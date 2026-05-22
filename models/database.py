"""SQLite 数据库初始化与模拟数据"""
import aiosqlite
import os
from datetime import datetime, timedelta
import random
from config import DATABASE_PATH


async def get_db():
    """获取数据库连接"""
    db_dir = os.path.dirname(DATABASE_PATH)
    os.makedirs(db_dir, exist_ok=True)
    db = await aiosqlite.connect(DATABASE_PATH)
    db.row_factory = aiosqlite.Row
    return db


async def init_database():
    """初始化数据库表和模拟数据"""
    db_dir = os.path.dirname(DATABASE_PATH)
    os.makedirs(db_dir, exist_ok=True)

    async with aiosqlite.connect(DATABASE_PATH) as db:
        # 创建客户表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS customers (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                phone TEXT,
                email TEXT,
                register_date TEXT NOT NULL,
                risk_level TEXT DEFAULT 'low',
                total_claims INTEGER DEFAULT 0,
                total_spent REAL DEFAULT 0.0
            )
        """)

        # 创建订单表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                product TEXT NOT NULL,
                amount REAL NOT NULL,
                order_date TEXT NOT NULL,
                status TEXT DEFAULT 'completed',
                FOREIGN KEY (customer_id) REFERENCES customers(id)
            )
        """)

        # 创建工单表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS tickets (
                id TEXT PRIMARY KEY,
                customer_id TEXT,
                order_id TEXT,
                description TEXT NOT NULL,
                category TEXT DEFAULT 'unknown',
                sub_category TEXT DEFAULT '',
                status TEXT DEFAULT 'pending',
                amount REAL DEFAULT 0.0,
                result TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        # 创建工单事件流表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS ticket_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id TEXT NOT NULL,
                agent_name TEXT NOT NULL,
                action TEXT NOT NULL,
                result TEXT NOT NULL,
                details TEXT DEFAULT '',
                timestamp TEXT NOT NULL,
                FOREIGN KEY (ticket_id) REFERENCES tickets(id)
            )
        """)

        # 创建通知记录表
        await db.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticket_id TEXT NOT NULL,
                customer_id TEXT,
                content TEXT NOT NULL,
                channel TEXT DEFAULT 'system',
                sent_at TEXT NOT NULL,
                FOREIGN KEY (ticket_id) REFERENCES tickets(id)
            )
        """)

        # 检查是否已有模拟数据
        cursor = await db.execute("SELECT COUNT(*) FROM customers")
        count = (await cursor.fetchone())[0]
        if count > 0:
            await db.commit()
            return

        # ========== 插入模拟客户 ==========
        customers = [
            ("C001", "张三", "13800001001", "zhangsan@example.com", "2023-01-15", "low", 0, 15800.0),
            ("C002", "李四", "13800001002", "lisi@example.com", "2023-03-22", "medium", 3, 8500.0),
            ("C003", "王五", "13800001003", "wangwu@example.com", "2024-01-10", "high", 7, 3200.0),
            ("C004", "赵六", "13800001004", "zhaoliu@example.com", "2024-06-05", "low", 1, 22000.0),
            ("C005", "孙七", "13800001005", "sunqi@example.com", "2024-11-20", "low", 0, 1500.0),
        ]
        await db.executemany(
            "INSERT INTO customers (id, name, phone, email, register_date, risk_level, total_claims, total_spent) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            customers
        )

        # ========== 插入模拟订单 ==========
        orders = [
            ("ORD001", "C001", "iPhone 15 Pro Max 256GB", 9999.0, "2024-08-10", "completed"),
            ("ORD002", "C001", "AirPods Pro 2", 1899.0, "2024-09-15", "completed"),
            ("ORD003", "C002", "MacBook Air M3", 8999.0, "2024-07-20", "completed"),
            ("ORD004", "C002", "Apple Watch Ultra 2", 6499.0, "2024-10-05", "shipping"),
            ("ORD005", "C003", "iPad Pro 12.9", 8999.0, "2024-05-18", "completed"),
            ("ORD006", "C003", "MagSafe充电器", 399.0, "2024-06-01", "completed"),
            ("ORD007", "C004", "MacBook Pro 16寸", 19999.0, "2024-09-01", "completed"),
            ("ORD008", "C004", "Studio Display", 11499.0, "2024-09-02", "completed"),
            ("ORD009", "C005", "iPhone SE", 3499.0, "2025-01-10", "delivered"),
            ("ORD010", "C001", "HomePod mini", 749.0, "2025-02-14", "completed"),
            ("ORD011", "C002", "AirTag 4件装", 779.0, "2024-12-25", "completed"),
            ("ORD012", "C003", "iPhone 14", 5999.0, "2023-12-01", "completed"),
        ]
        await db.executemany(
            "INSERT INTO orders (id, customer_id, product, amount, order_date, status) VALUES (?, ?, ?, ?, ?, ?)",
            orders
        )

        # ========== 插入历史工单 ==========
        now = datetime.now()
        tickets = [
            ("TK001", "C002", "ORD003", "笔记本电脑屏幕出现坏点，要求换货", "after_sales", "return", "completed", 8999.0,
             "已换货处理", (now - timedelta(days=30)).isoformat(), (now - timedelta(days=28)).isoformat()),
            ("TK002", "C003", "ORD005", "iPad运输过程中损坏，申请理赔", "claim", "damaged", "completed", 8999.0,
             "全额退款", (now - timedelta(days=15)).isoformat(), (now - timedelta(days=12)).isoformat()),
            ("TK003", "C003", "ORD006", "充电器无法充电", "after_sales", "repair", "completed", 399.0,
             "已换新", (now - timedelta(days=5)).isoformat(), (now - timedelta(days=3)).isoformat()),
        ]
        await db.executemany(
            "INSERT INTO tickets (id, customer_id, order_id, description, category, sub_category, status, amount, result, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            tickets
        )

        # ========== 插入历史事件 ==========
        events = [
            (1, "TK001", "ReceptionAgent", "接收工单", "提取信息完成", (now - timedelta(days=30)).isoformat()),
            (2, "TK001", "ClassificationAgent", "分类", "售后-退换货 (置信度:0.92)", (now - timedelta(days=30)).isoformat()),
            (3, "TK001", "InvestigationAgent", "调查", "确认订单有效，产品在保修期内", (now - timedelta(days=29)).isoformat()),
            (4, "TK001", "DecisionAgent", "决策", "批准换货", (now - timedelta(days=29)).isoformat()),
            (5, "TK001", "NotificationAgent", "通知", "已通知客户换货安排", (now - timedelta(days=28)).isoformat()),
            (6, "TK002", "ReceptionAgent", "接收工单", "提取信息完成", (now - timedelta(days=15)).isoformat()),
            (7, "TK002", "ClassificationAgent", "分类", "理赔-损坏 (置信度:0.88)", (now - timedelta(days=15)).isoformat()),
            (8, "TK002", "InvestigationAgent", "调查", "物流记录显示运输异常", (now - timedelta(days=14)).isoformat()),
            (9, "TK002", "FraudDetectionAgent", "欺诈检测", "风险评分:35(中风险) - 客户历史申请频繁", (now - timedelta(days=14)).isoformat()),
            (10, "TK002", "AssessmentAgent", "理赔评估", "全额退款 ¥8999.00", (now - timedelta(days=13)).isoformat()),
            (11, "TK002", "DecisionAgent", "决策", "批准全额退款", (now - timedelta(days=13)).isoformat()),
            (12, "TK002", "NotificationAgent", "通知", "已通知客户退款安排", (now - timedelta(days=12)).isoformat()),
            (13, "TK003", "ReceptionAgent", "接收工单", "提取信息完成", (now - timedelta(days=5)).isoformat()),
            (14, "TK003", "ClassificationAgent", "分类", "售后-维修 (置信度:0.85)", (now - timedelta(days=5)).isoformat()),
            (15, "TK003", "InvestigationAgent", "调查", "产品在保修期内", (now - timedelta(days=4)).isoformat()),
            (16, "TK003", "DecisionAgent", "决策", "批准换新", (now - timedelta(days=4)).isoformat()),
            (17, "TK003", "NotificationAgent", "通知", "已通知客户换新安排", (now - timedelta(days=3)).isoformat()),
        ]
        await db.executemany(
            "INSERT INTO ticket_events (id, ticket_id, agent_name, action, result, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
            events
        )

        await db.commit()
        print("[数据库] 初始化完成，已插入模拟数据")


