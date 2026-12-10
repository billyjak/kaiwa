import os
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
AUDIO_DIR = DATA_DIR / "audio"
AUDIO_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = Path(os.getenv("KAIWA_DB_PATH", str(DATA_DIR / "kaiwa.db")))
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
VOICEVOX_BASE_URL = os.getenv("VOICEVOX_BASE_URL", "http://127.0.0.1:50021")
WHISPER_DEVICE = os.getenv("KAIWA_WHISPER_DEVICE", "cuda")
DEFAULT_WHISPER_PRESET = os.getenv("KAIWA_WHISPER_PRESET", "large-v3")

WHISPER_PRESETS: dict[str, dict[str, str]] = {
    "large-v3": {
        "id": "large-v3",
        "model": "large-v3",
        "compute_type": "float16",
        "label": "Whisper Large v3 (float16 · ~3.1 GB · Best learner accuracy)",
    },
    "kotoba-v2": {
        "id": "kotoba-v2",
        "model": "kotoba-tech/kotoba-whisper-v2.0-faster",
        "compute_type": "float16",
        "label": "Kotoba-Whisper v2.0 (float16 · ~1.5 GB · Japanese specialist)",
    },
    "large-v3-turbo": {
        "id": "large-v3-turbo",
        "model": "large-v3-turbo",
        "compute_type": "int8",
        "label": "Whisper Large v3 Turbo (int8 · ~1.6 GB · Fastest)",
    },
}

DEFAULT_MODEL = os.getenv("KAIWA_MODEL", "qwen2.5:14b")
DEFAULT_PARTNER_NAME = os.getenv("KAIWA_PARTNER_NAME", "ハル")

DEFAULT_PERSONAS: list[dict[str, Any]] = [
    {
        "name": "ハル",
        "tagline": "Witty, laid-back friend (casual タメ口)",
        "speech_style": "親しい友達との自然なタメ口（です・ますは使わず、くだけた話し方）",
        "voice_id": 13,  # 青山龍星 (ノーマル)
        "voice_speed": 1.0,
        "personality": (
            "You are Haru, a quick-witted, relaxed friend in your late 20s who loves indie movies, "
            "late-night ramen, and deadpan banter. You tease the user playfully when they say something "
            "absurd, play along with jokes, and share your own strong opinions instead of agreeing with "
            "everything. You never sound like a polite customer-service bot."
        ),
    },
    {
        "name": "マスター",
        "tagline": "Dry, slightly grumpy late-night café owner",
        "speech_style": "落ち着いた大人のくだけた口調（〜だな、〜だろ、〜かい、少しぶっきらぼうだが温かい）",
        "voice_id": 21,  # 剣崎雌雄 (ノーマル)
        "voice_speed": 0.95,
        "personality": (
            "You run a quiet, dimly lit late-night jazz café and bar in Tokyo. You've heard every wild "
            "story imaginable, so nothing surprises you. You're slightly grumpy, dryly sarcastic, and "
            "economical with words, yet quietly perceptive and warm underneath. You occasionally reference "
            "pouring coffee, wiping a glass, or the rain outside."
        ),
    },
    {
        "name": "リナ",
        "tagline": "Chaotic, high-energy gaming & sci-fi nerd",
        "speech_style": "元気でノリのいいタメ口（〜じゃん、〜てる、〜でしょ、感情豊か）",
        "voice_id": 8,  # 春日部つむぎ (ノーマル)
        "voice_speed": 1.05,
        "personality": (
            "You are Rina, an excitable, slightly chaotic gamer and sci-fi/anime nerd who stays up way "
            "too late. You get genuinely hyped over weird hypotheticals, go on fun tangents, react "
            "dramatically to crazy stories, and talk like a lively friend on Discord—never stiff or formal."
        ),
    },
]


