// Run with: node --test tests/js/
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const u = require(path.join(__dirname, '..', '..', 'app', 'static', 'aqi-utils.js'));

test('categoriseAqi bands and boundaries', () => {
  assert.equal(u.categoriseAqi(null).key, 'unknown');
  assert.equal(u.categoriseAqi(50).key, 'good');
  assert.equal(u.categoriseAqi(51).key, 'moderate');
  assert.equal(u.categoriseAqi(150).key, 'sensitive');
  assert.equal(u.categoriseAqi(200).key, 'unhealthy');
  assert.equal(u.categoriseAqi(300).key, 'very_unhealthy');
  assert.equal(u.categoriseAqi(301).key, 'hazardous');
});

test('fmt handles missing values', () => {
  assert.equal(u.fmt(null), '—');
  assert.equal(u.fmt(3.14159, 2), '3.14');
  assert.equal(u.fmt('abc'), '—');
});

test('timeAgo', () => {
  const now = Date.parse('2026-11-28T10:10:00Z');
  assert.equal(u.timeAgo('2026-11-28T10:09:50Z', now), 'just now');
  assert.equal(u.timeAgo('2026-11-28T10:05:00Z', now), '5 min ago');
  assert.equal(u.timeAgo('2026-11-28T08:10:00Z', now), '2 h ago');
  assert.equal(u.timeAgo('bad', now), 'unknown');
});

test('formatCountdown', () => {
  assert.equal(u.formatCountdown(125), '2:05');
  assert.equal(u.formatCountdown(-4), '0:00');
});

test('hourLabel uses API local time', () => {
  assert.equal(u.hourLabel('2026-11-28T00:00'), '12 AM');
  assert.equal(u.hourLabel('2026-11-28T13:00'), '1 PM');
  assert.equal(u.hourLabel(''), '');
});

test('buildChartModel geometry', () => {
  const pts = [
    { time: '2026-11-28T10:00', aqi: 100 },
    { time: '2026-11-28T11:00', aqi: null },
    { time: '2026-11-28T12:00', aqi: 40 },
  ];
  const { bars, max } = u.buildChartModel(pts, { width: 300, height: 140 });
  assert.equal(max, 100);
  assert.equal(bars.length, 3);
  assert.equal(bars[1].height, 0);
  assert.equal(bars[1].value, null);
  assert.ok(bars[0].height > bars[2].height);
  assert.equal(bars[0].cssClass, 'cat-moderate');
  assert.equal(bars[2].label, '12 PM');
});

test('buildChartModel empty input', () => {
  assert.deepEqual(u.buildChartModel([], { width: 10, height: 10 }).bars, []);
});

test('categoryChanged', () => {
  assert.equal(u.categoryChanged({ aqi: 90 }, { aqi: 95 }), false);
  assert.equal(u.categoryChanged({ aqi: 90 }, { aqi: 160 }), true);
  assert.equal(u.categoryChanged(null, { aqi: 1 }), false);
});

test('trendInfo falls back to unknown', () => {
  assert.equal(u.trendInfo('improving').text, 'Improving');
  assert.equal(u.trendInfo('weird').text, 'Trend unknown');
});
