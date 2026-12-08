(function () {
  "use strict";

  // Cache DOM elements
  const appContainer = document.getElementById("tts-app");
  if (!appContainer) return;

  const csrfToken = appContainer.dataset.csrf;
  const generateUrl = appContainer.dataset.generateUrl;
  const voicesUrl = appContainer.dataset.voicesUrl;
  const presetsUrl = appContainer.dataset.presetsUrl;

  // Initial data from script tags
  let elevenVoices = [];
  let edgeVoices = [];
  try {
    const elevenEl = document.getElementById("initial-eleven-voices");
    if (elevenEl) elevenVoices = JSON.parse(elevenEl.textContent);
  } catch (e) {
    console.error("Failed to parse eleven voices", e);
  }
  try {
    const edgeEl = document.getElementById("initial-edge-voices");
    if (edgeEl) edgeVoices = JSON.parse(edgeEl.textContent);
  } catch (e) {
    console.error("Failed to parse edge voices", e);
  }

  const defaultVoiceId = appContainer.dataset.defaultVoiceId || "EOVAuWqgSZN2Oel78Psj";
  let voicePage = 0;
  let voiceHasMore = false;
  let voiceRequestId = 0;
  let voiceLibraryLoaded = false;
  let voiceSearchTimer = null;

  // Provider elements
  const btnEleven = document.getElementById("provider-elevenlabs-btn");
  const btnEdge = document.getElementById("provider-edge-btn");
  const selectedProviderInput = document.getElementById("selected-provider");
  const elevenModelContainer = document.getElementById("eleven-model-container");
  const edgeRateContainer = document.getElementById("edge-rate-container");
  const elevenTuningControls = document.getElementById("eleven-tuning-controls");
  const edgeTuningControls = document.getElementById("edge-tuning-controls");

  // Inputs
  const voiceSelect = document.getElementById("voice-select");
  const selectedVoiceNameInput = document.getElementById("selected-voice-name");
  const refreshVoicesBtn = document.getElementById("refresh-voices-btn");
  const modelSelect = document.getElementById("model-select");
  const voiceSearch = document.getElementById("voice-search");
  const voiceSource = document.getElementById("voice-source");
  const voiceCount = document.getElementById("voice-count");
  const voiceLoadMore = document.getElementById("voice-load-more");
  const elevenVoiceTools = document.getElementById("eleven-voice-tools");

  // Sliders
  const stabilitySlider = document.getElementById("stability-slider");
  const stabilityVal = document.getElementById("stability-val");
  const similaritySlider = document.getElementById("similarity-slider");
  const similarityVal = document.getElementById("similarity-val");
  const styleSlider = document.getElementById("style-slider");
  const styleVal = document.getElementById("style-val");
  const speakerBoostChk = document.getElementById("speaker-boost-chk");

  const edgeRateSelect = document.getElementById("edge-rate-select");
  const edgePitchSelect = document.getElementById("edge-pitch-select");
  const edgeVolumeSelect = document.getElementById("edge-volume-select");

  // Text inputs
  const textInput = document.getElementById("tts-text-input");
  const charCounter = document.getElementById("char-counter");
  const clearTextBtn = document.getElementById("clear-text-btn");
  const textFileInput = document.getElementById("text-file-input");
  const dropZone = document.getElementById("drop-zone");

  // Action
  const generateBtn = document.getElementById("generate-speech-btn");
  const btnSpinner = document.getElementById("btn-spinner");
  const btnIcon = document.getElementById("btn-icon");
  const btnLabel = document.getElementById("btn-label");
  const progressStrip = document.getElementById("progress-strip");
  const progressText = document.getElementById("progress-text");

  // Fallback Alert & Toast
  const fallbackAlert = document.getElementById("fallback-alert");
  const statusToast = document.getElementById("status-toast");

  // Player Elements
  const audioElement = document.getElementById("audio-element");
  const playerPlaceholder = document.getElementById("player-placeholder");
  const playerControls = document.getElementById("player-controls");
  const playPauseBtn = document.getElementById("play-pause-btn");
  const playPauseIcon = document.getElementById("play-pause-icon");
  const seekBar = document.getElementById("seek-bar");
  const currentTimeLabel = document.getElementById("current-time");
  const durationTimeLabel = document.getElementById("duration-time");
  const downloadAudioLink = document.getElementById("download-audio-link");
  const playerProviderBadge = document.getElementById("player-provider-badge");
  const metaVoice = document.getElementById("meta-voice");
  const metaChars = document.getElementById("meta-chars");
  const metaSize = document.getElementById("meta-size");

  // Player Text Elements
  const playerTextDetails = document.getElementById("player-text-details");
  const playerFullText = document.getElementById("player-full-text");
  const copyPlayerTextBtn = document.getElementById("copy-player-text-btn");
  const loadPlayerTextBtn = document.getElementById("load-player-text-btn");

  // History & Presets
  const historyList = document.getElementById("history-list");
  const historyEmpty = document.getElementById("history-empty");
  const historyCount = document.getElementById("history-count");
  const presetSelector = document.getElementById("preset-selector");
  const savePresetModalOpenBtn = document.getElementById("save-preset-modal-open-btn");
  const setDefaultPresetBtn = document.getElementById("set-default-preset-btn");
  const presetModal = document.getElementById("preset-modal");
  const closePresetModalBtn = document.getElementById("close-preset-modal-btn");
  const cancelPresetModalBtn = document.getElementById("cancel-preset-modal-btn");
  const confirmSavePresetBtn = document.getElementById("confirm-save-preset-btn");
  const presetNameInput = document.getElementById("preset-name-input");
  const presetIsDefaultChk = document.getElementById("preset-is-default-chk");

  // --- Helper Functions ---
  function showToast(message, isError = false) {
    if (!statusToast) return;
    statusToast.className = `rounded-lg px-3 py-2 text-xs border flex items-center gap-2 ${
      isError
        ? "bg-red-50 dark:bg-red-950/40 border-red-200 dark:border-red-800 text-red-800 dark:text-red-200"
        : "bg-emerald-50 dark:bg-emerald-950/40 border-emerald-200 dark:border-emerald-800 text-emerald-800 dark:text-emerald-200"
    }`;
    statusToast.innerHTML = `
      <span class="material-symbols-outlined text-sm">${isError ? "error" : "check_circle"}</span>
      <span></span>
    `;
    statusToast.lastElementChild.textContent = message;
    statusToast.classList.remove("hidden");
    setTimeout(() => {
      statusToast.classList.add("hidden");
    }, 6000);
  }

  function formatSeconds(sec) {
    if (isNaN(sec) || sec < 0) return "0:00";
    const total = Math.floor(sec);
    const m = Math.floor(total / 60);
    const s = total % 60;
    return `${m}:${s < 10 ? "0" : ""}${s}`;
  }

  function formatBytes(bytes) {
    if (!bytes || bytes === 0) return "0 B";
    const k = 1024;
    const sizes = ["B", "KB", "MB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return (bytes / Math.pow(k, i)).toFixed(1) + " " + sizes[i];
  }

  // Copy verbatim text to clipboard
  async function copyTextToClipboard(text) {
    if (!text) {
      showToast("No text to copy.", true);
      return;
    }
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
      } else {
        const tempTextarea = document.createElement("textarea");
        tempTextarea.value = text;
        tempTextarea.style.position = "fixed";
        tempTextarea.style.opacity = "0";
        document.body.appendChild(tempTextarea);
        tempTextarea.focus();
        tempTextarea.select();
        document.execCommand("copy");
        document.body.removeChild(tempTextarea);
      }
      showToast("Copied unformatted text to clipboard!");
    } catch (err) {
      showToast("Failed to copy text: " + err.message, true);
    }
  }

  // Load verbatim text into the editor
  function loadTextIntoEditor(text) {
    if (text === undefined || text === null) {
      showToast("No text found to load.", true);
      return;
    }
    textInput.value = text;
    updateCharCount();
    textInput.scrollIntoView({ behavior: "smooth", block: "center" });
    textInput.focus();
    showToast("Loaded text into editor!");
  }

  // Populate Voice Dropdown
  function populateVoices(voices, preferredVoiceId = "", append = false) {
    if (!append) voiceSelect.innerHTML = "";

    const existing = new Set(Array.from(voiceSelect.options).map((opt) => opt.value));
    if (!voices || voices.length === 0) {
      if (!append && voiceSelect.options.length === 0) {
        const opt = document.createElement("option");
        opt.value = "";
        opt.textContent = "No voices available";
        voiceSelect.appendChild(opt);
      }
      updateSelectedVoiceName();
      return;
    }

    voices.forEach((v) => {
      if (append && existing.has(v.voice_id)) return;
      const opt = document.createElement("option");
      opt.value = v.voice_id;
      opt.dataset.voiceName = v.name;
      opt.textContent = `${v.name} ${v.labels ? `(${v.labels})` : ""}`;
      voiceSelect.appendChild(opt);
    });

    const hasPreferred = preferredVoiceId && Array.from(voiceSelect.options).some((opt) => opt.value === preferredVoiceId);
    if (hasPreferred) {
      voiceSelect.value = preferredVoiceId;
    } else if (!append && voiceSelect.value === "") {
      voiceSelect.selectedIndex = 0;
    }
    updateSelectedVoiceName();
  }

  function updateSelectedVoiceName() {
    if (voiceSelect.selectedOptions[0]) {
      selectedVoiceNameInput.value = voiceSelect.selectedOptions[0].dataset.voiceName || voiceSelect.selectedOptions[0].textContent;
    } else {
      selectedVoiceNameInput.value = "";
    }
  }

  function updateVoiceCount(totalCount) {
    if (!voiceCount) return;
    const shown = voiceSelect.options.length;
    if (totalCount && totalCount > shown) {
      voiceCount.textContent = `${shown.toLocaleString()} of ${totalCount.toLocaleString()} voices`;
    } else {
      voiceCount.textContent = `${shown.toLocaleString()} voice${shown === 1 ? "" : "s"} loaded`;
    }
    if (voiceLoadMore) {
      voiceLoadMore.classList.toggle("hidden", !(voiceHasMore && selectedProviderInput.value === "elevenlabs"));
    }
  }

  async function loadVoices({ reset = false, refresh = false } = {}) {
    if (selectedProviderInput.value !== "elevenlabs") return false;

    const source = voiceSource ? voiceSource.value : "library";
    const search = voiceSearch ? voiceSearch.value.trim() : "";
    const page = reset ? 0 : voicePage + 1;
    const requestId = ++voiceRequestId;

    if (reset) {
      voicePage = 0;
      voiceHasMore = false;
      if (voiceLoadMore) voiceLoadMore.classList.add("hidden");
      if (voiceCount) voiceCount.textContent = "Loading voices...";
    }

    const url = new URL(voicesUrl, window.location.origin);
    url.searchParams.set("provider", "elevenlabs");
    url.searchParams.set("source", source);
    url.searchParams.set("page", String(page));
    if (search) url.searchParams.set("search", search);
    if (refresh) url.searchParams.set("refresh", "1");

    try {
      const resp = await fetch(url.toString());
      const data = await resp.json();
      if (requestId !== voiceRequestId) return false;
      // A late ElevenLabs response must not clobber the list after switching to Edge.
      if (selectedProviderInput.value !== "elevenlabs") return false;

      if (data.status !== "success" || !Array.isArray(data.voices)) {
        if (reset) {
          if (voiceCount) voiceCount.textContent = "";
          populateVoices(elevenVoices, voiceSelect.value || defaultVoiceId);
        }
        showToast(data.message || "Could not load ElevenLabs voices.", true);
        return false;
      }

      const currentVoiceId = voiceSelect.value;
      if (reset) {
        elevenVoices = data.voices;
        populateVoices(elevenVoices, currentVoiceId || defaultVoiceId);
      } else {
        elevenVoices = elevenVoices.concat(data.voices);
        populateVoices(data.voices, currentVoiceId, true);
      }

      voicePage = Number.isInteger(data.page) ? data.page : page;
      voiceHasMore = Boolean(data.has_more);
      voiceLibraryLoaded = true;
      updateVoiceCount(data.total_count);
      return true;
    } catch (err) {
      if (requestId !== voiceRequestId) return false;
      if (selectedProviderInput.value !== "elevenlabs") return false;
      if (reset) {
        if (voiceCount) voiceCount.textContent = "";
        populateVoices(elevenVoices, voiceSelect.value || defaultVoiceId);
      }
      showToast("Could not load ElevenLabs voices: " + err.message, true);
      return false;
    }
  }

  voiceSelect.addEventListener("change", updateSelectedVoiceName);

  // Switch Provider
  function setProvider(provider, retainVoiceId = "") {
    selectedProviderInput.value = provider;

    if (provider === "elevenlabs") {
      btnEleven.className = "provider-btn flex items-center justify-center gap-2 py-2 px-3 rounded-lg font-label-md text-label-md font-semibold transition-all shadow-sm bg-primary text-on-primary";
      btnEdge.className = "provider-btn flex items-center justify-center gap-2 py-2 px-3 rounded-lg font-label-md text-label-md font-medium transition-all text-on-surface-variant hover:text-on-surface hover:bg-surface-container-high";

      elevenModelContainer.classList.remove("hidden");
      edgeRateContainer.classList.add("hidden");
      elevenTuningControls.classList.remove("hidden");
      edgeTuningControls.classList.add("hidden");
      if (elevenVoiceTools) elevenVoiceTools.classList.remove("hidden");

      populateVoices(elevenVoices, retainVoiceId || defaultVoiceId);
      if (!voiceLibraryLoaded) loadVoices({ reset: true });
    } else {
      btnEdge.className = "provider-btn flex items-center justify-center gap-2 py-2 px-3 rounded-lg font-label-md text-label-md font-semibold transition-all shadow-sm bg-primary text-on-primary";
      btnEleven.className = "provider-btn flex items-center justify-center gap-2 py-2 px-3 rounded-lg font-label-md text-label-md font-medium transition-all text-on-surface-variant hover:text-on-surface hover:bg-surface-container-high";

      elevenModelContainer.classList.add("hidden");
      edgeRateContainer.classList.remove("hidden");
      elevenTuningControls.classList.add("hidden");
      edgeTuningControls.classList.remove("hidden");
      if (elevenVoiceTools) elevenVoiceTools.classList.add("hidden");
      if (voiceCount) voiceCount.textContent = `${edgeVoices.length.toLocaleString()} voices loaded`;
      if (voiceLoadMore) voiceLoadMore.classList.add("hidden");

      populateVoices(edgeVoices, retainVoiceId);
    }
  }

  btnEleven.addEventListener("click", () => setProvider("elevenlabs"));
  btnEdge.addEventListener("click", () => setProvider("edge_tts"));

  // Slider change listeners
  stabilitySlider.addEventListener("input", (e) => (stabilityVal.textContent = parseFloat(e.target.value).toFixed(2)));
  similaritySlider.addEventListener("input", (e) => (similarityVal.textContent = parseFloat(e.target.value).toFixed(2)));
  styleSlider.addEventListener("input", (e) => (styleVal.textContent = parseFloat(e.target.value).toFixed(2)));

  // Character counter
  function updateCharCount() {
    const len = textInput.value.length;
    charCounter.textContent = `${len.toLocaleString()} characters`;
  }
  textInput.addEventListener("input", updateCharCount);
  clearTextBtn.addEventListener("click", () => {
    textInput.value = "";
    updateCharCount();
  });

  // File Upload (.txt / .md)
  textFileInput.addEventListener("change", (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (evt) => {
      textInput.value = evt.target.result;
      updateCharCount();
      showToast(`Loaded file: ${file.name}`);
    };
    reader.readAsText(file, "UTF-8");
  });

  // Drag and Drop files onto text box
  dropZone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropZone.classList.add("ring-2", "ring-primary");
  });
  dropZone.addEventListener("dragleave", () => {
    dropZone.classList.remove("ring-2", "ring-primary");
  });
  dropZone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropZone.classList.remove("ring-2", "ring-primary");
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      const file = e.dataTransfer.files[0];
      const reader = new FileReader();
      reader.onload = (evt) => {
        textInput.value = evt.target.result;
        updateCharCount();
        showToast(`Loaded file: ${file.name}`);
      };
      reader.readAsText(file, "UTF-8");
    }
  });

  // Refresh Voices
  refreshVoicesBtn.addEventListener("click", async () => {
    refreshVoicesBtn.disabled = true;
    const origHtml = refreshVoicesBtn.innerHTML;
    refreshVoicesBtn.innerHTML = '<span class="material-symbols-outlined text-xs animate-spin">sync</span> Loading...';

    const provider = selectedProviderInput.value;
    try {
      if (provider === "elevenlabs") {
        const ok = await loadVoices({ reset: true, refresh: true });
        showToast(ok ? "Voice list refreshed." : "Could not refresh voices.", !ok);
      } else {
        const resp = await fetch(`${voicesUrl}?provider=edge_tts`);
        const data = await resp.json();
        if (data.status === "success" && data.voices) {
          edgeVoices = data.voices;
          populateVoices(edgeVoices, voiceSelect.value);
          if (voiceCount) voiceCount.textContent = `${edgeVoices.length.toLocaleString()} voices loaded`;
          showToast(`Refreshed ${data.voices.length} voices.`);
        } else {
          showToast(data.message || "Could not refresh Edge voices.", true);
        }
      }
    } catch (err) {
      showToast("Could not fetch latest voices: " + err.message, true);
    } finally {
      refreshVoicesBtn.disabled = false;
      refreshVoicesBtn.innerHTML = origHtml;
    }
  });

  if (voiceSearch) {
    voiceSearch.addEventListener("input", () => {
      clearTimeout(voiceSearchTimer);
      voiceSearchTimer = setTimeout(() => loadVoices({ reset: true }), 350);
    });
    voiceSearch.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        clearTimeout(voiceSearchTimer);
        loadVoices({ reset: true });
      }
    });
  }

  if (voiceSource) {
    voiceSource.addEventListener("change", () => loadVoices({ reset: true }));
  }

  if (voiceLoadMore) {
    voiceLoadMore.addEventListener("click", async () => {
      voiceLoadMore.disabled = true;
      await loadVoices({ reset: false });
      voiceLoadMore.disabled = false;
    });
  }

  // Preset Selection
  presetSelector.addEventListener("change", () => {
    const opt = presetSelector.selectedOptions[0];
    if (!opt || !opt.value) return;

    const provider = opt.dataset.provider;
    const voiceId = opt.dataset.voiceId;
    const modelId = opt.dataset.modelId;
    let settings = {};
    try {
      settings = JSON.parse(opt.dataset.settings || "{}");
    } catch (e) {}

    setProvider(provider, voiceId);

    if (modelId && modelSelect) modelSelect.value = modelId;

    if (provider === "elevenlabs") {
      if (settings.stability !== undefined) {
        stabilitySlider.value = settings.stability;
        stabilityVal.textContent = parseFloat(settings.stability).toFixed(2);
      }
      if (settings.similarity_boost !== undefined) {
        similaritySlider.value = settings.similarity_boost;
        similarityVal.textContent = parseFloat(settings.similarity_boost).toFixed(2);
      }
      if (settings.style !== undefined) {
        styleSlider.value = settings.style;
        styleVal.textContent = parseFloat(settings.style).toFixed(2);
      }
      if (settings.use_speaker_boost !== undefined) {
        speakerBoostChk.checked = Boolean(settings.use_speaker_boost);
      }
    } else {
      if (settings.rate) edgeRateSelect.value = settings.rate;
      if (settings.pitch) edgePitchSelect.value = settings.pitch;
      if (settings.volume) edgeVolumeSelect.value = settings.volume;
    }

    showToast(`Loaded preset: ${opt.textContent.trim()}`);
  });

  // Save Preset Modal
  savePresetModalOpenBtn.addEventListener("click", () => {
    presetModal.classList.remove("hidden");
    presetNameInput.focus();
  });
  closePresetModalBtn.addEventListener("click", () => presetModal.classList.add("hidden"));
  cancelPresetModalBtn.addEventListener("click", () => presetModal.classList.add("hidden"));

  confirmSavePresetBtn.addEventListener("click", async () => {
    const name = presetNameInput.value.trim();
    if (!name) {
      alert("Please enter a name for this preset.");
      return;
    }

    const provider = selectedProviderInput.value;
    const voiceId = voiceSelect.value;
    const voiceName = selectedVoiceNameInput.value || voiceId;
    const modelId = modelSelect ? modelSelect.value : "";
    const isDefault = presetIsDefaultChk.checked;

    const settings =
      provider === "elevenlabs"
        ? {
            stability: parseFloat(stabilitySlider.value),
            similarity_boost: parseFloat(similaritySlider.value),
            style: parseFloat(styleSlider.value),
            use_speaker_boost: speakerBoostChk.checked,
          }
        : {
            rate: edgeRateSelect.value,
            pitch: edgePitchSelect.value,
            volume: edgeVolumeSelect.value,
          };

    try {
      const resp = await fetch(presetsUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({
          name,
          provider,
          voice_id: voiceId,
          voice_name: voiceName,
          model_id: modelId,
          settings,
          is_default: isDefault,
        }),
      });

      const result = await resp.json();
      if (result.status === "success") {
        const newPreset = result.preset;
        const opt = document.createElement("option");
        opt.value = newPreset.id;
        opt.dataset.provider = newPreset.provider;
        opt.dataset.voiceId = newPreset.voice_id;
        opt.dataset.voiceName = newPreset.voice_name;
        opt.dataset.modelId = newPreset.model_id;
        opt.dataset.settings = JSON.stringify(newPreset.settings);
        opt.textContent = `${newPreset.name}${newPreset.is_default ? " (Default)" : ""}`;
        opt.selected = true;
        presetSelector.appendChild(opt);

        presetModal.classList.add("hidden");
        presetNameInput.value = "";
        showToast(`Preset '${newPreset.name}' saved!`);
      } else {
        alert(result.message || "Failed to save preset.");
      }
    } catch (err) {
      alert("Error saving preset: " + err.message);
    }
  });

  // Set default preset
  setDefaultPresetBtn.addEventListener("click", async () => {
    const opt = presetSelector.selectedOptions[0];
    if (!opt || !opt.value) {
      showToast("Select a preset first to set as default.", true);
      return;
    }
    const presetId = opt.value;
    try {
      const resp = await fetch(presetsUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({
          id: presetId,
          name: opt.textContent.replace(" (Default)", "").trim(),
          provider: opt.dataset.provider,
          voice_id: opt.dataset.voiceId,
          voice_name: opt.dataset.voiceName,
          model_id: opt.dataset.modelId,
          settings: JSON.parse(opt.dataset.settings || "{}"),
          is_default: true,
        }),
      });
      const data = await resp.json();
      if (data.status === "success") {
        showToast("Set as default preset!");
        opt.textContent = opt.textContent.replace(" (Default)", "") + " (Default)";
      }
    } catch (e) {
      showToast("Failed to update default: " + e.message, true);
    }
  });

  // --- Synthesis & AJAX Generation ---
  generateBtn.addEventListener("click", async () => {
    const text = textInput.value.trim();
    if (!text) {
      showToast("Please enter some text to synthesize.", true);
      textInput.focus();
      return;
    }

    const provider = selectedProviderInput.value;
    const voiceId = voiceSelect.value;
    const voiceName = selectedVoiceNameInput.value || voiceId;
    const modelId = modelSelect ? modelSelect.value : "eleven_multilingual_v2";

    const settings =
      provider === "elevenlabs"
        ? {
            stability: parseFloat(stabilitySlider.value),
            similarity_boost: parseFloat(similaritySlider.value),
            style: parseFloat(styleSlider.value),
            use_speaker_boost: speakerBoostChk.checked,
          }
        : {
            rate: edgeRateSelect.value,
            pitch: edgePitchSelect.value,
            volume: edgeVolumeSelect.value,
          };

    // UI state: loading
    generateBtn.disabled = true;
    btnSpinner.classList.remove("hidden");
    btnIcon.classList.add("hidden");
    btnLabel.textContent = "Synthesizing...";
    progressStrip.classList.remove("hidden");
    progressText.textContent = text.length > 2500 ? "Processing long text in chunks..." : "Synthesizing audio...";
    fallbackAlert.classList.add("hidden");

    try {
      const resp = await fetch(generateUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },
        body: JSON.stringify({
          text,
          provider,
          voice_id: voiceId,
          voice_name: voiceName,
          model_id: modelId,
          settings,
        }),
      });

      const data = await resp.json();
      if (data.status === "success" && data.generation) {
        showToast(data.message);

        // Check fallback banner
        if (data.metadata && data.metadata.fallback_occurred) {
          fallbackAlert.classList.remove("hidden");
          document.getElementById("fallback-alert-title").textContent = "ElevenLabs Quota Handover Occurred";
          document.getElementById("fallback-alert-body").textContent =
            "ElevenLabs API quota was reached. Generation seamlessly completed via Microsoft Edge Neural engine.";
        }

        // Load into player
        loadAudioIntoPlayer(data.generation, true);

        // Prepend to history
        prependHistoryItem(data.generation);
      } else {
        showToast(data.message || "Synthesis failed.", true);
      }
    } catch (err) {
      showToast("Generation error: " + err.message, true);
    } finally {
      generateBtn.disabled = false;
      btnSpinner.classList.add("hidden");
      btnIcon.classList.remove("hidden");
      btnLabel.textContent = "Generate Audio";
      progressStrip.classList.add("hidden");
    }
  });

  // --- Audio Player Controller ---
  function loadAudioIntoPlayer(gen, autoPlay = false) {
    if (!gen || !gen.audio_url) return;

    playerPlaceholder.classList.add("hidden");
    playerControls.classList.remove("hidden");

    audioElement.src = gen.audio_url;
    downloadAudioLink.href = gen.audio_url;
    downloadAudioLink.download = `${gen.title || "speech"}.mp3`;

    playerProviderBadge.textContent = gen.provider_used === "elevenlabs" ? "ElevenLabs" : "Microsoft Edge";
    playerProviderBadge.className = `px-2 py-0.5 rounded-full text-[11px] font-medium ${
      gen.provider_used === "elevenlabs" ? "bg-primary/10 text-primary" : "bg-emerald-50 text-emerald-800"
    }`;

    metaVoice.textContent = `Voice: ${gen.voice_name || "Neural"}`;
    metaChars.textContent = `${(gen.character_count || 0).toLocaleString()} chars`;
    metaSize.textContent = formatBytes(gen.file_size_bytes);

    if (playerFullText) {
      playerFullText.textContent = gen.text || "";
    }

    audioElement.load();
    if (autoPlay) {
      audioElement
        .play()
        .then(() => {
          playPauseIcon.textContent = "pause";
        })
        .catch(() => {});
    }
  }

  // Player Text Action Buttons
  if (copyPlayerTextBtn) {
    copyPlayerTextBtn.addEventListener("click", () => {
      copyTextToClipboard(playerFullText ? playerFullText.textContent : "");
    });
  }

  if (loadPlayerTextBtn) {
    loadPlayerTextBtn.addEventListener("click", () => {
      loadTextIntoEditor(playerFullText ? playerFullText.textContent : "");
    });
  }

  // Play / Pause Toggle
  playPauseBtn.addEventListener("click", () => {
    if (audioElement.paused) {
      audioElement.play();
      playPauseIcon.textContent = "pause";
    } else {
      audioElement.pause();
      playPauseIcon.textContent = "play_arrow";
    }
  });

  audioElement.addEventListener("play", () => (playPauseIcon.textContent = "pause"));
  audioElement.addEventListener("pause", () => (playPauseIcon.textContent = "play_arrow"));
  audioElement.addEventListener("ended", () => {
    playPauseIcon.textContent = "play_arrow";
    seekBar.value = 0;
  });

  // Time Updates
  audioElement.addEventListener("timeupdate", () => {
    const cur = audioElement.currentTime;
    const dur = audioElement.duration || 0;
    seekBar.value = cur;
    seekBar.max = dur;
    currentTimeLabel.textContent = formatSeconds(cur);
    durationTimeLabel.textContent = formatSeconds(dur);
  });

  seekBar.addEventListener("input", (e) => {
    audioElement.currentTime = e.target.value;
  });

  // Playback Speed
  document.querySelectorAll(".speed-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".speed-btn").forEach((b) => {
        b.className = "speed-btn px-2 py-1 text-xs rounded hover:bg-surface-container-high text-on-surface-variant";
      });
      btn.className = "speed-btn px-2 py-1 text-xs rounded bg-surface-container-high text-on-surface font-semibold";
      audioElement.playbackRate = parseFloat(btn.dataset.speed);
    });
  });

  // --- History Management ---
  function prependHistoryItem(gen) {
    if (historyEmpty) historyEmpty.remove();

    const item = document.createElement("div");
    item.className =
      "history-item group rounded-lg p-2.5 bg-surface-container-low/60 hover:bg-surface-container-high/60 border border-outline-variant/20 transition-all flex flex-col gap-1.5";
    item.dataset.id = gen.id;
    item.dataset.audioUrl = gen.audio_url;
    item.dataset.voiceName = gen.voice_name;
    item.dataset.provider = gen.provider_used;
    item.dataset.chars = gen.character_count;
    item.dataset.duration = gen.duration_seconds;
    item.dataset.size = gen.file_size_bytes;

    const badgeClass =
      gen.provider_used === "elevenlabs"
        ? "bg-primary/10 text-primary"
        : "bg-emerald-50 dark:bg-emerald-950/40 text-emerald-800 dark:text-emerald-300";

    // Raw unformatted verbatim text stored safely in hidden textarea
    const rawTextarea = document.createElement("textarea");
    rawTextarea.className = "raw-text-content hidden";
    rawTextarea.value = gen.text || "";
    item.appendChild(rawTextarea);

    const header = document.createElement("div");
    header.className = "flex items-start justify-between gap-2";
    header.innerHTML = `
      <p class="text-xs font-medium text-on-surface line-clamp-1 flex-1">${gen.title || "Untitled Audio"}</p>
      <div class="flex items-center gap-1 shrink-0">
        <button type="button" class="play-history-btn p-1 text-primary hover:bg-primary/10 rounded transition-colors" title="Play">
          <span class="material-symbols-outlined text-sm">play_arrow</span>
        </button>
        <button type="button" class="copy-history-btn p-1 text-on-surface-variant hover:text-on-surface rounded transition-colors" title="Copy Text">
          <span class="material-symbols-outlined text-sm">content_copy</span>
        </button>
        <button type="button" class="load-history-btn p-1 text-on-surface-variant hover:text-primary rounded transition-colors" title="Load into Editor">
          <span class="material-symbols-outlined text-sm">edit_note</span>
        </button>
        <a href="${gen.audio_url}" download class="p-1 text-on-surface-variant hover:text-on-surface rounded transition-colors" title="Download">
          <span class="material-symbols-outlined text-sm">download</span>
        </a>
        <button type="button" class="delete-history-btn p-1 text-on-surface-variant hover:text-error rounded transition-colors" title="Delete">
          <span class="material-symbols-outlined text-sm">delete</span>
        </button>
      </div>
    `;
    item.appendChild(header);

    // Expandable Raw Text Preview
    const details = document.createElement("details");
    details.className = "text-preview-details group/text text-[11px]";
    details.innerHTML = `
      <summary class="cursor-pointer text-on-surface-variant hover:text-on-surface flex items-center gap-1 select-none font-medium">
        <span class="material-symbols-outlined text-xs transition-transform group-open/text:rotate-90">chevron_right</span>
        <span>Full Text</span>
      </summary>
      <div class="history-preview-box mt-1 p-2 rounded bg-surface-container-lowest border border-outline-variant/20 whitespace-pre-wrap font-sans text-on-surface select-text max-h-36 overflow-y-auto leading-relaxed"></div>
    `;
    details.querySelector(".history-preview-box").textContent = gen.text || "";
    item.appendChild(details);

    const footer = document.createElement("div");
    footer.className = "flex items-center justify-between text-[11px] text-on-surface-variant pt-0.5 border-t border-outline-variant/10";
    footer.innerHTML = `
      <div class="flex items-center gap-1.5">
        <span class="px-1.5 py-0.2 rounded font-medium ${badgeClass}">
          ${gen.provider_used === "elevenlabs" ? "ElevenLabs" : "Edge-TTS"}
        </span>
        <span>${gen.voice_name}</span>
        <span>•</span>
        <span>${gen.character_count} chars</span>
      </div>
      <span>Just now</span>
    `;
    item.appendChild(footer);

    historyList.prepend(item);
    updateHistoryCount();
  }

  function updateHistoryCount() {
    const items = historyList.querySelectorAll(".history-item");
    if (historyCount) historyCount.textContent = `${items.length} clips`;
  }

  // History delegated events (play, copy, load, delete)
  historyList.addEventListener("click", async (e) => {
    const playBtn = e.target.closest(".play-history-btn");
    const copyBtn = e.target.closest(".copy-history-btn");
    const loadBtn = e.target.closest(".load-history-btn");
    const deleteBtn = e.target.closest(".delete-history-btn");
    const item = e.target.closest(".history-item");

    if (copyBtn && item) {
      const rawTextEl = item.querySelector(".raw-text-content");
      const rawText = rawTextEl ? rawTextEl.value : "";
      copyTextToClipboard(rawText);
      return;
    }

    if (loadBtn && item) {
      const rawTextEl = item.querySelector(".raw-text-content");
      const rawText = rawTextEl ? rawTextEl.value : "";
      loadTextIntoEditor(rawText);
      return;
    }

    if (playBtn && item) {
      const rawTextEl = item.querySelector(".raw-text-content");
      const rawText = rawTextEl ? rawTextEl.value : "";
      const genData = {
        title: item.querySelector("p") ? item.querySelector("p").textContent : "Clip",
        audio_url: item.dataset.audioUrl,
        provider_used: item.dataset.provider,
        voice_name: item.dataset.voiceName,
        text: rawText,
        character_count: parseInt(item.dataset.chars || "0", 10),
        file_size_bytes: parseInt(item.dataset.size || "0", 10),
      };
      loadAudioIntoPlayer(genData, true);
    }

    if (deleteBtn && item) {
      if (!confirm("Are you sure you want to delete this audio clip?")) return;
      const genId = item.dataset.id;
      try {
        const resp = await fetch(`/tools/text_to_speech/api/generations/${genId}/delete/`, {
          method: "POST",
          headers: { "X-CSRFToken": csrfToken },
        });
        const data = await resp.json();
        if (data.status === "success") {
          item.remove();
          updateHistoryCount();
          showToast("Audio clip deleted.");
        }
      } catch (err) {
        showToast("Failed to delete clip: " + err.message, true);
      }
    }
  });

  // Initialize Default State
  const initialProvider = presetSelector && presetSelector.selectedOptions[0] && presetSelector.selectedOptions[0].dataset.provider
    ? presetSelector.selectedOptions[0].dataset.provider
    : "elevenlabs";

  setProvider(initialProvider);
  updateCharCount();
})();