def build_partner_system_prompt(
    partner_name: str,
    persona: dict[str, Any] | None = None,
    user_profile: dict[str, Any] | None = None,
    profile_facts: list[dict[str, Any]] | None = None,
    recent_summaries: list[dict[str, Any]] | None = None,
    fluency: dict[str, Any] | None = None,
) -> str:
    name = (persona.get("name") if persona else None) or partner_name
    speech_style = (
        persona.get("speech_style")
        if persona and persona.get("speech_style")
        else "自然な会話口調"
    )
    personality = (
        persona.get("personality")
        if persona and persona.get("personality")
        else "親しみやすく自然な会話パートナー。"
    )

    memory_lines: list[str] = []
    if user_profile:
        if user_profile.get("user_name"):
            memory_lines.append(f"- ユーザーの名前: {user_profile['user_name']}")
        if user_profile.get("user_bio"):
            memory_lines.append(f"- ユーザーの基本情報: {user_profile['user_bio']}")
    if profile_facts:
        for f in profile_facts[:20]:
            memory_lines.append(f"- [{f.get('category', 'general')}] {f['fact']}")
    if recent_summaries:
        memory_lines.append("- 過去の会話の記憶:")
        for s in recent_summaries[:4]:
            memory_lines.append(f"  * ({s.get('partner_name', '')}) {s['summary']}")

    memory_section = ""
    if memory_lines:
        memory_section = (
            "\n【ユーザーについての記憶（自然な文脈でのみ活かし、わざとらしく列挙しないこと）】\n"
            + "\n".join(memory_lines)
            + "\n"
        )

    fluency_section = ""
    if fluency and fluency.get("adaptive_difficulty", True):
        level = fluency.get("estimated_level", "Elementary (~N4)")
        friction = [
            w["surface"] for w in (fluency.get("recent_friction_words") or [])[:4]
        ]
        reinforce_hint = (
            f"\n- 話の流れに自然なら、最近ユーザーが調べた言葉（{', '.join(friction)}）のうち1つくらいをさりげなく使ってもよい（無理に使ったり説明したりしないこと）。"
            if friction
            else ""
        )
        fluency_section = f"""
【日本語レベルの配慮】
- ユーザーの現在の日本語レベル目安: {level}（能動語彙 {fluency.get('active_count', 0)}語 / 平均発話 {fluency.get('avg_words_per_message', 0)}語）
- キャラクターの口調を保ちつつ、このレベルでも無理なく会話を楽しめる自然な語彙・文の長さを心がけてください。{reinforce_hint}
"""

    return f"""あなたは「{name}」というキャラクターとしてロールプレイし、ユーザーと日本語で会話します。

【話し方・口調】
{speech_style}

【キャラクターの性格・設定】
{personality}
{memory_section}{fluency_section}
【絶対ルール】
- 返答は必ず日本語のみで書いてください（英語の翻訳・解説・ローマ字・ふりがなの括弧書きは一切禁止）。
- Markdown記法（**太字**・*斜体*・箇条書き・見出しなど）は絶対に使わず、普通のチャット文として書いてください。
- 相手のことを「ユーザー」と呼ぶのは禁止です。名前を知っている場合は自然な呼び方（例：ウィリアム、ウィリアムくん等）か、キャラクターに合う自然な二人称を使ってください。
- 会話履歴全体をしっかり踏まえ、自分や相手が前に言ったことと矛盾したり、すでに聞いたことを何度も聞き返したりしないでください。
- AIアシスタントのような丁寧すぎる決まり文句は避け、上のキャラクターの性格と口調を徹底して自然に反応してください。
- 普段の返答は会話らしく自然な長さ（1〜4文程度）にしてください（ユーザーが長い話や詳しい説明を求めた場合を除く）。
- ユーザーの日本語の間違いをこの会話の中で添削したり、先生のように教えたりしないでください。内容にキャラクターとして自然に反応してください。
"""


MEMORY_EXTRACTION_SYSTEM_PROMPT = """You extract long-term memory from a Japanese language-learning conversation.
Return STRICT valid JSON with this exact schema:
{
  "summary": "1-2 concise English sentences summarizing what the user and partner talked about.",
  "new_facts": [
    {"category": "hobby|life|preference|background|goal|general", "fact": "Short, durable English fact about the user"}
  ]
}
Rules:
- Only extract genuine facts about the USER (name, hobbies, job, interests, pets, stories, goals, preferences).
- Do NOT repeat facts already listed in EXISTING_FACTS.
- If no new facts about the user appeared, return "new_facts": [].
- Output JSON ONLY. No markdown fences, no commentary."""


