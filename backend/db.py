import json
from datetime import datetime, timezone
from typing import Any

import aiosqlite

from .config import (
    DB_PATH,
    DEFAULT_MODEL,
    DEFAULT_PARTNER_NAME,
    DEFAULT_PERSONAS,
    DEFAULT_WHISPER_PRESET,
    WHISPER_PRESETS,
)


SCHEMA_SQL = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS personas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    tagline TEXT NOT NULL DEFAULT '',
    speech_style TEXT NOT NULL DEFAULT '',
    personality TEXT NOT NULL DEFAULT '',
    voice_id INTEGER NOT NULL DEFAULT 13,
    voice_speed REAL NOT NULL DEFAULT 1.0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    partner_name TEXT NOT NULL,
    persona_id INTEGER,
    model TEXT NOT NULL,
    summary TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (persona_id) REFERENCES personas(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
    raw_text TEXT NOT NULL,
    tokens_json TEXT NOT NULL DEFAULT '[]',
    english_translation TEXT,
    audio_path TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation_id
    ON messages(conversation_id, id);

-- Phase 2 ready: Shadow Tutor analysis threads anchored to a message/word
CREATE TABLE IF NOT EXISTS tutor_threads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL,
    target_message_id INTEGER,
    target_token_index INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
    FOREIGN KEY (target_message_id) REFERENCES messages(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS tutor_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id INTEGER NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (thread_id) REFERENCES tutor_threads(id) ON DELETE CASCADE
);

-- Phase 4: Vocabulary & lookup telemetry
CREATE TABLE IF NOT EXISTS vocab_stats (
    lemma TEXT PRIMARY KEY,
    surface_example TEXT NOT NULL,
    reading TEXT,
    times_produced INTEGER NOT NULL DEFAULT 0,
    times_encountered INTEGER NOT NULL DEFAULT 0,
    furigana_lookups INTEGER NOT NULL DEFAULT 0,
    meaning_lookups INTEGER NOT NULL DEFAULT 0,
    manual_status TEXT,
    last_seen_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS schema_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_profile_facts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL,
    fact TEXT NOT NULL,
    source_conversation_id INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY (source_conversation_id) REFERENCES conversations(id) ON DELETE SET NULL
);
"""


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.executescript(SCHEMA_SQL)

        # Lightweight migrations for existing databases
        conv_cols = [
            row[1]
            for row in await (
                await db.execute("PRAGMA table_info(conversations)")
            ).fetchall()
        ]
        if "persona_id" not in conv_cols:
            await db.execute(
                "ALTER TABLE conversations ADD COLUMN persona_id INTEGER REFERENCES personas(id) ON DELETE SET NULL"
            )

        persona_cols = [
            row[1]
            for row in await (
                await db.execute("PRAGMA table_info(personas)")
            ).fetchall()
        ]
        if "voice_id" not in persona_cols:
            await db.execute(
                "ALTER TABLE personas ADD COLUMN voice_id INTEGER NOT NULL DEFAULT 13"
            )
            await db.execute("UPDATE personas SET voice_id = 13 WHERE name = 'ハル'")
            await db.execute("UPDATE personas SET voice_id = 21 WHERE name = 'マスター'")
            await db.execute("UPDATE personas SET voice_id = 8 WHERE name = 'リナ'")
        if "voice_speed" not in persona_cols:
            await db.execute(
                "ALTER TABLE personas ADD COLUMN voice_speed REAL NOT NULL DEFAULT 1.0"
            )
            await db.execute("UPDATE personas SET voice_speed = 0.95 WHERE name = 'マスター'")
            await db.execute("UPDATE personas SET voice_speed = 1.05 WHERE name = 'リナ'")

        vocab_cols = [
            row[1]
            for row in await (
                await db.execute("PRAGMA table_info(vocab_stats)")
            ).fetchall()
        ]
        if "manual_status" not in vocab_cols:
            await db.execute("ALTER TABLE vocab_stats ADD COLUMN manual_status TEXT")

        # Seed default starter personas once if table is empty
        count = (
            await (await db.execute("SELECT COUNT(*) FROM personas")).fetchone()
        )[0]
        if count == 0:
            now = _now_iso()
            for p in DEFAULT_PERSONAS:
                await db.execute(
                    """
                    INSERT INTO personas (name, tagline, speech_style, personality, voice_id, voice_speed, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        p["name"],
                        p["tagline"],
                        p["speech_style"],
                        p["personality"],
                        p.get("voice_id", 13),
                        p.get("voice_speed", 1.0),
                        now,
                        now,
                    ),
                )
            # Attach existing conversations without a persona to the first starter persona
            first_row = await (
                await db.execute("SELECT id, name FROM personas ORDER BY id ASC LIMIT 1")
            ).fetchone()
            if first_row:
                await db.execute(
                    "UPDATE conversations SET persona_id = ? WHERE persona_id IS NULL",
                    (first_row[0],),
                )

        await db.commit()


