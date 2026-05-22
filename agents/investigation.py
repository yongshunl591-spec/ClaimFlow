"""调查取证 Agent - 收集订单信息、历史记录、相关证据"""
from datetime import datetime

from agents.base import BaseAgent
from models.schemas import AgentResult
from models import database


class InvestigationAgent(BaseAgent):
    """调查取证 Agent"""

    def __init__(self):
        super().__init__(
            agent_id="agent_investigation",
            agent_name="InvestigationAgent",
            capabilities=["订单查询", "历史调查", "证据收集", "关系分析"]
        )

    async def _process(self, task: dict) -> AgentResult:
        """根据分类结果，收集订单信息、历史记录，生成调查报告"""
        upstream = task.get("upstream_results", {})
        reception_data = upstream.get("reception", {}).get("data", {})
        classification_data = upstream.get("classification", {}).get("data", {})

        customer_id = reception_data.get("customer_id")
        order_id = reception_data.get("order_id")
        category = classification_data.get("category", "unknown")
        sub_category = classification_data.get("sub_category", "")
        ticket_id = task.get("ticket_id", "")

        # ========== 收集客户信息 ==========
        customer_info = reception_data.get("customer_info")
        if not customer_info and customer_id:
            customer_info = await database.query_customer(customer_id)

        # ========== 收集订单信息 ==========
        order_info = reception_data.get("order_info")
        if not order_info and order_id:
            order_info = await database.query_order(order_id)

        # ========== 收集客户所有订单 ==========
        customer_orders = []
        if customer_id:
            customer_orders = await database.query_customer_orders(customer_id)

        # ========== 收集历史工单 ==========
        history_tickets = []
        if customer_id:
            history_tickets = await database.query_customer_tickets(customer_id)

        # ========== 统计理赔次数 ==========
        claim_count = 0
        if customer_id:
            claim_count = await database.count_customer_claims(customer_id)

        # ========== 生成调查报告 ==========
        report = self._generate_report(
            customer_info, order_info, customer_orders,
            history_tickets, claim_count, category, sub_category
        )

        # ========== 记录事件 ==========
        if ticket_id:
            summary = f"调查完成: 客户风险={report['customer_risk']}, 历史申请={report['total_history']}, 理赔次数={claim_count}"
            await database.add_ticket_event(ticket_id, self.agent_name, "调查", summary)

        return AgentResult(
            status="success",
            data={
                "ticket_id": ticket_id,
                "customer_info": customer_info,
                "order_info": order_info,
                "customer_orders": customer_orders,
                "history_tickets": history_tickets,
                "claim_count": claim_count,
                "report": report,
            },
            confidence=0.85,
            reasoning=report.get("summary", "调查完成"),
        )

    def _generate_report(self, customer_info, order_info, customer_orders,
                         history_tickets, claim_count, category, sub_category) -> dict:
        """生成调查报告"""
        report = {
            "customer_risk": "unknown",
            "order_status": "unknown",
            "total_orders": 0,
            "total_spent": 0.0,
            "total_history": 0,
            "claim_count": claim_count,
            "order_in_warranty": False,
            "flags": [],
            "summary": "",
        }

        # 客户风险等级
        if customer_info:
            report["customer_risk"] = customer_info.get("risk_level", "unknown")
            report["total_spent"] = customer_info.get("total_spent", 0.0)
            report["total_history"] = customer_info.get("total_claims", 0)

        # 订单状态
        if order_info:
            report["order_status"] = order_info.get("status", "unknown")
            # 简单判断是否在保修期内（1年内）
            order_date_str = order_info.get("order_date", "")
            if order_date_str:
                try:
                    order_date = datetime.fromisoformat(order_date_str)
                    days_since = (datetime.now() - order_date).days
                    report["order_in_warranty"] = days_since <= 365
                    if days_since > 365:
                        report["flags"].append(f"订单已过保修期({days_since}天)")
                except (ValueError, TypeError):
                    pass
        else:
            report["flags"].append("未找到相关订单")

        # 总订单数
        report["total_orders"] = len(customer_orders) if customer_orders else 0

        # 高频申请检测
        if claim_count >= 3:
            report["flags"].append(f"高频理赔客户(共{claim_count}次)")

        # 历史工单检查
        if history_tickets:
            recent = [t for t in history_tickets if t.get("status") == "completed"]
            if len(recent) >= 3:
                report["flags"].append("近期有多次完成记录")

        # 生成摘要
        parts = []
        if customer_info:
            parts.append(f"客户[{customer_info.get('name', '未知')}]风险等级={report['customer_risk']}")
        if order_info:
            parts.append(f"订单[{order_info.get('product', '未知')}]状态={report['order_status']}")
            if report["order_in_warranty"]:
                parts.append("在保修期内")
            else:
                parts.append("可能已过保修期")
        if report["flags"]:
            parts.append(f"标记: {'; '.join(report['flags'])}")

        report["summary"] = " | ".join(parts) if parts else "调查完成，信息有限"
        report["total_history"] = len(history_tickets) if history_tickets else 0

        return report
