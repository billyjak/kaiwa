import asyncio
import ctypes
import gc
import os
import re
import subprocess
import threading
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from .config import (
    AUDIO_DIR,
    BASE_DIR,
    DEFAULT_WHISPER_PRESET,
    VOICEVOX_BASE_URL,
    WHISPER_DEVICE,
    WHISPER_PRESETS,
)

_voicevox_proc: subprocess.Popen | None = None
_whisper_model: Any = None
_whisper_loaded_preset: str | None = None
_whisper_lock = threading.Lock()
_whisper_active_device: str = WHISPER_DEVICE

_BASE_JA_PROMPT = "こんにちは。今日はいい天気ですね！えっ、本当に？そうなんですか、なるほど。"


def _find_voicevox_binary() -> Path | None:
    root = BASE_DIR / "tools" / "voicevox_engine"
    if not root.exists():
        return None
    for candidate in (
        root / "linux-cpu-x64" / "run",
        root / "run",
    ):
        if candidate.is_file():
            return candidate
    for p in root.rglob("run"):
        if p.is_file() and os.access(p, os.X_OK):
            return p
    return None


async def is_voicevox_ready() -> bool:
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            resp = await client.get(f"{VOICEVOX_BASE_URL}/version")
            return resp.status_code == 200
    except Exception:
        return False


async def ensure_voicevox_running() -> bool:
    """Auto-launch the bundled local VOICEVOX Engine binary if not already running."""
    global _voicevox_proc
    if await is_voicevox_ready():
        return True

    binary = _find_voicevox_binary()
    if not binary:
        return False

    if _voicevox_proc is None or _voicevox_proc.poll() is not None:
        log_path = BASE_DIR / "data" / "voicevox.log"
        log_file = open(log_path, "ab")
        _voicevox_proc = subprocess.Popen(
            [str(binary), "--host", "127.0.0.1", "--port", "50021"],
            cwd=str(binary.parent),
            stdout=log_file,
            stderr=log_file,
        )

    # Wait briefly for VOICEVOX HTTP server to come up
    for _ in range(30):
        if await is_voicevox_ready():
            return True
        if _voicevox_proc.poll() is not None:
            return False
        await asyncio.sleep(0.5)
    return False


def stop_voicevox_if_managed() -> None:
    global _voicevox_proc
    if _voicevox_proc is not None and _voicevox_proc.poll() is None:
        _voicevox_proc.terminate()
        try:
            _voicevox_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            _voicevox_proc.kill()
    _voicevox_proc = None


async def list_voicevox_speakers() -> list[dict[str, Any]]:
    async with httpx.AsyncClient(timeout=5.0) as client:
        resp = await client.get(f"{VOICEVOX_BASE_URL}/speakers")
        resp.raise_for_status()
        raw = resp.json()

    speakers: list[dict[str, Any]] = []
    for sp in raw:
        name = sp.get("name", "")
        for st in sp.get("styles", []):
            sid = st.get("id")
            st_name = st.get("name", "")
            if sid is not None:
                speakers.append(
                    {
                        "id": int(sid),
                        "name": name,
                        "style": st_name,
                        "label": f"{name}（{st_name}）",
                    }
                )
    return speakers


_VOICE_STRIP_RE = re.compile(
    r"[*_`~#]|[\U00010000-\U0010ffff]|[\u2600-\u27bf\ufe0f]"
)


