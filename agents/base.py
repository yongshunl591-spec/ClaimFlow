"""Agent 基类 - 包含消息总线接口、状态管理"""
import asyncio
import time
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Optional

from models.schemas import AgentResult, AgentStatus


class BaseAgent(ABC):
    """所有 Agent 的基类"""

    def __init__(self, agent_id: str, agent_name: str, capabilities: list[str] = None):
        self.agent_id = agent_id
        self.agent_name = agent_name
        self.status = AgentStatus.IDLE
        self.capabilities = capabilities or []
        self.processed_count = 0
        self.last_action: Optional[str] = None
        self.last_processed_at: Optional[str] = None
        self._message_bus = None
        self._execution_times: list[float] = []

    def set_message_bus(self, bus):
        """设置消息总线"""
        self._message_bus = bus

    async def execute(self, task: dict) -> AgentResult:
        """
        执行任务（模板方法）
        Args:
            task: 任务上下文，包含工单信息和上游结果
        Returns:
            AgentResult: 结构化处理结果
        """
        self.status = AgentStatus.RUNNING
        start_time = time.time()
        print(f"[{self.agent_name}] 开始处理任务...")

        try:
            result = await self._process(task)
            self.processed_count += 1
            self.last_action = f"处理完成: {result.reasoning[:50]}"
            self.last_processed_at = datetime.now().isoformat()

            elapsed = time.time() - start_time
            self._execution_times.append(elapsed)
            print(f"[{self.agent_name}] 处理完成 (耗时: {elapsed:.2f}s, 置信度: {result.confidence})")

            self.status = AgentStatus.IDLE
            return result

        except Exception as e:
            elapsed = time.time() - start_time
            self._execution_times.append(elapsed)
            print(f"[{self.agent_name}] 处理异常: {e}")
            self.status = AgentStatus.ERROR
            self.last_action = f"处理异常: {str(e)[:50]}"
            return AgentResult(
                status="error",
                data={"error": str(e)},
                confidence=0.0,
                reasoning=f"Agent 处理异常: {e}"
            )

    @abstractmethod
    async def _process(self, task: dict) -> AgentResult:
        """子类实现的具体处理逻辑"""
        pass

    async def send_message(self, target: str, msg_type: str, payload: dict):
        """向目标 Agent 发送消息"""
        if self._message_bus:
            from models.schemas import MessagePayload
            msg = MessagePayload(
                from_agent=self.agent_name,
                to_agent=target,
                msg_type=msg_type,
                payload=payload,
                timestamp=datetime.now().isoformat()
            )
            await self._message_bus.send(msg)

    async def receive_message(self) -> Optional[dict]:
        """接收消息"""
        if self._message_bus:
            msg = await self._message_bus.receive(self.agent_name, timeout=0.1)
            return msg.model_dump() if msg else None
        return None

    def get_info(self) -> dict:
        """获取 Agent 信息"""
        avg_time = sum(self._execution_times) / len(self._execution_times) if self._execution_times else 0
        return {
            "agent_id": self.agent_id,
            "agent_name": self.agent_name,
            "status": self.status.value,
            "capabilities": self.capabilities,
            "last_action": self.last_action,
            "processed_count": self.processed_count,
            "avg_execution_time": round(avg_time, 3),
        }
