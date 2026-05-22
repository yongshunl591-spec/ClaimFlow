"""客服接待 Agent - 接收客户请求，提取关键信息，生成标准化工单"""
import re
from datetime import datetime

from agents.base import BaseAgent
from models.schemas import AgentResult
from models import database


class ReceptionAgent(BaseAgent):
    """客服接待 Agent"""

    def __init__(self):
        super().__init__(
            agent_id="agent_reception",
            agent_name="ReceptionAgent",
            capabilities=["信息提取", "工单创建", "意图识别"]
        )

    async def _process(self, task: dict) -> AgentResult:
        """解析客户描述，提取关键信息，创建标准化工单"""
        description = task.get("description", "")
        customer_id = task.get("customer_id")
        order_id = task.get("order_id")
        amount = task.get("amount")
        ticket_id = task.get("ticket_id", "")

        # ========== 信息提取 ==========
        extracted = self._extract_info(description)

        # 合并显式传入的信息和提取的信息
        final_customer_id = customer_id or extracted.get("customer_id")
        final_order_id = order_id or extracted.get("order_id")
        final_amount = amount or extracted.get("amount")

        # ========== 信息验证 ==========
        validation_issues = []
        customer_info = None
        order_info = None

        if final_customer_id:
            customer_info = await database.query_customer(final_customer_id)
            if not customer_info:
                validation_issues.append(f"客户ID '{final_customer_id}' 不存在")

        if final_order_id:
            order_info = await database.query_order(final_order_id)
            if not order_info:
                validation_issues.append(f"订单号 '{final_order_id}' 不存在")
            elif final_customer_id and order_info.get("customer_id") != final_customer_id:
                validation_issues.append(f"订单 '{final_order_id}' 不属于客户 '{final_customer_id}'")

        # ========== 生成工单数据 ==========
        ticket_data = {
            "id": ticket_id,
            "customer_id": final_customer_id,
            "order_id": final_order_id,
            "description": description,
            "category": "unknown",
            "status": "processing",
            "amount": final_amount or 0.0,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
        }

        # 如果有订单信息，补充金额
        if order_info and not final_amount:
            ticket_data["amount"] = order_info.get("amount", 0.0)

        # ========== 保存工单到数据库 ==========
        if ticket_id:
            await database.create_ticket(ticket_data)

        # ========== 判断是否需要补充信息 ==========
        need_info = False
        reasoning_parts = []

        if not final_customer_id:
            need_info = True
            reasoning_parts.append("缺少客户ID")
        if not final_order_id:
            reasoning_parts.append("缺少订单号（非必须）")

        if validation_issues:
            reasoning_parts.extend(validation_issues)

        # ========== 记录事件 ==========
        if ticket_id:
            action_summary = f"提取信息: 客户={final_customer_id or '未知'}, 订单={final_order_id or '未知'}, 金额={final_amount or '未指定'}"
            if validation_issues:
                action_summary += f" | 验证问题: {'; '.join(validation_issues)}"
            await database.add_ticket_event(ticket_id, self.agent_name, "接收工单", action_summary)

        # ========== 构建结果 ==========
        status = "success" if not need_info else "partial"
        reasoning = "; ".join(reasoning_parts) if reasoning_parts else "信息提取完整"

        return AgentResult(
            status=status,
            data={
                "ticket_id": ticket_id,
                "customer_id": final_customer_id,
                "order_id": final_order_id,
                "amount": ticket_data["amount"],
                "customer_info": customer_info,
                "order_info": order_info,
                "need_info": need_info,
                "validation_issues": validation_issues,
                "extracted_keywords": extracted.get("keywords", []),
            },
            confidence=0.9 if not need_info else 0.5,
            reasoning=reasoning,
        )

    def _extract_info(self, text: str) -> dict:
        """从自然语言中提取关键信息"""
        result = {"customer_id": None, "order_id": None, "amount": None, "keywords": []}

        # 提取客户ID (C开头+数字)
        customer_match = re.search(r'\b(C\d{3,})\b', text)
        if customer_match:
            result["customer_id"] = customer_match.group(1)

        # 提取订单号 (ORD开头+数字)
        order_match = re.search(r'\b(ORD\d{3,})\b', text)
        if order_match:
            result["order_id"] = order_match.group(1)

        # 提取金额
        amount_match = re.search(r'[¥￥]?\s*(\d+\.?\d*)\s*元?', text)
        if amount_match:
            try:
                result["amount"] = float(amount_match.group(1))
            except ValueError:
                pass

        # 提取关键词（用于后续分类）
        keywords = []
        keyword_patterns = {
            "退货": "退货", "退款": "退款", "换货": "换货", "维修": "维修", "投诉": "投诉",
            "损坏": "损坏", "破损": "损坏", "丢了": "丢失", "丢失": "丢失", "找不到": "丢失",
            "意外": "意外", "理赔": "理赔", "赔偿": "理赔", "咨询": "咨询", "询问": "咨询",
            "坏了": "损坏", "碎了": "损坏", "裂了": "损坏", "不工作": "维修", "不充电": "维修",
            "质量问题": "投诉", "假货": "投诉",
        }
        for pattern, keyword in keyword_patterns.items():
            if pattern in text:
                keywords.append(keyword)
        result["keywords"] = list(set(keywords))

        return result