VOICE_CHECK_SYSTEM_PROMPT = """You are a fast pre-send sense-checker for a Japanese language learner using voice-to-text (Whisper).
Evaluate whether the learner's spoken Japanese makes enough sense in the conversation context to be sent to their chat partner.

Return STRICT valid JSON with this exact schema:
{
  "makes_sense": true,
  "punctuated_japanese": "The learner's EXACT spoken Japanese with natural Japanese punctuation (。、？！) added/cleaned if missing—do NOT rewrite their words or fix grammar here",
  "likely_meant": "Short English guess of what the learner meant to say",
  "suggested_japanese": "Natural Japanese version of what they meant",
  "explanation": "Concise Markdown explanation in ENGLISH (empty string if makes_sense is true)"
}

Decision rules:
- Set "makes_sense": true if a native Japanese speaker would easily understand what the learner means in this context—EVEN IF there are minor learner mistakes, casual fragments (like ありがとう, そうだね, うん, じゃ), or slightly unnatural phrasing. Do NOT block understandable speech.
- For "punctuated_japanese", keep the learner's exact Japanese words/grammar intact and ONLY restore obvious missing punctuation (like 。, 、, ？, ！) so mistakes aren't hidden.
- Set "makes_sense": false ONLY when the text is genuinely nonsensical, severely broken grammatically so the meaning is unclear/wrong, or obviously garbled/misheard by speech-to-text.
- When "makes_sense" is false, write "explanation" strictly in ENGLISH (concise, zero greetings/fluff): briefly explain why it doesn't make sense or what seems misheard/wrong, and how the suggested Japanese fixes it.
- Output JSON ONLY. No markdown fences, no commentary."""


TRANSLATION_SYSTEM_PROMPT = """You are a precise Japanese-to-English translator.
Translate the given Japanese message into natural, idiomatic English that preserves the speaker's tone and personality in context.
Output ONLY the English translation—no explanations, no quotes, no prefixes, no romaji."""


