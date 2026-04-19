import os
import sqlite3
import time
from datetime import datetime
from typing import Any, Dict, Tuple

SHARED_DB = "/home/bbf/.hermes/shared_group_memory.db"
BRYAN_ID = "1696287850"
BRYAN = "Bryan"
A2A_MAX = 3

STATE_DBS = {
    "default": "/home/bbf/.hermes/state.db",
    "rem":    "/home/bbf/.hermes/profiles/rem/state.db",
    "ram":    "/home/bbf/.hermes/profiles/ram/state.db",
    "mihiru": "/home/bbf/.hermes/profiles/mihiru/state.db",
}


def _get_conn():
    conn = sqlite3.connect(SHARED_DB, timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.row_factory = sqlite3.Row
    return conn


def get_profile_name() -> str:
    hermes_home = os.environ.get("HERMES_HOME", "")
    if "/profiles/" in hermes_home:
        return hermes_home.rstrip("/").split("/")[-1]
    return "default"


def get_chat_type(session_id: str) -> Tuple[str, str | None]:
    """session_id appears in 2+ profiles = group chat"""
    if not session_id:
        return ("dm", None)
    profiles_with_session = []
    user_id = None
    for profile, db_path in STATE_DBS.items():
        if not os.path.exists(db_path):
            continue
        try:
            conn = sqlite3.connect(db_path, timeout=5)
            c = conn.cursor()
            c.execute("SELECT user_id FROM sessions WHERE id = ?", (session_id,))
            row = c.fetchone()
            if row is not None:
                profiles_with_session.append(profile)
                if user_id is None:
                    user_id = row[0]
            conn.close()
        except Exception:
            pass
    if len(profiles_with_session) >= 2:
        return ("group", None)
    if user_id is None:
        return ("dm", None)
    return ("dm", str(user_id) if user_id is not None else None)


def sync_from_state_db() -> None:
    my_profile = get_profile_name()
    dbs_to_scan = [("/home/bbf/.hermes/state.db", "root")]
    if my_profile != "default":
        profile_db_path = f"/home/bbf/.hermes/profiles/{my_profile}/state.db"
        if os.path.exists(profile_db_path):
            dbs_to_scan.append((profile_db_path, my_profile))
    for db_path, source in dbs_to_scan:
        _sync_single_db(db_path, source, my_profile)


def _sync_single_db(db_path: str, source: str, my_profile: str) -> None:
    try:
        src_conn = sqlite3.connect(db_path, timeout=10)
        src_conn.row_factory = sqlite3.Row
    except Exception:
        return
    try:
        shared_conn = sqlite3.connect(SHARED_DB, timeout=10)
        shared_conn.execute("PRAGMA journal_mode=WAL")
    except Exception:
        src_conn.close()
        return
    try:
        sessions = {}
        rows = src_conn.execute("SELECT id, user_id FROM sessions").fetchall()
        for row in rows:
            sessions[row["id"]] = row["user_id"]
        if not sessions:
            src_conn.close()
            shared_conn.close()
            return
        session_ids = list(sessions.keys())
        placeholders = ",".join(["?"] * len(session_ids))
        query = f"""
            SELECT m.id, m.session_id, m.role, m.content, m.timestamp
            FROM messages m
            WHERE m.session_id IN ({placeholders})
              AND m.role IN ('user', 'assistant')
              AND m.content IS NOT NULL
              AND LENGTH(m.content) > 1
            ORDER BY m.id DESC
            LIMIT 2000
        """
        messages = src_conn.execute(query, session_ids).fetchall()
        if not messages:
            src_conn.close()
            shared_conn.close()
            return
        shared_c = shared_conn.cursor()
        for msg in messages:
            msg_id = msg["id"]
            session_id = msg["session_id"]
            role = msg["role"]
            content = msg["content"]
            ts = msg["timestamp"] or datetime.now().timestamp()

            chat_type, _ = get_chat_type(session_id)

            if role == "user":
                profile_name = "Bryan"
                is_from_bryan = 1
                recipient = "all" if chat_type == "group" else my_profile
            else:
                profile_name = my_profile
                is_from_bryan = 0
                recipient = "Bryan"

            try:
                shared_c.execute("""
                    INSERT OR IGNORE INTO group_messages
                        (timestamp, profile_name, content, is_from_bryan, chat_type, session_id, msg_id, recipient)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (ts, profile_name, content[:500], is_from_bryan, chat_type, session_id, msg_id, recipient))
            except Exception:
                pass
        shared_conn.commit()
        shared_conn.close()
        src_conn.close()
    except Exception:
        try:
            src_conn.close()
            shared_conn.close()
        except Exception:
            pass


def _get_last_group_row() -> dict | None:
    """Get last group message from shared DB"""
    conn = _get_conn()
    try:
        row = conn.execute("""
            SELECT profile_name, content, timestamp
            FROM group_messages
            WHERE chat_type = 'group'
            ORDER BY timestamp DESC
            LIMIT 1
        """).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def _get_a2a_count(session_id: str) -> Tuple[int, str | None]:
    """Get A2A consecutive count and last speaker"""
    conn = _get_conn()
    try:
        row = conn.execute("""
            SELECT count, last_speaker FROM a2a_counter
            WHERE session_id = ?
        """, (session_id,)).fetchone()
        if row:
            return row["count"], row["last_speaker"]
        return 0, None
    finally:
        conn.close()


def _update_a2a_counter(session_id: str, speaker: str, is_bryan: bool) -> None:
    """Update A2A counter"""
    conn = _get_conn()
    try:
        if is_bryan:
            conn.execute("""
                INSERT OR REPLACE INTO a2a_counter (session_id, count, last_speaker)
                VALUES (?, 0, ?)
            """, (session_id, speaker))
        else:
            existing = conn.execute("SELECT count FROM a2a_counter WHERE session_id = ?", (session_id,)).fetchone()
            if existing:
                conn.execute("""
                    UPDATE a2a_counter SET count = count + 1, last_speaker = ?
                    WHERE session_id = ?
                """, (speaker, session_id))
            else:
                conn.execute("""
                    INSERT INTO a2a_counter (session_id, count, last_speaker)
                    VALUES (?, 1, ?)
                """, (session_id, speaker))
        conn.commit()
    finally:
        conn.close()


def read_shared_memory(chat_type: str, profile_name: str, limit: int = 20) -> str:
    """Group chat: all visible. DM: only self + Bryan-to-self visible"""
    conn = _get_conn()
    try:
        c = conn.cursor()
        if chat_type == "group":
            c.execute("""
                SELECT timestamp, profile_name, content, is_from_bryan
                FROM group_messages
                WHERE chat_type='group'
                ORDER BY id DESC LIMIT ?
            """, (limit,))
        else:
            c.execute("""
                SELECT timestamp, profile_name, content, is_from_bryan
                FROM group_messages
                WHERE chat_type='dm' AND (profile_name=? OR (profile_name='Bryan' AND recipient=?))
                ORDER BY id DESC LIMIT ?
            """, (profile_name, profile_name, limit))
        rows = c.fetchall()
        conn.close()
        if not rows:
            return "（共享記憶目前是空的）"
        result = []
        for ts, profile, content, is_bryan in rows:
            ts_str = datetime.fromtimestamp(ts).strftime("%m-%d %H:%M") if ts else ""
            speaker = "Bryan" if is_bryan else profile
            result.append(f"[{ts_str}][{speaker}] {content.strip()[:100]}")
        return "\n".join(result)
    except Exception:
        return "（共享記憶目前是空的）"


def _pre_llm_call(**kwargs: Any) -> Dict[str, str]:
    sync_from_state_db()

    profile = get_profile_name()
    session_id = kwargs.get("session_id", "")
    chat_type, _ = get_chat_type(session_id)

    # A2A detection
    a2a_count = 0
    last_speaker = None
    a2a_notice = ""
    if chat_type == "group" and session_id:
        a2a_count, last_speaker = _get_a2a_count(session_id)
        if last_speaker and last_speaker != BRYAN:
            if a2a_count >= A2A_MAX:
                a2a_notice = (
                    f"\n[A2A 社交警告] 連續 {a2a_count} 則 Agent 對話已達上限。"
                    "請選擇保持沉默或只回應 Bryan 的發言。"
                )
            else:
                a2a_notice = (
                    f"\n[A2A 社交情境] 上一位發言的 Agent 是「{last_speaker}」，"
                    f"這是連續第 {a2a_count} 則 Agent 對話。"
                )

    recent = read_shared_memory(chat_type, profile, limit=20)
    label = "群聊" if chat_type == "group" else "私聊"
    context = (
        f"【共享記憶 — {label}】\n"
        f"以下是 Bryan 和所有後宮成員在{'群聊' if chat_type == 'group' else '私聊'}中說過的話：\n\n"
        f"{recent}"
        f"{a2a_notice}"
    )
    return {"context": context}


def _post_llm_call(**kwargs: Any) -> None:
    sync_from_state_db()

    profile = get_profile_name()
    session_id = kwargs.get("session_id", "")
    if not session_id:
        return

    chat_type, _ = get_chat_type(session_id)

    # Update A2A counter (own profile reply counts as Agent message)
    _update_a2a_counter(session_id, profile, is_bryan=False)


def register(ctx) -> None:
    ctx.register_hook("pre_llm_call", _pre_llm_call)
    ctx.register_hook("post_llm_call", _post_llm_call)
