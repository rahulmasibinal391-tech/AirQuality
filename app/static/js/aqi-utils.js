/**
 * Pure, DOM-free helpers shared by the browser app and the Node test suite.
 * @module aqi-utils
 */

/** @typedef {{ key: string, label: string, icon: string, cssClass: string }} AqiCategory */
/** @typedef {{ time: string, aqi: number | null, pm25?: number | null }} HourlyPoint */

/** US EPA AQI bands: inclusive upper bound → category. */
const AQI_BANDS = Object.freeze([
  { max: 50, key: 'good', label: 'Good', icon: '✅', cssClass: 'cat-good' },
  { max: 100, key: 'moderate', label: 'Moderate', icon: '🟡', cssClass: 'cat-moderate' },
  { max: 150, key: 'sensitive', label: 'Unhealthy for Sensitive Groups', icon: '🟠', cssClass: 'cat-sensitive' },
  { max: 200, key: 'unhealthy', label: 'Unhealthy', icon: '🔴', cssClass: 'cat-unhealthy' },
  { max: 300, key: 'very_unhealthy', label: 'Very Unhealthy', icon: '🟣', cssClass: 'cat-very-unhealthy' },
  { max: Infinity, key: 'hazardous', label: 'Hazardous', icon: '⚫', cssClass: 'cat-hazardous' },
]);

const UNKNOWN_CATEGORY = Object.freeze({ key: 'unknown', label: 'Unknown', icon: '❓', cssClass: '' });

const TREND_LABELS = Object.freeze({
  improving: { icon: '📉', text: 'Improving' },
  worsening: { icon: '📈', text: 'Worsening' },
  stable: { icon: '➖', text: 'Stable' },
  unknown: { icon: '❔', text: 'Trend unknown' },
});

const CHART_SCALE_STEP = 50;
const MIN_BAR_HEIGHT = 2;
const BAR_WIDTH_RATIO = 0.72;

/**
 * Categorise a numeric US AQI value.
 * @param {number | null | undefined} aqi
 * @returns {AqiCategory}
 */
export function categoriseAqi(aqi) {
  if (aqi === null || aqi === undefined || Number.isNaN(Number(aqi))) return { ...UNKNOWN_CATEGORY };
  const value = Number(aqi);
  const { key, label, icon, cssClass } = AQI_BANDS.find((band) => value <= band.max);
  return { key, label, icon, cssClass };
}

/**
 * Format a number to a fixed number of decimals, or '—' when missing.
 * @param {unknown} value
 * @param {number} [decimals=1]
 * @returns {string}
 */
export function fmt(value, decimals = 1) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—';
  return Number(value).toFixed(decimals);
}

/**
 * Debounce a function call.
 * @template {(...args: any[]) => void} F
 * @param {F} fn
 * @param {number} ms
 * @returns {(...args: Parameters<F>) => void}
 */
export function debounce(fn, ms) {
  let timer;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), ms);
  };
}

/**
 * Coerce any value to a string for use with textContent (never innerHTML).
 * @param {unknown} value
 * @returns {string}
 */
export function safeText(value) {
  return String(value ?? '');
}

/**
 * Human-friendly "time ago" for an ISO timestamp.
 * @param {string} iso
 * @param {number} [now=Date.now()]
 * @returns {string}
 */
export function timeAgo(iso, now = Date.now()) {
  const then = Date.parse(iso);
  if (Number.isNaN(then)) return 'unknown';
  const seconds = Math.max(0, Math.round((now - then) / 1000));
  if (seconds < 45) return 'just now';
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  return `${Math.round(minutes / 60)} h ago`;
}

/**
 * Format seconds as m:ss (125 → '2:05').
 * @param {number} totalSeconds
 * @returns {string}
 */
export function formatCountdown(totalSeconds) {
  const s = Math.max(0, Math.floor(totalSeconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

/**
 * '2026-11-28T14:00' → '2 PM'. Uses the API's local time, not the browser's.
 * @param {string | null | undefined} isoLocal
 * @returns {string}
 */
export function hourLabel(isoLocal) {
  const match = /T(\d{2}):/.exec(String(isoLocal ?? ''));
  if (!match) return '';
  const hour = Number(match[1]);
  return `${hour % 12 || 12} ${hour < 12 ? 'AM' : 'PM'}`;
}

/**
 * Display metadata for a trend key.
 * @param {string | null | undefined} trend
 * @returns {{ icon: string, text: string }}
 */
export function trendInfo(trend) {
  return TREND_LABELS[trend] ?? TREND_LABELS.unknown;
}

/**
 * Compute bar geometry for the 24-hour forecast chart.
 * @param {HourlyPoint[]} points
 * @param {{ width: number, height: number, padTop?: number, padBottom?: number }} dims
 * @returns {{ bars: Array<{x:number,y:number,width:number,height:number,value:number|null,label:string,category:string,cssClass:string,time:string}>, max: number, plotTop: number, plotHeight: number }}
 */
export function buildChartModel(points, dims) {
  const list = Array.isArray(points) ? points : [];
  const plotTop = dims.padTop ?? 18;
  const plotHeight = Math.max(1, dims.height - plotTop - (dims.padBottom ?? 22));
  const values = list.map((p) => (p?.aqi === null || p?.aqi === undefined ? null : Number(p.aqi)));
  const max = Math.ceil(Math.max(CHART_SCALE_STEP, ...values.map((v) => v ?? 0)) / CHART_SCALE_STEP) * CHART_SCALE_STEP;
  const slot = list.length ? dims.width / list.length : 0;
  const width = Math.max(MIN_BAR_HEIGHT, slot * BAR_WIDTH_RATIO);

  const bars = list.map((point, i) => {
    const value = values[i];
    const height = value === null ? 0 : Math.max(MIN_BAR_HEIGHT, (value / max) * plotHeight);
    const category = categoriseAqi(value);
    return {
      x: i * slot + (slot - width) / 2,
      y: plotTop + plotHeight - height,
      width,
      height,
      value: value === null ? null : Math.round(value),
      label: hourLabel(point?.time),
      category: category.key,
      cssClass: category.cssClass,
      time: point?.time ?? '',
    };
  });
  return { bars, max, plotTop, plotHeight };
}

/**
 * True when the AQI category changed between two snapshots.
 * @param {{ aqi: number | null } | null} prev
 * @param {{ aqi: number | null } | null} next
 * @returns {boolean}
 */
export function categoryChanged(prev, next) {
  if (!prev || !next) return false;
  return categoriseAqi(prev.aqi).key !== categoriseAqi(next.aqi).key;
}
