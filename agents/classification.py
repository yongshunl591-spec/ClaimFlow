"""问题分类 Agent - 对工单进行分类"""
from agents.base import BaseAgent
from models.schemas import AgentResult
from config import AGENT_CONFIG
from models import database


class ClassificationAgent(BaseAgent):
    """问题分类 Agent"""

    # 分类关键词映射
    CATEGORY_KEYWORDS = {
        "after_sales": {
            "return": ["退货", "退款", "不要了", "不想要", "退回", "退钱"],
            "exchange": ["换货", "换一个", "更换", "换新", "调换"],
            "repair": ["维修", "修理", "修一下", "不工作", "不充电", "故障", "失灵", "无法开机", "黑屏"],
            "complaint": ["投诉", "质量问题", "假货", "虚假宣传", "服务差", "态度差"],
        },
        "claim": {
            "damaged": ["损坏", "破损", "碎了", "裂了", "坏了", "划伤", "变形"],
            "lost": ["丢了", "丢失", "找不到", "没收到", "缺失", "遗失"],
            "accident": ["意外", "事故", "水浸", "进水", "摔了", "掉落", "火灾"],
        },
        "consultation": {
            "general": ["咨询", "询问", "怎么", "如何", "什么", "是否", "能不能", "多久", "流程", "政策"],
        },
    }

    def __init__(self):
        super().__init__(
            agent_id="agent_classification",
            agent_name="ClassificationAgent",
            capabilities=["问题分类", "子类识别", "置信度评估"]
        )

    async def _process(self, task: dict) -> AgentResult:
        """对工单进行分类"""
        description = task.get("description", "")
        extracted_keywords = task.get("upstream_results", {}).get("reception", {}).get("data", {}).get("extracted_keywords", [])
        ticket_id = task.get("ticket_id", "")

        # ========== 分类逻辑 ==========
        category_scores = {"after_sales": 0, "claim": 0, "consultation": 0}
        sub_category = ""
        matched_keywords = []

        # 先判断是否为纯咨询（疑问句 + 询问政策/流程/规则，非实质性诉求）
        is_question = any(description.startswith(p) for p in ["请问", "问一下", "想问", "咨询", "想知道"]) or \
                      any(p in description for p in ["吗？", "呢？", "能否", "能不能", "政策", "流程", "规则", "规定"])
        has_after_sales_intent = any(kw in description for kw in ["退货", "退款", "换货", "维修", "投诉"]) and \
                                 not any(p in description for p in ["政策", "流程", "规则", "规定", "怎么退", "如何退"])
        has_claim_intent = any(kw in description for kw in ["理赔", "赔偿", "损坏", "碎了", "丢了"]) and \
                           not any(p in description for p in ["政策", "流程", "规则", "规定"])

        # 纯疑问句且询问政策规则 → 直接归咨询
        if is_question and not has_after_sales_intent and not has_claim_intent:
            category_scores["consultation"] += 10
            sub_category = "general"
            matched_keywords.append("疑问句模式")

        # 基于描述关键词评分
        for cat, sub_cats in self.CATEGORY_KEYWORDS.items():
            for sub_cat, keywords in sub_cats.items():
                for keyword in keywords:
                    if keyword in description:
                        category_scores[cat] += 2
                        if not sub_category and cat != "consultation":
                            sub_category = sub_cat
                        matched_keywords.append(keyword)

        # 基于提取关键词额外加分
        for kw in extracted_keywords:
            for cat, sub_cats in self.CATEGORY_KEYWORDS.items():
                for sub_cat, keywords in sub_cats.items():
                    if kw in keywords:
                        category_scores[cat] += 3
                        if not sub_category and cat != "consultation":
                            sub_category = sub_cat

        # ========== 特殊规则 ==========
        # 包含"理赔"关键词强制归类
        if "理赔" in description or "赔偿" in description:
            category_scores["claim"] += 10
            if not sub_category:
                sub_category = "damaged"

        # 金额较大且涉及损坏，偏向理赔
        amount = task.get("amount") or task.get("upstream_results", {}).get("reception", {}).get("data", {}).get("amount", 0)
        if amount and amount > 1000 and any(kw in description for kw in ["损坏", "破损", "碎了"]):
            category_scores["claim"] += 5

        # 没有明显倾向时默认咨询
        if all(v == 0 for v in category_scores.values()):
            category_scores["consultation"] = 1
            sub_category = "general"

        # ========== 确定最终分类 ==========
        sorted_cats = sorted(category_scores.items(), key=lambda x: x[1], reverse=True)
        top_category = sorted_cats[0][0]
        top_score = sorted_cats[0][1]
        second_score = sorted_cats[1][1] if len(sorted_cats) > 1 else 0

        # 计算置信度
        total_score = sum(category_scores.values()) or 1
        confidence = min(top_score / total_score, 1.0)

        # 如果前两名分差不大，降低置信度
        if top_score - second_score <= 1 and top_score > 0:
            confidence *= 0.7

        confidence = round(confidence, 2)

        # 置信度低于阈值
        threshold = AGENT_CONFIG["classification_confidence_threshold"]
        need_manual = confidence < threshold

        # ========== 更新工单 ==========
        if ticket_id:
            updates = {"category": top_category, "sub_category": sub_category, "updated_at": __import__("datetime").datetime.now().isoformat()}
            await database.update_ticket(ticket_id, updates)
            result_text = f"{top_category}-{sub_category} (置信度:{confidence})"
            if need_manual:
                result_text += " [需人工确认]"
            await database.add_ticket_event(ticket_id, self.agent_name, "分类", result_text)

        # ========== 构建结果 ==========
        category_names = {"after_sales": "售后问题", "claim": "理赔申请", "consultation": "一般咨询"}
        reasoning = f"分类为'{category_names.get(top_category, top_category)}'({sub_category})，"
        reasoning += f"匹配关键词: {', '.join(matched_keywords[:5]) or '无'}，"
        reasoning += f"置信度: {confidence}"
        if need_manual:
            reasoning += "（低于阈值，需人工确认）"

        return AgentResult(
            status="success",
            data={
                "category": top_category,
                "sub_category": sub_category,
                "confidence": confidence,
                "category_scores": category_scores,
                "matched_keywords": matched_keywords,
                "need_manual": need_manual,
            },
            confidence=confidence,
            reasoning=reasoning,
        )
