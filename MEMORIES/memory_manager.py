
"""
JARVIS Persistent Memory Manager
SQLite conversation storage + JSON memories + zlib archives.

No third-party dependencies required.
"""

from __future__ import annotations

import json
import sqlite3
import zlib
import uuid

from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# MAIN directory = parent of this memory package
ROOT_DIR = Path(__file__).resolve().parent.parent
MEMORY_DIR = ROOT_DIR / "memory"

DB_PATH = MEMORY_DIR / "memory.db"
MEMORIES_PATH = MEMORY_DIR / "memories.json"
CONFIG_PATH = ROOT_DIR / "config.json"


DEFAULT_CONFIG = {
    "ai": {"provider": "ollama", "model": "llama3.1"},
    "memory": {
        "enabled": True,
        "mode": "approval",
        "auto_extract_every": 10,
        "max_context_memories": 8,
        "max_recent_messages": 12,
        "archive_after_messages": 100,
        "compression": "zlib",
        "max_memory_context_tokens": 1200,
    }
}


def now_utc() -> str:
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc).isoformat()


def initialize_memory() -> None:
    """Create memory files and SQLite tables if they do not exist."""
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)

    if not CONFIG_PATH.exists():
        CONFIG_PATH.write_text(
            json.dumps(DEFAULT_CONFIG, indent=4),
            encoding="utf-8",
        )

    if not MEMORIES_PATH.exists():
        MEMORIES_PATH.write_text(
            json.dumps(
                {"version": 1, "memories": [], "pending": []},
                indent=4,
            ),
            encoding="utf-8",
        )

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                started_at TEXT NOT NULL,
                ended_at TEXT,
                archived INTEGER NOT NULL DEFAULT 0
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (conversation_id)
                    REFERENCES conversations(id)
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS archives (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id TEXT UNIQUE NOT NULL,
                compressed_data BLOB NOT NULL,
                created_at TEXT NOT NULL
            )
        """)

        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_messages_conversation
            ON messages(conversation_id, id)
        """)

        conn.commit()


def load_config() -> dict[str, Any]:
    """Load config.json and merge missing defaults."""
    initialize_memory()

    with CONFIG_PATH.open("r", encoding="utf-8") as file:
        config = json.load(file)

    config.setdefault("ai", {})
    for key, value in DEFAULT_CONFIG["ai"].items():
        config["ai"].setdefault(key, value)

    config.setdefault("memory", {})

    for key, value in DEFAULT_CONFIG["memory"].items():
        config["memory"].setdefault(key, value)

    return config


def save_config(config: dict[str, Any]) -> None:
    """Atomically save configuration without discarding unrelated settings."""
    initialize_memory()
    temp_path = CONFIG_PATH.with_suffix(".tmp")
    temp_path.write_text(
        json.dumps(config, indent=4, ensure_ascii=False),
        encoding="utf-8",
    )
    temp_path.replace(CONFIG_PATH)


def load_memories() -> dict[str, Any]:
    """Load long-term memories from JSON."""
    initialize_memory()

    with MEMORIES_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)

    data.setdefault("memories", [])
    data.setdefault("pending", [])

    return data


def save_memories(data: dict[str, Any]) -> None:
    """Persist the memories JSON file."""
    initialize_memory()

    temp_path = MEMORIES_PATH.with_suffix(".tmp")

    temp_path.write_text(
        json.dumps(data, indent=4, ensure_ascii=False),
        encoding="utf-8",
    )

    temp_path.replace(MEMORIES_PATH)


def start_conversation() -> str:
    """Create and return a new conversation ID."""
    initialize_memory()

    conversation_id = str(uuid.uuid4())

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO conversations (id, started_at)
            VALUES (?, ?)
            """,
            (conversation_id, now_utc()),
        )

    return conversation_id


def save_message(
    conversation_id: str,
    role: str,
    content: str,
) -> None:
    """Save a message to SQLite."""
    if role not in {"user", "assistant", "system", "tool"}:
        raise ValueError(f"Invalid message role: {role}")

    if not content or not content.strip():
        return

    initialize_memory()

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO messages
                (conversation_id, role, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (conversation_id, role, content, now_utc()),
        )


def get_recent_messages(
    conversation_id: str,
    limit: int = 12,
) -> list[dict[str, str]]:
    """Retrieve recent messages in chronological order."""
    initialize_memory()

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row

        rows = conn.execute(
            """
            SELECT role, content, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (conversation_id, max(1, limit)),
        ).fetchall()

    return [
        {
            "role": row["role"],
            "content": row["content"],
            "created_at": row["created_at"],
        }
        for row in reversed(rows)
    ]