async def synthesize_voicevox_wav(
    text: str, speaker_id: int = 13, speed_scale: float = 1.0
) -> bytes:
    clean_text = _VOICE_STRIP_RE.sub("", text).strip()
    if not clean_text:
        raise ValueError("Cannot synthesize empty text")

    timeout = httpx.Timeout(connect=5.0, read=60.0, write=10.0, pool=10.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        q_resp = await client.post(
            f"{VOICEVOX_BASE_URL}/audio_query",
            params={"text": clean_text, "speaker": speaker_id},
        )
        q_resp.raise_for_status()
        query = q_resp.json()
        query["speedScale"] = max(0.5, min(2.0, float(speed_scale)))

        s_resp = await client.post(
            f"{VOICEVOX_BASE_URL}/synthesis",
            params={"speaker": speaker_id},
            json=query,
        )
        s_resp.raise_for_status()
        return s_resp.content


async def synthesize_message_audio(
    message_id: int, text: str, speaker_id: int = 13, speed_scale: float = 1.0
) -> Path:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    out_path = AUDIO_DIR / f"msg_{message_id}.wav"
    wav_bytes = await synthesize_voicevox_wav(
        text=text, speaker_id=speaker_id, speed_scale=speed_scale
    )
    out_path.write_bytes(wav_bytes)
    return out_path


def _preload_cuda12_libs() -> None:
    """Preload pip-bundled libcublas.so.12 so ctranslate2 works on CUDA 13 systems (e.g. Arch)."""
    try:
        import nvidia.cublas  # type: ignore

        for pkg_dir in nvidia.cublas.__path__:
            lib_dir = Path(pkg_dir) / "lib"
            for name in ("libcublasLt.so.12", "libcublas.so.12"):
                candidate = lib_dir / name
                if candidate.is_file():
                    ctypes.CDLL(str(candidate), mode=ctypes.RTLD_GLOBAL)
    except Exception:
        pass


def unload_whisper_model() -> None:
    """Release loaded Whisper weights from VRAM so switching presets stays clean."""
    global _whisper_model, _whisper_loaded_preset
    with _whisper_lock:
        _whisper_model = None
        _whisper_loaded_preset = None
    gc.collect()


def _load_whisper_model(
    preset_id: str = DEFAULT_WHISPER_PRESET, force_cpu: bool = False
):
    global _whisper_model, _whisper_loaded_preset, _whisper_active_device
    if preset_id not in WHISPER_PRESETS:
        preset_id = DEFAULT_WHISPER_PRESET

    if (
        _whisper_model is not None
        and _whisper_loaded_preset == preset_id
        and not force_cpu
    ):
        return _whisper_model

    with _whisper_lock:
        if (
            _whisper_model is not None
            and _whisper_loaded_preset == preset_id
            and not force_cpu
        ):
            return _whisper_model

        # Free previous model weights before loading the newly selected preset
        if _whisper_model is not None:
            _whisper_model = None
            _whisper_loaded_preset = None
            gc.collect()

        from faster_whisper import WhisperModel

        preset = WHISPER_PRESETS[preset_id]
        model_name = preset["model"]
        cuda_compute = preset["compute_type"]

        preferred = "cpu" if force_cpu else WHISPER_DEVICE
        if preferred in ("auto", "cuda"):
            try:
                _preload_cuda12_libs()
                _whisper_model = WhisperModel(
                    model_name, device="cuda", compute_type=cuda_compute
                )
                _whisper_loaded_preset = preset_id
                _whisper_active_device = "cuda"
                return _whisper_model
            except Exception:
                pass

        _whisper_model = WhisperModel(
            model_name, device="cpu", compute_type="int8"
        )
        _whisper_loaded_preset = preset_id
        _whisper_active_device = "cpu"
        return _whisper_model


def get_whisper_info(active_preset: str = DEFAULT_WHISPER_PRESET) -> dict[str, Any]:
    preset = WHISPER_PRESETS.get(active_preset, WHISPER_PRESETS[DEFAULT_WHISPER_PRESET])
    return {
        "preset": preset["id"],
        "model": preset["model"],
        "compute_type": preset["compute_type"],
        "device": _whisper_active_device,
        "loaded": _whisper_model is not None and _whisper_loaded_preset == preset["id"],
        "presets": list(WHISPER_PRESETS.values()),
    }


def _decode_audio_to_16k_float32(audio_bytes: bytes) -> np.ndarray:
    """Decode any browser audio format (webm/ogg/wav) to 16kHz mono float32 via ffmpeg."""
    proc = subprocess.run(
        [
            "ffmpeg",
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-i",
            "pipe:0",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "f32le",
            "pipe:1",
        ],
        input=audio_bytes,
        capture_output=True,
        check=True,
    )
    return np.frombuffer(proc.stdout, dtype=np.float32)


def _build_initial_prompt(context_text: str = "") -> str:
    ctx = context_text.strip()
    if ctx:
        # Keep well inside Whisper's 224-token prompt limit while giving natural punctuation + topic vocab
        snippet = ctx[-120:] if len(ctx) > 120 else ctx
        return f"{_BASE_JA_PROMPT} {snippet}"
    return _BASE_JA_PROMPT


def transcribe_audio_sync(
    audio_bytes: bytes,
    preset_id: str = DEFAULT_WHISPER_PRESET,
    context_text: str = "",
    suffix: str = ".webm",
) -> str:
    if not audio_bytes:
        return ""
    audio_np = _decode_audio_to_16k_float32(audio_bytes)
    if audio_np.size < 1600:  # < 0.1s
        return ""

    initial_prompt = _build_initial_prompt(context_text)
    vad_params = {"min_silence_duration_ms": 500, "speech_pad_ms": 400}

    model = _load_whisper_model(preset_id=preset_id)
    try:
        segments, _info = model.transcribe(
            audio_np,
            language="ja",
            initial_prompt=initial_prompt,
            vad_filter=True,
            vad_parameters=vad_params,
            beam_size=5,
            condition_on_previous_text=False,
        )
        return "".join(seg.text for seg in segments).strip()
    except RuntimeError:
        if _whisper_active_device != "cpu":
            model = _load_whisper_model(preset_id=preset_id, force_cpu=True)
            segments, _info = model.transcribe(
                audio_np,
                language="ja",
                initial_prompt=initial_prompt,
                vad_filter=True,
                vad_parameters=vad_params,
                beam_size=5,
                condition_on_previous_text=False,
            )
            return "".join(seg.text for seg in segments).strip()
        raise
