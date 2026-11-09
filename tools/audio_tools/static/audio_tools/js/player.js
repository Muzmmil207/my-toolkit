/**
 * Pronunciation & Shadowing Player Engine
 * Synchronizes audio playback with continuous SRT transcript highlighting,
 * full shadowing suite (speed, loop cue, auto-pause), and lesson management.
 */

(function () {
  'use strict';

  // DOM Elements
  const audioEl = document.getElementById('player-audio');
  const readerContainer = document.getElementById('reader-container');
  const readerContent = document.getElementById('reader-content');
  const emptyState = document.getElementById('reader-empty-state');
  const activeLessonTitle = document.getElementById('active-lesson-title');
  const progressBadge = document.getElementById('progress-badge');
  const shadowingStatusBadge = document.getElementById('shadowing-status-badge');

  // Audio & SRT File Inputs
  const audioFileInput = document.getElementById('audio-file-input');
  const srtFileInput = document.getElementById('srt-file-input');
  const audioDropzone = document.getElementById('audio-dropzone');
  const srtDropzone = document.getElementById('srt-dropzone');
  const audioFileStatus = document.getElementById('audio-file-status');
  const srtFileStatus = document.getElementById('srt-file-status');
  const loadSampleBtn = document.getElementById('load-sample-btn');

  // Controls
  const playPauseBtn = document.getElementById('play-pause-btn');
  const playPauseIcon = document.getElementById('play-pause-icon');
  const prevCueBtn = document.getElementById('prev-cue-btn');
  const nextCueBtn = document.getElementById('next-cue-btn');
  const skipBackBtn = document.getElementById('skip-back-btn');
  const skipFwdBtn = document.getElementById('skip-fwd-btn');
  const scrubBar = document.getElementById('player-scrub-bar');
  const timeCurrentEl = document.getElementById('time-current');
  const timeTotalEl = document.getElementById('time-total');
  const loopCueBtn = document.getElementById('loop-cue-btn');
  const autoPauseBtn = document.getElementById('auto-pause-btn');
  const speedBtnGroup = document.getElementById('speed-btn-group');

  // Reader extras
  const fontDecBtn = document.getElementById('font-dec-btn');
  const fontIncBtn = document.getElementById('font-inc-btn');
  const searchInput = document.getElementById('reader-search-input');
  const searchCountBadge = document.getElementById('search-count-badge');
  const fullscreenToggleBtn = document.getElementById('fullscreen-toggle-btn');
  const readerCard = document.getElementById('reader-card');

  // Save Modal
  const saveLessonBtn = document.getElementById('save-lesson-btn');
  const saveModal = document.getElementById('save-modal');
  const saveModalClose = document.getElementById('save-modal-close');
  const saveForm = document.getElementById('save-lesson-form');
  const saveTitleInput = document.getElementById('save-lesson-title');
  const saveSubmitBtn = document.getElementById('save-submit-btn');

  // State
  let cues = [];
  let activeCueIndex = -1;
  let isLoopingCue = false;
  let isAutoPause = false;
  let waitingUserResume = false;
  let currentAudioFile = null;
  let currentSrtFile = null;
  let currentSrtText = '';
  let lessonTitle = 'Untitled Practice';
  let fontSizes = ['text-sm leading-relaxed', 'text-base leading-relaxed', 'text-lg leading-loose', 'text-xl leading-loose'];
  let currentFontSizeIdx = 1; // default 16px
  let isUserManualScrolling = false;
  let userScrollTimeout = null;
  let lastTickTime = 0;
  let audioObjectUrl = null;

  // Configuration passed from template
  const configEl = document.getElementById('player-config');
  const sampleAudioUrl = configEl ? configEl.dataset.sampleAudio : '';
  const sampleSrtUrl = configEl ? configEl.dataset.sampleSrt : '';
  const csrfToken = configEl ? configEl.dataset.csrf : '';

  /* ==========================================================================
     1. Initialization & Event Listeners
     ========================================================================== */
  function init() {
    setupFileInputs();
    setupDropzones();
    setupAudioEvents();
    setupPlayerControls();
    setupReaderControls();
    setupSaveModal();
    setupKeyboardShortcuts();
    setupSavedLessonsActions();

    // Cue interaction listeners are bound once; the transcript DOM is re-rendered on every load.
    if (readerContent) {
      readerContent.addEventListener('click', handleCueClick);
      readerContent.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && e.target.classList.contains('cue-span')) {
          handleCueClick(e);
        }
      });
    }

    // Track user scroll to prevent autoscroll fight
    if (readerContainer) {
      readerContainer.addEventListener('scroll', () => {
        isUserManualScrolling = true;
        clearTimeout(userScrollTimeout);
        userScrollTimeout = setTimeout(() => {
          isUserManualScrolling = false;
        }, 1200);
      }, { passive: true });
    }
  }

  /* ==========================================================================
     2. File Loading & Drag and Drop
     ========================================================================== */
  function setupFileInputs() {
    if (audioFileInput) {
      audioFileInput.addEventListener('change', (e) => {
        const file = e.target.files && e.target.files[0];
        if (file) loadAudioFile(file);
      });
    }

    if (srtFileInput) {
      srtFileInput.addEventListener('change', (e) => {
        const file = e.target.files && e.target.files[0];
        if (file) loadSrtFile(file);
      });
    }

    if (loadSampleBtn) {
      loadSampleBtn.addEventListener('click', loadSampleLesson);
    }
  }

  function setupDropzones() {
    const attachDropzone = (zone, onFile) => {
      if (!zone) return;
      ['dragenter', 'dragover'].forEach(name => {
        zone.addEventListener(name, (e) => {
          e.preventDefault();
          e.stopPropagation();
          zone.classList.add('border-primary', 'bg-primary/5');
        });
      });

      ['dragleave', 'drop'].forEach(name => {
        zone.addEventListener(name, (e) => {
          e.preventDefault();
          e.stopPropagation();
          zone.classList.remove('border-primary', 'bg-primary/5');
        });
      });

      zone.addEventListener('drop', (e) => {
        const files = e.dataTransfer && e.dataTransfer.files;
        if (files && files.length > 0) onFile(files[0]);
      });
    };

    attachDropzone(audioDropzone, (file) => loadAudioFile(file));
    attachDropzone(srtDropzone, (file) => loadSrtFile(file));
  }

  function releaseAudioObjectUrl() {
    if (audioObjectUrl) {
      URL.revokeObjectURL(audioObjectUrl);
      audioObjectUrl = null;
    }
  }

  function setAudioSource(url) {
    releaseAudioObjectUrl();
    lastTickTime = 0;
    audioEl.src = url;
    audioEl.load();
  }

  function setAudioBlobSource(blob) {
    releaseAudioObjectUrl();
    audioObjectUrl = URL.createObjectURL(blob);
    lastTickTime = 0;
    audioEl.src = audioObjectUrl;
    audioEl.load();
  }

  function seekTo(seconds) {
    audioEl.currentTime = seconds;
    lastTickTime = audioEl.currentTime;
  }

  function loadAudioFile(file) {
    currentAudioFile = file;
    setAudioBlobSource(file);

    if (audioFileStatus) {
      audioFileStatus.innerHTML = `
        <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-emerald-50 text-emerald-800 text-xs font-medium border border-emerald-200">
          <span class="material-symbols-outlined text-sm text-emerald-600">check_circle</span>
          <span class="truncate max-w-[180px]">${escapeHtml(file.name)}</span>
        </span>
      `;
    }

    if (!lessonTitle || lessonTitle === 'Untitled Practice') {
      const nameWithoutExt = file.name.replace(/\.[^/.]+$/, '');
      updateLessonTitle(nameWithoutExt);
    }

    checkReadyToPlay();
  }

  function loadSrtFile(file) {
    currentSrtFile = file;
    const reader = new FileReader();
    reader.onload = function (e) {
      const text = e.target.result;
      processSrtContent(text, file.name);
    };
    reader.readAsText(file);
  }

  function loadSampleLesson() {
    if (!sampleAudioUrl || !sampleSrtUrl) return;

    loadSampleBtn.disabled = true;
    loadSampleBtn.classList.add('opacity-75');

    // Fetch both assets so the demo can be saved like any uploaded lesson.
    Promise.all([
      fetch(sampleSrtUrl).then(res => {
        if (!res.ok) throw new Error('Sample SRT could not be loaded');
        return res.text();
      }),
      fetch(sampleAudioUrl).then(res => {
        if (!res.ok) throw new Error('Sample audio could not be loaded');
        return res.blob();
      })
    ])
      .then(([srtText, audioBlob]) => {
        currentSrtFile = null;
        currentAudioFile = new File([audioBlob], 'sample_speech.wav', { type: 'audio/wav' });
        setAudioBlobSource(audioBlob);

        processSrtContent(srtText, 'sample_speech.srt');
        updateLessonTitle('English Pronunciation Masterclass (Sample)');

        if (audioFileStatus) {
          audioFileStatus.innerHTML = `
            <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-emerald-50 text-emerald-800 text-xs font-medium border border-emerald-200">
              <span class="material-symbols-outlined text-sm text-emerald-600">check_circle</span>
              <span>sample_speech.wav</span>
            </span>
          `;
        }

        checkReadyToPlay();
      })
      .catch(err => {
        console.error('Error loading sample:', err);
        alert('Could not load sample lesson files.');
      })
      .finally(() => {
        loadSampleBtn.disabled = false;
        loadSampleBtn.classList.remove('opacity-75');
      });
  }

  function processSrtContent(rawText, sourceName) {
    currentSrtText = rawText;
    cues = window.SrtParser.parse(rawText);

    // A new transcript invalidates any cue highlighted from the previous lesson.
    activeCueIndex = -1;
    waitingUserResume = false;

    if (srtFileStatus) {
      srtFileStatus.innerHTML = `
        <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-emerald-50 text-emerald-800 text-xs font-medium border border-emerald-200">
          <span class="material-symbols-outlined text-sm text-emerald-600">check_circle</span>
          <span class="truncate max-w-[180px]">${escapeHtml(sourceName)} (${cues.length} cues)</span>
        </span>
      `;
    }

    renderContinuousTranscript();
    updateProgressDisplay();
    checkReadyToPlay();
  }

  function updateLessonTitle(title) {
    lessonTitle = title;
    if (activeLessonTitle) activeLessonTitle.textContent = title;
    if (saveTitleInput && (!saveTitleInput.value || saveTitleInput.value === 'Untitled Practice')) {
      saveTitleInput.value = title;
    }
  }

  function checkReadyToPlay() {
    const isAudioLoaded = Boolean(audioEl.src);
    const isSrtLoaded = cues.length > 0;

    if (playPauseBtn) {
      playPauseBtn.disabled = !isAudioLoaded;
      playPauseBtn.classList.toggle('opacity-50', !isAudioLoaded);
      playPauseBtn.classList.toggle('cursor-not-allowed', !isAudioLoaded);
    }

    if (isAudioLoaded && isSrtLoaded) {
      updateShadowingBadge('Ready to practice', 'neutral');
    }
  }

  /* ==========================================================================
     3. Continuous Transcript Rendering & Click-to-Seek
     ========================================================================== */
  function renderContinuousTranscript() {
    if (!readerContent) return;

    if (cues.length === 0) {
      if (emptyState) emptyState.classList.remove('hidden');
      readerContent.classList.add('hidden');
      readerContent.innerHTML = '';
      return;
    }

    if (emptyState) emptyState.classList.add('hidden');
    readerContent.classList.remove('hidden');

    // Build paragraphs with continuous sentences
    // Group cues into natural paragraph chunks of 3-5 sentences for readable flow
    let html = '';
    const chunkSize = 4;
    for (let i = 0; i < cues.length; i += chunkSize) {
      const chunk = cues.slice(i, i + chunkSize);
      html += '<p class="mb-4 leading-relaxed">';
      for (const cue of chunk) {
        const cueIdx = cue.index - 1;
        html += `
          <span
            id="cue-${cueIdx}"
            class="cue-span inline cursor-pointer rounded px-1.5 py-0.5 mx-0.5 transition-all duration-150 hover:bg-primary/10 hover:text-primary focus:outline-none"
            data-index="${cueIdx}"
            data-start="${cue.start}"
            data-end="${cue.end}"
            tabindex="0"
            title="Click to jump to ${window.SrtParser.secondsToTimecode(cue.start)}"
          >${escapeHtml(cue.text)}</span>
        `;
      }
      html += '</p>';
    }

    readerContent.innerHTML = html;
    applyFontSize();
  }

  function handleCueClick(e) {
    const span = e.target.closest('.cue-span');
    if (!span) return;

    const startSec = parseFloat(span.dataset.start);
    const cueIdx = parseInt(span.dataset.index, 10);

    if (isNaN(startSec)) return;

    waitingUserResume = false;
    seekTo(startSec);
    setActiveCue(cueIdx, true);

    if (audioEl.paused) {
      audioEl.play().catch(console.error);
    }
  }

  function setActiveCue(index, shouldScroll = true) {
    if (activeCueIndex === index) return;

    // Remove active styles from previous cue
    if (activeCueIndex !== -1) {
      const prevEl = document.getElementById(`cue-${activeCueIndex}`);
      if (prevEl) {
        prevEl.classList.remove(
          'active-cue',
          'bg-primary/15',
          'text-on-surface',
          'font-semibold',
          'ring-1',
          'ring-primary/40',
          'shadow-xs'
        );
      }
    }

    activeCueIndex = index;

    // Apply active styles to new cue
    if (activeCueIndex !== -1) {
      const curEl = document.getElementById(`cue-${activeCueIndex}`);
      if (curEl) {
        curEl.classList.add(
          'active-cue',
          'bg-primary/15',
          'text-on-surface',
          'font-semibold',
          'ring-1',
          'ring-primary/40',
          'shadow-xs'
        );

        if (shouldScroll && !isUserManualScrolling && readerContainer) {
          curEl.scrollIntoView({
            behavior: 'smooth',
            block: 'center',
            inline: 'nearest'
          });
        }
      }
    }

    updateProgressDisplay();
  }

  function updateProgressDisplay() {
    if (!progressBadge) return;
    if (cues.length === 0) {
      progressBadge.textContent = '0 / 0';
      return;
    }
    const currentNum = activeCueIndex >= 0 ? activeCueIndex + 1 : 0;
    const pct = Math.round((currentNum / cues.length) * 100);
    progressBadge.textContent = `Sentence ${currentNum} of ${cues.length} (${pct}%)`;
  }

  function updateShadowingBadge(text, state = 'neutral') {
    if (!shadowingStatusBadge) return;
    shadowingStatusBadge.textContent = text;

    shadowingStatusBadge.className = 'px-2.5 py-0.5 rounded-full text-xs font-medium inline-flex items-center gap-1.5 transition-colors shadow-xs ';
    if (state === 'loop') {
      shadowingStatusBadge.className += 'bg-amber-100 text-amber-900 border border-amber-300';
    } else if (state === 'paused') {
      shadowingStatusBadge.className += 'bg-purple-100 text-purple-900 border border-purple-300 animate-pulse';
    } else if (state === 'playing') {
      shadowingStatusBadge.className += 'bg-emerald-100 text-emerald-900 border border-emerald-300';
    } else {
      shadowingStatusBadge.className += 'bg-surface-container-high text-on-surface-variant border border-outline-variant/40';
    }
  }

  /* ==========================================================================
     4. Audio Playback & Synchronization Engine
     ========================================================================== */
  function setupAudioEvents() {
    if (!audioEl) return;

    audioEl.addEventListener('play', () => {
      if (playPauseIcon) playPauseIcon.textContent = 'pause';
      waitingUserResume = false;
      if (isLoopingCue) {
        updateShadowingBadge('Looping active sentence', 'loop');
      } else {
        updateShadowingBadge('Playing & shadowing', 'playing');
      }
    });

    audioEl.addEventListener('pause', () => {
      if (playPauseIcon) playPauseIcon.textContent = 'play_arrow';
      if (waitingUserResume) {
        updateShadowingBadge('Shadowing pause: Speak aloud, then press Space', 'paused');
      } else {
        updateShadowingBadge('Paused', 'neutral');
      }
    });

    audioEl.addEventListener('timeupdate', handleAudioTimeUpdate);

    // Keep the tick baseline in sync after user seeks so loop/auto-pause only
    // trigger on real playback crossings, not on jumps.
    audioEl.addEventListener('seeking', () => {
      lastTickTime = audioEl.currentTime;
    });

    audioEl.addEventListener('loadedmetadata', () => {
      if (timeTotalEl) {
        timeTotalEl.textContent = window.SrtParser.formatMinutesSeconds(audioEl.duration);
      }
      if (scrubBar) {
        scrubBar.max = audioEl.duration || 100;
      }
    });

    audioEl.addEventListener('ended', () => {
      if (playPauseIcon) playPauseIcon.textContent = 'play_arrow';
      updateShadowingBadge('Completed lesson', 'neutral');
    });
  }

  function handleAudioTimeUpdate() {
    const curTime = audioEl.currentTime;
    const prevTime = lastTickTime;
    lastTickTime = curTime;

    // Update time indicators & scrub bar
    if (timeCurrentEl) {
      timeCurrentEl.textContent = window.SrtParser.formatMinutesSeconds(curTime);
    }
    if (scrubBar && !scrubBar.matches(':active')) {
      scrubBar.value = curTime;
    }

    if (cues.length === 0) return;

    // 1. Loop the active cue when playback actually crosses its end.
    //    Comparing prevTime avoids snapping back after a manual seek.
    if (isLoopingCue && activeCueIndex >= 0 && activeCueIndex < cues.length) {
      const curCue = cues[activeCueIndex];
      if (prevTime < curCue.end && curTime >= curCue.end) {
        seekTo(curCue.start);
        return;
      }
    }

    // 2. Auto-pause once, when playback crosses the end of the active cue.
    if (isAutoPause && !isLoopingCue && activeCueIndex >= 0 && activeCueIndex < cues.length && !waitingUserResume) {
      const curCue = cues[activeCueIndex];
      const pauseAt = curCue.end - 0.04;
      if (prevTime < pauseAt && curTime >= pauseAt) {
        audioEl.pause();
        waitingUserResume = true;
        updateShadowingBadge('Shadowing pause: Speak aloud, then press Space to continue', 'paused');
        return;
      }
    }

    // 3. Find and update active cue based on current time
    const foundIdx = window.SrtParser.findCueIndexAtTime(cues, curTime);
    if (foundIdx !== -1 && foundIdx !== activeCueIndex) {
      setActiveCue(foundIdx, true);
    }
  }

  /* ==========================================================================
     5. Player Controls & Shadowing Actions
     ========================================================================== */
  function setupPlayerControls() {
    if (playPauseBtn) {
      playPauseBtn.addEventListener('click', togglePlayPause);
    }

    if (skipBackBtn) {
      skipBackBtn.addEventListener('click', () => {
        seekTo(Math.max(0, audioEl.currentTime - 3));
      });
    }

    if (skipFwdBtn) {
      skipFwdBtn.addEventListener('click', () => {
        seekTo(Math.min(audioEl.duration || 9999, audioEl.currentTime + 3));
      });
    }

    if (prevCueBtn) {
      prevCueBtn.addEventListener('click', jumpToPrevCue);
    }

    if (nextCueBtn) {
      nextCueBtn.addEventListener('click', jumpToNextCue);
    }

    if (scrubBar) {
      scrubBar.addEventListener('input', () => {
        seekTo(parseFloat(scrubBar.value) || 0);
      });
    }

    if (loopCueBtn) {
      loopCueBtn.addEventListener('click', toggleLoopCue);
    }

    if (autoPauseBtn) {
      autoPauseBtn.addEventListener('click', toggleAutoPause);
    }

    if (speedBtnGroup) {
      speedBtnGroup.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-speed]');
        if (!btn) return;
        const rate = parseFloat(btn.dataset.speed);
        setPlaybackSpeed(rate);
      });
    }
  }

  function togglePlayPause() {
    if (!audioEl.src) return;
    if (audioEl.paused) {
      if (waitingUserResume && activeCueIndex < cues.length - 1) {
        // Resume from auto-pause by moving to next cue
        waitingUserResume = false;
        jumpToNextCue();
      } else {
        waitingUserResume = false;
        audioEl.play().catch(console.error);
      }
    } else {
      audioEl.pause();
    }
  }

  function jumpToPrevCue() {
    if (cues.length === 0) return;
    let targetIdx = activeCueIndex - 1;
    if (targetIdx < 0) targetIdx = 0;

    waitingUserResume = false;
    seekTo(cues[targetIdx].start);
    setActiveCue(targetIdx, true);
    if (audioEl.paused) audioEl.play().catch(console.error);
  }

  function jumpToNextCue() {
    if (cues.length === 0) return;
    let targetIdx = activeCueIndex + 1;
    if (targetIdx >= cues.length) targetIdx = cues.length - 1;

    waitingUserResume = false;
    seekTo(cues[targetIdx].start);
    setActiveCue(targetIdx, true);
    if (audioEl.paused) audioEl.play().catch(console.error);
  }

  function toggleLoopCue() {
    isLoopingCue = !isLoopingCue;
    if (loopCueBtn) {
      loopCueBtn.classList.toggle('bg-primary', isLoopingCue);
      loopCueBtn.classList.toggle('text-on-primary', isLoopingCue);
      loopCueBtn.classList.toggle('bg-surface-container-high', !isLoopingCue);
      loopCueBtn.classList.toggle('text-on-surface', !isLoopingCue);
    }

    if (isLoopingCue) {
      // Disallow simultaneous auto-pause to avoid conflicting loops
      if (isAutoPause) toggleAutoPause();
      updateShadowingBadge('Loop sentence mode enabled', 'loop');
    } else {
      updateShadowingBadge(audioEl.paused ? 'Paused' : 'Playing', audioEl.paused ? 'neutral' : 'playing');
    }
  }

  function toggleAutoPause() {
    isAutoPause = !isAutoPause;
    if (autoPauseBtn) {
      autoPauseBtn.classList.toggle('bg-primary', isAutoPause);
      autoPauseBtn.classList.toggle('text-on-primary', isAutoPause);
      autoPauseBtn.classList.toggle('bg-surface-container-high', !isAutoPause);
      autoPauseBtn.classList.toggle('text-on-surface', !isAutoPause);
    }

    if (isAutoPause) {
      if (isLoopingCue) toggleLoopCue();
      updateShadowingBadge('Auto-pause after sentence enabled', 'paused');
    } else {
      waitingUserResume = false;
      updateShadowingBadge(audioEl.paused ? 'Paused' : 'Playing', audioEl.paused ? 'neutral' : 'playing');
    }
  }

  function setPlaybackSpeed(rate) {
    if (!audioEl || isNaN(rate)) return;
    audioEl.playbackRate = rate;

    if (speedBtnGroup) {
      speedBtnGroup.querySelectorAll('[data-speed]').forEach(b => {
        const isCurrent = Math.abs(parseFloat(b.dataset.speed) - rate) < 0.01;
        b.classList.toggle('bg-primary', isCurrent);
        b.classList.toggle('text-on-primary', isCurrent);
        b.classList.toggle('bg-surface-container', !isCurrent);
        b.classList.toggle('text-on-surface-variant', !isCurrent);
      });
    }
  }

  /* ==========================================================================
     6. Reader Controls (Font size, Search, Fullscreen)
     ========================================================================== */
  function setupReaderControls() {
    if (fontDecBtn) {
      fontDecBtn.addEventListener('click', () => {
        if (currentFontSizeIdx > 0) {
          currentFontSizeIdx--;
          applyFontSize();
        }
      });
    }

    if (fontIncBtn) {
      fontIncBtn.addEventListener('click', () => {
        if (currentFontSizeIdx < fontSizes.length - 1) {
          currentFontSizeIdx++;
          applyFontSize();
        }
      });
    }

    if (searchInput) {
      searchInput.addEventListener('input', handleTranscriptSearch);
    }

    if (fullscreenToggleBtn && readerCard) {
      fullscreenToggleBtn.addEventListener('click', toggleReaderFullscreen);
    }

    document.addEventListener('fullscreenchange', syncFullscreenIcon);
  }

  function applyFontSize() {
    if (!readerContent) return;
    fontSizes.forEach(cls => readerContent.classList.remove(...cls.split(' ')));
    readerContent.classList.add(...fontSizes[currentFontSizeIdx].split(' '));
  }

  function handleTranscriptSearch() {
    const query = searchInput.value.trim().toLowerCase();
    const spans = readerContent.querySelectorAll('.cue-span');

    if (!query) {
      if (searchCountBadge) searchCountBadge.textContent = '';
      spans.forEach(s => s.classList.remove('bg-yellow-200/50', 'dark:bg-yellow-900/40'));
      return;
    }

    let matchCount = 0;
    let firstMatchSpan = null;

    spans.forEach(span => {
      const text = span.textContent.toLowerCase();
      if (text.includes(query)) {
        span.classList.add('bg-yellow-200/50', 'dark:bg-yellow-900/40');
        matchCount++;
        if (!firstMatchSpan) firstMatchSpan = span;
      } else {
        span.classList.remove('bg-yellow-200/50', 'dark:bg-yellow-900/40');
      }
    });

    if (searchCountBadge) {
      searchCountBadge.textContent = matchCount > 0 ? `${matchCount} found` : 'No matches';
    }

    if (firstMatchSpan) {
      firstMatchSpan.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
  }

  function toggleReaderFullscreen() {
    if (!document.fullscreenElement) {
      if (!readerCard.requestFullscreen) return;
      readerCard.requestFullscreen().catch(err => {
        console.warn('Fullscreen request failed:', err);
      });
    } else if (document.exitFullscreen) {
      document.exitFullscreen().catch(console.error);
    }
  }

  function syncFullscreenIcon() {
    const icon = fullscreenToggleBtn && fullscreenToggleBtn.querySelector('.material-symbols-outlined');
    if (icon) icon.textContent = document.fullscreenElement ? 'fullscreen_exit' : 'fullscreen';
  }

  /* ==========================================================================
     7. Keyboard Shortcuts
     ========================================================================== */
  function setupKeyboardShortcuts() {
    window.addEventListener('keydown', (e) => {
      // Don't trigger shortcuts when the user is typing or activating a control.
      const tag = e.target.tagName;
      if (['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON', 'A'].includes(tag) || e.target.isContentEditable) return;

      switch (e.key) {
        case ' ':
          e.preventDefault();
          togglePlayPause();
          break;
        case 'ArrowLeft':
          e.preventDefault();
          seekTo(Math.max(0, audioEl.currentTime - 3));
          break;
        case 'ArrowRight':
          e.preventDefault();
          seekTo(Math.min(audioEl.duration || 9999, audioEl.currentTime + 3));
          break;
        case '[':
          e.preventDefault();
          jumpToPrevCue();
          break;
        case ']':
          e.preventDefault();
          jumpToNextCue();
          break;
        case 'l':
        case 'L':
          e.preventDefault();
          toggleLoopCue();
          break;
        case 'p':
        case 'P':
          e.preventDefault();
          toggleAutoPause();
          break;
      }
    });
  }

  /* ==========================================================================
     8. Lesson Persistence: Save & Load Lessons
     ========================================================================== */
  function setupSaveModal() {
    if (saveLessonBtn && saveModal) {
      saveLessonBtn.addEventListener('click', () => {
        if (!currentAudioFile || !currentSrtText) {
          alert('Please load an audio file and an SRT transcript first before saving.');
          return;
        }
        if (saveTitleInput) saveTitleInput.value = lessonTitle;
        saveModal.classList.remove('hidden');
      });
    }

    if (saveModalClose && saveModal) {
      saveModalClose.addEventListener('click', () => saveModal.classList.add('hidden'));
    }

    if (saveForm) {
      saveForm.addEventListener('submit', handleSaveLessonSubmit);
    }
  }

  function handleSaveLessonSubmit(e) {
    e.preventDefault();
    if (!currentAudioFile) {
      alert('Audio file missing. Please select an audio file.');
      return;
    }

    const title = (saveTitleInput && saveTitleInput.value.trim()) || lessonTitle || 'Untitled Practice';
    const formData = new FormData();
    formData.append('title', title);
    formData.append('audio_file', currentAudioFile);

    // If srt is a File object, append it. If not, create a Blob from currentSrtText
    if (currentSrtFile instanceof File) {
      formData.append('srt_file', currentSrtFile);
    } else {
      const srtBlob = new Blob([currentSrtText], { type: 'text/plain' });
      formData.append('srt_file', srtBlob, `${title.replace(/\s+/g, '_')}.srt`);
    }

    formData.append('duration_seconds', audioEl.duration || 0);
    formData.append('cue_count', cues.length);

    if (saveSubmitBtn) {
      saveSubmitBtn.disabled = true;
      saveSubmitBtn.textContent = 'Saving...';
    }

    fetch('/tools/pronunciation_player/save/', {
      method: 'POST',
      headers: {
        'X-CSRFToken': csrfToken,
        'X-Requested-With': 'XMLHttpRequest',
      },
      body: formData,
    })
      .then(res => res.json())
      .then(data => {
        if (data.success) {
          saveModal.classList.add('hidden');
          updateLessonTitle(data.lesson.title);
          addLessonToSavedList(data.lesson);
          alert('Lesson saved to your toolkit library!');
        } else {
          alert('Failed to save lesson: ' + JSON.stringify(data.errors));
        }
      })
      .catch(err => {
        console.error('Error saving lesson:', err);
        alert('An error occurred while saving.');
      })
      .finally(() => {
        if (saveSubmitBtn) {
          saveSubmitBtn.disabled = false;
          saveSubmitBtn.textContent = 'Save Lesson';
        }
      });
  }

  function setupSavedLessonsActions() {
    const listEl = document.getElementById('saved-lessons-list');
    if (!listEl) return;

    listEl.addEventListener('click', (e) => {
      const loadBtn = e.target.closest('[data-load-lesson]');
      const deleteBtn = e.target.closest('[data-delete-lesson]');

      if (loadBtn) {
        const id = loadBtn.dataset.loadLesson;
        loadSavedLesson(id);
      } else if (deleteBtn) {
        const id = deleteBtn.dataset.deleteLesson;
        deleteSavedLesson(id);
      }
    });
  }

  function loadSavedLesson(lessonId) {
    fetch(`/tools/pronunciation_player/lesson/${lessonId}/?content=1`)
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then(data => {
        if (data.success && data.lesson) {
          const l = data.lesson;

          // Saved audio lives on the server; there is no local File to re-save.
          currentAudioFile = null;
          currentSrtFile = null;

          updateLessonTitle(l.title);
          setAudioSource(l.audio_url);

          if (audioFileStatus) {
            audioFileStatus.innerHTML = `
              <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-emerald-50 text-emerald-800 text-xs font-medium border border-emerald-200">
                <span class="material-symbols-outlined text-sm text-emerald-600">check_circle</span>
                <span class="truncate max-w-[180px]">${escapeHtml(l.title)}</span>
              </span>
            `;
          }

          // Process SRT
          if (l.srt_content) {
            processSrtContent(l.srt_content, `${l.title} (Saved)`);
          } else if (l.srt_url) {
            fetch(l.srt_url)
              .then(r => {
                if (!r.ok) throw new Error(`HTTP ${r.status}`);
                return r.text();
              })
              .then(text => processSrtContent(text, `${l.title} (Saved)`))
              .catch(err => console.error('Error loading saved transcript:', err));
          } else {
            processSrtContent('', `${l.title} (Saved)`);
          }

          checkReadyToPlay();
        }
      })
      .catch(err => console.error('Error loading saved lesson:', err));
  }

  function deleteSavedLesson(lessonId) {
    if (!confirm('Are you sure you want to delete this saved lesson?')) return;

    fetch(`/tools/pronunciation_player/lesson/${lessonId}/delete/`, {
      method: 'POST',
      headers: {
        'X-CSRFToken': csrfToken,
        'X-Requested-With': 'XMLHttpRequest',
      },
    })
      .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then(data => {
        if (data.success) {
          const item = document.getElementById(`saved-lesson-${lessonId}`);
          if (item) item.remove();
          updateLibraryCount();
        }
      })
      .catch(err => console.error('Error deleting lesson:', err));
  }

  function addLessonToSavedList(lesson) {
    const listEl = document.getElementById('saved-lessons-list');
    const emptyNotice = document.getElementById('saved-lessons-empty');
    if (emptyNotice) emptyNotice.remove();
    if (!listEl) return;

    const li = document.createElement('div');
    li.id = `saved-lesson-${lesson.id}`;
    li.className = 'flex items-center justify-between p-2.5 rounded-lg bg-surface-container-low hover:bg-surface-container border border-outline-variant/30 text-xs transition-colors';
    li.innerHTML = `
      <div class="flex flex-col truncate pr-2">
        <span class="font-medium text-on-surface truncate">${escapeHtml(lesson.title)}</span>
        <span class="text-outline text-[11px]">${lesson.cue_count} cues · ${lesson.created_at}</span>
      </div>
      <div class="flex items-center gap-1.5 shrink-0">
        <button type="button" data-load-lesson="${lesson.id}" class="px-2 py-1 bg-primary text-on-primary rounded text-xs font-medium hover:bg-primary-container transition-colors shadow-xs">
          Load
        </button>
        <button type="button" data-delete-lesson="${lesson.id}" class="p-1 text-outline hover:text-error rounded transition-colors" title="Delete lesson">
          <span class="material-symbols-outlined text-sm">delete</span>
        </button>
      </div>
    `;
    listEl.prepend(li);
    updateLibraryCount();
  }

  function updateLibraryCount() {
    const countEl = document.getElementById('library-count');
    const listEl = document.getElementById('saved-lessons-list');
    if (!countEl || !listEl) return;
    countEl.textContent = String(listEl.querySelectorAll('[data-load-lesson]').length);
  }

  function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
  }

  // Auto initialize on DOMContentLoaded
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