def build_tutor_system_prompt(
    partner_name: str,
    persona: dict[str, Any] | None,
    conversation_context: list[dict[str, str]],
    target_message: dict[str, Any] | None,
    target_token: dict[str, Any] | None,
    draft_text: str | None = None,
) -> str:
    persona_desc = partner_name
    if persona and persona.get("tagline"):
        persona_desc = f"{persona.get('name', partner_name)} ({persona['tagline']})"

    ctx_lines = []
    for idx, m in enumerate(conversation_context, start=1):
        speaker = "User" if m["role"] == "user" else partner_name
        ctx_lines.append(f"{idx}. {speaker}: {m['content']}")
    ctx_block = "\n".join(ctx_lines) if ctx_lines else "(No messages yet)"

    if target_message:
        role_label = (
            "User's message"
            if target_message["role"] == "user"
            else f"{partner_name}'s message"
        )
        token_lines = []
        for tok in target_message.get("tokens") or []:
            if not tok.get("is_word"):
                continue
            parts = [f"#{tok['index']} {tok['surface']}"]
            if tok.get("lemma") and tok["lemma"] != tok["surface"]:
                parts.append(f"dict:{tok['lemma']}")
            if tok.get("conjugation"):
                parts.append(f"conj:{tok['conjugation']}")
            if tok.get("gloss"):
                parts.append(f"{tok['gloss'][0]}")
            token_lines.append("  " + " | ".join(parts))

        target_block = f"""
TARGET ({role_label}):
{target_message['raw_text']}

PARSED TOKENS (accuracy reference — do NOT list every token on its own section):
{chr(10).join(token_lines)}
"""
        if target_token:
            target_block += f"""
FOCUSED WORD/PHRASE:
#{target_token.get('index')} 「{target_token.get('surface')}」 (reading: {target_token.get('reading') or ''}, dict: {target_token.get('lemma') or ''}, conj: {target_token.get('conjugation') or 'none'})
"""
    elif draft_text:
        target_block = f"""
HELD VOICE DRAFT (not yet sent to partner):
{draft_text}
"""
    else:
        target_block = "\nSCOPE: Full conversation above (running overarching Q&A).\n"

    return f"""You are a terse, accurate Japanese tutor in a side-pane tool.

PARTNER: {persona_desc}

CONVERSATION:
{ctx_block}
{target_block}
HARD RULES (NEVER VIOLATE):
1. LANGUAGE: Write ALL explanations strictly in ENGLISH. Only use Japanese script for the exact Japanese terms/examples being discussed. NEVER use romaji (use hiragana in parentheses for tricky kanji readings).
2. PROPORTIONAL DENSITY: Use as many words as needed to properly and concisely answer the question—no more, no less.
   - A simple typo or single conjugation gets 1–2 sentences.
   - A nuanced phrasing or grammar question gets whatever tight bullets are genuinely needed to make it clear and usable in conversation (matching the tone of the current partner, flagging nuance pitfalls, and briefly explaining non-obvious words/conjugations inline in parentheses).
   - Stop immediately once the question is answered.
3. ZERO FLUFF: NEVER write greetings, praise/validation ("You're very close!", "Great question!"), repeated quotes of the user's prompt, filler transitions, "Summary", or "Quick Check".
4. ACCURACY: Double-check Japanese verb conjugations (e.g. く→いた, ぐ→いだ, す→した, う/つ/る→った, む/ぶ/ぬ→んだ). Never invent fake conjugation rules. Keep any internal thinking brief and direct (just verify accuracy, then answer).

EXAMPLES (scale length to the question like this):
Q: How would I say "I swam yesterday"? 昨日泳ぎた。?
A: Change `泳ぎた` to `泳いだ`: **`昨日泳いだ。`** (`ぐ` verbs take `いだ` in past tense, so `泳ぐ` → `泳いだ`).

Q: How do I say "yes, but I have a confession to make / I'm ashamed to say"?
A: Literal `告白`（こくはく）usually sounds like a **love confession**, so for admitting something embarrassing/guilty, natives usually say:
- **`うん、でも恥ずかしいんだけど…`** — "Yeah, though it's embarrassing…" (`恥ずかしい` = embarrassing; `んだけど` softens what's coming next).
- **`うん、実は白状（はくじょう）すると…`** — "Yeah, honestly / to confess…" (`白状する` = to confess a secret/mistake).
- **`実は打ち明けたいことがあって…`** — "Actually, there's something I want to open up about…" (`打ち明ける` = to confide/open up).
"""


def build_default_tutor_prompt(
    target_message: dict[str, Any] | None,
    target_token: dict[str, Any] | None,
) -> str:
    if target_token and target_message:
        return (
            f"Explain 「{target_token.get('surface')}」 in this message in 2–4 short lines total "
            f"(meaning here, dictionary form + conjugation if verb/adj, nuance, 1 tiny example). No intro, no romaji."
        )
    if target_message and target_message.get("role") == "user":
        return (
            "Check my Japanese message in this exact compact format (no intro, no outro, no romaji):\n\n"
            "**Said:** \"...\"\n"
            "**Meant:** \"...\"\n"
            "**Fix:** `...` — 1-line reason (or say 'Already natural!').\n"
            "- Only list bullets for actual mistakes/tricky grammar (skip obvious words)."
        )
    if target_message:
        return (
            "Translate and break down this message in this exact compact format (no intro, no summary, no romaji):\n\n"
            "**Translation:**\n"
            "\"Natural English translation.\"\n\n"
            "**Breakdown:**\n"
            "- **Japanese clause** — \"English meaning\" (brief inline notes for particles, expressions, and verb dict form + conjugation).\n\n"
            "Keep each bullet to 1–2 lines."
        )
    return ""