async def list_personas() -> list[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM personas ORDER BY id ASC")
        return [dict(r) for r in await cursor.fetchall()]


async def get_persona(persona_id: int) -> dict[str, Any] | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute("SELECT * FROM personas WHERE id = ?", (persona_id,))
        row = await cursor.fetchone()
        return dict(row) if row else None


async def create_persona(
    name: str,
    tagline: str = "",
    speech_style: str = "",
    personality: str = "",
    voice_id: int = 13,
    voice_speed: float = 1.0,
) -> dict[str, Any]:
    now = _now_iso()
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            """
            INSERT INTO personas (name, tagline, speech_style, personality, voice_id, voice_speed, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (name, tagline, speech_style, personality, voice_id, voice_speed, now, now),
        )
        pid = cursor.lastrowid
        await db.commit()
    return {
        "id": pid,
        "name": name,
        "tagline": tagline,
        "speech_style": speech_style,
        "personality": personality,
        "voice_id": voice_id,
        "voice_speed": voice_speed,
        "created_at": now,
        "updated_at": now,
    }


async def update_persona(
    persona_id: int,
    name: str | None = None,
    tagline: str | None = None,
    speech_style: str | None = None,
    personality: str | None = None,
    voice_id: int | None = None,
    voice_speed: float | None = None,
) -> dict[str, Any] | None:
    existing = await get_persona(persona_id)
    if not existing:
        return None
    new_name = name if name is not None else existing["name"]
    new_tagline = tagline if tagline is not None else existing["tagline"]
    new_style = speech_style if speech_style is not None else existing["speech_style"]
    new_personality = (
        personality if personality is not None else existing["personality"]
    )
    new_voice_id = voice_id if voice_id is not None else existing.get("voice_id", 13)
    new_voice_speed = (
        voice_speed if voice_speed is not None else existing.get("voice_speed", 1.0)
    )
    now = _now_iso()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            UPDATE personas
            SET name = ?, tagline = ?, speech_style = ?, personality = ?, voice_id = ?, voice_speed = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                new_name,
                new_tagline,
                new_style,
                new_personality,
                new_voice_id,
                new_voice_speed,
                now,
                persona_id,
            ),
        )
        # Keep partner_name in sync on conversations using this persona
        await db.execute(
            "UPDATE conversations SET partner_name = ? WHERE persona_id = ?",
            (new_name, persona_id),
        )
        # If voice changed, invalidate cached WAV paths so replay uses the new voice
        if (
            new_voice_id != existing.get("voice_id")
            or new_voice_speed != existing.get("voice_speed")
        ):
            await db.execute(
                """
                UPDATE messages SET audio_path = NULL
                WHERE role = 'assistant'
                  AND conversation_id IN (SELECT id FROM conversations WHERE persona_id = ?)
                """,
                (persona_id,),
            )
        await db.commit()
    return await get_persona(persona_id)


async def delete_persona(persona_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA foreign_keys = ON")
        await db.execute("DELETE FROM personas WHERE id = ?", (persona_id,))
        await db.commit()


async def create_conversation(
    title: str = "新しい会話",
    partner_name: str = DEFAULT_PARTNER_NAME,
    model: str = DEFAULT_MODEL,
    persona_id: int | None = None,
) -> dict[str, Any]:
    now = _now_iso()
    if persona_id is not None:
        persona = await get_persona(persona_id)
        if persona:
            partner_name = persona["name"]
    else:
        personas = await list_personas()
        if personas:
            persona_id = personas[0]["id"]
            partner_name = personas[0]["name"]

    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            """
            INSERT INTO conversations (title, partner_name, persona_id, model, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (title, partner_name, persona_id, model, now, now),
        )
        conv_id = cursor.lastrowid
        await db.commit()
    return {
        "id": conv_id,
        "title": title,
        "partner_name": partner_name,
        "persona_id": persona_id,
        "model": model,
        "summary": None,
        "created_at": now,
        "updated_at": now,
    }


async def list_conversations() -> list[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT c.*, COUNT(m.id) AS message_count
            FROM conversations c
            LEFT JOIN messages m ON m.conversation_id = c.id
            GROUP BY c.id
            ORDER BY c.updated_at DESC, c.id DESC
            """
        )
        rows = await cursor.fetchall()
        return [dict(r) for r in rows]


async def get_conversation(conversation_id: int) -> dict[str, Any] | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM conversations WHERE id = ?", (conversation_id,)
        )
        row = await cursor.fetchone()
        return dict(row) if row else None


async def update_conversation_model(conversation_id: int, model: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE conversations SET model = ?, updated_at = ? WHERE id = ?",
            (model, _now_iso(), conversation_id),
        )
        await db.commit()


async def update_conversation_title(conversation_id: int, title: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
            (title, _now_iso(), conversation_id),
        )
        await db.commit()


async def update_conversation_persona(
    conversation_id: int, persona_id: int
) -> None:
    persona = await get_persona(persona_id)
    if not persona:
        return
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            UPDATE conversations
            SET persona_id = ?, partner_name = ?, updated_at = ?
            WHERE id = ?
            """,
            (persona_id, persona["name"], _now_iso(), conversation_id),
        )
        await db.execute(
            "UPDATE messages SET audio_path = NULL WHERE conversation_id = ? AND role = 'assistant'",
            (conversation_id,),
        )
        await db.commit()


async def delete_conversation(conversation_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA foreign_keys = ON")
        await db.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        await db.commit()


async def add_message(
    conversation_id: int,
    role: str,
    raw_text: str,
    tokens: list[dict[str, Any]],
    english_translation: str | None = None,
) -> dict[str, Any]:
    now = _now_iso()
    tokens_json = json.dumps(tokens, ensure_ascii=False)
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            """
            INSERT INTO messages (conversation_id, role, raw_text, tokens_json, english_translation, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (conversation_id, role, raw_text, tokens_json, english_translation, now),
        )
        msg_id = cursor.lastrowid
        await db.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (now, conversation_id),
        )
        await db.commit()
    return {
        "id": msg_id,
        "conversation_id": conversation_id,
        "role": role,
        "raw_text": raw_text,
        "tokens": tokens,
        "english_translation": english_translation,
        "audio_path": None,
        "created_at": now,
    }


async def list_messages(conversation_id: int) -> list[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT id, conversation_id, role, raw_text, tokens_json,
                   english_translation, audio_path, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY id ASC
            """,
            (conversation_id,),
        )
        rows = await cursor.fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["tokens"] = json.loads(item.pop("tokens_json") or "[]")
            result.append(item)
        return result


async def get_message(message_id: int) -> dict[str, Any] | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT id, conversation_id, role, raw_text, tokens_json,
                   english_translation, audio_path, created_at
            FROM messages
            WHERE id = ?
            """,
            (message_id,),
        )
        row = await cursor.fetchone()
        if not row:
            return None
        item = dict(row)
        item["tokens"] = json.loads(item.pop("tokens_json") or "[]")
        return item


async def get_or_create_tutor_thread(
    conversation_id: int,
    target_message_id: int | None,
    target_token_index: int | None,
) -> dict[str, Any]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT * FROM tutor_threads
            WHERE conversation_id = ?
              AND target_message_id IS ?
              AND target_token_index IS ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (conversation_id, target_message_id, target_token_index),
        )
        row = await cursor.fetchone()
        if row:
            return dict(row)

        now = _now_iso()
        cur = await db.execute(
            """
            INSERT INTO tutor_threads (conversation_id, target_message_id, target_token_index, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (conversation_id, target_message_id, target_token_index, now),
        )
        tid = cur.lastrowid
        await db.commit()
        return {
            "id": tid,
            "conversation_id": conversation_id,
            "target_message_id": target_message_id,
            "target_token_index": target_token_index,
            "created_at": now,
        }


async def find_tutor_thread(
    conversation_id: int,
    target_message_id: int | None,
    target_token_index: int | None,
) -> dict[str, Any] | None:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT * FROM tutor_threads
            WHERE conversation_id = ?
              AND target_message_id IS ?
              AND target_token_index IS ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (conversation_id, target_message_id, target_token_index),
        )
        row = await cursor.fetchone()
        return dict(row) if row else None


