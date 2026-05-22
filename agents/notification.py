"""通知反馈 Agent - 向客户推送处理结果，记录通知日志"""
from agents.base import BaseAgent
from models.schemas import AgentResult
from models import database


class NotificationAgent(BaseAgent):
    """通知反馈 Agent"""

    def __init__(self):
        super().__init__(
            agent_id="agent_notification",
            agent_name="NotificationAgent",
            capabilities=["通知生成", "消息推送", "日志记录"]
        )

    async def _process(self, task: dict) -> AgentResult:
        """生成客户通知文案，记录通知日志"""
        upstream = task.get("upstream_results", {})
        reception_data = upstream.get("reception", {}).get("data", {})
        classification_data = upstream.get("classification", {}).get("data", {})
        decision_data = upstream.get("decision", {}).get("data", {})

        ticket_id = task.get("ticket_id", "")
        customer_id = reception_data.get("customer_id")
        customer_info = reception_data.get("customer_info") or upstream.get("investigation", {}).get("data", {}).get("customer_info")

        decision = decision_data.get("decision", "unknown")
        result_text = decision_data.get("result_text", "")
        compensation = decision_data.get("compensation", 0)
        scheme = decision_data.get("scheme", "")
        category = classification_data.get("category", "unknown")

        # ========== 生成通知文案 ==========
        customer_name = customer_info.get("name", "客户") if customer_info else "客户"
        notification = self._generate_notification(
            customer_name, decision, result_text, compensation, scheme, category
        )

        # ========== 记录通知 ==========
        if ticket_id:
            await database.add_notification(ticket_id, customer_id, notification, "system")
            await database.add_ticket_event(
                ticket_id, self.agent_name, "通知",
                f"已向客户 {customer_name} 发送通知"
            )

        return AgentResult(
            status="success",
            data={
                "ticket_id": ticket_id,
                "customer_id": customer_id,
                "notification": notification,
                "channel": "system",
            },
            confidence=1.0,
            reasoning=f"已生成并发送通知给客户 {customer_name}",
        )

    def _generate_notification(self, customer_name: str, decision: str,
                                result_text: str, compensation: float,
                                scheme: str, category: str) -> str:
        """生成客户通知文案"""
        notification = f"尊敬的{customer_name}，您好！\n\n"

        if decision == "approved":
            notification += "您的工单已审核通过。\n"
            if compensation > 0:
                notification += f"赔付方案：{result_text}\n"
                notification += f"赔付金额：¥{compensation:.2f}\n"
            elif scheme == "exchange":
                notification += "处理方案：我们将为您安排换货。\n"
            elif scheme == "repair":
                notification += "处理方案：我们将为您安排维修服务。\n"
            elif scheme == "consultation_reply":
                notification += f"{result_text}\n"
            else:
                notification += f"处理方案：{result_text}\n"

            notification += "\n我们将在1-3个工作日内完成后续处理，请留意通知。"

        elif decision == "rejected":
            notification += "很遗憾，您的申请未能通过审核。\n"
            notification += f"原因：{result_text}\n"
            notification += "\n如您有异议，请联系人工客服进行申诉。"

        elif decision == "need_manual":
            notification += "您的工单需要人工审核，我们已将您的申请转交给专业客服团队。\n"
            notification += "预计1-2个工作日内会有专人联系您，请保持联系方式畅通。"

        else:
            notification += f"您的工单状态已更新：{result_text}"

        notification += "\n\n感谢您的耐心等待！\n— 智能售后与理赔处理系统"

        return notification
