// Run with: npm test   (or: node --test tests/js/)
import assert from 'node:assert/strict';
import test from 'node:test';

import {
  buildChartModel,
  categoriseAqi,
  categoryChanged,
  debounce,
  fmt,
  formatCountdown,
  hourLabel,
  safeText,
  timeAgo,
  trendInfo,
} from '../../app/static/js/aqi-utils.js';

test('categoriseAqi bands and boundaries', () => {
  const cases = [
    [null, 'unknown'], [undefined, 'unknown'], ['abc', 'unknown'],
    [0, 'good'], [50, 'good'], [51, 'moderate'], [100, 'moderate'], [150, 'sensitive'],
    [200, 'unhealthy'], [300, 'very_unhealthy'], [301, 'hazardous'], [999, 'hazardous'],
  ];
  for (const [aqi, key] of cases) assert.equal(categoriseAqi(aqi).key, key, `aqi=${aqi}`);
  assert.equal(categoriseAqi(42).cssClass, 'cat-good');
});

test('categoriseAqi returns a fresh object each call', () => {
  const a = categoriseAqi(null);
  a.key = 'mutated';
  assert.equal(categoriseAqi(null).key, 'unknown');
});

test('fmt handles missing and numeric values', () => {
  assert.equal(fmt(null), '—');
  assert.equal(fmt(undefined), '—');
  assert.equal(fmt('abc'), '—');
  assert.equal(fmt(3.14159, 2), '3.14');
  assert.equal(fmt(7, 0), '7');
});

test('safeText coerces to string', () => {
  assert.equal(safeText(null), '');
  assert.equal(safeText(5), '5');
  assert.equal(safeText('<b>x</b>'), '<b>x</b>');
});

test('timeAgo', () => {
  const now = Date.parse('2026-11-28T10:10:00Z');
  assert.equal(timeAgo('2026-11-28T10:09:50Z', now), 'just now');
  assert.equal(timeAgo('2026-11-28T10:05:00Z', now), '5 min ago');
  assert.equal(timeAgo('2026-11-28T08:10:00Z', now), '2 h ago');
  assert.equal(timeAgo('2026-11-28T10:20:00Z', now), 'just now');
  assert.equal(timeAgo('bad', now), 'unknown');
});

test('formatCountdown', () => {
  assert.equal(formatCountdown(125), '2:05');
  assert.equal(formatCountdown(59.9), '0:59');
  assert.equal(formatCountdown(-4), '0:00');
});

test('hourLabel uses the API local time', () => {
  assert.equal(hourLabel('2026-11-28T00:00'), '12 AM');
  assert.equal(hourLabel('2026-11-28T12:00'), '12 PM');
  assert.equal(hourLabel('2026-11-28T13:00'), '1 PM');
  assert.equal(hourLabel(''), '');
  assert.equal(hourLabel(null), '');
});

test('trendInfo falls back to unknown', () => {
  assert.equal(trendInfo('improving').text, 'Improving');
  assert.equal(trendInfo('worsening').icon, '📈');
  assert.equal(trendInfo('weird').text, 'Trend unknown');
  assert.equal(trendInfo(undefined).text, 'Trend unknown');
});

test('buildChartModel geometry', () => {
  const points = [
    { time: '2026-11-28T10:00', aqi: 100 },
    { time: '2026-11-28T11:00', aqi: null },
    { time: '2026-11-28T12:00', aqi: 40 },
  ];
  const { bars, max, plotTop, plotHeight } = buildChartModel(points, { width: 300, height: 140 });
  assert.equal(max, 100);
  assert.equal(plotTop, 18);
  assert.equal(plotHeight, 100);
  assert.equal(bars.length, 3);
  assert.equal(bars[1].height, 0);
  assert.equal(bars[1].value, null);
  assert.ok(bars[0].height > bars[2].height);
  assert.equal(bars[0].y + bars[0].height, plotTop + plotHeight);
  assert.equal(bars[0].cssClass, 'cat-moderate');
  assert.equal(bars[2].label, '12 PM');
});

test('buildChartModel rounds the scale up and handles empty input', () => {
  assert.equal(buildChartModel([{ time: 'T01:', aqi: 151 }], { width: 10, height: 100 }).max, 200);
  assert.deepEqual(buildChartModel([], { width: 10, height: 10 }).bars, []);
  assert.deepEqual(buildChartModel(null, { width: 10, height: 10 }).bars, []);
});

test('categoryChanged', () => {
  assert.equal(categoryChanged({ aqi: 90 }, { aqi: 95 }), false);
  assert.equal(categoryChanged({ aqi: 90 }, { aqi: 160 }), true);
  assert.equal(categoryChanged(null, { aqi: 1 }), false);
});

test('debounce only fires the last call', async () => {
  const calls = [];
  const fn = debounce((value) => calls.push(value), 10);
  fn(1);
  fn(2);
  fn(3);
  await new Promise((resolve) => setTimeout(resolve, 30));
  assert.deepEqual(calls, [3]);
});
