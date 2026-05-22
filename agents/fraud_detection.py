"""欺诈检测 Agent - 仅理赔路径触发，检查异常模式，输出风险评分"""
from agents.base import BaseAgent
from models.schemas import AgentResult
from config import AGENT_CONFIG
from models import database


class FraudDetectionAgent(BaseAgent):
    """欺诈检测 Agent"""

    # 评分规则
    SCORING_RULES = {
        "high_frequency": {"score": 30, "desc": "高频申请(≥3次理赔)"},
        "large_amount": {"score": 20, "desc": "大额索赔(>5000元)"},
        "info_contradiction": {"score": 25, "desc": "信息矛盾"},
        "new_customer": {"score": 10, "desc": "新客户(注册<90天)"},
        "high_risk_customer": {"score": 20, "desc": "高风险客户标记"},
        "order_mismatch": {"score": 15, "desc": "订单信息不匹配"},
        "no_order_found": {"score": 25, "desc": "未找到关联订单"},
        "over_warranty": {"score": 10, "desc": "已过保修期"},
    }

    def __init__(self):
        super().__init__(
            agent_id="agent_fraud_detection",
            agent_name="FraudDetectionAgent",
            capabilities=["风险评分", "异常检测", "模式识别"]
        )

    async def _process(self, task: dict) -> AgentResult:
        """基于规则进行欺诈风险评分"""
        upstream = task.get("upstream_results", {})
        reception_data = upstream.get("reception", {}).get("data", {})
        classification_data = upstream.get("classification", {}).get("data", {})
        investigation_data = upstream.get("investigation", {}).get("data", {})

        ticket_id = task.get("ticket_id", "")
        report = investigation_data.get("report", {})
        customer_info = reception_data.get("customer_info") or investigation_data.get("customer_info")
        order_info = reception_data.get("order_info") or investigation_data.get("order_info")

        # ========== 风险评分 ==========
        total_score = 0
        triggered_rules = []
        details = []

        # 规则1: 高频申请
        claim_count = investigation_data.get("claim_count", 0)
        if claim_count >= 3:
            total_score += self.SCORING_RULES["high_frequency"]["score"]
            triggered_rules.append("high_frequency")
            details.append(f"高频申请: {claim_count}次理赔")

        # 规则2: 大额索赔
        amount = reception_data.get("amount", 0) or 0
        if amount > 5000:
            total_score += self.SCORING_RULES["large_amount"]["score"]
            triggered_rules.append("large_amount")
            details.append(f"大额索赔: ¥{amount:.2f}")

        # 规则3: 信息矛盾
        validation_issues = reception_data.get("validation_issues", [])
        if validation_issues:
            total_score += self.SCORING_RULES["info_contradiction"]["score"]
            triggered_rules.append("info_contradiction")
            details.append(f"信息矛盾: {'; '.join(validation_issues)}")

        # 规则4: 新客户
        if customer_info:
            register_date = customer_info.get("register_date", "")
            if register_date:
                from datetime import datetime
                try:
                    reg_dt = datetime.fromisoformat(register_date)
                    days = (datetime.now() - reg_dt).days
                    if days < 90:
                        total_score += self.SCORING_RULES["new_customer"]["score"]
                        triggered_rules.append("new_customer")
                        details.append(f"新客户: 注册{days}天")
                except (ValueError, TypeError):
                    pass

        # 规则5: 高风险客户
        risk_level = report.get("customer_risk", "unknown")
        if risk_level == "high":
            total_score += self.SCORING_RULES["high_risk_customer"]["score"]
            triggered_rules.append("high_risk_customer")
            details.append("高风险客户标记")

        # 规则6: 订单不匹配
        if order_info:
            # 检查订单金额与索赔金额是否差距过大
            order_amount = order_info.get("amount", 0)
            if amount > order_amount * 1.2 and amount > 0:
                total_score += self.SCORING_RULES["order_mismatch"]["score"]
                triggered_rules.append("order_mismatch")
                details.append(f"索赔金额({amount})超出订单金额({order_amount})20%")
        else:
            # 未找到订单
            total_score += self.SCORING_RULES["no_order_found"]["score"]
            triggered_rules.append("no_order_found")
            details.append("未找到关联订单")

        # 规则7: 过保修期
        flags = report.get("flags", [])
        if any("过保修期" in f for f in flags):
            total_score += self.SCORING_RULES["over_warranty"]["score"]
            triggered_rules.append("over_warranty")
            details.append("已过保修期")

        # ========== 确定风险等级 ==========
        high_threshold = AGENT_CONFIG["fraud_score_high"]
        medium_threshold = AGENT_CONFIG["fraud_score_medium"]

        if total_score >= high_threshold:
            risk_level_result = "high"
        elif total_score >= medium_threshold:
            risk_level_result = "medium"
        else:
            risk_level_result = "low"

        # ========== 记录事件 ==========
        if ticket_id:
            result_text = f"风险评分:{total_score}({risk_level_result}风险)"
            if triggered_rules:
                result_text += f" - 触发规则: {', '.join(triggered_rules)}"
            await database.add_ticket_event(ticket_id, self.agent_name, "欺诈检测", result_text)

        # ========== 构建结果 ==========
        risk_names = {"low": "低风险", "medium": "中风险", "high": "高风险"}
        reasoning = f"欺诈风险评分: {total_score}分({risk_names[risk_level_result]})"
        if details:
            reasoning += f"，原因: {'; '.join(details)}"

        confidence = min(total_score / 100, 1.0) if total_score > 0 else 0.9

        return AgentResult(
            status="success",
            data={
                "fraud_score": total_score,
                "risk_level": risk_level_result,
                "triggered_rules": triggered_rules,
                "details": details,
                "max_possible_score": sum(r["score"] for r in self.SCORING_RULES.values()),
            },
            confidence=confidence,
            reasoning=reasoning,
        )
