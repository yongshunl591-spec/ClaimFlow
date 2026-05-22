"""系统配置文件"""
import os

# 数据库配置
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATABASE_PATH = os.path.join(BASE_DIR, "data", "smart_after_sales.db")

# Agent 参数
AGENT_CONFIG = {
    "classification_confidence_threshold": 0.6,
    "fraud_score_high": 60,
    "fraud_score_medium": 30,
    "auto_approval_amount_limit": 5000,
}

# 工作流定义
WORKFLOW_CONFIG = {
    "max_retries": 2,
    "timeout_seconds": 120,
}

# 服务器配置
HOST = "0.0.0.0"
PORT = 8000
