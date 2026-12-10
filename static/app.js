(() => {
  "use strict";

  const state = {
    conversations: [],
    personas: [],
    currentConv: null,
    messages: [],
    models: [],
    defaultModel: "qwen2.5:14b",

    // Character modal state
    personaModalOpen: false,
    editingPersonaId: null, // null = creating new

    // Phase 4: Profile, Memory & Vocab modal state
    profileModalOpen: false,
    activeProfileTab: "fluency", // "fluency" | "memory" | "vocab"
    vocabFilter: "all",
    vocabSearch: "",

    // Analysis Mode (Shadow Tutor) state
    tutorOpen: false,
    tutorInputFocused: false,
    tutorThreadId: null,
    tutorTargetMsgId: null,
    tutorTargetTokIdx: null,
    tutorDraftText: null,
    tutorMessages: [],
    tutorStreaming: false,
    tutorStreamingRaw: "",
    tutorThinkingRaw: "",
    tutorEnableThinking: true,
    tutorAbortController: null,

    // Vim navigation state
    mode: "NORMAL", // "NORMAL" | "INSERT"
    selectedMsgIdx: null, // null = Global scope, number = index in state.messages
    wordBuffer: "", // Persistent typed word number (e.g. "12")
    pendingGAt: 0, // Timestamp for 'gg'

    // Edit & rewind state
    rewindFromMsgId: null,
    rewindFromMsgIdx: null,

    // Phase 3: Voice I/O state
    voiceSpeakers: [],
    voicevoxOk: false,
    whisperPresets: [],
    activeWhisperPreset: "large-v3",
    autoPlayVoice: true,
    playingMsgId: null,
    loadingAudioMsgId: null,
    currentAudio: null,
    currentAudioUrl: null,
    playRequestSeq: 0,
    previewAudio: null,

    // Push-to-talk (hold Space)
    isRecording: false,
    recordingCancelled: false,
    isTranscribing: false,
    isCheckingVoice: false,
    voiceAbortController: null,
    recordingStartedAt: 0,
    mediaRecorder: null,
    mediaStream: null,
    recordedChunks: [],

    // Scoped hold-to-peek state
    holdingF: false,
    holdingT: false,
    peekTimer: null,

    // Streaming state
    isStreaming: false,
    streamingRawText: "",
    chatEnableThinking: true,
  };

  // DOM elements
  const el = {
    convSelect: document.getElementById("conversation-select"),
    newChatBtn: document.getElementById("new-chat-btn"),
    deleteChatBtn: document.getElementById("delete-chat-btn"),
    personaSelect: document.getElementById("persona-select"),
    editPersonasBtn: document.getElementById("edit-personas-btn"),
    openProfileBtn: document.getElementById("open-profile-btn"),
    modelSelect: document.getElementById("model-select"),
    chatThinkBtn: document.getElementById("chat-think-btn"),
    autoPlayBtn: document.getElementById("autoplay-btn"),
    ollamaStatus: document.getElementById("ollama-status"),

    personaModal: document.getElementById("persona-modal"),
    personaModalClose: document.getElementById("persona-modal-close"),
    personaNewBtn: document.getElementById("persona-new-btn"),
    personaList: document.getElementById("persona-list"),
    personaForm: document.getElementById("persona-form"),
    pfName: document.getElementById("pf-name"),
    pfTagline: document.getElementById("pf-tagline"),
    pfStyle: document.getElementById("pf-style"),
    pfVoice: document.getElementById("pf-voice"),
    pfSpeed: document.getElementById("pf-speed"),
    pfSpeedVal: document.getElementById("pf-speed-val"),
    pfTestVoiceBtn: document.getElementById("pf-test-voice-btn"),
    pfPersonality: document.getElementById("pf-personality"),
    pfDeleteBtn: document.getElementById("pf-delete-btn"),
    pfSaveChatBtn: document.getElementById("pf-save-chat-btn"),

    viewport: document.getElementById("messages-viewport"),
    list: document.getElementById("messages-list"),
    emptyState: document.getElementById("empty-state"),
    emptyPartnerName: document.getElementById("empty-partner-name"),

    wordPeekCard: document.getElementById("word-peek-card"),
    peekSurface: document.getElementById("peek-surface"),
    peekReading: document.getElementById("peek-reading"),
    peekPos: document.getElementById("peek-pos"),
    peekConj: document.getElementById("peek-conj"),
    peekLemma: document.getElementById("peek-lemma"),
    peekGlossList: document.getElementById("peek-gloss-list"),

    toast: document.getElementById("toast"),
    modeBadge: document.getElementById("mode-badge"),
    scopeBadge: document.getElementById("scope-badge"),
    numberBox: document.getElementById("number-box"),
    numberValue: document.getElementById("number-value"),

    input: document.getElementById("chat-input"),
    sendBtn: document.getElementById("send-btn"),
    rewindBanner: document.getElementById("rewind-banner"),
    rewindBannerText: document.getElementById("rewind-banner-text"),
    rewindCancelBtn: document.getElementById("rewind-cancel-btn"),

    tutorPane: document.getElementById("tutor-pane"),
    tutorThinkBtn: document.getElementById("tutor-think-btn"),
    tutorClearBtn: document.getElementById("tutor-clear-btn"),
    tutorCloseBtn: document.getElementById("tutor-close-btn"),
    tutorTargetLabel: document.getElementById("tutor-target-label"),
    tutorTargetText: document.getElementById("tutor-target-text"),
    tutorMessages: document.getElementById("tutor-messages"),
    tutorInput: document.getElementById("tutor-input"),
    tutorSendBtn: document.getElementById("tutor-send-btn"),

    // Phase 4: Profile, Memory & Vocab modal elements
    profileModal: document.getElementById("profile-modal"),
    profileModalClose: document.getElementById("profile-modal-close"),
    flLevel: document.getElementById("fl-level"),
    flSub: document.getElementById("fl-sub"),
    flActive: document.getElementById("fl-active"),
    flPassive: document.getElementById("fl-passive"),
    flLearning: document.getElementById("fl-learning"),
    flPeekRate: document.getElementById("fl-peek-rate"),
    flFrictionWrap: document.getElementById("fl-friction-wrap"),
    flFrictionChips: document.getElementById("fl-friction-chips"),
    userProfileForm: document.getElementById("user-profile-form"),
    upName: document.getElementById("up-name"),
    upLevel: document.getElementById("up-level"),
    upWhisper: document.getElementById("up-whisper"),
    upBio: document.getElementById("up-bio"),
    upAdaptive: document.getElementById("up-adaptive"),
    memExtractBtn: document.getElementById("mem-extract-btn"),
    memAddForm: document.getElementById("mem-add-form"),
    memCat: document.getElementById("mem-cat"),
    memInput: document.getElementById("mem-input"),
    memFactsList: document.getElementById("mem-facts-list"),
    memSummariesList: document.getElementById("mem-summaries-list"),
    vocabSearch: document.getElementById("vocab-search"),
    vocabSeedForm: document.getElementById("vocab-seed-form"),
    vocabSeedInput: document.getElementById("vocab-seed-input"),
    vocabTbody: document.getElementById("vocab-tbody"),
  };

  let toastTimeout = null;
  let lastCompositionEndAt = 0;

  window.addEventListener("compositionend", () => {
    lastCompositionEndAt = Date.now();
  });

  function isImeCommitEvent(e) {
    return (
      e.isComposing ||
      e.keyCode === 229 ||
      Date.now() - lastCompositionEndAt < 150
    );
  }

  function showToast(text, durationMs = 2400) {
    el.toast.textContent = text;
    el.toast.classList.remove("hidden");
    clearTimeout(toastTimeout);
    toastTimeout = setTimeout(() => {
      el.toast.classList.add("hidden");
    }, durationMs);
  }

  // ---------- Helpers ----------

  function getSelectedMessage() {
    if (state.selectedMsgIdx === null) return null;
    return state.messages[state.selectedMsgIdx] || null;
  }

  function getActiveWordToken() {
    const msg = getSelectedMessage();
    if (!msg || !state.wordBuffer) return null;
    const targetNum = parseInt(state.wordBuffer, 10);
    if (!Number.isFinite(targetNum) || targetNum <= 0) return null;
    return (msg.tokens || []).find((t) => t.is_word && t.index === targetNum) || null;
  }

  function getCurrentScope() {
    if (state.selectedMsgIdx === null) return "GLOBAL";
    if (getActiveWordToken() !== null) return "WORD";
    return "MESSAGE";
  }

  // ---------- API ----------

  async function fetchJson(url, opts = {}) {
    const resp = await fetch(url, opts);
    if (!resp.ok) {
      const text = await resp.text();
      throw new Error(text || `HTTP ${resp.status}`);
    }
    return resp.json();
  }

  async function initHealth() {
    try {
      const data = await fetchJson("/api/health");
      state.models = data.models || [];
      state.defaultModel = data.default_model || state.defaultModel;
      el.ollamaStatus.classList.toggle("ok", !!data.ollama_ok);
      el.ollamaStatus.classList.toggle("err", !data.ollama_ok);
      el.ollamaStatus.title = data.ollama_ok
        ? `Ollama connected (${state.models.length} models)`
        : `Ollama unreachable: ${data.error || "check service"}`;
      renderModelSelect();
    } catch (err) {
      el.ollamaStatus.classList.add("err");
      el.ollamaStatus.title = `Backend error: ${err.message}`;
    }
  }

  async function loadVoiceStatus() {
    try {
      const data = await fetchJson("/api/voice/status");
      state.voicevoxOk = !!data.voicevox_ok;
      state.voiceSpeakers = data.speakers || [];
      if (data.whisper) {
        state.whisperPresets = data.whisper.presets || [];
        state.activeWhisperPreset = data.whisper.preset || state.activeWhisperPreset;
      }
      renderVoiceSelect();
      renderWhisperSelect();
    } catch {
      state.voicevoxOk = false;
    }
  }

  function renderWhisperSelect() {
    if (!el.upWhisper) return;
    el.upWhisper.innerHTML = "";
    for (const p of state.whisperPresets) {
      const opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = p.label;
      if (p.id === state.activeWhisperPreset) opt.selected = true;
      el.upWhisper.appendChild(opt);
    }
  }

  function renderVoiceSelect(selectedId = null) {
    const currentVal =
      selectedId !== null
        ? String(selectedId)
        : el.pfVoice.value || "13";
    el.pfVoice.innerHTML = "";
    if (!state.voiceSpeakers.length) {
      const opt = document.createElement("option");
      opt.value = currentVal;
      opt.textContent = `VOICEVOX Speaker #${currentVal} (engine starting…)`;
      el.pfVoice.appendChild(opt);
      return;
    }
    for (const sp of state.voiceSpeakers) {
      const opt = document.createElement("option");
      opt.value = String(sp.id);
      opt.textContent = sp.label;
      if (String(sp.id) === currentVal) opt.selected = true;
      el.pfVoice.appendChild(opt);
    }
  }

  async function loadPersonas() {
    state.personas = await fetchJson("/api/personas");
    renderPersonaSelect();
    if (state.personaModalOpen) {
      renderPersonaList();
    }
  }

  async function loadConversations(selectId = null) {
    state.conversations = await fetchJson("/api/conversations");
    if (state.conversations.length === 0) {
      const firstPersonaId = state.personas[0]?.id ?? null;
      const created = await fetchJson("/api/conversations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          model: state.defaultModel,
          persona_id: firstPersonaId,
        }),
      });
      state.conversations = [created];
    }

    const targetId =
      selectId ??
      (state.currentConv ? state.currentConv.id : state.conversations[0].id);

    await openConversation(targetId);
  }

  async function openConversation(convId) {
    stopAudioPlayback();
    cancelRewindEdit(false);
    closeTutorPane();
    const data = await fetchJson(`/api/conversations/${convId}`);
    state.currentConv = data.conversation;
    state.messages = data.messages || [];
    state.selectedMsgIdx = null;
    state.wordBuffer = "";
    releasePeeks();

    renderConversationSelect();
    renderPersonaSelect();
    renderModelSelect();
    renderMessages();
    updateStatusBar();
    scrollToBottom();
  }

  async function createNewConversation(overridePersonaId = null) {
    const selectedModel = el.modelSelect.value || state.defaultModel;
    const selectedPersonaId =
      overridePersonaId ??
      (el.personaSelect.value ? parseInt(el.personaSelect.value, 10) : null);
    const created = await fetchJson("/api/conversations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        model: selectedModel,
        persona_id: selectedPersonaId,
      }),
    });
    await loadConversations(created.id);
    showToast(`Started new chat with ${created.partner_name}`);
  }

  async function deleteCurrentConversation() {
    if (!state.currentConv) return;
    await fetchJson(`/api/conversations/${state.currentConv.id}`, {
      method: "DELETE",
    });
    state.currentConv = null;
    await loadConversations();
    showToast("Conversation deleted");
  }

  function logLookupTelemetry(token, lookupType) {
    if (!token || !token.is_word) return;
    fetch("/api/telemetry/lookup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        lemma: token.lemma || token.surface,
        surface: token.surface,
        reading: token.reading || null,
        lookup_type: lookupType,
      }),
    }).catch(() => {});
  }

  async function sendMessage() {
    const content = el.input.value.trim();
    if (!content || state.isStreaming || !state.currentConv) return;

    const rewindId = state.rewindFromMsgId;
    const rewindIdx = state.rewindFromMsgIdx;
    state.rewindFromMsgId = null;
    state.rewindFromMsgIdx = null;
    el.rewindBanner.classList.add("hidden");
    el.sendBtn.textContent = "Send";

    el.input.value = "";
    autoResizeInput();
    exitInsertMode();

    if (rewindId !== null && rewindIdx !== null) {
      closeTutorPane();
      state.messages = state.messages.slice(0, rewindIdx);
      state.selectedMsgIdx = null;
      state.wordBuffer = "";
      renderMessages();
    }

    state.isStreaming = true;
    state.streamingRawText = "";
    el.sendBtn.disabled = true;

    try {
      const payload = {
        content,
        enable_thinking: state.chatEnableThinking,
      };
      if (rewindId !== null) {
        payload.rewind_from_message_id = rewindId;
      }
      const resp = await fetch(
        `/api/conversations/${state.currentConv.id}/messages`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        }
      );

      if (!resp.ok || !resp.body) {
        throw new Error(`HTTP ${resp.status}`);
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        let sepIdx;
        while ((sepIdx = buffer.indexOf("\n\n")) !== -1) {
          const rawEvent = buffer.slice(0, sepIdx);
          buffer = buffer.slice(sepIdx + 2);
          handleSseBlock(rawEvent);
        }
      }
    } catch (err) {
      showToast(`Error: ${err.message}`, 4000);
    } finally {
      state.isStreaming = false;
      state.streamingRawText = "";
      el.sendBtn.disabled = false;
      removeStreamingBubble();
      // Refresh sidebar titles in case conversation was auto-titled
      fetchJson("/api/conversations")
        .then((convs) => {
          state.conversations = convs;
          renderConversationSelect();
        })
        .catch(() => {});
    }
  }

  function handleSseBlock(block) {
    let eventName = "message";
    const dataLines = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (!dataLines.length) return;

    let payload;
    try {
      payload = JSON.parse(dataLines.join("\n"));
    } catch {
      return;
    }

    if (eventName === "user_message") {
      state.messages.push(payload);
      renderMessages();
      createStreamingBubble();
      scrollToBottom();
    } else if (eventName === "chunk") {
      state.streamingRawText += payload.delta || "";
      updateStreamingBubble(state.streamingRawText);
      scrollToBottom();
    } else if (eventName === "assistant_message") {
      removeStreamingBubble();
      state.messages.push(payload);
      renderMessages();
      applySelectionAndPeeks();
      scrollToBottom();
    } else if (eventName === "audio_ready") {
      const target = state.messages.find((m) => m.id === payload.message_id);
      if (target) {
        target.audio_ready = true;
        if (state.autoPlayVoice) {
          playMessageAudio(target.id);
        }
      }
    } else if (eventName === "translation") {
      const target = state.messages.find((m) => m.id === payload.message_id);
      if (target) {
        target.english_translation = payload.english_translation;
        const msgEl = el.list.querySelector(`[data-msg-id="${target.id}"]`);
        if (msgEl) {
          const enEl = msgEl.querySelector(".message-en");
          const badgeEl = msgEl.querySelector(".translation-badge");
          if (enEl) enEl.textContent = target.english_translation;
          if (badgeEl) {
            badgeEl.textContent = "EN ready";
            badgeEl.classList.add("ready");
          }
        }
      }
    } else if (eventName === "error") {
      showToast(payload.message || "LLM error", 4000);
    }
  }

  // ---------- Rendering ----------

  function renderConversationSelect() {
    el.convSelect.innerHTML = "";
    for (const c of state.conversations) {
      const opt = document.createElement("option");
      opt.value = String(c.id);
      opt.textContent = `${c.title} (${c.partner_name})`;
      if (state.currentConv && c.id === state.currentConv.id) {
        opt.selected = true;
      }
      el.convSelect.appendChild(opt);
    }
    if (state.currentConv) {
      el.emptyPartnerName.textContent = state.currentConv.partner_name;
    }
  }

  function renderPersonaSelect() {
    el.personaSelect.innerHTML = "";
    const activeId = state.currentConv?.persona_id ?? null;
    for (const p of state.personas) {
      const opt = document.createElement("option");
      opt.value = String(p.id);
      opt.textContent = p.tagline ? `${p.name} — ${p.tagline}` : p.name;
      if (p.id === activeId) opt.selected = true;
      el.personaSelect.appendChild(opt);
    }
  }

  function renderPersonaList() {
    el.personaList.innerHTML = "";
    for (const p of state.personas) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className =
        "persona-item" + (p.id === state.editingPersonaId ? " active" : "");
      btn.innerHTML = `<div class="persona-item-name"></div><div class="persona-item-tag"></div>`;
      btn.querySelector(".persona-item-name").textContent = p.name;
      btn.querySelector(".persona-item-tag").textContent =
        p.tagline || p.speech_style || "Custom character";
      btn.addEventListener("click", () => populatePersonaForm(p));
      el.personaList.appendChild(btn);
    }
  }

  function populatePersonaForm(persona) {
    if (persona) {
      state.editingPersonaId = persona.id;
      el.pfName.value = persona.name || "";
      el.pfTagline.value = persona.tagline || "";
      el.pfStyle.value = persona.speech_style || "";
      el.pfPersonality.value = persona.personality || "";
      const vid = persona.voice_id ?? 13;
      const spd = persona.voice_speed ?? 1.0;
      renderVoiceSelect(vid);
      el.pfVoice.value = String(vid);
      el.pfSpeed.value = String(spd);
      el.pfSpeedVal.textContent = `${Number(spd).toFixed(2)}x`;
      el.pfDeleteBtn.disabled = state.personas.length <= 1;
    } else {
      state.editingPersonaId = null;
      el.pfName.value = "";
      el.pfTagline.value = "";
      el.pfStyle.value = "";
      el.pfPersonality.value = "";
      renderVoiceSelect(13);
      el.pfVoice.value = "13";
      el.pfSpeed.value = "1.0";
      el.pfSpeedVal.textContent = "1.00x";
      el.pfDeleteBtn.disabled = true;
    }
    renderPersonaList();
  }

  function openPersonaModal() {
    releasePeeks();
    if (state.mode === "INSERT") exitInsertMode();
    state.personaModalOpen = true;
    el.personaModal.classList.remove("hidden");
    if (!state.voiceSpeakers.length) {
      loadVoiceStatus();
    }
    const activePersona =
      state.personas.find((p) => p.id === state.currentConv?.persona_id) ||
      state.personas[0] ||
      null;
    populatePersonaForm(activePersona);
    el.pfName.focus();
  }

  function closePersonaModal() {
    state.personaModalOpen = false;
    el.personaModal.classList.add("hidden");
    if (document.activeElement instanceof HTMLElement) {
      document.activeElement.blur();
    }
    updateStatusBar();
  }

  // ---------- Phase 4: Profile, Long-Term Memory & Known-Word Dictionary ----------

  function switchProfileTab(tabName) {
    state.activeProfileTab = tabName;
    document.querySelectorAll(".tab-btn").forEach((b) => {
      b.classList.toggle("active", b.dataset.tab === tabName);
    });
    document.querySelectorAll(".tab-panel").forEach((p) => {
      p.classList.toggle("hidden", p.id !== `tab-${tabName}`);
    });
    if (tabName === "vocab") {
      loadVocabTable();
    }
  }

  async function openProfileModal(initialTab = "fluency") {
    releasePeeks();
    if (state.mode === "INSERT") exitInsertMode();
    state.profileModalOpen = true;
    el.profileModal.classList.remove("hidden");
    switchProfileTab(initialTab);
    if (!state.whisperPresets.length) {
      loadVoiceStatus();
    } else {
      renderWhisperSelect();
    }
    await loadProfileAndMemory();
  }

  function closeProfileModal() {
    state.profileModalOpen = false;
    el.profileModal.classList.add("hidden");
    if (document.activeElement instanceof HTMLElement) {
      document.activeElement.blur();
    }
    updateStatusBar();
  }

  function renderFluencyCard(fluency) {
    if (!fluency) return;
    el.flLevel.textContent = fluency.estimated_level || "Beginner";
    const src = fluency.level_source === "manual" ? "Manual level" : "Auto-estimated";
    el.flSub.textContent = `${src} · ${fluency.total_user_messages} messages sent · avg ${fluency.avg_words_per_message} words/msg`;
    el.flActive.textContent = String(fluency.active_count ?? 0);
    el.flPassive.textContent = String(fluency.passive_count ?? 0);
    el.flLearning.textContent = String(fluency.learning_count ?? 0);
    el.flPeekRate.textContent = `${fluency.peek_rate_pct ?? 0}%`;

    const friction = fluency.recent_friction_words || [];
    el.flFrictionChips.innerHTML = "";
    if (friction.length) {
      for (const w of friction) {
        const chip = document.createElement("span");
        chip.className = "friction-chip";
        chip.textContent = w.reading && w.reading !== w.surface
          ? `${w.surface} (${w.reading})`
          : w.surface;
        el.flFrictionChips.appendChild(chip);
      }
      el.flFrictionWrap.classList.remove("hidden");
    } else {
      el.flFrictionWrap.classList.add("hidden");
    }
  }

  function renderMemoryLists(facts, summaries) {
    el.memFactsList.innerHTML = "";
    if (!facts || !facts.length) {
      const p = document.createElement("div");
      p.className = "tutor-empty";
      p.textContent =
        "No facts stored yet. Chat a bit and click 'Extract Memory from Current Chat', or add one above.";
      el.memFactsList.appendChild(p);
    } else {
      for (const f of facts) {
        const item = document.createElement("div");
        item.className = "fact-item";
        const left = document.createElement("div");
        const cat = document.createElement("span");
        cat.className = "fact-cat";
        cat.textContent = f.category || "general";
        left.appendChild(cat);
        left.appendChild(document.createTextNode(f.fact));

        const del = document.createElement("button");
        del.type = "button";
        del.className = "fact-del";
        del.textContent = "×";
        del.title = "Forget this fact";
        del.addEventListener("click", async () => {
          await fetchJson(`/api/memory/facts/${f.id}`, { method: "DELETE" });
          await loadProfileAndMemory();
        });

        item.appendChild(left);
        item.appendChild(del);
        el.memFactsList.appendChild(item);
      }
    }

    el.memSummariesList.innerHTML = "";
    if (!summaries || !summaries.length) {
      const p = document.createElement("div");
      p.className = "tutor-empty";
      p.textContent = "No conversation summaries saved yet.";
      el.memSummariesList.appendChild(p);
    } else {
      for (const s of summaries) {
        const item = document.createElement("div");
        item.className = "summary-item";
        const meta = document.createElement("div");
        meta.className = "summary-meta";
        meta.textContent = `${s.partner_name} · ${s.title}`;
        const body = document.createElement("div");
        body.textContent = s.summary;
        item.appendChild(meta);
        item.appendChild(body);
        el.memSummariesList.appendChild(item);
      }
    }
  }

  async function loadProfileAndMemory() {
    try {
      const data = await fetchJson("/api/profile");
      const p = data.profile || {};
      el.upName.value = p.user_name || "";
      el.upBio.value = p.user_bio || "";
      el.upLevel.value = p.user_level_hint || "auto";
      el.upAdaptive.checked = p.adaptive_difficulty !== false;
      renderFluencyCard(data.fluency);
      renderMemoryLists(data.facts, data.summaries);
    } catch (err) {
      showToast(`Profile error: ${err.message}`, 3500);
    }
  }

  async function loadVocabTable() {
    try {
      const params = new URLSearchParams({
        status: state.vocabFilter,
        search: state.vocabSearch,
      });
      const data = await fetchJson(`/api/vocab?${params.toString()}`);
      renderFluencyCard(data.fluency);
      el.vocabTbody.innerHTML = "";
      const entries = data.entries || [];
      if (!entries.length) {
        const tr = document.createElement("tr");
        tr.innerHTML = `<td colspan="6" style="text-align:center;color:var(--text-muted);padding:20px;">No tracked words match this filter yet.</td>`;
        el.vocabTbody.appendChild(tr);
        return;
      }
      for (const e of entries) {
        const tr = document.createElement("tr");
        const peeks = (e.furigana_lookups || 0) + (e.meaning_lookups || 0);
        const statusLabel = e.manual_status
          ? `${e.manual_status} (manual)`
          : e.status;

        tr.innerHTML = `<td><strong></strong></td><td></td><td></td><td></td><td></td><td></td>`;
        const tds = tr.querySelectorAll("td");
        tds[0].querySelector("strong").textContent = e.surface_example || e.lemma;
        tds[1].textContent = e.reading || "";
        tds[2].textContent = String(e.times_produced || 0);
        tds[3].textContent = String(e.times_encountered || 0);
        tds[4].textContent = String(peeks);

        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = `vocab-status-btn st-${e.status}`;
        btn.textContent = statusLabel;
        btn.title = "Click to cycle: Auto -> Known -> Learning";
        btn.addEventListener("click", async () => {
          const next =
            e.manual_status === null
              ? "known"
              : e.manual_status === "known"
              ? "learning"
              : null;
          await fetchJson("/api/vocab", {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ lemma: e.lemma, manual_status: next }),
          });
          await loadVocabTable();
        });
        tds[5].appendChild(btn);
        el.vocabTbody.appendChild(tr);
      }
    } catch (err) {
      showToast(`Vocab error: ${err.message}`, 3500);
    }
  }

  async function savePersonaFromForm(startNewChat = false) {
    const payload = {
      name: el.pfName.value.trim(),
      tagline: el.pfTagline.value.trim(),
      speech_style: el.pfStyle.value.trim(),
      personality: el.pfPersonality.value.trim(),
      voice_id: parseInt(el.pfVoice.value, 10) || 13,
      voice_speed: parseFloat(el.pfSpeed.value) || 1.0,
    };
    if (!payload.name) {
      showToast("Character name is required");
      el.pfName.focus();
      return;
    }

    let saved;
    if (state.editingPersonaId === null) {
      saved = await fetchJson("/api/personas", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      showToast(`Created character: ${saved.name}`);
    } else {
      saved = await fetchJson(`/api/personas/${state.editingPersonaId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      showToast(`Saved character: ${saved.name}`);
    }

    await loadPersonas();
    populatePersonaForm(saved);

    if (startNewChat) {
      closePersonaModal();
      await createNewConversation(saved.id);
    } else if (state.currentConv && state.currentConv.persona_id === saved.id) {
      state.currentConv.partner_name = saved.name;
      renderConversationSelect();
      renderMessages();
    }
  }

  function renderModelSelect() {
    el.modelSelect.innerHTML = "";
    const activeModel = state.currentConv?.model || state.defaultModel;
    const names = new Set(state.models.map((m) => m.name));
    if (activeModel && !names.has(activeModel)) {
      const opt = document.createElement("option");
      opt.value = activeModel;
      opt.textContent = activeModel;
      opt.selected = true;
      el.modelSelect.appendChild(opt);
    }
    for (const m of state.models) {
      const opt = document.createElement("option");
      opt.value = m.name;
      opt.textContent = `${m.name} (${m.size_gb} GB)`;
      if (m.name === activeModel) opt.selected = true;
      el.modelSelect.appendChild(opt);
    }
  }

  function buildTokenElement(tok) {
    const span = document.createElement("span");
    span.className = "token";
    if (tok.is_word) {
      span.classList.add("word");
      if (tok.is_phrase) span.classList.add("phrase");
      span.dataset.wordIndex = String(tok.index);
    }

    const segments = tok.segments || [{ text: tok.surface, ruby: null }];
    for (const seg of segments) {
      if (seg.ruby) {
        const ruby = document.createElement("ruby");
        ruby.appendChild(document.createTextNode(seg.text));
        const rt = document.createElement("rt");
        rt.textContent = seg.ruby;
        ruby.appendChild(rt);
        span.appendChild(ruby);
      } else {
        span.appendChild(document.createTextNode(seg.text));
      }
    }

    if (tok.is_word && tok.index != null) {
      const badge = document.createElement("span");
      badge.className = "word-idx";
      badge.textContent = String(tok.index);
      span.appendChild(badge);
    }

    return span;
  }

  function buildMessageElement(msg, idx) {
    const card = document.createElement("article");
    card.className = `message role-${msg.role}`;
    card.dataset.msgIdx = String(idx);
    card.dataset.msgId = String(msg.id);

    const meta = document.createElement("div");
    meta.className = "message-meta";

    const speaker = document.createElement("span");
    speaker.className = "speaker-name";
    speaker.textContent =
      msg.role === "user"
        ? "あなた (You)"
        : state.currentConv?.partner_name || "ハル";

    const metaRight = document.createElement("div");
    metaRight.className = "message-meta-right";

    const audioBadge = document.createElement("span");
    audioBadge.className = "audio-badge";
    audioBadge.textContent = "🔊 playing";

    const badge = document.createElement("span");
    badge.className =
      "translation-badge" + (msg.english_translation ? " ready" : "");
    badge.textContent = msg.english_translation ? "EN ready" : "EN translating…";

    metaRight.appendChild(audioBadge);
    metaRight.appendChild(badge);
    meta.appendChild(speaker);
    meta.appendChild(metaRight);
    card.appendChild(meta);

    const jp = document.createElement("div");
    jp.className = "message-jp";
    for (const tok of msg.tokens || []) {
      jp.appendChild(buildTokenElement(tok));
    }
    card.appendChild(jp);

    const en = document.createElement("div");
    en.className = "message-en";
    en.textContent = msg.english_translation || "Translating…";
    card.appendChild(en);

    // Optional click support: clicking a message selects it without fighting keyboard nav
    card.addEventListener("click", () => {
      if (state.mode === "INSERT") exitInsertMode();
      state.selectedMsgIdx = idx;
      applySelectionAndPeeks(false);
    });

    return card;
  }

  function renderMessages() {
    el.list.innerHTML = "";
    const hasMessages = state.messages.length > 0;
    el.emptyState.classList.toggle("hidden", hasMessages);
    state.messages.forEach((msg, idx) => {
      el.list.appendChild(buildMessageElement(msg, idx));
    });
    applySelectionAndPeeks(false);
  }

  function createStreamingBubble() {
    removeStreamingBubble();
    const card = document.createElement("article");
    card.id = "streaming-bubble";
    card.className = "message role-assistant";

    const partnerName = state.currentConv?.partner_name || "ハル";
    const meta = document.createElement("div");
    meta.className = "message-meta";
    const speaker = document.createElement("span");
    speaker.className = "speaker-name";
    speaker.textContent = partnerName;
    meta.appendChild(speaker);
    card.appendChild(meta);

    const jp = document.createElement("div");
    jp.className = "message-jp responding-placeholder";
    jp.textContent = `${partnerName} is responding…`;
    card.appendChild(jp);

    el.list.appendChild(card);
  }

  function updateStreamingBubble(text) {
    const bubble = document.getElementById("streaming-bubble");
    if (!bubble) return;
    const jp = bubble.querySelector(".message-jp");
    if (jp) {
      jp.classList.remove("responding-placeholder");
      jp.classList.add("streaming-cursor");
      jp.textContent = text;
    }
  }

  function removeStreamingBubble() {
    const bubble = document.getElementById("streaming-bubble");
    if (bubble) bubble.remove();
  }

  function scrollToBottom() {
    el.viewport.scrollTop = el.viewport.scrollHeight;
  }

  function scrollSelectedMessageIntoView() {
    if (state.selectedMsgIdx === null) return;
    const msgEl = el.list.querySelector(
      `[data-msg-idx="${state.selectedMsgIdx}"]`
    );
    if (msgEl) {
      msgEl.scrollIntoView({ block: "nearest", behavior: "auto" });
    }
  }

  // ---------- Selection & Scoped Hold-to-Peek ----------

  function applySelectionAndPeeks(shouldScroll = true) {
    // 1. Update message & word selection highlights
    const cards = el.list.querySelectorAll(".message[data-msg-idx]");
    const targetWordNum = state.wordBuffer ? parseInt(state.wordBuffer, 10) : null;

    cards.forEach((card) => {
      const idx = parseInt(card.dataset.msgIdx, 10);
      const isSelected = idx === state.selectedMsgIdx;
      card.classList.toggle("selected", isSelected);
      card.classList.toggle(
        "will-rewind",
        state.rewindFromMsgIdx !== null && idx >= state.rewindFromMsgIdx
      );

      // Clear prior peek/word classes
      card.classList.remove("furi-message", "showing-en");
      card.querySelectorAll(".token.word-selected, .token.furi-word").forEach((t) => {
        t.classList.remove("word-selected", "furi-word");
      });

      if (isSelected && targetWordNum && Number.isFinite(targetWordNum)) {
        const wordEl = card.querySelector(
          `.token.word[data-word-index="${targetWordNum}"]`
        );
        if (wordEl) {
          wordEl.classList.add("word-selected");
        }
      }
    });

    // 2. Apply Hold 'f' (Furigana) according to current scope
    const scope = getCurrentScope();
    el.list.classList.toggle("furi-global", state.holdingF && scope === "GLOBAL");

    if (state.holdingF && state.selectedMsgIdx !== null) {
      const selCard = el.list.querySelector(
        `.message[data-msg-idx="${state.selectedMsgIdx}"]`
      );
      if (selCard) {
        if (scope === "WORD") {
          const wordEl = selCard.querySelector(".token.word-selected");
          if (wordEl) wordEl.classList.add("furi-word");
        } else {
          selCard.classList.add("furi-message");
        }
      }
    }

    // 3. Apply Hold 't' (Translate / Word Meaning) according to current scope
    if (state.holdingT) {
      if (scope === "GLOBAL") {
        cards.forEach((c) => c.classList.add("showing-en"));
        el.wordPeekCard.classList.add("hidden");
      } else if (scope === "MESSAGE") {
        const selCard = el.list.querySelector(
          `.message[data-msg-idx="${state.selectedMsgIdx}"]`
        );
        if (selCard) selCard.classList.add("showing-en");
        el.wordPeekCard.classList.add("hidden");
      } else if (scope === "WORD") {
        const tok = getActiveWordToken();
        if (tok) {
          showWordPeekCard(tok);
        } else {
          el.wordPeekCard.classList.add("hidden");
        }
      }
    } else {
      el.wordPeekCard.classList.add("hidden");
    }

    if (shouldScroll) {
      scrollSelectedMessageIntoView();
    }
    updateStatusBar();
  }

  function showWordPeekCard(tok) {
    el.peekSurface.textContent = tok.surface;
    el.peekReading.textContent =
      tok.reading && tok.reading !== tok.surface ? tok.reading : "";
    el.peekPos.textContent = tok.pos || (tok.is_phrase ? "expression" : "");
    el.peekPos.classList.toggle("hidden", !el.peekPos.textContent);

    el.peekConj.textContent = tok.conjugation || "";
    el.peekConj.classList.toggle("hidden", !el.peekConj.textContent);

    if (tok.lemma && tok.lemma !== tok.surface) {
      el.peekLemma.textContent = `dict: ${tok.lemma}`;
      el.peekLemma.classList.remove("hidden");
    } else {
      el.peekLemma.classList.add("hidden");
    }

    el.peekGlossList.innerHTML = "";
    const glosses = tok.gloss && tok.gloss.length ? tok.gloss : ["(No dictionary entry found)"];
    for (const g of glosses) {
      const li = document.createElement("li");
      li.textContent = g;
      el.peekGlossList.appendChild(li);
    }
    el.wordPeekCard.classList.remove("hidden");
  }

  function releasePeeks() {
    clearTimeout(state.peekTimer);
    state.peekTimer = null;
    if (state.holdingF || state.holdingT) {
      state.holdingF = false;
      state.holdingT = false;
      applySelectionAndPeeks(false);
    }
  }

  function updateStatusBar() {
    // Mode badge
    el.modeBadge.classList.remove(
      "mode-normal",
      "mode-insert",
      "mode-peek",
      "mode-analysis",
      "mode-rec"
    );
    if (state.isRecording) {
      el.modeBadge.textContent = "● REC · SPEAK JAPANESE (Esc / ⌫ cancel)";
      el.modeBadge.classList.add("mode-rec");
    } else if (state.isTranscribing) {
      el.modeBadge.textContent = "TRANSCRIBING… (Esc cancel)";
      el.modeBadge.classList.add("mode-peek");
    } else if (state.isCheckingVoice) {
      el.modeBadge.textContent = "CHECKING JAPANESE… (Esc cancel)";
      el.modeBadge.classList.add("mode-analysis");
    } else if (state.tutorOpen) {
      el.modeBadge.textContent = state.tutorInputFocused
        ? "ANALYSIS · INPUT"
        : "ANALYSIS · SCROLL";
      el.modeBadge.classList.add("mode-analysis");
    } else if (state.mode === "INSERT") {
      if (state.rewindFromMsgId !== null) {
        el.modeBadge.textContent = "EDIT · REWIND";
        el.modeBadge.classList.add("mode-peek");
      } else {
        el.modeBadge.textContent = "INSERT";
        el.modeBadge.classList.add("mode-insert");
      }
    } else if (state.holdingF) {
      el.modeBadge.textContent = "PEEK · FURIGANA";
      el.modeBadge.classList.add("mode-peek");
    } else if (state.holdingT) {
      el.modeBadge.textContent = "PEEK · ENGLISH";
      el.modeBadge.classList.add("mode-peek");
    } else {
      el.modeBadge.textContent = "NORMAL";
      el.modeBadge.classList.add("mode-normal");
    }

    // Scope badge & persistent Vim number box
    if (state.selectedMsgIdx === null) {
      el.scopeBadge.textContent = "GLOBAL";
      el.numberBox.classList.add("hidden");
    } else {
      const total = state.messages.length;
      const msgNum = state.selectedMsgIdx + 1;
      const activeTok = getActiveWordToken();
      if (state.wordBuffer && activeTok) {
        el.scopeBadge.textContent = `MSG ${msgNum}/${total} · WORD ${activeTok.index}`;
      } else if (state.wordBuffer) {
        el.scopeBadge.textContent = `MSG ${msgNum}/${total} · (#${state.wordBuffer} out of range)`;
      } else {
        el.scopeBadge.textContent = `MSG ${msgNum}/${total}`;
      }
      el.numberValue.textContent = state.wordBuffer;
      el.numberBox.classList.remove("hidden");
    }
  }

  // ---------- Mode Switching ----------

  function enterInsertMode() {
    releasePeeks();
    state.mode = "INSERT";
    el.input.focus();
    updateStatusBar();
  }

  function exitInsertMode() {
    state.mode = "NORMAL";
    el.input.blur();
    updateStatusBar();
  }

  function startRewindEdit() {
    if (state.isStreaming) return;
    const msg = getSelectedMessage();
    if (!msg || msg.role !== "user") {
      showToast("Select one of your own messages to edit & rewind");
      return;
    }
    releasePeeks();
    state.rewindFromMsgId = msg.id;
    state.rewindFromMsgIdx = state.selectedMsgIdx;
    const removedCount = state.messages.length - state.selectedMsgIdx;
    el.rewindBannerText.textContent = `Rewinding to Msg ${state.selectedMsgIdx + 1} (replaces ${removedCount} msg${removedCount === 1 ? "" : "s"}) — Ctrl+Enter to resend`;
    el.rewindBanner.classList.remove("hidden");
    el.sendBtn.textContent = "Resend";
    el.input.value = msg.raw_text;
    autoResizeInput();
    state.mode = "INSERT";
    el.input.focus();
    el.input.setSelectionRange(el.input.value.length, el.input.value.length);
    applySelectionAndPeeks(false);
  }

  function cancelRewindEdit(clearInput = true) {
    if (state.rewindFromMsgId === null) return;
    state.rewindFromMsgId = null;
    state.rewindFromMsgIdx = null;
    el.rewindBanner.classList.add("hidden");
    el.sendBtn.textContent = "Send";
    if (clearInput) {
      el.input.value = "";
      autoResizeInput();
    }
    applySelectionAndPeeks(false);
  }

  // ---------- Phase 3: VOICEVOX Playback ('s') & Whisper Push-to-Talk ('Space') ----------

  function updateAudioMessageBadges() {
    el.list.querySelectorAll(".message[data-msg-id]").forEach((card) => {
      const mid = parseInt(card.dataset.msgId, 10);
      const isPlaying = state.playingMsgId === mid;
      const isLoading = state.loadingAudioMsgId === mid;
      card.classList.toggle("playing-audio", isPlaying);
      card.classList.toggle("loading-audio", isLoading);
      const badge = card.querySelector(".audio-badge");
      if (badge) {
        badge.textContent = isLoading ? "🔊 synthesizing…" : "🔊 playing";
      }
    });
  }

  function stopAudioPlayback() {
    state.playRequestSeq += 1;
    if (state.currentAudio) {
      state.currentAudio.pause();
      state.currentAudio.currentTime = 0;
      state.currentAudio = null;
    }
    if (state.previewAudio) {
      state.previewAudio.pause();
      state.previewAudio.currentTime = 0;
      state.previewAudio = null;
    }
    if (state.currentAudioUrl) {
      URL.revokeObjectURL(state.currentAudioUrl);
      state.currentAudioUrl = null;
    }
    state.playingMsgId = null;
    state.loadingAudioMsgId = null;
    updateAudioMessageBadges();
  }

  async function playMessageAudio(messageId) {
    stopAudioPlayback();
    const reqSeq = state.playRequestSeq;
    state.loadingAudioMsgId = messageId;
    updateAudioMessageBadges();

    try {
      const resp = await fetch(`/api/messages/${messageId}/audio`);
      if (!resp.ok) {
        const errText = await resp.text();
        throw new Error(errText || `HTTP ${resp.status}`);
      }
      const blob = await resp.blob();
      if (reqSeq !== state.playRequestSeq) return; // Cancelled or switched to another msg

      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      state.currentAudio = audio;
      state.currentAudioUrl = url;
      state.loadingAudioMsgId = null;
      state.playingMsgId = messageId;
      updateAudioMessageBadges();

      audio.addEventListener("ended", () => {
        if (state.currentAudio === audio) {
          stopAudioPlayback();
        }
      });
      audio.addEventListener("error", () => {
        if (state.currentAudio === audio) {
          stopAudioPlayback();
        }
      });

      await audio.play();
    } catch (err) {
      if (reqSeq === state.playRequestSeq) {
        state.loadingAudioMsgId = null;
        state.playingMsgId = null;
        updateAudioMessageBadges();
        showToast(`Voice playback error: ${err.message}`, 3500);
      }
    }
  }

  function handleSpeakKey() {
    const sel = getSelectedMessage();
    const isActive =
      state.playingMsgId !== null ||
      state.loadingAudioMsgId !== null ||
      state.currentAudio !== null ||
      state.previewAudio !== null;

    // If nothing is selected or a user message is selected, 's' always stops any active playback
    if (!sel || sel.role !== "assistant") {
      if (isActive) {
        stopAudioPlayback();
      }
      return;
    }
    // Pressing 's' on the currently playing/loading message stops it
    if (state.playingMsgId === sel.id || state.loadingAudioMsgId === sel.id) {
      stopAudioPlayback();
      return;
    }
    // Otherwise stop any other playing message and immediately start this one
    playMessageAudio(sel.id);
  }

  async function previewSelectedVoice() {
    if (state.previewAudio) {
      state.previewAudio.pause();
      state.previewAudio = null;
    }
    const voiceId = parseInt(el.pfVoice.value, 10) || 13;
    const speed = parseFloat(el.pfSpeed.value) || 1.0;
    const name = el.pfName.value.trim() || "ハル";
    el.pfTestVoiceBtn.disabled = true;
    el.pfTestVoiceBtn.textContent = "…";
    try {
      const resp = await fetch("/api/voice/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          voice_id: voiceId,
          voice_speed: speed,
          text: `こんにちは！${name}だよ。今日も日本語で話そうね。`,
        }),
      });
      if (!resp.ok) throw new Error(await resp.text());
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      state.previewAudio = audio;
      audio.addEventListener("ended", () => URL.revokeObjectURL(url));
      await audio.play();
    } catch (err) {
      showToast(`Voice preview error: ${err.message}`, 3500);
    } finally {
      el.pfTestVoiceBtn.disabled = false;
      el.pfTestVoiceBtn.textContent = "▶ Test";
    }
  }

  function cleanupMicStream() {
    if (state.mediaStream) {
      state.mediaStream.getTracks().forEach((t) => t.stop());
      state.mediaStream = null;
    }
    state.mediaRecorder = null;
  }

  async function startPushToTalk() {
    if (
      state.isRecording ||
      state.isTranscribing ||
      state.isCheckingVoice ||
      state.isStreaming
    )
      return;
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      showToast("Microphone API unavailable in this browser");
      return;
    }

    stopAudioPlayback();
    releasePeeks();
    state.isRecording = true;
    state.recordingCancelled = false;
    state.recordingStartedAt = Date.now();
    state.recordedChunks = [];
    updateStatusBar();

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: false,
          autoGainControl: true,
        },
      });
      if (!state.isRecording) {
        // User already released Space before mic permission resolved
        stream.getTracks().forEach((t) => t.stop());
        return;
      }
      state.mediaStream = stream;
      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : MediaRecorder.isTypeSupported("audio/ogg;codecs=opus")
        ? "audio/ogg;codecs=opus"
        : "";
      const recorder = mimeType
        ? new MediaRecorder(stream, { mimeType })
        : new MediaRecorder(stream);

      recorder.ondataavailable = (ev) => {
        if (ev.data && ev.data.size > 0) {
          state.recordedChunks.push(ev.data);
        }
      };

      recorder.onstop = async () => {
        const wasCancelled = state.recordingCancelled;
        state.recordingCancelled = false;
        const elapsed = Date.now() - state.recordingStartedAt;
        const chunks = state.recordedChunks;
        state.recordedChunks = [];
        cleanupMicStream();

        if (wasCancelled || elapsed < 220 || !chunks.length) {
          updateStatusBar();
          return;
        }

        const blobType = recorder.mimeType || "audio/webm";
        const ext = blobType.includes("ogg") ? ".ogg" : ".webm";
        const blob = new Blob(chunks, { type: blobType });
        await transcribeAndFillComposer(blob, ext);
      };

      state.mediaRecorder = recorder;
      recorder.start();
    } catch (err) {
      state.isRecording = false;
      cleanupMicStream();
      updateStatusBar();
      showToast(`Mic error: ${err.message}`, 3500);
    }
  }

  function stopPushToTalk() {
    if (!state.isRecording) return;
    state.isRecording = false;
    updateStatusBar();
    if (state.mediaRecorder && state.mediaRecorder.state !== "inactive") {
      state.mediaRecorder.stop();
    } else {
      cleanupMicStream();
    }
  }

  function cancelPushToTalk() {
    if (!state.isRecording) return;
    state.recordingCancelled = true;
    state.isRecording = false;
    state.recordedChunks = [];
    if (state.mediaRecorder && state.mediaRecorder.state !== "inactive") {
      state.mediaRecorder.stop();
    } else {
      cleanupMicStream();
    }
    updateStatusBar();
    showToast("Voice recording cancelled — try again anytime", 1800);
  }

  function cancelInFlightVoice() {
    if (state.voiceAbortController) {
      state.voiceAbortController.abort();
      state.voiceAbortController = null;
    }
    state.isTranscribing = false;
    state.isCheckingVoice = false;
    updateStatusBar();
    showToast("Voice send cancelled", 1800);
  }

  function openVoiceCheckInTutor(spokenText, check) {
    releasePeeks();
    if (state.mode === "INSERT") exitInsertMode();

    state.tutorOpen = true;
    state.tutorTargetMsgId = null;
    state.tutorTargetTokIdx = null;
    state.tutorThreadId = null;
    state.tutorDraftText = spokenText;

    const mdLines = [];
    if (check.likely_meant) {
      mdLines.push(`**Likely meant:** ${check.likely_meant}`);
    }
    if (check.suggested_japanese && check.suggested_japanese !== spokenText) {
      mdLines.push(`**Suggested Japanese:** \`${check.suggested_japanese}\``);
    }
    if (check.explanation) {
      mdLines.push("");
      mdLines.push(check.explanation);
    }
    if (!mdLines.length) {
      mdLines.push(
        "The transcribed Japanese didn't quite make sense in context. Try rephrasing or holding Space to speak again."
      );
    }

    state.tutorMessages = [
      {
        role: "assistant",
        content: mdLines.join("\n"),
        voiceCheck: {
          original: spokenText,
          suggested: check.suggested_japanese || "",
        },
      },
    ];

    el.tutorTargetLabel.textContent = "VOICE CHECK · Held before sending";
    el.tutorTargetText.textContent = spokenText;
    el.tutorPane.classList.remove("hidden");
    el.tutorInput.value = "";
    renderTutorMessages();
    updateTutorPlaceholder();
    blurTutorInput();
    updateStatusBar();
  }

  async function transcribeAndFillComposer(blob, ext) {
    const controller = new AbortController();
    state.voiceAbortController = controller;
    state.isTranscribing = true;
    updateStatusBar();
    let text = "";
    try {
      const form = new FormData();
      form.append("audio", blob, `speech${ext}`);
      if (state.currentConv) {
        form.append("conversation_id", String(state.currentConv.id));
      }
      const resp = await fetch("/api/stt/transcribe", {
        method: "POST",
        body: form,
        signal: controller.signal,
      });
      if (!resp.ok) throw new Error(await resp.text());
      const data = await resp.json();
      text = (data.text || "").trim();
      if (!text) {
        showToast("No Japanese speech detected — try holding Space while speaking");
        return;
      }
    } catch (err) {
      if (err.name === "AbortError") return;
      showToast(`Transcription error: ${err.message}`, 4000);
      return;
    } finally {
      state.isTranscribing = false;
      updateStatusBar();
    }

    if (controller.signal.aborted || !state.currentConv) return;

    // Pre-send LLM sense-check before sending spoken Japanese to the partner
    state.isCheckingVoice = true;
    updateStatusBar();
    try {
      const check = await fetchJson(
        `/api/conversations/${state.currentConv.id}/voice-check`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text }),
          signal: controller.signal,
        }
      );

      if (controller.signal.aborted) return;

      if (check.makes_sense) {
        // Looks good — auto-send straight into the conversation (with clean punctuation)!
        const finalText = (check.punctuated_japanese || text).trim() || text;
        closeTutorPane();
        el.input.value = finalText;
        autoResizeInput();
        state.isCheckingVoice = false;
        state.voiceAbortController = null;
        updateStatusBar();
        await sendMessage();
      } else {
        // Too many errors / unclear — hold in composer & open Analysis pane with corrections
        el.input.value = text;
        autoResizeInput();
        openVoiceCheckInTutor(text, check);
        showToast("Voice message held — see suggested fix in Analysis", 3200);
      }
    } catch (err) {
      if (err.name === "AbortError") return;
      // Fallback: place transcript in composer so user can review/send manually
      el.input.value = text;
      autoResizeInput();
      enterInsertMode();
      showToast(`Voice check failed (${err.message}) — review in box`, 4000);
    } finally {
      if (state.voiceAbortController === controller) {
        state.voiceAbortController = null;
      }
      state.isCheckingVoice = false;
      updateStatusBar();
    }
  }

  function autoResizeInput() {
    el.input.style.height = "auto";
    el.input.style.height = `${Math.min(el.input.scrollHeight, 140)}px`;
  }

  // ---------- Phase 2: Shadow Tutor / Analysis Mode ----------

  function escapeHtml(str) {
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderSimpleMarkdown(md) {
    const escaped = escapeHtml(md || "");
    const lines = escaped.split("\n");
    const out = [];
    let inUl = false;
    let inOl = false;

    const closeLists = () => {
      if (inUl) {
        out.push("</ul>");
        inUl = false;
      }
      if (inOl) {
        out.push("</ol>");
        inOl = false;
      }
    };

    const inlineFormat = (text) =>
      text
        .replace(/`([^`]+)`/g, "<code>$1</code>")
        .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
        .replace(/\*([^*]+)\*/g, "<em>$1</em>");

    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line) {
        closeLists();
        continue;
      }
      const hMatch = line.match(/^(#{1,4})\s+(.+)$/);
      if (hMatch) {
        closeLists();
        const level = hMatch[1].length;
        out.push(`<h${level}>${inlineFormat(hMatch[2])}</h${level}>`);
        continue;
      }
      const ulMatch = line.match(/^[-*•]\s+(.+)$/);
      if (ulMatch) {
        if (inOl) {
          out.push("</ol>");
          inOl = false;
        }
        if (!inUl) {
          out.push("<ul>");
          inUl = true;
        }
        out.push(`<li>${inlineFormat(ulMatch[1])}</li>`);
        continue;
      }
      const olMatch = line.match(/^\d+\.\s+(.+)$/);
      if (olMatch) {
        if (inUl) {
          out.push("</ul>");
          inUl = false;
        }
        if (!inOl) {
          out.push("<ol>");
          inOl = true;
        }
        out.push(`<li>${inlineFormat(olMatch[1])}</li>`);
        continue;
      }
      closeLists();
      out.push(`<p>${inlineFormat(line)}</p>`);
    }
    closeLists();
    return out.join("");
  }

  function renderTutorMessages() {
    el.tutorMessages.innerHTML = "";
    if (!state.tutorMessages.length && !state.tutorStreaming) {
      const empty = document.createElement("div");
      empty.className = "tutor-empty";
      const hasMsg = state.tutorTargetMsgId !== null;
      const hasTok = state.tutorTargetTokIdx !== null;
      if (!hasMsg) {
        empty.innerHTML = `<strong>Running Conversation Analysis</strong><br/>Ask any overarching question about this entire conversation below.<br/><em>(Text required — pressing Enter empty won't dump the whole chat.)</em>`;
      } else {
        const targetDesc = hasTok
          ? "this word/phrase in context"
          : "this message";
        empty.innerHTML = `Press <kbd>Enter</kbd> for a compact breakdown of <strong>${targetDesc}</strong>, or type a specific question below first.`;
      }
      el.tutorMessages.appendChild(empty);
      return;
    }

    for (const msg of state.tutorMessages) {
      const box = document.createElement("div");
      box.className = `tutor-msg role-${msg.role}`;
      const body = document.createElement("div");
      body.className = "tutor-msg-body";
      if (msg.role === "assistant") {
        body.innerHTML = renderSimpleMarkdown(msg.content);
      } else {
        body.textContent = msg.content;
      }
      box.appendChild(body);

      if (msg.voiceCheck) {
        const actions = document.createElement("div");
        actions.className = "voice-check-actions";

        if (
          msg.voiceCheck.suggested &&
          msg.voiceCheck.suggested !== msg.voiceCheck.original
        ) {
          const useBtn = document.createElement("button");
          useBtn.type = "button";
          useBtn.className = "btn-accent-outline";
          useBtn.textContent = "Use Suggested Fix";
          useBtn.addEventListener("click", () => {
            el.input.value = msg.voiceCheck.suggested;
            autoResizeInput();
            closeTutorPane();
            enterInsertMode();
            el.input.setSelectionRange(el.input.value.length, el.input.value.length);
          });
          actions.appendChild(useBtn);
        }

        const sendOrigBtn = document.createElement("button");
        sendOrigBtn.type = "button";
        sendOrigBtn.className = "btn-subtle";
        sendOrigBtn.textContent = "Send Original Anyway";
        sendOrigBtn.addEventListener("click", () => {
          el.input.value = msg.voiceCheck.original;
          closeTutorPane();
          sendMessage();
        });
        actions.appendChild(sendOrigBtn);

        box.appendChild(actions);
      }

      el.tutorMessages.appendChild(box);
    }

    if (state.tutorStreaming) {
      const box = document.createElement("div");
      box.id = "tutor-streaming-box";
      box.className = "tutor-msg role-assistant";

      if (state.tutorThinkingRaw || (state.tutorEnableThinking && !state.tutorStreamingRaw)) {
        const details = document.createElement("details");
        details.className = "tutor-thinking-box";
        const summary = document.createElement("summary");
        summary.textContent = state.tutorStreamingRaw
          ? "🧠 Thought process (click to inspect)"
          : "🧠 Thinking…";
        const content = document.createElement("div");
        content.className = "tutor-thinking-content";
        content.textContent = state.tutorThinkingRaw || "Reasoning through Japanese grammar…";
        details.appendChild(summary);
        details.appendChild(content);
        box.appendChild(details);
      }

      const body = document.createElement("div");
      body.className = "tutor-msg-body" + (state.tutorStreamingRaw ? " streaming-cursor" : "");
      body.innerHTML = state.tutorStreamingRaw
        ? renderSimpleMarkdown(state.tutorStreamingRaw)
        : "";
      box.appendChild(body);
      el.tutorMessages.appendChild(box);
    }

    el.tutorMessages.scrollTop = el.tutorMessages.scrollHeight;
  }

  function updateTutorPlaceholder() {
    if (state.tutorTargetMsgId === null) {
      el.tutorInput.placeholder =
        "Text needed — ask a question about the full conversation…";
      el.tutorSendBtn.textContent = "Ask";
    } else if (state.tutorMessages.length === 0) {
      el.tutorInput.placeholder =
        "Ask a question… or press Enter for a compact breakdown";
      el.tutorSendBtn.textContent = "Analyze";
    } else {
      el.tutorInput.placeholder = "Ask a follow-up question… (Esc to close)";
      el.tutorSendBtn.textContent = "Ask";
    }
  }

  async function openTutorPane() {
    if (!state.currentConv) return;
    releasePeeks();
    if (state.mode === "INSERT") exitInsertMode();

    const selMsg = getSelectedMessage();
    const selTok = getActiveWordToken();

    state.tutorOpen = true;
    state.tutorTargetMsgId = selMsg ? selMsg.id : null;
    state.tutorTargetTokIdx = selTok ? selTok.index : null;
    state.tutorThreadId = null;
    state.tutorDraftText = null;
    state.tutorMessages = [];

    if (selTok && selMsg) {
      const who =
        selMsg.role === "user"
          ? "Your message"
          : state.currentConv.partner_name;
      el.tutorTargetLabel.textContent = `WORD #${selTok.index} 「${selTok.surface}」 · ${who}`;
      el.tutorTargetText.textContent = selMsg.raw_text;
    } else if (selMsg) {
      const who =
        selMsg.role === "user"
          ? "YOUR MESSAGE (Correction + Breakdown)"
          : `${state.currentConv.partner_name.toUpperCase()}'S MESSAGE (Full Breakdown)`;
      el.tutorTargetLabel.textContent = `${who} · MSG ${state.selectedMsgIdx + 1}/${state.messages.length}`;
      el.tutorTargetText.textContent = selMsg.raw_text;
    } else {
      el.tutorTargetLabel.textContent = `RUNNING CONVERSATION TUTOR · Full Chat (${state.messages.length} msgs)`;
      el.tutorTargetText.textContent =
        "Has full conversation context. Type a question below (e.g. recurring mistakes, tone shifts, or general grammar).";
    }

    el.tutorPane.classList.remove("hidden");
    el.tutorInput.value = "";
    renderTutorMessages();
    updateTutorPlaceholder();
    focusTutorInput();

    // Load prior Tutor conversation for this exact message/word if one exists
    try {
      const params = new URLSearchParams();
      if (state.tutorTargetMsgId !== null) {
        params.set("target_message_id", String(state.tutorTargetMsgId));
      }
      if (state.tutorTargetTokIdx !== null) {
        params.set("target_token_index", String(state.tutorTargetTokIdx));
      }
      const data = await fetchJson(
        `/api/conversations/${state.currentConv.id}/tutor?${params.toString()}`
      );
      if (state.tutorOpen) {
        state.tutorThreadId = data.thread ? data.thread.id : null;
        state.tutorMessages = data.messages || [];
        renderTutorMessages();
        updateTutorPlaceholder();
      }
    } catch {
      // Non-fatal
    }
  }

  function stopTutorStream() {
    if (!state.tutorStreaming) return;
    if (state.tutorAbortController) {
      state.tutorAbortController.abort();
      state.tutorAbortController = null;
    }
    const partial = state.tutorStreamingRaw.trim();
    state.tutorStreaming = false;
    state.tutorStreamingRaw = "";
    state.tutorThinkingRaw = "";
    if (partial) {
      state.tutorMessages.push({
        role: "assistant",
        content: `${partial} *(stopped)*`,
      });
    }
    el.tutorSendBtn.classList.remove("btn-stop");
    el.tutorSendBtn.disabled = false;
    renderTutorMessages();
    updateTutorPlaceholder();
  }

  function closeTutorPane() {
    if (!state.tutorOpen) return;
    stopTutorStream();
    state.tutorOpen = false;
    state.tutorInputFocused = false;
    state.tutorDraftText = null;
    el.tutorPane.classList.add("hidden");
    el.tutorInput.blur();
    updateStatusBar();
  }

  function focusTutorInput() {
    state.tutorInputFocused = true;
    el.tutorInput.focus();
    updateStatusBar();
  }

  function blurTutorInput() {
    state.tutorInputFocused = false;
    el.tutorInput.blur();
    updateStatusBar();
  }

  async function submitTutorQuestion() {
    if (state.tutorStreaming) {
      stopTutorStream();
      return;
    }
    if (!state.currentConv) return;
    const question = el.tutorInput.value.trim();

    // Global running conversation tutor always requires a question
    if (!question && state.tutorTargetMsgId === null) {
      showToast("Text needed — type a question about the conversation");
      return;
    }

    // Avoid accidental empty double-Enter when a breakdown is already loaded
    if (!question && state.tutorMessages.length > 0) {
      showToast("Type a follow-up question, or click Clear to re-run breakdown");
      return;
    }

    const controller = new AbortController();
    state.tutorAbortController = controller;
    el.tutorInput.value = "";
    state.tutorStreaming = true;
    state.tutorStreamingRaw = "";
    state.tutorThinkingRaw = "";
    el.tutorSendBtn.disabled = false;
    el.tutorSendBtn.textContent = "Stop";
    el.tutorSendBtn.classList.add("btn-stop");

    try {
      const resp = await fetch(
        `/api/conversations/${state.currentConv.id}/tutor/ask`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            target_message_id: state.tutorTargetMsgId,
            target_token_index: state.tutorTargetTokIdx,
            question,
            draft_text: state.tutorDraftText,
            enable_thinking: state.tutorEnableThinking,
          }),
          signal: controller.signal,
        }
      );
      if (!resp.ok || !resp.body) {
        throw new Error(`HTTP ${resp.status}`);
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        let sepIdx;
        while ((sepIdx = buffer.indexOf("\n\n")) !== -1) {
          const rawEvent = buffer.slice(0, sepIdx);
          buffer = buffer.slice(sepIdx + 2);
          handleTutorSseBlock(rawEvent);
        }
      }
    } catch (err) {
      if (err.name === "AbortError") return;
      showToast(`Tutor error: ${err.message}`, 4000);
    } finally {
      if (state.tutorAbortController === controller) {
        state.tutorAbortController = null;
      }
      state.tutorStreaming = false;
      state.tutorStreamingRaw = "";
      state.tutorThinkingRaw = "";
      el.tutorSendBtn.classList.remove("btn-stop");
      el.tutorSendBtn.disabled = false;
      renderTutorMessages();
      updateTutorPlaceholder();
    }
  }

  function handleTutorSseBlock(block) {
    let eventName = "message";
    const dataLines = [];
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataLines.push(line.slice(5).trim());
      }
    }
    if (!dataLines.length) return;

    let payload;
    try {
      payload = JSON.parse(dataLines.join("\n"));
    } catch {
      return;
    }

    if (eventName === "thread") {
      state.tutorThreadId = payload.id;
    } else if (eventName === "user_message") {
      state.tutorMessages.push(payload);
      renderTutorMessages();
    } else if (eventName === "thinking") {
      state.tutorThinkingRaw += payload.delta || "";
      const box = document.getElementById("tutor-streaming-box");
      const thinkEl = box ? box.querySelector(".tutor-thinking-content") : null;
      if (thinkEl) {
        thinkEl.textContent = state.tutorThinkingRaw;
        thinkEl.scrollTop = thinkEl.scrollHeight;
      } else {
        renderTutorMessages();
      }
    } else if (eventName === "chunk") {
      state.tutorStreamingRaw += payload.delta || "";
      const box = document.getElementById("tutor-streaming-box");
      if (box) {
        const summaryEl = box.querySelector(".tutor-thinking-box summary");
        if (summaryEl) summaryEl.textContent = "🧠 Thought process (click to inspect)";
        const body = box.querySelector(".tutor-msg-body");
        if (body) {
          body.classList.add("streaming-cursor");
          body.innerHTML = renderSimpleMarkdown(state.tutorStreamingRaw);
        }
        el.tutorMessages.scrollTop = el.tutorMessages.scrollHeight;
      } else {
        renderTutorMessages();
      }
    } else if (eventName === "assistant_message") {
      state.tutorStreaming = false;
      state.tutorStreamingRaw = "";
      state.tutorThinkingRaw = "";
      state.tutorMessages.push(payload);
      renderTutorMessages();
      updateTutorPlaceholder();
    } else if (eventName === "error") {
      showToast(payload.message || "Tutor error", 4000);
    }
  }

  async function clearTutorThread() {
    if (state.tutorThreadId !== null) {
      await fetchJson(`/api/tutor/threads/${state.tutorThreadId}`, {
        method: "DELETE",
      });
    }
    state.tutorThreadId = null;
    state.tutorMessages = [];
    renderTutorMessages();
    updateTutorPlaceholder();
    focusTutorInput();
  }

  // ---------- Keyboard Controller ----------

  window.addEventListener("keydown", (e) => {
    // Instant abort while holding Space to record (scraps audio locally; never hits Whisper/LLM)
    if (state.isRecording) {
      if (e.key === "Escape" || e.key === "Backspace") {
        e.preventDefault();
        cancelPushToTalk();
      } else if (e.code === "Space" || e.key === " ") {
        e.preventDefault();
      }
      return;
    }

    // Abort in-flight transcription or pre-send check if Esc is pressed right after releasing Space
    if ((state.isTranscribing || state.isCheckingVoice) && e.key === "Escape") {
      e.preventDefault();
      cancelInFlightVoice();
      return;
    }

    // When Profile Modal is open, pause Vim shortcuts and allow Esc to close
    if (state.profileModalOpen) {
      if (e.key === "Escape") {
        e.preventDefault();
        closeProfileModal();
      }
      return;
    }

    // When Persona Modal is open, pause Vim shortcuts and allow Esc to close
    if (state.personaModalOpen) {
      if (e.key === "Escape") {
        e.preventDefault();
        closePersonaModal();
      }
      return;
    }

    // ANALYSIS MODE (Shadow Tutor open)
    if (state.tutorOpen) {
      // Pressing Esc while Tutor is streaming immediately shuts it up!
      if (state.tutorStreaming && e.key === "Escape") {
        e.preventDefault();
        stopTutorStream();
        showToast("Tutor stopped", 1500);
        return;
      }

      if (state.tutorInputFocused) {
        if (e.key === "Escape") {
          e.preventDefault();
          if (el.tutorInput.value.trim() === "") {
            closeTutorPane();
          } else {
            blurTutorInput();
          }
        } else if (e.key === "Enter" && !e.shiftKey && !isImeCommitEvent(e)) {
          e.preventDefault();
          submitTutorQuestion();
        }
        return;
      }

      // Analysis Scroll/Browse sub-mode (when Tutor input is blurred)
      if (e.metaKey || e.altKey) return;
      if (e.ctrlKey) {
        if (e.key === "u" || e.key === "U") {
          e.preventDefault();
          el.tutorMessages.scrollBy({ top: -Math.round(el.tutorMessages.clientHeight * 0.5) });
        } else if (e.key === "d" || e.key === "D") {
          e.preventDefault();
          el.tutorMessages.scrollBy({ top: Math.round(el.tutorMessages.clientHeight * 0.5) });
        }
        return;
      }
      if (e.key === "Escape" || e.key === "a") {
        e.preventDefault();
        closeTutorPane();
      } else if (e.code === "Space" || e.key === " ") {
        e.preventDefault();
        if (!e.repeat) startPushToTalk();
      } else if (e.key === "s" || e.key === "S" || e.code === "KeyS") {
        e.preventDefault();
        stopAudioPlayback();
      } else if (e.key === "i") {
        e.preventDefault();
        focusTutorInput();
      } else if (e.key === "j") {
        e.preventDefault();
        el.tutorMessages.scrollBy({ top: 72 });
      } else if (e.key === "k") {
        e.preventDefault();
        el.tutorMessages.scrollBy({ top: -72 });
      } else if (e.key === "PageDown") {
        e.preventDefault();
        el.tutorMessages.scrollBy({ top: Math.round(el.tutorMessages.clientHeight * 0.85) });
      } else if (e.key === "PageUp") {
        e.preventDefault();
        el.tutorMessages.scrollBy({ top: -Math.round(el.tutorMessages.clientHeight * 0.85) });
      } else if (e.key === "G") {
        e.preventDefault();
        el.tutorMessages.scrollTop = el.tutorMessages.scrollHeight;
      } else if (e.key === "g") {
        e.preventDefault();
        const now = Date.now();
        if (now - state.pendingGAt < 600) {
          state.pendingGAt = 0;
          el.tutorMessages.scrollTop = 0;
        } else {
          state.pendingGAt = now;
        }
      }
      return;
    }

    // Allow select dropdowns to behave normally when explicitly focused
    if (
      document.activeElement &&
      document.activeElement.tagName === "SELECT"
    ) {
      if (e.key === "Escape") {
        document.activeElement.blur();
      }
      return;
    }

    // INSERT MODE (Main Japanese composer: Ctrl+Enter sends; plain Enter is reserved for Mozc)
    if (state.mode === "INSERT") {
      if (e.key === "Escape") {
        e.preventDefault();
        if (state.rewindFromMsgId !== null) {
          cancelRewindEdit(true);
        }
        exitInsertMode();
      } else if (e.key === "Enter" && e.ctrlKey && !isImeCommitEvent(e)) {
        e.preventDefault();
        sendMessage();
      }
      return;
    }

    // NORMAL MODE
    // Ignore Cmd/Alt shortcuts (except our explicit Ctrl+u / Ctrl+d)
    if (e.metaKey || e.altKey) return;

    // Ctrl+u / Ctrl+d scrolling
    if (e.ctrlKey) {
      if (e.key === "u" || e.key === "U") {
        e.preventDefault();
        el.viewport.scrollBy({
          top: -Math.round(el.viewport.clientHeight * 0.5),
          behavior: "auto",
        });
      } else if (e.key === "d" || e.key === "D") {
        e.preventDefault();
        el.viewport.scrollBy({
          top: Math.round(el.viewport.clientHeight * 0.5),
          behavior: "auto",
        });
      }
      return;
    }

    // PageUp / PageDown scrolling
    if (e.key === "PageUp") {
      e.preventDefault();
      el.viewport.scrollBy({
        top: -Math.round(el.viewport.clientHeight * 0.85),
        behavior: "auto",
      });
      return;
    }
    if (e.key === "PageDown") {
      e.preventDefault();
      el.viewport.scrollBy({
        top: Math.round(el.viewport.clientHeight * 0.85),
        behavior: "auto",
      });
      return;
    }

    // Enter Insert Mode
    if (e.key === "i") {
      e.preventDefault();
      enterInsertMode();
      return;
    }

    // Escape exits message-select mode completely
    if (e.key === "Escape") {
      e.preventDefault();
      state.selectedMsgIdx = null;
      state.wordBuffer = "";
      state.pendingGAt = 0;
      releasePeeks();
      applySelectionAndPeeks(false);
      return;
    }

    // Hold 'f' (Furigana)
    if (e.key === "f") {
      e.preventDefault();
      if (e.repeat) return;
      state.holdingF = true;
      applySelectionAndPeeks(false);
      const tok = getActiveWordToken();
      if (tok) {
        clearTimeout(state.peekTimer);
        state.peekTimer = setTimeout(() => {
          if (state.holdingF) logLookupTelemetry(tok, "furigana");
        }, 250);
      }
      return;
    }

    // Hold 't' (Translate / Word meaning)
    if (e.key === "t") {
      e.preventDefault();
      if (e.repeat) return;
      state.holdingT = true;
      applySelectionAndPeeks(false);
      const tok = getActiveWordToken();
      if (tok) {
        clearTimeout(state.peekTimer);
        state.peekTimer = setTimeout(() => {
          if (state.holdingT) logLookupTelemetry(tok, "meaning");
        }, 250);
      }
      return;
    }

    // Open Analysis Mode (Shadow Tutor) for current selection
    if (e.key === "a") {
      e.preventDefault();
      openTutorPane();
      return;
    }

    // Hold Space in Normal mode for push-to-talk Japanese voice input
    if (e.code === "Space" || e.key === " ") {
      e.preventDefault();
      if (e.repeat) return;
      startPushToTalk();
      return;
    }

    // Play / stop / switch partner voice playback (also handles KeyS if IME is still active)
    if (e.key === "s" || e.key === "S" || e.code === "KeyS") {
      e.preventDefault();
      handleSpeakKey();
      return;
    }

    // Edit & rewind from a highlighted user message
    if (e.key === "e") {
      e.preventDefault();
      startRewindEdit();
      return;
    }

    // Message navigation: k (up; starts at bottom-most), j (down; starts at top-most)
    if (e.key === "k") {
      e.preventDefault();
      state.pendingGAt = 0;
      if (state.messages.length === 0) return;
      if (state.selectedMsgIdx === null) {
        state.selectedMsgIdx = state.messages.length - 1;
      } else if (state.selectedMsgIdx > 0) {
        state.selectedMsgIdx -= 1;
      }
      applySelectionAndPeeks(true);
      return;
    }

    if (e.key === "j") {
      e.preventDefault();
      state.pendingGAt = 0;
      if (state.messages.length === 0) return;
      if (state.selectedMsgIdx === null) {
        state.selectedMsgIdx = 0;
      } else if (state.selectedMsgIdx < state.messages.length - 1) {
        state.selectedMsgIdx += 1;
      }
      applySelectionAndPeeks(true);
      return;
    }

    // gg (top-most message)
    if (e.key === "g") {
      e.preventDefault();
      const now = Date.now();
      if (now - state.pendingGAt < 600) {
        state.pendingGAt = 0;
        if (state.messages.length > 0) {
          state.selectedMsgIdx = 0;
          applySelectionAndPeeks(true);
        }
      } else {
        state.pendingGAt = now;
      }
      return;
    }

    // G (bottom-most message)
    if (e.key === "G") {
      e.preventDefault();
      state.pendingGAt = 0;
      if (state.messages.length > 0) {
        state.selectedMsgIdx = state.messages.length - 1;
        applySelectionAndPeeks(true);
      }
      return;
    }

    // Persistent Word Number Input (when a message is highlighted)
    if (state.selectedMsgIdx !== null) {
      if (e.key >= "0" && e.key <= "9") {
        e.preventDefault();
        state.pendingGAt = 0;
        if (state.wordBuffer === "" && e.key === "0") {
          return; // Ignore leading zero (words are 1-indexed)
        }
        if (state.wordBuffer.length < 4) {
          state.wordBuffer += e.key;
          applySelectionAndPeeks(false);
        }
        return;
      }

      if (e.key === "Backspace") {
        e.preventDefault();
        state.pendingGAt = 0;
        if (state.wordBuffer.length > 0) {
          state.wordBuffer = state.wordBuffer.slice(0, -1);
          applySelectionAndPeeks(false);
        }
        return;
      }
    }
  });

  window.addEventListener("keyup", (e) => {
    if ((e.code === "Space" || e.key === " ") && state.isRecording) {
      e.preventDefault();
      stopPushToTalk();
      return;
    }
    if (e.key === "f" && state.holdingF) {
      state.holdingF = false;
      clearTimeout(state.peekTimer);
      applySelectionAndPeeks(false);
    } else if (e.key === "t" && state.holdingT) {
      state.holdingT = false;
      clearTimeout(state.peekTimer);
      applySelectionAndPeeks(false);
    }
  });

  // Never let 'f', 't', or Space push-to-talk get stuck if user Alt-Tabs
  window.addEventListener("blur", () => {
    releasePeeks();
    if (state.isRecording) stopPushToTalk();
  });

  // ---------- UI Event Wiring ----------

  el.input.addEventListener("focus", () => {
    if (state.mode !== "INSERT") {
      releasePeeks();
      state.mode = "INSERT";
      updateStatusBar();
    }
  });

  el.input.addEventListener("input", autoResizeInput);
  el.sendBtn.addEventListener("click", sendMessage);
  el.rewindCancelBtn.addEventListener("click", () => {
    cancelRewindEdit(true);
    exitInsertMode();
  });

  el.tutorInput.addEventListener("focus", () => {
    if (state.tutorOpen && !state.tutorInputFocused) {
      state.tutorInputFocused = true;
      updateStatusBar();
    }
  });
  el.tutorSendBtn.addEventListener("click", submitTutorQuestion);
  el.tutorCloseBtn.addEventListener("click", closeTutorPane);
  el.tutorClearBtn.addEventListener("click", clearTutorThread);
  el.tutorThinkBtn.addEventListener("click", () => {
    el.tutorThinkBtn.blur();
    state.tutorEnableThinking = !state.tutorEnableThinking;
    el.tutorThinkBtn.classList.toggle("btn-active", state.tutorEnableThinking);
    el.tutorThinkBtn.textContent = state.tutorEnableThinking ? "🧠 Think" : "⚡ Fast";
    showToast(
      state.tutorEnableThinking
        ? "Tutor thinking mode ON (higher accuracy on Qwen 3)"
        : "Tutor fast mode ON (no thinking delay)",
      2200
    );
  });

  el.convSelect.addEventListener("change", () => {
    const id = parseInt(el.convSelect.value, 10);
    el.convSelect.blur();
    if (Number.isFinite(id)) openConversation(id);
  });

  el.newChatBtn.addEventListener("click", () => {
    el.newChatBtn.blur();
    createNewConversation();
  });

  el.deleteChatBtn.addEventListener("click", () => {
    el.deleteChatBtn.blur();
    deleteCurrentConversation();
  });

  el.modelSelect.addEventListener("change", async () => {
    const model = el.modelSelect.value;
    el.modelSelect.blur();
    if (!state.currentConv || !model) return;
    await fetchJson(`/api/conversations/${state.currentConv.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model }),
    });
    state.currentConv.model = model;
    showToast(`Switched model to ${model}`);
  });

  el.chatThinkBtn.addEventListener("click", () => {
    el.chatThinkBtn.blur();
    state.chatEnableThinking = !state.chatEnableThinking;
    el.chatThinkBtn.classList.toggle("btn-active", state.chatEnableThinking);
    el.chatThinkBtn.textContent = state.chatEnableThinking ? "🧠 Think" : "⚡ Fast";
    showToast(
      state.chatEnableThinking
        ? "Partner thinking mode ON (more thoughtful in-character replies)"
        : "Partner fast mode ON (instant streaming)",
      2200
    );
  });

  el.autoPlayBtn.addEventListener("click", () => {
    el.autoPlayBtn.blur();
    state.autoPlayVoice = !state.autoPlayVoice;
    el.autoPlayBtn.classList.toggle("btn-active", state.autoPlayVoice);
    el.autoPlayBtn.textContent = state.autoPlayVoice ? "🔊 Auto" : "🔇 Muted";
    if (!state.autoPlayVoice) stopAudioPlayback();
  });

  el.pfSpeed.addEventListener("input", () => {
    el.pfSpeedVal.textContent = `${Number(el.pfSpeed.value).toFixed(2)}x`;
  });

  el.pfTestVoiceBtn.addEventListener("click", previewSelectedVoice);

  el.personaSelect.addEventListener("change", async () => {
    const personaId = parseInt(el.personaSelect.value, 10);
    el.personaSelect.blur();
    if (!state.currentConv || !Number.isFinite(personaId)) return;
    const updated = await fetchJson(`/api/conversations/${state.currentConv.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ persona_id: personaId }),
    });
    state.currentConv = updated;
    state.conversations = await fetchJson("/api/conversations");
    renderConversationSelect();
    renderMessages();
    showToast(`Switched partner to ${updated.partner_name}`);
  });

  el.editPersonasBtn.addEventListener("click", () => {
    el.editPersonasBtn.blur();
    openPersonaModal();
  });

  el.openProfileBtn.addEventListener("click", () => {
    el.openProfileBtn.blur();
    openProfileModal("fluency");
  });

  el.profileModalClose.addEventListener("click", closeProfileModal);
  el.profileModal.addEventListener("click", (e) => {
    if (e.target === el.profileModal) closeProfileModal();
  });

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchProfileTab(btn.dataset.tab));
  });

  el.userProfileForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const data = await fetchJson("/api/profile", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          user_name: el.upName.value,
          user_bio: el.upBio.value,
          user_level_hint: el.upLevel.value,
          adaptive_difficulty: el.upAdaptive.checked,
        }),
      });
      renderFluencyCard(data.fluency);
      showToast("Profile saved — characters will use this immediately");
    } catch (err) {
      showToast(`Save error: ${err.message}`, 3500);
    }
  });

  el.upWhisper.addEventListener("change", async () => {
    const presetId = el.upWhisper.value;
    if (!presetId) return;
    try {
      const res = await fetchJson("/api/voice/whisper", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ preset_id: presetId }),
      });
      state.activeWhisperPreset = res.whisper?.preset || presetId;
      showToast(
        `STT switched to ${presetId} (loads automatically on next Space press)`,
        3200
      );
    } catch (err) {
      showToast(`STT switch error: ${err.message}`, 3500);
    }
  });

  el.memExtractBtn.addEventListener("click", async () => {
    if (!state.currentConv) return;
    el.memExtractBtn.disabled = true;
    el.memExtractBtn.textContent = "Extracting memory…";
    try {
      const res = await fetchJson(
        `/api/memory/extract/${state.currentConv.id}`,
        { method: "POST" }
      );
      await loadProfileAndMemory();
      const n = (res.added_facts || []).length;
      showToast(
        n > 0
          ? `Extracted ${n} new fact${n === 1 ? "" : "s"} & updated summary!`
          : "Summary updated (no brand-new facts found)"
      );
    } catch (err) {
      showToast(`Memory extraction error: ${err.message}`, 4000);
    } finally {
      el.memExtractBtn.disabled = false;
      el.memExtractBtn.textContent = "✦ Extract Memory from Current Chat";
    }
  });

  el.memAddForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fact = el.memInput.value.trim();
    if (!fact) return;
    await fetchJson("/api/memory/facts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ category: el.memCat.value, fact }),
    });
    el.memInput.value = "";
    await loadProfileAndMemory();
    showToast("Fact saved to long-term memory");
  });

  document.querySelectorAll("[data-vfilter]").forEach((chip) => {
    chip.addEventListener("click", () => {
      state.vocabFilter = chip.dataset.vfilter;
      document
        .querySelectorAll("[data-vfilter]")
        .forEach((c) => c.classList.toggle("active-chip", c === chip));
      loadVocabTable();
    });
  });

  let vocabSearchTimer = null;
  el.vocabSearch.addEventListener("input", () => {
    state.vocabSearch = el.vocabSearch.value;
    clearTimeout(vocabSearchTimer);
    vocabSearchTimer = setTimeout(loadVocabTable, 150);
  });

  el.vocabSeedForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const text = el.vocabSeedInput.value.trim();
    if (!text) return;
    const res = await fetchJson("/api/vocab/seed", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    el.vocabSeedInput.value = "";
    await loadVocabTable();
    showToast(`Marked ${res.seeded} word${res.seeded === 1 ? "" : "s"} as known`);
  });

  el.personaModalClose.addEventListener("click", closePersonaModal);
  el.personaModal.addEventListener("click", (e) => {
    if (e.target === el.personaModal) closePersonaModal();
  });

  el.personaNewBtn.addEventListener("click", () => {
    populatePersonaForm(null);
    el.pfName.focus();
  });

  el.personaForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await savePersonaFromForm(false);
    } catch (err) {
      showToast(`Error: ${err.message}`, 3500);
    }
  });

  el.pfSaveChatBtn.addEventListener("click", async () => {
    try {
      await savePersonaFromForm(true);
    } catch (err) {
      showToast(`Error: ${err.message}`, 3500);
    }
  });

  el.pfDeleteBtn.addEventListener("click", async () => {
    if (state.editingPersonaId === null || state.personas.length <= 1) return;
    await fetchJson(`/api/personas/${state.editingPersonaId}`, {
      method: "DELETE",
    });
    await loadPersonas();
    populatePersonaForm(state.personas[0] || null);
    showToast("Character deleted");
  });

  document.querySelectorAll(".preset-chips .chip").forEach((chip) => {
    chip.addEventListener("click", () => {
      el.pfStyle.value = chip.dataset.style || "";
    });
  });

  // ---------- Bootstrap ----------

  (async function bootstrap() {
    await initHealth();
    await loadPersonas();
    await loadConversations();
    loadVoiceStatus();
  })();
})();
