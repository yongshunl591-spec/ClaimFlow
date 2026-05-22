"""理赔评估 Agent - 仅理赔路径触发，计算赔付金额和方案"""
from agents.base import BaseAgent
from models.schemas import AgentResult
from models import database


class AssessmentAgent(BaseAgent):
    """理赔评估 Agent"""

    # 赔付方案
    SCHEMES = {
        "full_refund": "全额退款",
        "partial_refund": "部分退款",
        "exchange": "换货",
        "repair": "维修",
        "reject": "拒绝赔付",
    }

    # 损坏程度对应赔付比例
    DAMAGE_RATIO = {
        "complete": 1.0,    # 完全损坏
        "severe": 0.7,      # 严重损坏
        "moderate": 0.5,    # 中度损坏
        "minor": 0.3,       # 轻微损坏
        "cosmetic": 0.1,    # 外观瑕疵
    }

    def __init__(self):
        super().__init__(
            agent_id="agent_assessment",
            agent_name="AssessmentAgent",
            capabilities=["赔付计算", "方案制定", "责任判定"]
        )

    async def _process(self, task: dict) -> AgentResult:
        """根据调查报告和风险评分计算赔付金额和方案"""
        upstream = task.get("upstream_results", {})
        reception_data = upstream.get("reception", {}).get("data", {})
        classification_data = upstream.get("classification", {}).get("data", {})
        investigation_data = upstream.get("investigation", {}).get("data", {})
        fraud_data = upstream.get("fraud_detection", {}).get("data", {})

        ticket_id = task.get("ticket_id", "")
        description = task.get("description", "")
        order_info = reception_data.get("order_info") or investigation_data.get("order_info")
        customer_info = reception_data.get("customer_info") or investigation_data.get("customer_info")
        fraud_score = fraud_data.get("fraud_score", 0)
        fraud_risk = fraud_data.get("risk_level", "low")
        sub_category = classification_data.get("sub_category", "damaged")

        # ========== 责任判定 ==========
        liability = self._determine_liability(description, sub_category, order_info, investigation_data)

        # ========== 损坏程度评估 ==========
        damage_level = self._assess_damage(description, sub_category)

        # ========== 计算赔付金额 ==========
        order_amount = order_info.get("amount", 0) if order_info else 0
        claim_amount = reception_data.get("amount", 0) or order_amount

        # 基础赔付比例
        base_ratio = self.DAMAGE_RATIO.get(damage_level, 0.5)

        # 责任调整
        liability_multiplier = {"full": 1.0, "partial": 0.7, "customer": 0.2, "none": 0.0}
        multiplier = liability_multiplier.get(liability, 0.5)

        # 风险调整
        if fraud_risk == "high":
            multiplier *= 0.0  # 高风险直接拒绝
        elif fraud_risk == "medium":
            multiplier *= 0.6  # 中风险降低赔付

        # 最终赔付金额
        final_amount = round(order_amount * base_ratio * multiplier, 2)
        if fraud_risk == "high":
            final_amount = 0.0

        # ========== 确定赔付方案 ==========
        scheme = self._determine_scheme(
            fraud_risk, liability, damage_level, final_amount, order_amount, sub_category
        )

        # ========== 记录事件 ==========
        if ticket_id:
            scheme_name = self.SCHEMES.get(scheme, scheme)
            result_text = f"{scheme_name} ¥{final_amount:.2f} (损坏:{damage_level}, 责任:{liability}, 风险:{fraud_risk})"
            await database.add_ticket_event(ticket_id, self.agent_name, "理赔评估", result_text)

        # ========== 构建结果 ==========
        scheme_name = self.SCHEMES.get(scheme, scheme)
        reasoning = f"赔付方案: {scheme_name}"
        reasoning += f"，赔付金额: ¥{final_amount:.2f}"
        reasoning += f"（商品价值¥{order_amount:.2f} × 损坏比例{base_ratio} × 责任系数{multiplier:.1f}）"
        reasoning += f"，损坏程度: {damage_level}，责任判定: {liability}"

        return AgentResult(
            status="success",
            data={
                "scheme": scheme,
                "scheme_name": scheme_name,
                "compensation_amount": final_amount,
                "order_amount": order_amount,
                "damage_level": damage_level,
                "liability": liability,
                "base_ratio": base_ratio,
                "multiplier": multiplier,
                "fraud_risk": fraud_risk,
            },
            confidence=0.8 if fraud_risk != "high" else 0.6,
            reasoning=reasoning,
        )

    def _determine_liability(self, description: str, sub_category: str, order_info: dict, investigation_data: dict) -> str:
        """责任判定: full(我方全责)/partial(部分责任)/customer(客户责任)/none(无责任)"""
        # 物流损坏/丢失 -> 我方责任
        if sub_category in ("damaged", "lost"):
            if any(kw in description for kw in ["运输", "快递", "物流", "送货"]):
                return "full"
            return "partial"

        # 意外 -> 部分责任
        if sub_category == "accident":
            if any(kw in description for kw in ["进水", "水浸"]):
                return "partial"  # 意外险覆盖
            return "customer"

        return "partial"

    def _assess_damage(self, description: str, sub_category: str) -> str:
        """评估损坏程度"""
        if sub_category == "lost":
            return "complete"

        # 基于关键词判断
        complete_kws = ["完全损坏", "不能用了", "无法使用", "报废", "碎了"]
        severe_kws = ["严重", "大面积", "完全", "全部"]
        minor_kws = ["轻微", "小", "一点", "划痕", "小划"]
        cosmetic_kws = ["外观", "划伤", "磕碰", "掉漆"]

        for kw in complete_kws:
            if kw in description:
                return "complete"
        for kw in severe_kws:
            if kw in description:
                return "severe"
        for kw in cosmetic_kws:
            if kw in description:
                return "cosmetic"
        for kw in minor_kws:
            if kw in description:
                return "minor"

        return "moderate"  # 默认中度

    def _determine_scheme(self, fraud_risk, liability, damage_level, final_amount, order_amount, sub_category) -> str:
        """确定赔付方案"""
        # 高风险拒绝
        if fraud_risk == "high":
            return "reject"

        # 客户责任，低赔付
        if liability == "none":
            return "reject"
        if liability == "customer":
            return "partial_refund" if final_amount > 0 else "reject"

        # 丢失 -> 全额退款
        if sub_category == "lost":
            return "full_refund"

        # 完全损坏 -> 全额退款
        if damage_level == "complete":
            return "full_refund"

        # 严重损坏 -> 换货
        if damage_level == "severe":
            return "exchange"

        # 中度损坏
        if damage_level == "moderate":
            if final_amount > order_amount * 0.5:
                return "exchange"
            return "partial_refund"

        # 轻微损坏
        if damage_level == "minor":
            return "repair"

        # 外观瑕疵
        if damage_level == "cosmetic":
            return "partial_refund"

        return "partial_refund"
