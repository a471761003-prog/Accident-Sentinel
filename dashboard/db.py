# -*- coding: utf-8 -*-
"""
车祸哨兵 - SQLite 数据库模块
存储: 报警记录 / 照片数据 / 设备状态日志
SQLite 为 Python 内置, 无需额外安装
"""
import os
import json
import sqlite3
from datetime import datetime

# 数据库文件路径 (与 app.py 同目录)
# 数据库文件路径: 优先使用环境变量, 默认放在项目根目录
# (沙盒环境下可通过 SENTINEL_DB_PATH 环境变量指定可写路径)
DB_PATH = os.environ.get(
    "SENTINEL_DB_PATH",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sentinel.db")
)


def get_db():
    """获取数据库连接 (每调用一次新建一个连接, 用完需 close)"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # 返回字典式结果
    conn.execute("PRAGMA journal_mode=WAL")  # WAL 模式提升并发写入
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """初始化数据库: 创建所有表和索引"""
    conn = get_db()
    cur = conn.cursor()

    # === 报警记录表 ===
    cur.execute("""
        CREATE TABLE IF NOT EXISTS accidents (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            match_id        TEXT,
            device_id       TEXT NOT NULL,
            level           TEXT NOT NULL,
            class           TEXT,
            confidence      REAL,
            lat             REAL,
            lng             REAL,
            server_time     TEXT NOT NULL,
            device_timestamp INTEGER,
            has_photo       INTEGER DEFAULT 0,
            created_at      TEXT DEFAULT (datetime('now','localtime'))
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_acc_level ON accidents(level)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_acc_device ON accidents(device_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_acc_time ON accidents(server_time)")

    # === 照片表 ===
    cur.execute("""
        CREATE TABLE IF NOT EXISTS photos (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            accident_id     INTEGER,
            match_id        TEXT,
            photo_data      TEXT,
            size_bytes      INTEGER,
            created_at      TEXT DEFAULT (datetime('now','localtime')),
            FOREIGN KEY (accident_id) REFERENCES accidents(id)
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_photo_match ON photos(match_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_photo_accident ON photos(accident_id)")

    # === 设备状态日志表 ===
    cur.execute("""
        CREATE TABLE IF NOT EXISTS device_logs (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id       TEXT,
            event           TEXT NOT NULL,
            details         TEXT,
            created_at      TEXT DEFAULT (datetime('now','localtime'))
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_log_device ON device_logs(device_id)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_log_time ON device_logs(created_at)")

    conn.commit()
    conn.close()
    print(f"[DB] 数据库已初始化: {DB_PATH}")


# ===================== 写入操作 =====================

def insert_accident(data):
    """插入一条报警记录, 返回新记录的 id"""
    conn = get_db()
    cur = conn.cursor()
    has_photo = 1 if data.get("photo") else 0
    cur.execute("""
        INSERT INTO accidents (match_id, device_id, level, class, confidence,
                               lat, lng, server_time, device_timestamp, has_photo)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        data.get("match_id", ""),
        data.get("device", "unknown"),
        data.get("level", "WARNING"),
        data.get("class", "unknown"),
        float(data.get("confidence", 0)),
        data.get("lat"),
        data.get("lng"),
        data.get("server_time", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        data.get("timestamp"),
        has_photo,
    ))
    accident_id = cur.lastrowid
    conn.commit()
    conn.close()
    return accident_id


def insert_photo(match_id, photo_b64, accident_id=None):
    """插入一条照片记录"""
    conn = get_db()
    cur = conn.cursor()
    size = len(photo_b64) if photo_b64 else 0
    cur.execute("""
        INSERT INTO photos (accident_id, match_id, photo_data, size_bytes)
        VALUES (?, ?, ?, ?)
    """, (accident_id, match_id, photo_b64, size))
    photo_id = cur.lastrowid
    # 同时更新 accidents 表的 has_photo 标记
    if accident_id:
        cur.execute("UPDATE accidents SET has_photo=1 WHERE id=?", (accident_id,))
    conn.commit()
    conn.close()
    return photo_id


def insert_device_log(device_id, event, details=None):
    """插入一条设备状态日志"""
    conn = get_db()
    cur = conn.cursor()
    details_str = json.dumps(details, ensure_ascii=False) if details else None
    cur.execute("""
        INSERT INTO device_logs (device_id, event, details)
        VALUES (?, ?, ?)
    """, (device_id, event, details_str))
    log_id = cur.lastrowid
    conn.commit()
    conn.close()
    return log_id


# ===================== 查询操作 =====================

def query_history(page=1, per_page=20, level=None, device_id=None,
                  start_time=None, end_time=None):
    """分页查询历史报警记录"""
    conn = get_db()
    cur = conn.cursor()

    where_parts = []
    params = []
    if level:
        where_parts.append("level = ?")
        params.append(level)
    if device_id:
        where_parts.append("device_id = ?")
        params.append(device_id)
    if start_time:
        where_parts.append("server_time >= ?")
        params.append(start_time)
    if end_time:
        where_parts.append("server_time <= ?")
        params.append(end_time)

    where_clause = (" WHERE " + " AND ".join(where_parts)) if where_parts else ""

    # 总数
    cur.execute(f"SELECT COUNT(*) as cnt FROM accidents{where_clause}", params)
    total = cur.fetchone()["cnt"]

    # 分页数据
    offset = (page - 1) * per_page
    cur.execute(f"""
        SELECT id, match_id, device_id, level, class, confidence,
               lat, lng, server_time, device_timestamp, has_photo, created_at
        FROM accidents{where_clause}
        ORDER BY server_time DESC
        LIMIT ? OFFSET ?
    """, params + [per_page, offset])
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()

    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "total_pages": (total + per_page - 1) // per_page,
        "records": rows,
    }


def get_photo_by_accident(accident_id):
    """根据事故 ID 获取照片"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, photo_data, size_bytes, created_at
        FROM photos WHERE accident_id = ?
        ORDER BY id DESC LIMIT 1
    """, (accident_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def get_photo_by_match(match_id):
    """根据 match_id 获取照片"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT id, accident_id, photo_data, size_bytes, created_at
        FROM photos WHERE match_id = ?
        ORDER BY id DESC LIMIT 1
    """, (match_id,))
    row = cur.fetchone()
    conn.close()
    return dict(row) if row else None


def query_stats(period="daily", limit=30):
    """按天/周/月聚合统计"""
    conn = get_db()
    cur = conn.cursor()

    if period == "daily":
        group_expr = "date(server_time)"
    elif period == "monthly":
        group_expr = "strftime('%Y-%m', server_time)"
    else:
        group_expr = "date(server_time)"

    cur.execute(f"""
        SELECT
            {group_expr} as period,
            COUNT(*) as total,
            SUM(CASE WHEN level='CRITICAL' THEN 1 ELSE 0 END) as critical,
            SUM(CASE WHEN level='WARNING' THEN 1 ELSE 0 END) as warning,
            SUM(CASE WHEN class='severe' THEN 1 ELSE 0 END) as severe,
            SUM(CASE WHEN class='moderate' THEN 1 ELSE 0 END) as moderate,
            ROUND(AVG(confidence) * 100, 1) as avg_confidence
        FROM accidents
        GROUP BY {group_expr}
        ORDER BY period DESC
        LIMIT ?
    """, (limit,))
    rows = [dict(r) for r in cur.fetchall()]

    # 总览
    cur.execute("""
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN level='CRITICAL' THEN 1 ELSE 0 END) as critical,
            SUM(CASE WHEN level='WARNING' THEN 1 ELSE 0 END) as warning,
            COUNT(DISTINCT device_id) as device_count,
            SUM(has_photo) as photo_count
        FROM accidents
    """)
    overview = dict(cur.fetchone())

    conn.close()
    return {"period": period, "overview": overview, "trend": rows}


def query_device_logs(limit=50, device_id=None):
    """查询设备状态日志"""
    conn = get_db()
    cur = conn.cursor()

    if device_id:
        cur.execute("""
            SELECT id, device_id, event, details, created_at
            FROM device_logs WHERE device_id = ?
            ORDER BY id DESC LIMIT ?
        """, (device_id, limit))
    else:
        cur.execute("""
            SELECT id, device_id, event, details, created_at
            FROM device_logs
            ORDER BY id DESC LIMIT ?
        """, (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows


def get_overview():
    """获取数据库总览统计"""
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        SELECT
            COUNT(*) as total_accidents,
            SUM(CASE WHEN level='CRITICAL' THEN 1 ELSE 0 END) as critical,
            SUM(CASE WHEN level='WARNING' THEN 1 ELSE 0 END) as warning,
            COUNT(DISTINCT device_id) as device_count,
            SUM(has_photo) as photo_count,
            MIN(server_time) as first_accident,
            MAX(server_time) as last_accident
        FROM accidents
    """)
    overview = dict(cur.fetchone())
    cur.execute("SELECT COUNT(*) as cnt FROM photos")
    overview["total_photos"] = cur.fetchone()["cnt"]
    cur.execute("SELECT COUNT(*) as cnt FROM device_logs")
    overview["total_logs"] = cur.fetchone()["cnt"]
    conn.close()
    return overview
