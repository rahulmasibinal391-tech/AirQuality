/**
 * Renders the 24-hour forecast: trend chip, best/worst windows, an SVG bar
 * chart (built with DOM APIs, so it is CSP-safe) and an accessible table.
 * @module render-forecast
 */

import { buildChartModel, categoriseAqi, fmt, trendInfo } from './aqi-utils.js';
import { byId, createEl, setText, toggle } from './dom.js';

const SVG_NS = 'http://www.w3.org/2000/svg';
const CHART = Object.freeze({ width: 720, height: 180, labelEvery: 3, gridStep: 50 });

/**
 * @param {string} tag
 * @param {Record<string, string | number>} attrs
 * @returns {SVGElement}
 */
function svgEl(tag, attrs) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, String(value));
  return el;
}

/**
 * Times (ISO strings) covered by a window, so they can be highlighted.
 * @param {Array<{time: string}>} points
 * @param {{start: string, end: string} | null} window
 * @returns {Set<string>}
 */
function windowTimes(points, window) {
  if (!window) return new Set();
  const times = points.map((p) => p.time);
  const start = times.indexOf(window.start);
  const end = times.indexOf(window.end);
  return start >= 0 && end >= start ? new Set(times.slice(start, end + 1)) : new Set();
}

/** @param {{label: string, avg_aqi: number} | null} window */
const describeWindow = (window) => (window ? `${window.label} · AQI ~${Math.round(window.avg_aqi)}` : '—');

function renderTrend(snapshot) {
  const chip = byId('trendChip');
  const { icon, text } = trendInfo(snapshot.trend);
  chip.className = `trend-chip trend-${snapshot.trend || 'unknown'}`;
  setText(chip, `${icon} ${text}`);
  chip.title = snapshot.trend_message || '';
}

function renderChart(svg, bars, max, best) {
  const { width, height, labelEvery, gridStep } = CHART;
  const slot = width / bars.length;
  const { plotTop, plotHeight } = buildChartModel([], { width, height });

  for (let value = gridStep; value < max; value += gridStep) {
    const y = plotTop + plotHeight * (1 - value / max);
    svg.appendChild(svgEl('line', { x1: 0, x2: width, y1: y, y2: y, class: 'chart-grid' }));
    svg.appendChild(svgEl('text', { x: 4, y: y - 3, class: 'chart-axis' })).textContent = String(value);
  }

  bars.forEach((bar, i) => {
    if (best.has(bar.time)) {
      svg.appendChild(svgEl('rect', { x: i * slot, y: 0, width: slot, height: height - 20, class: 'chart-best' }));
    }
    const rect = svgEl('rect', { x: bar.x, y: bar.y, width: bar.width, height: bar.height, rx: 2, class: `chart-bar ${bar.cssClass}` });
    rect.appendChild(svgEl('title', {})).textContent = `${bar.label}: AQI ${bar.value ?? 'n/a'}`;
    svg.appendChild(rect);
    if (i % labelEvery === 0) {
      const label = svgEl('text', { x: bar.x + bar.width / 2, y: height - 6, class: 'chart-label', 'text-anchor': 'middle' });
      label.textContent = i === 0 ? 'Now' : bar.label;
      svg.appendChild(label);
    }
  });
}

function renderTable(tbody, points, bars, best) {
  bars.forEach((bar, i) => {
    const row = createEl('tr', { className: best.has(bar.time) ? 'row-best' : '' });
    const cells = [i === 0 ? `${bar.label} (now)` : bar.label, bar.value ?? '—', fmt(points[i].pm25), categoriseAqi(points[i].aqi).label];
    cells.forEach((value, col) => {
      const cell = createEl(col === 0 ? 'th' : 'td', { text: value });
      if (col === 0) cell.setAttribute('scope', 'row');
      row.appendChild(cell);
    });
    tbody.appendChild(row);
  });
}

/** @param {Record<string, any>} snapshot */
export function renderForecast(snapshot) {
  const points = snapshot.hourly_forecast || [];
  const svg = byId('forecastChart');
  const tbody = byId('forecastTableBody');
  svg.replaceChildren();
  tbody.replaceChildren();

  renderTrend(snapshot);
  setText(byId('bestWindow'), describeWindow(snapshot.best_window));
  setText(byId('worstWindow'), describeWindow(snapshot.worst_window));

  const hasData = points.length > 0;
  toggle(byId('chartWrap'), hasData);
  toggle(byId('forecastEmpty'), !hasData);
  if (!hasData) {
    setText(byId('forecastChartDesc'), '');
    return;
  }

  const { bars, max } = buildChartModel(points, CHART);
  const best = windowTimes(points, snapshot.best_window);
  renderChart(svg, bars, max, best);
  renderTable(tbody, points, bars, best);

  const values = bars.map((b) => b.value).filter((v) => v !== null);
  setText(
    byId('forecastChartDesc'),
    `Bar chart of hourly US AQI for the next ${bars.length} hours. ` +
      `Lowest ${Math.min(...values)}, highest ${Math.max(...values)}. ` +
      (snapshot.best_window ? `Best time outside: ${snapshot.best_window.label}. ` : '') +
      (snapshot.trend_message || ''),
  );
}
