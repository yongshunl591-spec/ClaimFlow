"""FastAPI 路由"""
import asyncio
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse, FileResponse
import os

from models.schemas import (
    TicketCreateRequest, TicketDetailResponse, TicketListItem,
    TicketEventResponse, AgentStatusResponse, StatsResponse
)
from models import database

router = APIRouter()

# 全局引用（在 main.py 中设置）
workflow_engine = None
agents = {}
message_bus = None


def set_globals(engine, agent_dict, bus):
    """设置全局引用"""
    global workflow_engine, agents, message_bus
    workflow_engine = engine
    agents = agent_dict
    message_bus = bus


# ========== 页面路由 ==========

@router.get("/", response_class=HTMLResponse)
async def dashboard():
    """Dashboard 页面"""
    static_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
    html_path = os.path.join(static_dir, "dashboard.html")
    if os.path.exists(html_path):
        with open(html_path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h1>Dashboard not found</h1>")


# ========== API 路由 ==========

@router.post("/api/tickets")
async def create_ticket(request: TicketCreateRequest):
    """提交新工单（触发工作流）"""
    if workflow_engine is None:
        raise HTTPException(status_code=500, detail="工作流引擎未初始化")

    # 生成工单ID
    ticket_id = f"TK{uuid.uuid4().hex[:6].upper()}"

    # 构建工作流输入
    workflow_input = {
        "ticket_id": ticket_id,
        "customer_id": request.customer_id,
        "order_id": request.order_id,
        "description": request.description,
        "amount": request.amount,
    }

    # 异步执行工作流
    async def run_workflow():
        try:
            result = await workflow_engine.execute(workflow_input)
            print(f"[API] 工单 {ticket_id} 工作流执行完成: {result['status']}")
        except Exception as e:
            print(f"[API] 工单 {ticket_id} 工作流执行失败: {e}")

    # 启动工作流（非阻塞）
    asyncio.create_task(run_workflow())

    return {
        "ticket_id": ticket_id,
        "status": "processing",
        "message": "工单已提交，正在处理中",
    }


@router.get("/api/tickets")
async def list_tickets(
    status: Optional[str] = Query(None, description="按状态过滤"),
    category: Optional[str] = Query(None, description="按分类过滤"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """查询工单列表"""
    tickets = await database.list_tickets(status=status, category=category, limit=limit, offset=offset)
    return {
        "total": len(tickets),
        "items": tickets,
    }


@router.get("/api/tickets/{ticket_id}")
async def get_ticket_detail(ticket_id: str):
    """查询工单详情（含事件流）"""
    ticket = await database.get_ticket(ticket_id)
    if not ticket:
        raise HTTPException(status_code=404, detail=f"工单 {ticket_id} 不存在")

    events = await database.get_ticket_events(ticket_id)

    return {
        "id": ticket["id"],
        "customer_id": ticket.get("customer_id"),
        "order_id": ticket.get("order_id"),
        "description": ticket.get("description", ""),
        "category": ticket.get("category", "unknown"),
        "sub_category": ticket.get("sub_category", ""),
        "status": ticket.get("status", "pending"),
        "amount": ticket.get("amount", 0),
        "result": ticket.get("result", ""),
        "created_at": ticket.get("created_at", ""),
        "updated_at": ticket.get("updated_at", ""),
        "events": [
            {
                "id": e["id"],
                "ticket_id": e["ticket_id"],
                "agent_name": e["agent_name"],
                "action": e["action"],
                "result": e["result"],
                "timestamp": e["timestamp"],
            }
            for e in events
        ],
    }


@router.get("/api/agents")
async def list_agents():
    """查询所有Agent状态"""
    result = []
    for agent in agents.values():
        result.append(agent.get_info())
    return {"agents": result}


@router.get("/api/agents/{agent_name}")
async def get_agent_detail(agent_name: str):
    """查询指定Agent详情"""
    if agent_name not in agents:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_name}' 不存在")
    return agents[agent_name].get_info()


@router.get("/api/stats")
async def get_stats():
    """系统统计"""
    stats = await database.get_stats()
    # 补充风险分布
    stats["risk_distribution"] = {
        "low": sum(1 for a in agents.values() if a.status.value == "idle"),
        "running": sum(1 for a in agents.values() if a.status.value == "running"),
        "error": sum(1 for a in agents.values() if a.status.value == "error"),
    }
    return stats


@router.get("/api/workflow/status")
async def get_workflow_status():
    """获取工作流状态"""
    if workflow_engine is None:
        raise HTTPException(status_code=500, detail="工作流引擎未初始化")
    return workflow_engine.get_workflow_status()
