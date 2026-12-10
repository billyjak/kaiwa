# 会話 · Kaiwa (Phase 1)

Local, keyboard-driven Japanese immersion app powered by Ollama, SudachiPy, and JMdict.

## Quick Start

Launch as a standalone desktop app (starts backend + VOICEVOX automatically, opens Chromium app window, and shuts everything down when closed):

```bash
kaiwa
```

Or launch **Kaiwa (会話)** from your desktop app launcher (`~/.local/share/applications/kaiwa.desktop`).

For development with live backend reload:
```bash
cd /home/williamg/Projects/kaiwa
uv run uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

## Keyboard Controls (Normal Mode)

| Key | Action |
| :--- | :--- |
| `i` | Enter **Insert mode** to type a Japanese message (`Ctrl+Enter` sends, plain `Enter` is safe for Mozc/newlines, `Esc` exits) |
| `k` | Select bottom-most message (if none selected) / move up |
| `j` | Select top-most message (if none selected) / move down |
| `gg` / `G` | Jump to top-most / bottom-most message |
| `Ctrl+u` / `Ctrl+d` | Scroll half-page up / down (`PageUp`, `PageDown`, mouse wheel also work) |
| `0`–`9` | Highlight the Nth word/phrase in the selected message (persists across `j`/`k`) |
| `Backspace` | Delete last digit from word number (`12` → `1` → none) |
| `Esc` | Exit message selection back to **Global** scope |
| Hold `f` | Peek **furigana** on current scope (Global / Message / Word) |
| Hold `t` | Peek **English translation** (Global / Message) or **dictionary meaning** (Word) |
| `a` | Toggle **Analysis Mode (Shadow Tutor)** for current selection (`Enter` on empty box = full breakdown, or type a question first) |
| `e` | **Edit & rewind** from the highlighted user message (`Enter` resends & branches, `Esc` cancels) |
| Hold `Space` | **Push-to-talk** Japanese voice input (`faster-whisper`) → LLM sense-check → auto-sends if clear, or opens Analysis with corrections if unclear |
| `s` | **Play / stop / switch** VOICEVOX speech playback on highlighted partner message |
