import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import db, llm, voice
from .config import (
    BASE_DIR,
    DEFAULT_MODEL,
    DEFAULT_PARTNER_NAME,
    build_default_tutor_prompt,
)
from .nlp import TOKENIZER_VERSION, get_nlp

STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await db.init_db()
    # Warm up SudachiPy + JMdict expression index on startup
    nlp = await asyncio.to_thread(get_nlp)
    await db.retokenize_if_needed(TOKENIZER_VERSION, nlp.tokenize)
    # Launch bundled VOICEVOX Engine automatically in background if present
    asyncio.create_task(voice.ensure_voicevox_running())
    yield
    voice.stop_voicevox_if_managed()


app = FastAPI(title="Kaiwa (会話)", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class CreateConversationReq(BaseModel):
    title: str = "新しい会話"
    partner_name: str = DEFAULT_PARTNER_NAME
    persona_id: int | None = None
    model: str | None = None


class UpdateConversationReq(BaseModel):
    title: str | None = None
    model: str | None = None
    persona_id: int | None = None


class CreatePersonaReq(BaseModel):
    name: str
    tagline: str = ""
    speech_style: str = ""
    personality: str = ""
    voice_id: int = 13
    voice_speed: float = 1.0


class UpdatePersonaReq(BaseModel):
    name: str | None = None
    tagline: str | None = None
    speech_style: str | None = None
    personality: str | None = None
    voice_id: int | None = None
    voice_speed: float | None = None


class VoicePreviewReq(BaseModel):
    voice_id: int = 13
    voice_speed: float = 1.0
    text: str = "こんにちは！今日も楽しく日本語で話そうね。"


class SendMessageReq(BaseModel):
    content: str
    rewind_from_message_id: int | None = None
    enable_thinking: bool = True


class LookupTelemetryReq(BaseModel):
    lemma: str
    surface: str
    reading: str | None = None
    lookup_type: str  # "furigana" | "meaning"


class TutorAskReq(BaseModel):
    target_message_id: int | None = None
    target_token_index: int | None = None
    question: str = ""
    draft_text: str | None = None
    enable_thinking: bool = True


class VoiceCheckReq(BaseModel):
    text: str


class UpdateWhisperReq(BaseModel):
    preset_id: str


class UpdateProfileReq(BaseModel):
    user_name: str | None = None
    user_bio: str | None = None
    user_level_hint: str | None = None
    adaptive_difficulty: bool | None = None


class AddFactReq(BaseModel):
    category: str = "general"
    fact: str


class UpdateVocabStatusReq(BaseModel):
    lemma: str
    manual_status: str | None = None  # "known" | "learning" | None (auto)


class SeedVocabReq(BaseModel):
    text: str


def _sse(event: str, data: Any) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
async def health():
    try:
        models = await llm.list_ollama_models()
        ollama_ok = True
    except Exception as exc:
        models = []
        ollama_ok = False
        return {
            "ollama_ok": ollama_ok,
            "error": str(exc),
            "models": models,
            "default_model": DEFAULT_MODEL,
        }

    model_names = [m["name"] for m in models]
    recommended = DEFAULT_MODEL if DEFAULT_MODEL in model_names else (model_names[0] if model_names else DEFAULT_MODEL)
    return {
        "ollama_ok": ollama_ok,
        "models": models,
        "default_model": recommended,
    }


@app.get("/api/personas")
async def get_personas():
    return await db.list_personas()


@app.post("/api/personas")
async def create_persona(req: CreatePersonaReq):
    name = req.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Persona name cannot be empty")
    return await db.create_persona(
        name=name,
        tagline=req.tagline.strip(),
        speech_style=req.speech_style.strip(),
        personality=req.personality.strip(),
        voice_id=req.voice_id,
        voice_speed=req.voice_speed,
    )


@app.patch("/api/personas/{persona_id}")
async def update_persona(persona_id: int, req: UpdatePersonaReq):
    updated = await db.update_persona(
        persona_id=persona_id,
        name=req.name.strip() if req.name is not None else None,
        tagline=req.tagline.strip() if req.tagline is not None else None,
        speech_style=req.speech_style.strip() if req.speech_style is not None else None,
        personality=req.personality.strip() if req.personality is not None else None,
        voice_id=req.voice_id,
        voice_speed=req.voice_speed,
    )
    if not updated:
        raise HTTPException(status_code=404, detail="Persona not found")
    return updated


@app.delete("/api/personas/{persona_id}")
async def delete_persona(persona_id: int):
    await db.delete_persona(persona_id)
    return {"ok": True}


@app.get("/api/conversations")
async def get_conversations():
    return await db.list_conversations()


@app.post("/api/conversations")
async def create_conversation(req: CreateConversationReq):
    model = req.model or DEFAULT_MODEL
    if not req.model:
        try:
            models = await llm.list_ollama_models()
            names = [m["name"] for m in models]
            if DEFAULT_MODEL not in names and names:
                model = names[0]
        except Exception:
            pass
    return await db.create_conversation(
        title=req.title,
        partner_name=req.partner_name,
        model=model,
        persona_id=req.persona_id,
    )


@app.get("/api/conversations/{conversation_id}")
async def get_conversation(conversation_id: int):
    conv = await db.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    messages = await db.list_messages(conversation_id)
    return {"conversation": conv, "messages": messages}


@app.patch("/api/conversations/{conversation_id}")
async def update_conversation(conversation_id: int, req: UpdateConversationReq):
    conv = await db.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if req.model is not None:
        await db.update_conversation_model(conversation_id, req.model)
    if req.title is not None:
        await db.update_conversation_title(conversation_id, req.title)
    if req.persona_id is not None:
        persona = await db.get_persona(req.persona_id)
        if not persona:
            raise HTTPException(status_code=404, detail="Persona not found")
        await db.update_conversation_persona(conversation_id, req.persona_id)
    return await db.get_conversation(conversation_id)


@app.delete("/api/conversations/{conversation_id}")
async def delete_conversation(conversation_id: int):
    await db.delete_conversation(conversation_id)
    return {"ok": True}


@app.post("/api/conversations/{conversation_id}/messages")
async def send_message(conversation_id: int, req: SendMessageReq):
    content = req.content.strip()
    if not content:
        raise HTTPException(status_code=400, detail="Message content cannot be empty")

    conv = await db.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    if req.rewind_from_message_id is not None:
        target = await db.get_message(req.rewind_from_message_id)
        if not target or target["conversation_id"] != conversation_id:
            raise HTTPException(status_code=404, detail="Rewind target message not found")
        if target["role"] != "user":
            raise HTTPException(status_code=400, detail="Can only edit and rewind from your own messages")
        await db.delete_messages_from(conversation_id, req.rewind_from_message_id)

    nlp = get_nlp()
    prior_messages = await db.list_messages(conversation_id)

    # Auto-title the conversation from the first user message (or when editing the first message)
    if not prior_messages:
        snippet = content[:24] + ("…" if len(content) > 24 else "")
        await db.update_conversation_title(conversation_id, snippet)

    user_tokens = await asyncio.to_thread(nlp.tokenize, content)
    user_msg = await db.add_message(
        conversation_id=conversation_id,
        role="user",
        raw_text=content,
        tokens=user_tokens,
    )
    await db.record_vocab_exposure(user_tokens, role="user")

    history_for_llm = [
        {"role": m["role"], "content": m["raw_text"]} for m in prior_messages
    ]
    history_for_llm.append({"role": "user", "content": content})

    persona = (
        await db.get_persona(conv["persona_id"])
        if conv.get("persona_id") is not None
        else None
    )
    user_profile = await db.get_user_profile()
    profile_facts = await db.list_profile_facts()
    recent_summaries = await db.list_recent_conversation_summaries(
        exclude_conversation_id=conversation_id, limit=4
    )
    fluency = await db.compute_fluency_snapshot()

    user_turn_count = sum(1 for m in history_for_llm if m["role"] == "user")

    async def event_stream():
        # 1. Immediately send back the tokenized user message
        yield _sse("user_message", user_msg)

        # 2. Stream the Partner LLM's Japanese reply live
        assistant_chunks: list[str] = []
        sent_thinking_signal = False
        try:
            async for kind, delta in llm.stream_partner_reply(
                model=conv["model"],
                partner_name=conv["partner_name"],
                history=history_for_llm,
                persona=persona,
                user_profile=user_profile,
                profile_facts=profile_facts,
                recent_summaries=recent_summaries,
                fluency=fluency,
                enable_thinking=req.enable_thinking,
            ):
                if kind == "thinking":
                    if not sent_thinking_signal:
                        sent_thinking_signal = True
                        yield _sse("responding", {"partner_name": conv["partner_name"]})
                else:
                    assistant_chunks.append(delta)
                    yield _sse("chunk", {"delta": delta})
        except Exception as exc:
            yield _sse("error", {"message": f"Ollama error: {exc}"})
            return

        assistant_text = "".join(assistant_chunks).strip()
        assistant_tokens = await asyncio.to_thread(nlp.tokenize, assistant_text)
        assistant_msg = await db.add_message(
            conversation_id=conversation_id,
            role="assistant",
            raw_text=assistant_text,
            tokens=assistant_tokens,
        )
        await db.record_vocab_exposure(assistant_tokens, role="assistant")

        # 3. Send the finalized tokenized assistant message (word numbers + furigana + JMdict)
        yield _sse("assistant_message", assistant_msg)

        # 3b. Synthesize partner voice via VOICEVOX in parallel / right away so playback starts fast
        try:
            if await voice.is_voicevox_ready():
                speaker_id = persona.get("voice_id", 13) if persona else 13
                speed = persona.get("voice_speed", 1.0) if persona else 1.0
                wav_path = await voice.synthesize_message_audio(
                    message_id=assistant_msg["id"],
                    text=assistant_text,
                    speaker_id=speaker_id,
                    speed_scale=speed,
                )
                await db.update_message_audio_path(assistant_msg["id"], str(wav_path))
                yield _sse(
                    "audio_ready",
                    {"message_id": assistant_msg["id"]},
                )
        except Exception:
            pass

        # 4. Pre-cache natural English translations for both messages over the same stream
        #    so Hold `t` is instantaneous!
        context_before_user = history_for_llm[:-1]
        try:
            user_en = await llm.translate_to_english(
                model=conv["model"],
                japanese_text=content,
                context_messages=context_before_user,
            )
            await db.update_message_translation(user_msg["id"], user_en)
            yield _sse(
                "translation",
                {"message_id": user_msg["id"], "english_translation": user_en},
            )
        except Exception:
            pass

        try:
            asst_en = await llm.translate_to_english(
                model=conv["model"],
                japanese_text=assistant_text,
                context_messages=history_for_llm,
            )
            await db.update_message_translation(assistant_msg["id"], asst_en)
            yield _sse(
                "translation",
                {"message_id": assistant_msg["id"], "english_translation": asst_en},
            )
        except Exception:
            pass

        # 5. Periodically refresh long-term memory in background every 4 user turns
        if user_turn_count > 0 and user_turn_count % 4 == 0:
            asyncio.create_task(_background_extract_memory(conversation_id))

        yield _sse("done", {"ok": True})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/telemetry/lookup")
async def log_lookup(req: LookupTelemetryReq):
    if req.lookup_type not in ("furigana", "meaning"):
        raise HTTPException(status_code=400, detail="Invalid lookup_type")
    await db.record_vocab_lookup(
        lemma=req.lemma,
        surface=req.surface,
        reading=req.reading,
        lookup_type=req.lookup_type,
    )
    return {"ok": True}


@app.get("/api/voice/status")
async def voice_status():
    vv_ok = await voice.is_voicevox_ready()
    speakers = []
    if vv_ok:
        try:
            speakers = await voice.list_voicevox_speakers()
        except Exception:
            vv_ok = False
    active_preset = await db.get_whisper_preset()
    return {
        "voicevox_ok": vv_ok,
        "speakers": speakers,
        "whisper": voice.get_whisper_info(active_preset),
    }


@app.patch("/api/voice/whisper")
async def switch_whisper_preset(req: UpdateWhisperReq):
    try:
        saved = await db.save_whisper_preset(req.preset_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    voice.unload_whisper_model()
    return {"whisper": voice.get_whisper_info(saved)}


@app.post("/api/voice/preview")
async def voice_preview(req: VoicePreviewReq):
    if not await voice.is_voicevox_ready():
        ready = await voice.ensure_voicevox_running()
        if not ready:
            raise HTTPException(status_code=503, detail="VOICEVOX Engine is not running")
    try:
        wav = await voice.synthesize_voicevox_wav(
            text=req.text, speaker_id=req.voice_id, speed_scale=req.voice_speed
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"VOICEVOX error: {exc}")
    return Response(content=wav, media_type="audio/wav")


@app.get("/api/messages/{message_id}/audio")
async def get_message_audio(message_id: int):
    msg = await db.get_message(message_id)
    if not msg:
        raise HTTPException(status_code=404, detail="Message not found")
    if msg["role"] != "assistant":
        raise HTTPException(status_code=400, detail="User messages have no voice playback")

    existing_path = Path(msg["audio_path"]) if msg.get("audio_path") else None
    if existing_path and existing_path.is_file():
        return FileResponse(existing_path, media_type="audio/wav")

    if not await voice.is_voicevox_ready():
        ready = await voice.ensure_voicevox_running()
        if not ready:
            raise HTTPException(status_code=503, detail="VOICEVOX Engine is not running")

    conv = await db.get_conversation(msg["conversation_id"])
    persona = (
        await db.get_persona(conv["persona_id"])
        if conv and conv.get("persona_id") is not None
        else None
    )
    speaker_id = persona.get("voice_id", 13) if persona else 13
    speed = persona.get("voice_speed", 1.0) if persona else 1.0

    try:
        wav_path = await voice.synthesize_message_audio(
            message_id=msg["id"],
            text=msg["raw_text"],
            speaker_id=speaker_id,
            speed_scale=speed,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"VOICEVOX synthesis failed: {exc}")

    await db.update_message_audio_path(msg["id"], str(wav_path))
    return FileResponse(wav_path, media_type="audio/wav")


async def _run_memory_extraction(conversation_id: int) -> dict[str, Any]:
    conv = await db.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    msgs = await db.list_messages(conversation_id)
    if not msgs:
        return {"summary": "", "added_facts": []}
    existing_facts = await db.list_profile_facts()
    extracted = await llm.extract_conversation_memory(
        model=conv["model"],
        partner_name=conv["partner_name"],
        messages=msgs,
        existing_facts=existing_facts,
    )
    if extracted.get("summary"):
        await db.update_conversation_summary(conversation_id, extracted["summary"])
    added = []
    for f in extracted.get("new_facts") or []:
        saved = await db.add_profile_fact(
            category=f["category"],
            fact=f["fact"],
            source_conversation_id=conversation_id,
        )
        added.append(saved)
    return {"summary": extracted.get("summary", ""), "added_facts": added}


async def _background_extract_memory(conversation_id: int) -> None:
    try:
        await _run_memory_extraction(conversation_id)
    except Exception:
        pass


@app.get("/api/profile")
async def get_profile():
    profile = await db.get_user_profile()
    fluency = await db.compute_fluency_snapshot()
    facts = await db.list_profile_facts()
    summaries = await db.list_recent_conversation_summaries(limit=10)
    return {
        "profile": profile,
        "fluency": fluency,
        "facts": facts,
        "summaries": summaries,
    }


@app.patch("/api/profile")
async def patch_profile(req: UpdateProfileReq):
    profile = await db.save_user_profile(
        user_name=req.user_name,
        user_bio=req.user_bio,
        user_level_hint=req.user_level_hint,
        adaptive_difficulty=req.adaptive_difficulty,
    )
    fluency = await db.compute_fluency_snapshot()
    return {"profile": profile, "fluency": fluency}


@app.post("/api/memory/facts")
async def create_fact(req: AddFactReq):
    if not req.fact.strip():
        raise HTTPException(status_code=400, detail="Fact cannot be empty")
    return await db.add_profile_fact(category=req.category, fact=req.fact)


@app.delete("/api/memory/facts/{fact_id}")
async def remove_fact(fact_id: int):
    await db.delete_profile_fact(fact_id)
    return {"ok": True}


@app.post("/api/memory/extract/{conversation_id}")
async def extract_memory_now(conversation_id: int):
    try:
        return await _run_memory_extraction(conversation_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Memory extraction error: {exc}")


@app.get("/api/vocab")
async def get_vocab(status: str = "all", search: str = ""):
    entries = await db.list_vocab_entries(status_filter=status, search=search)
    fluency = await db.compute_fluency_snapshot()
    return {"entries": entries, "fluency": fluency}


@app.patch("/api/vocab")
async def update_vocab_status(req: UpdateVocabStatusReq):
    try:
        await db.set_vocab_manual_status(req.lemma, req.manual_status)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    fluency = await db.compute_fluency_snapshot()
    return {"ok": True, "fluency": fluency}


@app.post("/api/vocab/seed")
async def seed_vocab(req: SeedVocabReq):
    text = req.text.strip()
    if not text:
        raise HTTPException(status_code=400, detail="Provide Japanese words to seed")
    nlp = get_nlp()
    tokens = await asyncio.to_thread(nlp.tokenize, text)
    added = await db.seed_known_words(tokens)
    fluency = await db.compute_fluency_snapshot()
    return {"seeded": added, "fluency": fluency}


@app.post("/api/stt/transcribe")
async def transcribe_speech(
    audio: UploadFile = File(...),
    conversation_id: int | None = Form(None),
):
    data = await audio.read()
    if len(data) < 400:
        return {"text": ""}
    suffix = Path(audio.filename or "recording.webm").suffix or ".webm"
    preset_id = await db.get_whisper_preset()
    context_text = ""
    if conversation_id is not None:
        msgs = await db.list_messages(conversation_id)
        if msgs:
            context_text = msgs[-1].get("raw_text", "")
    try:
        text = await asyncio.to_thread(
            voice.transcribe_audio_sync, data, preset_id, context_text, suffix
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Whisper error: {exc}")
    return {"text": text, "preset": preset_id}


@app.post("/api/conversations/{conversation_id}/voice-check")
async def voice_check(conversation_id: int, req: VoiceCheckReq):
    text = req.text.strip()
    if not text:
        return {
            "makes_sense": False,
            "likely_meant": "",
            "suggested_japanese": "",
            "explanation": "No Japanese speech was captured.",
        }
    conv = await db.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    msgs = await db.list_messages(conversation_id)
    recent_ctx = [{"role": m["role"], "content": m["raw_text"]} for m in msgs[-6:]]
    try:
        return await llm.check_spoken_japanese(
            model=conv["model"],
            partner_name=conv["partner_name"],
            recent_context=recent_ctx,
            spoken_text=text,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Voice check error: {exc}")


@app.get("/api/conversations/{conversation_id}/tutor")
async def get_tutor_thread(
    conversation_id: int,
    target_message_id: int | None = None,
    target_token_index: int | None = None,
):
    conv = await db.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    thread = await db.find_tutor_thread(
        conversation_id=conversation_id,
        target_message_id=target_message_id,
        target_token_index=target_token_index,
    )
    if not thread:
        return {"thread": None, "messages": []}
    messages = await db.list_tutor_messages(thread["id"])
    return {"thread": thread, "messages": messages}


@app.delete("/api/tutor/threads/{thread_id}")
async def delete_tutor_thread(thread_id: int):
    await db.delete_tutor_thread(thread_id)
    return {"ok": True}


@app.post("/api/conversations/{conversation_id}/tutor/ask")
async def ask_tutor(conversation_id: int, req: TutorAskReq):
    conv = await db.get_conversation(conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    all_messages = await db.list_messages(conversation_id)
    target_msg = None
    target_tok = None
    if req.target_message_id is not None:
        target_msg = next(
            (m for m in all_messages if m["id"] == req.target_message_id), None
        )
        if not target_msg:
            raise HTTPException(status_code=404, detail="Target message not found")
        if req.target_token_index is not None:
            target_tok = next(
                (
                    t
                    for t in (target_msg.get("tokens") or [])
                    if t.get("is_word") and t.get("index") == req.target_token_index
                ),
                None,
            )

    # Slice conversation context:
    # - Global scope (no target message): include the full conversation so overarching Q&A has complete context.
    # - Message/Word scope: include surrounding turns around the target message.
    if target_msg:
        target_pos = next(
            (idx for idx, m in enumerate(all_messages) if m["id"] == target_msg["id"]),
            len(all_messages) - 1,
        )
        end_pos = min(len(all_messages), target_pos + 2)
        start_pos = max(0, target_pos - 6)
        ctx_slice = all_messages[start_pos:end_pos]
    else:
        ctx_slice = all_messages

    raw_question = req.question.strip()
    is_default = raw_question == ""
    if is_default and target_msg is None and not req.draft_text:
        raise HTTPException(
            status_code=400,
            detail="Text needed: type a question to ask about the full conversation.",
        )

    conv_context = [{"role": m["role"], "content": m["raw_text"]} for m in ctx_slice]
    persona = (
        await db.get_persona(conv["persona_id"])
        if conv.get("persona_id") is not None
        else None
    )

    thread = await db.get_or_create_tutor_thread(
        conversation_id=conversation_id,
        target_message_id=req.target_message_id,
        target_token_index=req.target_token_index if target_tok else None,
    )
    prior_tutor_msgs = await db.list_tutor_messages(thread["id"])

    llm_user_prompt = (
        build_default_tutor_prompt(target_msg, target_tok)
        if is_default
        else raw_question
    )
    display_user_text = (
        "Full breakdown (default analysis)" if is_default else raw_question
    )

    saved_user_msg = await db.add_tutor_message(
        thread_id=thread["id"], role="user", content=display_user_text
    )

    tutor_history = [
        {"role": m["role"], "content": m["content"]} for m in prior_tutor_msgs
    ]
    tutor_history.append({"role": "user", "content": llm_user_prompt})

    async def event_stream():
        yield _sse("thread", thread)
        yield _sse("user_message", saved_user_msg)

        chunks: list[str] = []
        # High safety ceiling only (fast mode); length is governed by proportional-density prompting
        max_tokens = 1200
        try:
            async for kind, delta in llm.stream_tutor_reply(
                model=conv["model"],
                partner_name=conv["partner_name"],
                persona=persona,
                conversation_context=conv_context,
                target_message=target_msg,
                target_token=target_tok,
                tutor_history=tutor_history,
                draft_text=req.draft_text,
                max_tokens=max_tokens,
                enable_thinking=req.enable_thinking,
            ):
                if kind == "thinking":
                    yield _sse("thinking", {"delta": delta})
                else:
                    chunks.append(delta)
                    yield _sse("chunk", {"delta": delta})
        except Exception as exc:
            yield _sse("error", {"message": f"Tutor error: {exc}"})
            return

        full_reply = "".join(chunks).strip()
        saved_asst_msg = await db.add_tutor_message(
            thread_id=thread["id"], role="assistant", content=full_reply
        )
        yield _sse("assistant_message", saved_asst_msg)
        yield _sse("done", {"ok": True})

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
