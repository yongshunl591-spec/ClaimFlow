"""智能售后与理赔处理系统 - 应用入口"""
import asyncio
import sys
import os

# 确保项目根目录在 Python 路径中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
import uvicorn

from config import HOST, PORT
from models.database import init_database
from engine.message_bus import MessageBus
from engine.workflow import WorkflowEngine
from agents import (
    ReceptionAgent, ClassificationAgent, InvestigationAgent,
    FraudDetectionAgent, AssessmentAgent, DecisionAgent, NotificationAgent
)
from api.routes import router, set_globals


def build_workflow(engine: WorkflowEngine):
    """构建工作流 DAG"""
    # 添加节点
    engine.add_node("reception", "ReceptionAgent")
    engine.add_node("classification", "ClassificationAgent")
    engine.add_node("investigation", "InvestigationAgent")
    engine.add_node("fraud_detection", "FraudDetectionAgent")
    engine.add_node("assessment", "AssessmentAgent")
    engine.add_node("decision", "DecisionAgent")
    engine.add_node("notification", "NotificationAgent")

    # 定义条件分支函数
    # results 是 dict[str, AgentResult]，需要用属性访问
    def _get_category(results):
        """从上游结果中获取分类"""
        from models.schemas import AgentResult
        cls_result = results.get("classification")
        if cls_result is None:
            return "unknown"
        # AgentResult 对象有 .data 属性
        if isinstance(cls_result, AgentResult):
            return cls_result.data.get("category", "unknown")
        # 也可能是 dict（序列化后的）
        if isinstance(cls_result, dict):
            data = cls_result.get("data", {})
            return data.get("category", "unknown")
        return "unknown"

    def is_after_sales(results):
        return _get_category(results) == "after_sales"

    def is_claim(results):
        return _get_category(results) == "claim"

    def is_consultation(results):
        return _get_category(results) == "consultation"

    def is_unknown(results):
        cat = _get_category(results)
        return cat not in ("after_sales", "claim", "consultation")

    # 添加边
    # Reception → Classification（必经路径）
    engine.add_edge("reception", "classification", label="必经")

    # Classification → Investigation（售后 & 理赔路径）
    engine.add_edge("classification", "investigation", condition=is_after_sales, label="售后")
    engine.add_edge("classification", "investigation", condition=is_claim, label="理赔")
    engine.add_edge("classification", "investigation", condition=is_unknown, label="未知")

    # Investigation → FraudDetection（仅理赔路径）
    engine.add_edge("investigation", "fraud_detection", condition=is_claim, label="理赔→欺诈检测")

    # FraudDetection → Assessment（仅理赔路径）
    engine.add_edge("fraud_detection", "assessment", condition=is_claim, label="理赔→评估")

    # Assessment → Decision（理赔路径）
    engine.add_edge("assessment", "decision", condition=is_claim, label="理赔→决策")

    # Investigation → Decision（售后路径）
    engine.add_edge("investigation", "decision", condition=is_after_sales, label="售后→决策")
    engine.add_edge("investigation", "decision", condition=is_unknown, label="未知→决策")

    # Classification → Decision（咨询路径：直接跳过调查）
    engine.add_edge("classification", "decision", condition=is_consultation, label="咨询→决策")

    # Decision → Notification（必经路径）
    engine.add_edge("decision", "notification", label="通知")


async def startup():
    """应用启动初始化"""
    # 1. 初始化数据库
    await init_database()
    print("[启动] 数据库初始化完成")

    # 2. 创建消息总线
    bus = MessageBus()
    print("[启动] 消息总线创建完成")

    # 3. 创建所有 Agent
    agent_list = [
        ReceptionAgent(),
        ClassificationAgent(),
        InvestigationAgent(),
        FraudDetectionAgent(),
        AssessmentAgent(),
        DecisionAgent(),
        NotificationAgent(),
    ]

    agents_dict = {}
    for agent in agent_list:
        agent.set_message_bus(bus)
        bus.register(agent.agent_name)
        agents_dict[agent.agent_name] = agent
    print(f"[启动] 已创建 {len(agents_dict)} 个 Agent")

    # 4. 创建工作流引擎
    engine = WorkflowEngine(message_bus=bus)
    for agent in agent_list:
        engine.register_agent(agent)

    # 5. 构建工作流 DAG
    build_workflow(engine)
    print("[启动] 工作流引擎构建完成")

    # 6. 设置全局引用
    set_globals(engine, agents_dict, bus)

    return engine, agents_dict, bus


# 创建 FastAPI 应用
app = FastAPI(
    title="智能售后与理赔处理系统",
    description="多智能体协作的售后与理赔自动处理系统",
    version="1.0.0",
)

# 挂载路由
app.include_router(router)


@app.on_event("startup")
async def on_startup():
    """FastAPI 启动事件"""
    await startup()
    print(f"\n{'='*60}")
    print(f"  智能售后与理赔处理系统 已启动")
    print(f"  访问地址: http://{HOST}:{PORT}")
    print(f"  API文档: http://{HOST}:{PORT}/docs")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    uvicorn.run("main:app", host=HOST, port=PORT, reload=False)
