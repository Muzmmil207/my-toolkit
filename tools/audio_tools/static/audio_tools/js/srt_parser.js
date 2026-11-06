/**
 * Pronunciation & Shadowing Player - SRT Subtitle Parser
 * Robust client-side parser converting standard SRT / WebVTT files into timed cues.
 */

window.SrtParser = (function () {
  'use strict';

  /**
   * Parse timestamp string (HH:MM:SS,mmm or HH:MM:SS.mmm) into seconds.
   * @param {string} tc 
   * @returns {number}
   */
  function timecodeToSeconds(tc) {
    if (!tc) return 0;
    const clean = tc.trim().replace(',', '.');
    const parts = clean.split(':');
    if (parts.length === 3) {
      const h = parseFloat(parts[0]) || 0;
      const m = parseFloat(parts[1]) || 0;
      const s = parseFloat(parts[2]) || 0;
      return h * 3600 + m * 60 + s;
    } else if (parts.length === 2) {
      const m = parseFloat(parts[0]) || 0;
      const s = parseFloat(parts[1]) || 0;
      return m * 60 + s;
    }
    return parseFloat(clean) || 0;
  }

  /**
   * Format seconds to HH:MM:SS,mmm.
   * @param {number} sec 
   * @returns {string}
   */
  function secondsToTimecode(sec) {
    if (isNaN(sec) || sec < 0) sec = 0;
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    const s = Math.floor(sec % 60);
    const ms = Math.floor((sec - Math.floor(sec)) * 1000);
    return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')},${String(ms).padStart(3, '0')}`;
  }

  /**
   * Format seconds to MM:SS display format.
   * @param {number} sec 
   * @returns {string}
   */
  function formatMinutesSeconds(sec) {
    if (isNaN(sec) || sec < 0) sec = 0;
    const m = Math.floor(sec / 60);
    const s = Math.floor(sec % 60);
    return `${m}:${String(s).padStart(2, '0')}`;
  }

  /**
   * Parse SRT string into an array of cue objects.
   * @param {string} rawSrt 
   * @returns {Array<{index: number, start: number, end: number, text: string}>}
   */
  function parse(rawSrt) {
    if (!rawSrt || typeof rawSrt !== 'string') return [];

    // Strip BOM and normalize line breaks
    let text = rawSrt.replace(/^\uFEFF/, '').replace(/\r\n/g, '\n').replace(/\r/g, '\n');

    // Remove WebVTT header if present
    if (text.startsWith('WEBVTT')) {
      text = text.replace(/^WEBVTT[^\n]*\n+/g, '');
    }

    const blocks = text.trim().split(/\n\s*\n+/);
    const cues = [];
    let cueIndex = 1;

    for (const block of blocks) {
      const lines = block.split('\n').map(l => l.trim()).filter(Boolean);
      if (lines.length === 0) continue;

      let timeLineIdx = -1;
      for (let i = 0; i < lines.length; i++) {
        if (lines[i].includes('-->')) {
          timeLineIdx = i;
          break;
        }
      }

      if (timeLineIdx === -1) continue;

      const timeLine = lines[timeLineIdx];
      const timeParts = timeLine.split('-->');
      if (timeParts.length !== 2) continue;

      // Extract optional WebVTT styling / settings after end timecode
      const endTc = timeParts[1].trim().split(/\s+/)[0];
      const startSec = timecodeToSeconds(timeParts[0]);
      const endSec = timecodeToSeconds(endTc);

      if (isNaN(startSec) || isNaN(endSec) || endSec <= startSec) continue;

      const textLines = lines.slice(timeLineIdx + 1);
      // Strip formatting tags like <i>, <b>, <font color="...">, etc.
      const rawCueText = textLines.join(' ').replace(/<[^>]+>/g, '').trim();

      if (rawCueText) {
        cues.push({
          index: cueIndex++,
          start: Math.round(startSec * 1000) / 1000,
          end: Math.round(endSec * 1000) / 1000,
          text: rawCueText
        });
      }
    }

    return cues;
  }

  /**
   * Fast binary search to find cue containing currentTime.
   * Returns index in cues array, or -1 if none matches.
   * @param {Array} cues 
   * @param {number} time 
   * @returns {number}
   */
  function findCueIndexAtTime(cues, time) {
    if (!cues || cues.length === 0) return -1;
    let low = 0;
    let high = cues.length - 1;

    while (low <= high) {
      const mid = Math.floor((low + high) / 2);
      const cue = cues[mid];

      if (time >= cue.start && time <= cue.end) {
        return mid;
      } else if (time < cue.start) {
        high = mid - 1;
      } else {
        low = mid + 1;
      }
    }
    return -1;
  }

  return {
    parse,
    timecodeToSeconds,
    secondsToTimecode,
    formatMinutesSeconds,
    findCueIndexAtTime
  };
})();