async def list_tutor_messages(thread_id: int) -> list[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT id, thread_id, role, content, created_at
            FROM tutor_messages
            WHERE thread_id = ?
            ORDER BY id ASC
            """,
            (thread_id,),
        )
        return [dict(r) for r in await cursor.fetchall()]


async def add_tutor_message(
    thread_id: int, role: str, content: str
) -> dict[str, Any]:
    now = _now_iso()
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            """
            INSERT INTO tutor_messages (thread_id, role, content, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (thread_id, role, content, now),
        )
        mid = cur.lastrowid
        await db.commit()
    return {
        "id": mid,
        "thread_id": thread_id,
        "role": role,
        "content": content,
        "created_at": now,
    }


async def delete_tutor_thread(thread_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA foreign_keys = ON")
        await db.execute("DELETE FROM tutor_threads WHERE id = ?", (thread_id,))
        await db.commit()


async def update_message_translation(message_id: int, english_translation: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE messages SET english_translation = ? WHERE id = ?",
            (english_translation, message_id),
        )
        await db.commit()


async def update_message_audio_path(message_id: int, audio_path: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE messages SET audio_path = ? WHERE id = ?",
            (audio_path, message_id),
        )
        await db.commit()


async def delete_messages_from(conversation_id: int, from_message_id: int) -> int:
    """Rewind a conversation by deleting from_message_id and all subsequent messages."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("PRAGMA foreign_keys = ON")
        cursor = await db.execute(
            "DELETE FROM messages WHERE conversation_id = ? AND id >= ?",
            (conversation_id, from_message_id),
        )
        deleted = cursor.rowcount or 0
        await db.execute(
            "UPDATE conversations SET updated_at = ? WHERE id = ?",
            (_now_iso(), conversation_id),
        )
        await db.commit()
        return deleted


async def retokenize_if_needed(tokenizer_version: str, tokenize_fn) -> int:
    """Re-tokenize existing saved messages once whenever tokenizer logic upgrades."""
    async with aiosqlite.connect(DB_PATH) as db:
        row = await (
            await db.execute(
                "SELECT value FROM schema_meta WHERE key = 'tokenizer_version'"
            )
        ).fetchone()
        if row and row[0] == tokenizer_version:
            return 0

        cursor = await db.execute("SELECT id, raw_text FROM messages")
        rows = await cursor.fetchall()
        for msg_id, raw_text in rows:
            new_tokens = tokenize_fn(raw_text)
            await db.execute(
                "UPDATE messages SET tokens_json = ? WHERE id = ?",
                (json.dumps(new_tokens, ensure_ascii=False), msg_id),
            )
        await db.execute(
            """
            INSERT INTO schema_meta (key, value) VALUES ('tokenizer_version', ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (tokenizer_version,),
        )
        await db.commit()
        return len(rows)


async def record_vocab_exposure(
    tokens: list[dict[str, Any]], role: str
) -> None:
    """Silently track active (user) and passive (assistant) vocabulary exposure."""
    now = _now_iso()
    col = "times_produced" if role == "user" else "times_encountered"
    async with aiosqlite.connect(DB_PATH) as db:
        for tok in tokens:
            if not tok.get("is_word"):
                continue
            lemma = tok.get("lemma") or tok.get("surface")
            if not lemma:
                continue
            await db.execute(
                f"""
                INSERT INTO vocab_stats (lemma, surface_example, reading, {col}, last_seen_at)
                VALUES (?, ?, ?, 1, ?)
                ON CONFLICT(lemma) DO UPDATE SET
                    {col} = {col} + 1,
                    last_seen_at = excluded.last_seen_at
                """,
                (lemma, tok.get("surface", lemma), tok.get("reading"), now),
            )
        await db.commit()


async def record_vocab_lookup(
    lemma: str, surface: str, reading: str | None, lookup_type: str
) -> None:
    """Silently log when the user holds f (furigana) or t (meaning) on a specific word."""
    now = _now_iso()
    col = "furigana_lookups" if lookup_type == "furigana" else "meaning_lookups"
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            f"""
            INSERT INTO vocab_stats (lemma, surface_example, reading, {col}, last_seen_at)
            VALUES (?, ?, ?, 1, ?)
            ON CONFLICT(lemma) DO UPDATE SET
                {col} = {col} + 1,
                last_seen_at = excluded.last_seen_at
            """,
            (lemma, surface, reading, now),
        )
        await db.commit()


# ---------- Phase 4: User Profile, Long-Term Memory & Fluency Engine ----------

_PROFILE_META_DEFAULTS = {
    "user_name": "",
    "user_bio": "",
    "user_level_hint": "auto",
    "adaptive_difficulty": "true",
    "whisper_preset": DEFAULT_WHISPER_PRESET,
}


async def get_whisper_preset() -> str:
    async with aiosqlite.connect(DB_PATH) as db:
        row = await (
            await db.execute(
                "SELECT value FROM schema_meta WHERE key = 'whisper_preset'"
            )
        ).fetchone()
        if row and row[0] in WHISPER_PRESETS:
            return row[0]
    return DEFAULT_WHISPER_PRESET


async def save_whisper_preset(preset_id: str) -> str:
    if preset_id not in WHISPER_PRESETS:
        raise ValueError(f"Unknown whisper preset: {preset_id}")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO schema_meta (key, value) VALUES ('whisper_preset', ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (preset_id,),
        )
        await db.commit()
    return preset_id


async def get_user_profile() -> dict[str, Any]:
    result = dict(_PROFILE_META_DEFAULTS)
    async with aiosqlite.connect(DB_PATH) as db:
        cursor = await db.execute(
            "SELECT key, value FROM schema_meta WHERE key IN ('user_name', 'user_bio', 'user_level_hint', 'adaptive_difficulty')"
        )
        for k, v in await cursor.fetchall():
            result[k] = v
    return {
        "user_name": result["user_name"],
        "user_bio": result["user_bio"],
        "user_level_hint": result["user_level_hint"],
        "adaptive_difficulty": result["adaptive_difficulty"].lower() != "false",
    }


async def save_user_profile(
    user_name: str | None = None,
    user_bio: str | None = None,
    user_level_hint: str | None = None,
    adaptive_difficulty: bool | None = None,
) -> dict[str, Any]:
    updates: dict[str, str] = {}
    if user_name is not None:
        updates["user_name"] = user_name.strip()
    if user_bio is not None:
        updates["user_bio"] = user_bio.strip()
    if user_level_hint is not None:
        updates["user_level_hint"] = user_level_hint.strip() or "auto"
    if adaptive_difficulty is not None:
        updates["adaptive_difficulty"] = "true" if adaptive_difficulty else "false"

    if updates:
        async with aiosqlite.connect(DB_PATH) as db:
            for k, v in updates.items():
                await db.execute(
                    """
                    INSERT INTO schema_meta (key, value) VALUES (?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value
                    """,
                    (k, v),
                )
            await db.commit()
    return await get_user_profile()


async def list_profile_facts() -> list[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            "SELECT * FROM user_profile_facts ORDER BY id DESC"
        )
        return [dict(r) for r in await cursor.fetchall()]


async def add_profile_fact(
    category: str, fact: str, source_conversation_id: int | None = None
) -> dict[str, Any]:
    now = _now_iso()
    clean_cat = (category or "general").strip().lower()[:32]
    clean_fact = fact.strip()
    async with aiosqlite.connect(DB_PATH) as db:
        # Deduplicate exact/case-insensitive duplicates
        existing = await (
            await db.execute(
                "SELECT * FROM user_profile_facts WHERE LOWER(fact) = LOWER(?) LIMIT 1",
                (clean_fact,),
            )
        ).fetchone()
        if existing:
            db.row_factory = aiosqlite.Row
            row = await (
                await db.execute(
                    "SELECT * FROM user_profile_facts WHERE id = ?", (existing[0],)
                )
            ).fetchone()
            return dict(row)

        cur = await db.execute(
            """
            INSERT INTO user_profile_facts (category, fact, source_conversation_id, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (clean_cat, clean_fact, source_conversation_id, now),
        )
        fid = cur.lastrowid
        await db.commit()
    return {
        "id": fid,
        "category": clean_cat,
        "fact": clean_fact,
        "source_conversation_id": source_conversation_id,
        "created_at": now,
    }


async def delete_profile_fact(fact_id: int) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM user_profile_facts WHERE id = ?", (fact_id,))
        await db.commit()


async def update_conversation_summary(conversation_id: int, summary: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE conversations SET summary = ? WHERE id = ?",
            (summary.strip(), conversation_id),
        )
        await db.commit()


async def list_recent_conversation_summaries(
    exclude_conversation_id: int | None = None, limit: int = 5
) -> list[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        if exclude_conversation_id is not None:
            cursor = await db.execute(
                """
                SELECT id, title, partner_name, summary, updated_at
                FROM conversations
                WHERE summary IS NOT NULL AND TRIM(summary) != '' AND id != ?
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (exclude_conversation_id, limit),
            )
        else:
            cursor = await db.execute(
                """
                SELECT id, title, partner_name, summary, updated_at
                FROM conversations
                WHERE summary IS NOT NULL AND TRIM(summary) != ''
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (limit,),
            )
        return [dict(r) for r in await cursor.fetchall()]


def _classify_vocab_row(row: dict[str, Any]) -> str:
    manual = row.get("manual_status")
    if manual in ("known", "learning"):
        return manual
    peeks = (row.get("furigana_lookups") or 0) + (row.get("meaning_lookups") or 0)
    produced = row.get("times_produced") or 0
    encountered = row.get("times_encountered") or 0
    if produced >= 1 and peeks == 0:
        return "active"
    if produced >= 2 and produced >= peeks:
        return "active"
    if peeks > 0:
        return "learning"
    if encountered >= 2:
        return "passive"
    return "encountered"


async def list_vocab_entries(
    status_filter: str = "all", search: str = "", limit: int = 300
) -> list[dict[str, Any]]:
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        cursor = await db.execute(
            """
            SELECT * FROM vocab_stats
            ORDER BY last_seen_at DESC
            """
        )
        rows = [dict(r) for r in await cursor.fetchall()]

    q = search.strip().lower()
    out: list[dict[str, Any]] = []
    for r in rows:
        status = _classify_vocab_row(r)
        r["status"] = status
        if status_filter == "active" and status not in ("active", "known"):
            continue
        elif status_filter == "passive" and status != "passive":
            continue
        elif status_filter == "learning" and status != "learning":
            continue
        if q:
            hay = f"{r.get('lemma', '')} {r.get('surface_example', '')} {r.get('reading', '')}".lower()
            if q not in hay:
                continue
        out.append(r)
        if len(out) >= limit:
            break
    return out


async def set_vocab_manual_status(lemma: str, status: str | None) -> None:
    if status not in (None, "known", "learning"):
        raise ValueError("Invalid manual status")
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "UPDATE vocab_stats SET manual_status = ? WHERE lemma = ?",
            (status, lemma),
        )
        await db.commit()


async def seed_known_words(tokens: list[dict[str, Any]]) -> int:
    """Mark a batch of tokenized Japanese words as manually known."""
    now = _now_iso()
    count = 0
    async with aiosqlite.connect(DB_PATH) as db:
        for tok in tokens:
            if not tok.get("is_word"):
                continue
            lemma = tok.get("lemma") or tok.get("surface")
            if not lemma:
                continue
            await db.execute(
                """
                INSERT INTO vocab_stats (lemma, surface_example, reading, times_produced, manual_status, last_seen_at)
                VALUES (?, ?, ?, 1, 'known', ?)
                ON CONFLICT(lemma) DO UPDATE SET
                    manual_status = 'known',
                    last_seen_at = excluded.last_seen_at
                """,
                (lemma, tok.get("surface", lemma), tok.get("reading"), now),
            )
            count += 1
        await db.commit()
    return count


async def compute_fluency_snapshot() -> dict[str, Any]:
    profile = await get_user_profile()
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        vocab_rows = [
            dict(r)
            for r in await (
                await db.execute("SELECT * FROM vocab_stats ORDER BY last_seen_at DESC")
            ).fetchall()
        ]
        user_msgs = await (
            await db.execute(
                "SELECT tokens_json FROM messages WHERE role = 'user'"
            )
        ).fetchall()

    active_count = 0
    passive_count = 0
    learning_count = 0
    total_encounters = 0
    total_lookups = 0
    friction_words: list[dict[str, Any]] = []
    active_sample: list[str] = []

    for r in vocab_rows:
        st = _classify_vocab_row(r)
        enc = r.get("times_encountered") or 0
        furi = r.get("furigana_lookups") or 0
        mean = r.get("meaning_lookups") or 0
        total_encounters += enc
        total_lookups += furi + mean

        if st in ("active", "known"):
            active_count += 1
            if len(active_sample) < 12:
                active_sample.append(r["surface_example"])
        elif st == "passive":
            passive_count += 1
        elif st == "learning":
            learning_count += 1
            if len(friction_words) < 8:
                friction_words.append(
                    {
                        "lemma": r["lemma"],
                        "surface": r["surface_example"],
                        "reading": r.get("reading") or "",
                        "lookups": furi + mean,
                    }
                )

    total_user_msgs = len(user_msgs)
    word_counts = []
    for (tjson,) in user_msgs:
        try:
            toks = json.loads(tjson or "[]")
            word_counts.append(sum(1 for t in toks if t.get("is_word")))
        except Exception:
            pass
    avg_words = round(sum(word_counts) / len(word_counts), 1) if word_counts else 0.0
    peek_rate = (
        round((total_lookups / max(total_encounters, 1)) * 100, 1)
        if total_encounters > 0
        else 0.0
    )

    known_total = active_count + passive_count
    # Heuristic fluency tier when level hint is 'auto'
    hint = profile.get("user_level_hint", "auto")
    if hint and hint != "auto":
        estimated_level = hint
        level_source = "manual"
    else:
        level_source = "auto"
        score = active_count * 1.5 + passive_count * 0.5 + avg_words * 6
        if known_total < 40 and avg_words < 6:
            estimated_level = "Beginner (Pre-N5)"
        elif score < 220:
            estimated_level = "Upper Beginner (~N5)"
        elif score < 650:
            estimated_level = "Elementary (~N4)"
        elif score < 1600:
            estimated_level = "Intermediate (~N3)"
        elif score < 3200:
            estimated_level = "Upper Intermediate (~N2)"
        else:
            estimated_level = "Advanced (~N1)"

    return {
        "estimated_level": estimated_level,
        "level_source": level_source,
        "adaptive_difficulty": profile["adaptive_difficulty"],
        "active_count": active_count,
        "passive_count": passive_count,
        "learning_count": learning_count,
        "total_tracked": len(vocab_rows),
        "total_user_messages": total_user_msgs,
        "avg_words_per_message": avg_words,
        "total_lookups": total_lookups,
        "peek_rate_pct": peek_rate,
        "recent_friction_words": friction_words,
        "recent_active_words": active_sample,
    }
