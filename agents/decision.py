"""决策审批 Agent - 综合各Agent意见做最终决定"""
from agents.base import BaseAgent
from models.schemas import AgentResult
from config import AGENT_CONFIG
from models import database


class DecisionAgent(BaseAgent):
    """决策审批 Agent"""

    def __init__(self):
        super().__init__(
            agent_id="agent_decision",
            agent_name="DecisionAgent",
            capabilities=["综合决策", "审批判断", "人工升级"]
        )

    async def _process(self, task: dict) -> AgentResult:
        """综合上游所有Agent结果，做最终决定"""
        upstream = task.get("upstream_results", {})
        reception_data = upstream.get("reception", {}).get("data", {})
        classification_data = upstream.get("classification", {}).get("data", {})
        investigation_data = upstream.get("investigation", {}).get("data", {})
        fraud_data = upstream.get("fraud_detection", {}).get("data", {})
        assessment_data = upstream.get("assessment", {}).get("data", {})

        ticket_id = task.get("ticket_id", "")
        category = classification_data.get("category", "unknown")
        sub_category = classification_data.get("sub_category", "")
        description = task.get("description", "")
        customer_info = reception_data.get("customer_info") or investigation_data.get("customer_info")

        # ========== 决策逻辑 ==========
        decision = "approved"  # approved / rejected / need_manual
        decision_reason = ""
        compensation = 0.0
        scheme = ""
        result_text = ""

        if category == "consultation":
            # 咨询路径：直接回复
            decision, decision_reason, compensation, scheme, result_text = self._handle_consultation(description, sub_category)

        elif category == "after_sales":
            # 售后路径
            decision, decision_reason, compensation, scheme, result_text = self._handle_after_sales(
                description, sub_category, investigation_data, customer_info
            )

        elif category == "claim":
            # 理赔路径
            decision, decision_reason, compensation, scheme, result_text = self._handle_claim(
                description, sub_category, investigation_data, fraud_data, assessment_data
            )

        else:
            decision = "need_manual"
            decision_reason = "无法确定问题类别，需人工审核"
            result_text = "需人工审核"

        # ========== 更新工单 ==========
        if ticket_id:
            from datetime import datetime
            now = datetime.now().isoformat()
            ticket_updates = {
                "status": "completed" if decision != "need_manual" else "need_manual",
                "result": result_text,
                "updated_at": now,
            }
            await database.update_ticket(ticket_id, ticket_updates)
            await database.add_ticket_event(
                ticket_id, self.agent_name, "决策",
                f"决定: {decision} | {decision_reason}"
            )

        # ========== 构建结果 ==========
        return AgentResult(
            status="success",
            data={
                "decision": decision,
                "decision_reason": decision_reason,
                "compensation": compensation,
                "scheme": scheme,
                "result_text": result_text,
                "category": category,
            },
            confidence=0.9 if decision != "need_manual" else 0.5,
            reasoning=f"最终决定: {decision} - {decision_reason}",
        )

    def _handle_consultation(self, description: str, sub_category: str) -> tuple:
        """处理咨询类工单"""
        # 生成咨询回复
        if any(kw in description for kw in ["退货", "退款"]):
            reply = "尊敬的客户，退货政策如下：收到商品7天内可无理由退货，15天内可换货。请保持商品原包装完好，联系客服发起退货申请。"
        elif any(kw in description for kw in ["保修", "维修"]):
            reply = "尊敬的客户，我司产品均享有一年保修服务。如需维修，请提供订单号和问题描述，我们将为您安排维修服务。"
        elif any(kw in description for kw in ["理赔", "赔偿"]):
            reply = "尊敬的客户，理赔申请需要提供：订单号、损坏照片、情况说明。我们将在1-3个工作日内完成审核。"
        else:
            reply = "尊敬的客户，感谢您的咨询。如有更多问题，请随时联系我们的客服团队。"

        return "approved", f"咨询回复: {reply[:30]}...", 0.0, "consultation_reply", reply

    def _handle_after_sales(self, description: str, sub_category: str,
                            investigation_data: dict, customer_info: dict) -> tuple:
        """处理售后类工单"""
        report = investigation_data.get("report", {})
        order_info = investigation_data.get("order_info")
        in_warranty = report.get("order_in_warranty", False)
        amount = order_info.get("amount", 0) if order_info else 0

        # 大额需要人工审批
        if amount > AGENT_CONFIG["auto_approval_amount_limit"]:
            return "need_manual", f"金额超过¥{AGENT_CONFIG['auto_approval_amount_limit']}，需人工审批", 0.0, "", "需人工审批"

        # 过保商品
        if not in_warranty and order_info:
            return "rejected", "商品已过保修期", 0.0, "", "拒绝：已过保修期"

        # 根据子类别处理
        if sub_category == "return":
            return "approved", "退货申请批准", amount, "full_refund", f"批准退货，全额退款¥{amount:.2f}"
        elif sub_category == "exchange":
            return "approved", "换货申请批准", 0.0, "exchange", "批准换货"
        elif sub_category == "repair":
            return "approved", "维修申请批准", 0.0, "repair", "批准维修"
        elif sub_category == "complaint":
            return "need_manual", "投诉需人工处理", 0.0, "", "升级人工处理投诉"
        else:
            return "need_manual", "售后类型不明确，需人工确认", 0.0, "", "需人工确认"

    def _handle_claim(self, description: str, sub_category: str,
                      investigation_data: dict, fraud_data: dict, assessment_data: dict) -> tuple:
        """处理理赔类工单"""
        fraud_risk = fraud_data.get("risk_level", "low")
        fraud_score = fraud_data.get("fraud_score", 0)
        compensation = assessment_data.get("compensation_amount", 0)
        scheme = assessment_data.get("scheme", "")
        scheme_name = assessment_data.get("scheme_name", "")
        order_info = investigation_data.get("order_info")
        order_amount = order_info.get("amount", 0) if order_info else 0

        # 高风险直接拒绝
        if fraud_risk == "high":
            return (
                "rejected",
                f"欺诈风险评分{fraud_score}分(高风险)，拒绝理赔",
                0.0,
                "reject",
                f"拒绝理赔：欺诈风险过高(评分{fraud_score})"
            )

        # 大额需人工审批
        if compensation > AGENT_CONFIG["auto_approval_amount_limit"]:
            return (
                "need_manual",
                f"赔付金额¥{compensation:.2f}超过¥{AGENT_CONFIG['auto_approval_amount_limit']}，需人工审批",
                compensation,
                scheme,
                f"建议{scheme_name}¥{compensation:.2f}，需人工审批"
            )

        # 中风险但金额不大，可以批准但附加说明
        if fraud_risk == "medium":
            reason = f"欺诈风险评分{fraud_score}分(中风险)，赔付已做调整"
        else:
            reason = "理赔申请审核通过"

        return (
            "approved",
            reason,
            compensation,
            scheme,
            f"{scheme_name}¥{compensation:.2f}" if compensation > 0 else scheme_name
        )