async def query_customer(customer_id: str):
    """查询客户信息"""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM customers WHERE id = ?", (customer_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None


async def query_order(order_id: str):
    """查询订单信息"""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM orders WHERE id = ?", (order_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None


async def query_customer_orders(customer_id: str):
    """查询客户所有订单"""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM orders WHERE customer_id = ?", (customer_id,))
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]


async def query_customer_tickets(customer_id: str):
    """查询客户历史工单"""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM tickets WHERE customer_id = ? ORDER BY created_at DESC", (customer_id,))
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]


async def count_customer_claims(customer_id: str):
    """统计客户理赔次数"""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        cursor = await db.execute("SELECT COUNT(*) FROM tickets WHERE customer_id = ? AND category = 'claim'", (customer_id,))
        row = await cursor.fetchone()
        return row[0]


async def create_ticket(ticket_data: dict):
    """创建工单"""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            """INSERT INTO tickets (id, customer_id, order_id, description, category, sub_category, status, amount, result, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                ticket_data["id"], ticket_data.get("customer_id"), ticket_data.get("order_id"),
                ticket_data["description"], ticket_data.get("category", "unknown"),
                ticket_data.get("sub_category", ""), ticket_data.get("status", "pending"),
                ticket_data.get("amount", 0.0), ticket_data.get("result", ""),
                ticket_data["created_at"], ticket_data["updated_at"]
            )
        )
        await db.commit()


async def update_ticket(ticket_id: str, updates: dict):
    """更新工单"""
    if not updates:
        return
    set_clauses = []
    values = []
    for key, val in updates.items():
        set_clauses.append(f"{key} = ?")
        values.append(val)
    values.append(ticket_id)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(f"UPDATE tickets SET {', '.join(set_clauses)} WHERE id = ?", values)
        await db.commit()


async def add_ticket_event(ticket_id: str, agent_name: str, action: str, result: str, details: str = ""):
    """添加工单事件"""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT INTO ticket_events (ticket_id, agent_name, action, result, details, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
            (ticket_id, agent_name, action, result, details, datetime.now().isoformat())
        )
        await db.commit()


async def add_notification(ticket_id: str, customer_id: str, content: str, channel: str = "system"):
    """添加通知记录"""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT INTO notifications (ticket_id, customer_id, content, channel, sent_at) VALUES (?, ?, ?, ?, ?)",
            (ticket_id, customer_id, content, channel, datetime.now().isoformat())
        )
        await db.commit()


async def get_ticket(ticket_id: str):
    """获取工单"""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None


async def get_ticket_events(ticket_id: str):
    """获取工单事件流"""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM ticket_events WHERE ticket_id = ? ORDER BY timestamp ASC", (ticket_id,))
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]


async def list_tickets(status: str = None, category: str = None, limit: int = 20, offset: int = 0):
    """工单列表查询"""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        conditions = []
        params = []
        if status:
            conditions.append("status = ?")
            params.append(status)
        if category:
            conditions.append("category = ?")
            params.append(category)
        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        cursor = await db.execute(
            f"SELECT * FROM tickets {where_clause} ORDER BY created_at DESC LIMIT ? OFFSET ?",
            params + [limit, offset]
        )
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]


async def get_stats():
    """获取系统统计"""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row

        cursor = await db.execute("SELECT COUNT(*) as total FROM tickets")
        total = (await cursor.fetchone())["total"]

        cursor = await db.execute("SELECT status, COUNT(*) as cnt FROM tickets GROUP BY status")
        status_rows = await cursor.fetchall()
        status_dist = {r["status"]: r["cnt"] for r in status_rows}

        cursor = await db.execute("SELECT category, COUNT(*) as cnt FROM tickets GROUP BY category")
        cat_rows = await cursor.fetchall()
        cat_dist = {r["category"]: r["cnt"] for r in cat_rows}

        # 计算平均处理时间（仅已完成工单）
        cursor = await db.execute(
            "SELECT AVG((julianday(updated_at) - julianday(created_at)) * 86400) as avg_seconds FROM tickets WHERE status = 'completed'"
        )
        avg_row = await cursor.fetchone()
        avg_seconds = avg_row["avg_seconds"] or 0

        completed = status_dist.get("completed", 0)
        completion_rate = (completed / total * 100) if total > 0 else 0

        return {
            "total_tickets": total,
            "pending_tickets": status_dist.get("pending", 0),
            "processing_tickets": status_dist.get("processing", 0),
            "completed_tickets": completed,
            "failed_tickets": status_dist.get("failed", 0),
            "completion_rate": round(completion_rate, 1),
            "avg_processing_time_seconds": round(avg_seconds, 1),
            "risk_distribution": {"low": 0, "medium": 0, "high": 0},  # 将由实时计算填充
            "category_distribution": cat_dist,
        }
