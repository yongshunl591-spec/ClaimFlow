# 智能售后与理赔处理系统

多智能体协作的售后与理赔自动处理系统，基于 FastAPI + SQLite + DAG 工作流引擎。

## 系统架构

```
┌─────────────────────────────────────────────────────────┐
│                    客户请求 (API)                        │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│  ReceptionAgent (客服接待) → 提取信息，生成标准化工单      │
└─────────────────────┬───────────────────────────────────┘
                      ▼
┌─────────────────────────────────────────────────────────┐
│  ClassificationAgent (问题分类) → 售后/理赔/咨询          │
└──┬──────────────────┼──────────────────────┬────────────┘
   │ 售后             │ 理赔                  │ 咨询
   ▼                  ▼                       ▼
┌──────────────┐ ┌──────────────┐    ┌──────────────┐
│ Investigation│ │ Investigation│    │              │
│   (调查取证)  │ │   (调查取证)  │    │  直接跳到决策  │
└──────┬───────┘ └──────┬───────┘    └──────┬───────┘
       │                │                    │
       │                ▼                    │
       │         ┌──────────────┐            │
       │         │FraudDetection│            │
       │         │ (欺诈检测)    │            │
       │         └──────┬───────┘            │
       │                ▼                    │
       │         ┌──────────────┐            │
       │         │ Assessment   │            │
       │         │ (理赔评估)    │            │
       │         └──────┬───────┘            │
       ▼                ▼                    ▼
┌──────────────────────────────────────────────────────────┐
│              DecisionAgent (决策审批)                      │
│  欺诈风险>60 → 拒绝 | 金额>5000 → 人工审批 | 否则自动决策  │
└─────────────────────┬────────────────────────────────────┘
                      ▼
┌──────────────────────────────────────────────────────────┐
│              NotificationAgent (通知反馈)                   │
└──────────────────────────────────────────────────────────┘
```

## 7个协作Agent

| Agent | 职责 | 关键逻辑 |
|-------|------|----------|
| ReceptionAgent | 客服接待 | 正则提取客户ID/订单号/金额/关键词；验证信息有效性 |
| ClassificationAgent | 问题分类 | 关键词+规则分类，输出分类+置信度；<0.6需人工确认 |
| InvestigationAgent | 调查取证 | 查询订单/客户历史/理赔次数，生成调查报告 |
| FraudDetectionAgent | 欺诈检测 | 高频申请+30分/大额+20分/信息矛盾+25分/新客户+10分；>60高风险 |
| AssessmentAgent | 理赔评估 | 价值×损坏比例×责任系数×风险调整；输出赔付方案 |
| DecisionAgent | 决策审批 | 综合决策：高风险拒绝/>¥5000人工/其他自动 |
| NotificationAgent | 通知反馈 | 生成通知文案，记录通知日志 |

## 快速启动

```bash
cd smart_after_sales
pip install -r requirements.txt
python main.py
```

启动后访问：
- **Dashboard**: http://localhost:8000
- **API文档**: http://localhost:8000/docs

## API 文档

### 提交新工单
```
POST /api/tickets
Content-Type: application/json

{
  "customer_id": "C001",        // 可选
  "order_id": "ORD001",         // 可选
  "description": "我的iPhone在运输中损坏了",  // 必填
  "amount": 9999.0              // 可选
}

Response:
{
  "ticket_id": "TK1A2B3C",
  "status": "processing",
  "message": "工单已提交，正在处理中"
}
```

### 查询工单列表
```
GET /api/tickets?status=completed&category=claim&limit=20&offset=0

Response:
{
  "total": 5,
  "items": [
    {
      "id": "TK001",
      "customer_id": "C002",
      "order_id": "ORD003",
      "description": "...",
      "category": "after_sales",
      "status": "completed",
      "created_at": "2025-01-01T10:00:00"
    }
  ]
}
```

### 查询工单详情
```
GET /api/tickets/{ticket_id}

Response:
{
  "id": "TK001",
  "customer_id": "C002",
  "order_id": "ORD003",
  "description": "...",
  "category": "after_sales",
  "sub_category": "return",
  "status": "completed",
  "amount": 8999.0,
  "result": "批准换货",
  "events": [
    {
      "id": 1,
      "agent_name": "ReceptionAgent",
      "action": "接收工单",
      "result": "提取信息完成",
      "timestamp": "2025-01-01T10:00:00"
    }
  ]
}
```

### 查询 Agent 状态
```
GET /api/agents

Response:
{
  "agents": [
    {
      "agent_id": "agent_reception",
      "agent_name": "ReceptionAgent",
      "status": "idle",
      "processed_count": 5,
      "avg_execution_time": 0.15
    }
  ]
}
```

### 系统统计
```
GET /api/stats

Response:
{
  "total_tickets": 10,
  "pending_tickets": 2,
  "processing_tickets": 1,
  "completed_tickets": 6,
  "completion_rate": 60.0,
  "avg_processing_time_seconds": 120.5,
  "category_distribution": {"after_sales": 5, "claim": 3, "consultation": 2}
}
```

## 模拟数据

系统内置5个客户、12个订单、3条历史工单：

| 客户 | 风险等级 | 特点 |
|------|---------|------|
| C001 张三 | low | 正常客户，多次购买 |
| C002 李四 | medium | 有过3次理赔 |
| C003 王五 | high | 高频理赔（7次） |
| C004 赵六 | low | 大额消费客户 |
| C005 孙七 | low | 新客户 |

## 示例测试

### 售后场景
```json
{"customer_id": "C001", "order_id": "ORD001", "description": "我的iPhone 15 Pro Max屏幕出现坏点，要求换货"}
```
→ 分类: 售后-换货 → 调查 → 决策: 批准换货

### 理赔场景（高风险）
```json
{"customer_id": "C003", "order_id": "ORD005", "description": "我的iPad Pro在运输过程中完全损坏了，要求理赔赔偿8999元"}
```
→ 分类: 理赔-损坏 → 调查 → 欺诈检测: 高风险(≥60分) → 评估 → 决策: 拒绝

### 理赔场景（正常）
```json
{"customer_id": "C001", "order_id": "ORD002", "description": "AirPods Pro收到时外壳破损了，申请理赔"}
```
→ 分类: 理赔-损坏 → 调查 → 欺诈检测: 低风险 → 评估: 部分退款 → 决策: 批准

### 咨询场景
```json
{"description": "请问退货政策是什么？如何申请退货？"}
```
→ 分类: 咨询 → 决策: 直接回复政策说明

## 技术栈

- **后端**: FastAPI + SQLite (aiosqlite) + asyncio
- **工作流**: 自建DAG工作流引擎，支持条件分支
- **消息总线**: asyncio.Queue 实现的进程内消息总线
- **前端**: 单HTML文件 Dashboard，纯CSS+原生JS，深色科技主题
