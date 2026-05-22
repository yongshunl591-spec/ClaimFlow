"""DAG 工作流引擎 - 支持条件分支"""
import asyncio
from datetime import datetime
from typing import Callable, Optional
from enum import Enum

from models.schemas import AgentResult, TicketStatus


class WorkflowStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PAUSED = "paused"


class WorkflowNode:
    """工作流节点"""

    def __init__(self, name: str, agent_name: str, condition: Optional[Callable] = None):
        """
        Args:
            name: 节点名称
            agent_name: 绑定的 Agent 名称
            condition: 条件函数，接收上游结果 dict，返回 bool 决定是否执行此节点
        """
        self.name = name
        self.agent_name = agent_name
        self.condition = condition
        self.result: Optional[AgentResult] = None
        self.status = "pending"
        self.started_at: Optional[str] = None
        self.finished_at: Optional[str] = None


class WorkflowEdge:
    """工作流边"""

    def __init__(self, from_node: str, to_node: str, condition: Optional[Callable] = None, label: str = ""):
        """
        Args:
            from_node: 源节点名称
            to_node: 目标节点名称
            condition: 条件函数，接收上游所有结果 dict，返回 bool 决定是否走这条边
            label: 边的标签（用于可视化）
        """
        self.from_node = from_node
        self.to_node = to_node
        self.condition = condition
        self.label = label


class WorkflowEngine:
    """DAG 工作流引擎"""

    def __init__(self, message_bus=None):
        self.nodes: dict[str, WorkflowNode] = {}
        self.edges: list[WorkflowEdge] = []
        self.agents = {}  # agent_name -> agent_instance
        self.message_bus = message_bus
        self._execution_log: list[dict] = []

    def register_agent(self, agent):
        """注册 Agent 实例"""
        self.agents[agent.agent_name] = agent

    def add_node(self, name: str, agent_name: str, condition: Optional[Callable] = None):
        """添加节点"""
        self.nodes[name] = WorkflowNode(name, agent_name, condition)

    def add_edge(self, from_node: str, to_node: str, condition: Optional[Callable] = None, label: str = ""):
        """添加边"""
        self.edges.append(WorkflowEdge(from_node, to_node, condition, label))

    def _get_entry_nodes(self) -> list[str]:
        """获取入度为0的起始节点"""
        targets = {e.to_node for e in self.edges}
        return [n for n in self.nodes if n not in targets]

    def _get_next_nodes(self, node_name: str, results: dict) -> list[str]:
        """根据当前节点和已有结果，获取下一批要执行的节点"""
        next_nodes = []
        for edge in self.edges:
            if edge.from_node == node_name:
                if edge.condition is None or edge.condition(results):
                    next_nodes.append(edge.to_node)
        return next_nodes

    async def execute(self, initial_input: dict) -> dict:
        """
        执行工作流
        Args:
            initial_input: 初始输入，包含 ticket_id、description 等
        Returns:
            完整的执行结果
        """
        results: dict[str, AgentResult] = {}
        ticket_id = initial_input.get("ticket_id", "unknown")

        print(f"\n{'='*60}")
        print(f"[工作流引擎] 开始执行工作流 - 工单: {ticket_id}")
        print(f"{'='*60}")

        # 获取起始节点
        entry_nodes = self._get_entry_nodes()
        if not entry_nodes:
            raise ValueError("工作流没有起始节点")

        # 重置所有节点状态
        for node in self.nodes.values():
            node.status = "pending"
            node.result = None
            node.started_at = None
            node.finished_at = None

        # 使用 BFS 执行
        current_batch = entry_nodes
        executed = set()

        while current_batch:
            next_batch = []

            for node_name in current_batch:
                if node_name in executed:
                    continue

                node = self.nodes[node_name]

                # 检查节点条件
                if node.condition and not node.condition(results):
                    print(f"[工作流引擎] 节点 '{node_name}' 条件不满足，跳过")
                    node.status = "skipped"
                    executed.add(node_name)
                    continue

                # 检查 Agent 是否存在
                agent = self.agents.get(node.agent_name)
                if not agent:
                    print(f"[工作流引擎] Agent '{node.agent_name}' 未注册，跳过节点 '{node_name}'")
                    node.status = "error"
                    executed.add(node_name)
                    continue

                # 执行节点
                node.status = "running"
                node.started_at = datetime.now().isoformat()
                print(f"\n[工作流引擎] ▶ 执行节点: {node_name} (Agent: {node.agent_name})")

                try:
                    # 构建任务上下文
                    task = {
                        **initial_input,
                        "upstream_results": {k: v.model_dump() for k, v in results.items()},
                    }

                    # 执行 Agent
                    agent_result = await agent.execute(task)
                    node.result = agent_result
                    node.status = "completed"
                    results[node_name] = agent_result

                    print(f"[工作流引擎] ✓ 节点 '{node_name}' 完成 - 状态: {agent_result.status}, 置信度: {agent_result.confidence}")

                    # 广播消息
                    if self.message_bus:
                        await self.message_bus.broadcast(
                            node.agent_name,
                            "task_completed",
                            {"ticket_id": ticket_id, "node": node_name, "result": agent_result.model_dump()}
                        )

                except Exception as e:
                    node.status = "failed"
                    node.result = AgentResult(status="error", data={}, confidence=0, reasoning=str(e))
                    results[node_name] = node.result
                    print(f"[工作流引擎] ✗ 节点 '{node_name}' 失败: {e}")

                node.finished_at = datetime.now().isoformat()
                executed.add(node_name)

                # 获取下游节点
                next_nodes = self._get_next_nodes(node_name, results)
                next_batch.extend(n for n in next_nodes if n not in executed)

            # 去重
            current_batch = list(dict.fromkeys(next_batch))

        print(f"\n{'='*60}")
        print(f"[工作流引擎] 工作流执行完成 - 工单: {ticket_id}")
        completed = sum(1 for n in self.nodes.values() if n.status == "completed")
        total = len(self.nodes)
        print(f"[工作流引擎] 完成 {completed}/{total} 个节点")
        print(f"{'='*60}\n")

        return {
            "ticket_id": ticket_id,
            "status": "completed" if all(n.status in ("completed", "skipped", "pending") for n in self.nodes.values()) else ("partial" if any(n.status == "completed" for n in self.nodes.values()) else "failed"),
            "results": {k: v.model_dump() for k, v in results.items()},
            "nodes": {k: {"status": v.status, "started_at": v.started_at, "finished_at": v.finished_at} for k, v in self.nodes.items()},
        }

    def get_workflow_status(self) -> dict:
        """获取工作流当前状态（用于可视化）"""
        return {
            "nodes": {
                name: {
                    "agent_name": node.agent_name,
                    "status": node.status,
                    "condition": node.condition is not None,
                }
                for name, node in self.nodes.items()
            },
            "edges": [
                {"from": e.from_node, "to": e.to_node, "label": e.label, "has_condition": e.condition is not None}
                for e in self.edges
            ],
        }