def get_conversation_messages(
    conversation_id: str,
) -> list[dict[str, str]]:
    """Retrieve every message in a conversation in chronological order."""
    initialize_memory()

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row

        rows = conn.execute(
            """
            SELECT role, content, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id
            """,
            (conversation_id,),
        ).fetchall()

    return [
        {
            "role": row["role"],
            "content": row["content"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]


def end_conversation(conversation_id: str) -> None:
    """Mark a conversation as ended."""
    initialize_memory()

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            UPDATE conversations
            SET ended_at = ?
            WHERE id = ?
            """,
            (now_utc(), conversation_id),
        )


def archive_conversation(conversation_id: str) -> bool:
    """
    Compress a conversation into an archive BLOB.

    Original messages remain in SQLite for now.
    Returns True if archived successfully.
    """
    initialize_memory()

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row

        rows = conn.execute(
            """
            SELECT role, content, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id
            """,
            (conversation_id,),
        ).fetchall()

        if not rows:
            return False

        payload = json.dumps(
            [dict(row) for row in rows],
            ensure_ascii=False,
        ).encode("utf-8")

        compressed = zlib.compress(payload, level=6)

        conn.execute(
            """
            INSERT OR REPLACE INTO archives
                (conversation_id, compressed_data, created_at)
            VALUES (?, ?, ?)
            """,
            (conversation_id, compressed, now_utc()),
        )

        conn.execute(
            """
            UPDATE conversations
            SET archived = 1
            WHERE id = ?
            """,
            (conversation_id,),
        )

        conn.commit()

    return True


def read_archive(conversation_id: str) -> list[dict[str, Any]] | None:
    """Decompress and return an archived conversation."""
    initialize_memory()

    with sqlite3.connect(DB_PATH) as conn:
        row = conn.execute(
            """
            SELECT compressed_data
            FROM archives
            WHERE conversation_id = ?
            """,
            (conversation_id,),
        ).fetchone()

    if row is None:
        return None

    decompressed = zlib.decompress(row[0])
    return json.loads(decompressed.decode("utf-8"))


def add_memory(
    content: str,
    category: str = "general",
    importance: int = 5,
) -> dict[str, Any]:
    """Add a permanent long-term memory."""
    data = load_memories()

    memory = {
        "id": str(uuid.uuid4()),
        "category": category,
        "content": content.strip(),
        "importance": max(1, min(10, importance)),
        "created_at": now_utc(),
        "last_accessed": None,
    }

    if not memory["content"]:
        raise ValueError("Memory content cannot be empty.")

    data["memories"].append(memory)
    save_memories(data)

    return memory


def propose_memory(
    content: str,
    category: str = "general",
    importance: int = 5,
) -> dict[str, Any]:
    """Add a memory proposal awaiting approval."""
    data = load_memories()

    proposal = {
        "id": str(uuid.uuid4()),
        "category": category,
        "content": content.strip(),
        "importance": max(1, min(10, importance)),
        "created_at": now_utc(),
    }

    if not proposal["content"]:
        raise ValueError("Memory content cannot be empty.")

    data["pending"].append(proposal)
    save_memories(data)

    return proposal


def approve_memory(memory_id: str) -> dict[str, Any] | None:
    """Approve a pending proposal and save it permanently."""
    data = load_memories()

    proposal = next(
        (item for item in data["pending"] if item["id"] == memory_id),
        None,
    )

    if proposal is None:
        return None

    data["pending"].remove(proposal)

    permanent = {
        **proposal,
        "last_accessed": None,
    }

    data["memories"].append(permanent)
    save_memories(data)

    return permanent


def remove_memory(memory_id: str) -> dict[str, Any] | None:
    """Remove a permanent memory by ID."""
    data = load_memories()

    memories = data["memories"]

    # Match exact ID or UUID prefix
    memory = next(
        (
            item for item in memories
            if item["id"] == memory_id
            or item["id"].startswith(memory_id)
        ),
        None,
    )

    if memory is None:
        return None

    memories.remove(memory)
    save_memories(data)

    return memory


def reject_memory(memory_id: str) -> bool:
    """Reject and remove a pending memory proposal."""
    data = load_memories()

    original_count = len(data["pending"])

    data["pending"] = [
        item for item in data["pending"]
        if item["id"] != memory_id
    ]

    save_memories(data)

    return len(data["pending"]) < original_count


def search_memories(
    query: str,
    limit: int = 8,
) -> list[dict[str, Any]]:
    """
    Basic keyword-based memory retrieval.

    This is intentionally simple; semantic retrieval can be added later.
    """
    data = load_memories()

    keywords = {
        word.lower().strip(".,!?;:")
        for word in query.split()
        if len(word) >= 3
    }

    scored = []

    for memory in data["memories"]:
        content = memory["content"].lower()

        score = sum(
            1 for keyword in keywords
            if keyword in content
        )

        if score:
            score += memory.get("importance", 5) / 10
            scored.append((score, memory))

    scored.sort(key=lambda item: item[0], reverse=True)

    results = [
        memory for _, memory in scored[:max(1, limit)]
    ]

    # Update last_accessed for retrieved memories
    if results:
        result_ids = {item["id"] for item in results}

        for memory in data["memories"]:
            if memory["id"] in result_ids:
                memory["last_accessed"] = now_utc()

        save_memories(data)

    return results


def build_memory_context(
    query: str,
    conversation_id: str,
) -> str:
    """Build a compact context block for Ollama."""
    config = load_config()["memory"]

    if not config["enabled"]:
        return ""

    memories = search_memories(
        query,
        limit=config["max_context_memories"],
    )

    recent = get_recent_messages(
        conversation_id,
        limit=config["max_recent_messages"],
    )

    sections = []

    if memories:
        sections.append(
            "RELEVANT LONG-TERM MEMORIES:\n"
            + "\n".join(
                f"- [{item['category']}] {item['content']}"
                for item in memories
            )
        )

    if recent:
        sections.append(
            "RECENT CONVERSATION:\n"
            + "\n".join(
                f"{item['role']}: {item['content']}"
                for item in recent
            )
        )

    return "\n\n".join(sections)
