import os
import sqlite3
from datetime import datetime

SHARED_DB = "/home/bbf/.hermes/shared_group_memory.db"
BRYAN_ID = "1696287850"

def find_group_sessions_for_message(content: str, timestamp: float, window: float = 180.0) -> bool:
    content_prefix = content[:80] if content else ""
    if not content_prefix:
        return False
    profiles_found = []
    STATE_DBS = {
        "default": "/home/bbf/.hermes/state.db",
        "rem": "/home/bbf/.hermes/profiles/rem/state.db",
        "ram": "/home/bbf/.hermes/profiles/ram/state.db",
        "mihiru": "/home/bbf/.hermes/profiles/mihiru/state.db",
    }
    for profile, db_path in STATE_DBS.items():
        if not os.path.exists(db_path):
            continue
        try:
            conn = sqlite3.connect(db_path, timeout=5)
            c = conn.cursor()
            c.execute("""
                SELECT COUNT(*)
                FROM messages m
                JOIN sessions s ON m.session_id = s.id
                WHERE m.role = 'user'
                  AND s.user_id = ?
                  AND SUBSTR(m.content, 1, 80) = ?
                  AND m.timestamp BETWEEN ? AND ?
            """, (BRYAN_ID, content_prefix, timestamp - window, timestamp + window))
            count = c.fetchone()[0]
            if count > 0:
                profiles_found.append(profile)
            conn.close()
        except Exception:
            pass
    return len(profiles_found) >= 2

def migrate_dm_to_group():
    print("開始 Migration：將歷史 dm 記錄重新判定為 group...")
    conn = sqlite3.connect(SHARED_DB)
    c = conn.cursor()
    c.execute("""
        SELECT id, timestamp, content
        FROM group_messages
        WHERE chat_type = 'dm'
          AND is_from_bryan = 1
        ORDER BY timestamp
    """)
    rows = c.fetchall()
    updated_count = 0
    for row_id, ts, content in rows:
        if not content or len(content) < 10:
            continue
        is_group = find_group_sessions_for_message(content, ts, window=180.0)
        if is_group:
            c.execute("UPDATE group_messages SET chat_type = 'group' WHERE id = ?", (row_id,))
            updated_count += 1
            if updated_count % 50 == 0:
                print(f"已處理 {updated_count} 筆...")
    conn.commit()
    conn.close()
    print(f"\nMigration 完成！共更新 {updated_count} 筆記錄為 group。")

if __name__ == "__main__":
    migrate_dm_to_group()
