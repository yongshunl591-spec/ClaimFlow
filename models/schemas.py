"""Pydantic 请求/响应模型"""
from pydantic import BaseModel, Field
from typing import Optional, Any
from datetime import datetime
from enum import Enum


# ========== 枚举类型 ==========

class TicketStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    NEED_INFO = "need_info"
    NEED_MANUAL = "need_manual"


class CategoryType(str, Enum):
    AFTER_SALES = "after_sales"      # 售后问题
    CLAIM = "claim"                  # 理赔申请
    CONSULTATION = "consultation"    # 一般咨询
    UNKNOWN = "unknown"             # 未知


class AgentStatus(str, Enum):
    IDLE = "idle"
    RUNNING = "running"
    ERROR = "error"


class AfterSalesSubType(str, Enum):
    RETURN = "return"        # 退货
    EXCHANGE = "exchange"    # 换货
    REPAIR = "repair"        # 维修
    COMPLAINT = "complaint"  # 投诉


class ClaimSubType(str, Enum):
    DAMAGED = "damaged"      # 损坏
    LOST = "lost"            # 丢失
    ACCIDENT = "accident"    # 意外


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


# ========== 请求模型 ==========

class TicketCreateRequest(BaseModel):
    """创建工单请求"""
    customer_id: Optional[str] = Field(None, description="客户ID")
    order_id: Optional[str] = Field(None, description="订单号")
    description: str = Field(..., description="问题描述")
    amount: Optional[float] = Field(None, description="涉及金额")


class TicketQueryRequest(BaseModel):
    """工单查询请求"""
    status: Optional[TicketStatus] = None
    category: Optional[CategoryType] = None
    limit: int = Field(20, ge=1, le=100)
    offset: int = Field(0, ge=0)


# ========== 响应模型 ==========

class AgentResult(BaseModel):
    """Agent 处理结果"""
    status: str = Field(..., description="处理状态: success/partial/error")
    data: dict = Field(default_factory=dict, description="处理数据")
    confidence: float = Field(1.0, ge=0, le=1, description="置信度")
    reasoning: str = Field("", description="决策理由")


class TicketEventResponse(BaseModel):
    """工单事件"""
    id: int
    ticket_id: str
    agent_name: str
    action: str
    result: str
    timestamp: str


class TicketDetailResponse(BaseModel):
    """工单详情"""
    id: str
    customer_id: Optional[str] = None
    order_id: Optional[str] = None
    description: str
    category: str = "unknown"
    status: str = "pending"
    created_at: str = ""
    updated_at: str = ""
    events: list[TicketEventResponse] = Field(default_factory=list)


class TicketListItem(BaseModel):
    """工单列表项"""
    id: str
    customer_id: Optional[str] = None
    order_id: Optional[str] = None
    description: str
    category: str = "unknown"
    status: str = "pending"
    created_at: str = ""


class AgentStatusResponse(BaseModel):
    """Agent状态响应"""
    agent_id: str
    agent_name: str
    status: str
    capabilities: list[str] = Field(default_factory=list)
    last_action: Optional[str] = None
    processed_count: int = 0


class StatsResponse(BaseModel):
    """系统统计响应"""
    total_tickets: int = 0
    pending_tickets: int = 0
    processing_tickets: int = 0
    completed_tickets: int = 0
    failed_tickets: int = 0
    completion_rate: float = 0.0
    avg_processing_time_seconds: float = 0.0
    risk_distribution: dict = Field(default_factory=dict)
    category_distribution: dict = Field(default_factory=dict)


class MessagePayload(BaseModel):
    """消息总线消息"""
    from_agent: str
    to_agent: Optional[str] = None  # None 表示广播
    msg_type: str
    payload: dict = Field(default_factory=dict)
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())
