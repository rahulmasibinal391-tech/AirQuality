/**
 * AirWise — aqi-utils.js
 * Pure, DOM-free helpers shared by the browser app and the Node test suite.
 * Loaded before app.js; exposes `window.AirWiseUtils` in the browser and
 * `module.exports` in Node.
 */

'use strict';

(function (root) {
  const AQI_CATEGORIES = {
    good:           { label: 'Good',                           icon: '✅', cssClass: 'cat-good' },
    moderate:       { label: 'Moderate',                       icon: '🟡', cssClass: 'cat-moderate' },
    sensitive:      { label: 'Unhealthy for Sensitive Groups', icon: '🟠', cssClass: 'cat-sensitive' },
    unhealthy:      { label: 'Unhealthy',                      icon: '🔴', cssClass: 'cat-unhealthy' },
    very_unhealthy: { label: 'Very Unhealthy',                 icon: '🟣', cssClass: 'cat-very-unhealthy' },
    hazardous:      { label: 'Hazardous',                      icon: '⚫', cssClass: 'cat-hazardous' },
  };

  const TREND_LABELS = {
    improving: { icon: '📉', text: 'Improving' },
    worsening: { icon: '📈', text: 'Worsening' },
    stable:    { icon: '➖', text: 'Stable' },
    unknown:   { icon: '❔', text: 'Trend unknown' },
  };

  /** Categorise a numeric US AQI value. */
  function categoriseAqi(aqi) {
    if (aqi == null || Number.isNaN(Number(aqi))) {
      return { key: 'unknown', label: 'Unknown', icon: '❓', cssClass: '' };
    }
    const v = Number(aqi);
    if (v <= 50)  return { key: 'good',           ...AQI_CATEGORIES.good };
    if (v <= 100) return { key: 'moderate',       ...AQI_CATEGORIES.moderate };
    if (v <= 150) return { key: 'sensitive',      ...AQI_CATEGORIES.sensitive };
    if (v <= 200) return { key: 'unhealthy',      ...AQI_CATEGORIES.unhealthy };
    if (v <= 300) return { key: 'very_unhealthy', ...AQI_CATEGORIES.very_unhealthy };
    return               { key: 'hazardous',      ...AQI_CATEGORIES.hazardous };
  }

  /** Format a number to `decimals`, or '—' if missing. */
  function fmt(val, decimals = 1) {
    if (val == null || Number.isNaN(Number(val))) return '—';
    return Number(val).toFixed(decimals);
  }

  /** Debounce a function call. */
  function debounce(fn, ms) {
    let timer;
    return (...args) => {
      clearTimeout(timer);
      timer = setTimeout(() => fn(...args), ms);
    };
  }

  /** Coerce to string for textContent (documents intent: never innerHTML). */
  function safeText(str) {
    return String(str ?? '');
  }

  /** Human "time ago" for an ISO timestamp. */
  function timeAgo(iso, now = Date.now()) {
    const t = Date.parse(iso);
    if (Number.isNaN(t)) return 'unknown';
    const sec = Math.max(0, Math.round((now - t) / 1000));
    if (sec < 45) return 'just now';
    const min = Math.round(sec / 60);
    if (min < 60) return `${min} min ago`;
    const hr = Math.round(min / 60);
    return `${hr} h ago`;
  }

  /** 125 → '2:05'. */
  function formatCountdown(totalSeconds) {
    const s = Math.max(0, Math.floor(totalSeconds));
    const m = Math.floor(s / 60);
    return `${m}:${String(s % 60).padStart(2, '0')}`;
  }

  /** '2026-11-28T14:00' → '2 PM' (uses the API's local time, not the browser's). */
  function hourLabel(isoLocal) {
    const m = /T(\d{2}):/.exec(String(isoLocal || ''));
    if (!m) return '';
    const h = Number(m[1]);
    return `${h % 12 || 12} ${h < 12 ? 'AM' : 'PM'}`;
  }

  /** Trend metadata for display. */
  function trendInfo(trend) {
    return TREND_LABELS[trend] || TREND_LABELS.unknown;
  }

  /**
   * Compute bar geometry for the 24-hour forecast chart.
   * @param {Array<{time:string, aqi:number|null}>} points
   * @param {{width:number, height:number, padTop?:number, padBottom?:number}} dims
   * @returns {{bars: Array, max: number}}
   */
  function buildChartModel(points, dims) {
    const list = Array.isArray(points) ? points : [];
    const padTop = dims.padTop ?? 18;
    const padBottom = dims.padBottom ?? 22;
    const plotH = Math.max(1, dims.height - padTop - padBottom);
    const values = list.map((p) => (p && p.aqi != null ? Number(p.aqi) : 0));
    // Round the scale up to a friendly number so bars aren't always full height
    const rawMax = Math.max(50, ...values);
    const max = Math.ceil(rawMax / 50) * 50;
    const slot = list.length ? dims.width / list.length : 0;
    const barW = Math.max(2, slot * 0.72);

    const bars = list.map((p, i) => {
      const v = values[i];
      const h = p && p.aqi != null ? Math.max(2, (v / max) * plotH) : 0;
      const cat = categoriseAqi(p && p.aqi);
      return {
        x: i * slot + (slot - barW) / 2,
        y: padTop + plotH - h,
        width: barW,
        height: h,
        value: p && p.aqi != null ? Math.round(v) : null,
        label: hourLabel(p && p.time),
        category: cat.key,
        cssClass: cat.cssClass,
        time: p && p.time,
      };
    });
    return { bars, max };
  }

  /** True when the AQI band changed between two snapshots. */
  function categoryChanged(prev, next) {
    if (!prev || !next) return false;
    return categoriseAqi(prev.aqi).key !== categoriseAqi(next.aqi).key;
  }

  const api = {
    AQI_CATEGORIES,
    categoriseAqi,
    fmt,
    debounce,
    safeText,
    timeAgo,
    formatCountdown,
    hourLabel,
    trendInfo,
    buildChartModel,
    categoryChanged,
  };

  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  } else {
    root.AirWiseUtils = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
