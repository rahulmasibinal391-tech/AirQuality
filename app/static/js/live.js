/**
 * Real-time air data: initial load, 5-minute auto-refresh, live status bar
 * and the "conditions changed — update your plan" banner.
 * @module live
 */

import { categoryChanged, formatCountdown, hourLabel, timeAgo } from './aqi-utils.js';
import { fetchAirSnapshot } from './api.js';
import { byId, hide, setText, show } from './dom.js';
import { hasSensitivity } from './profile.js';
import { renderAqiCard } from './render-aqi.js';
import { renderForecast } from './render-forecast.js';
import { state } from './state.js';

const TICK_MS = 1000;

/** @param {import('./state.js').Place} place */
const unavailableSnapshot = (place) => ({
  lat: place.lat,
  lon: place.lon,
  aqi: null,
  aqi_label: 'Unknown',
  aqi_icon: '❓',
  plain_summary: 'Live air quality data could not be loaded. Retrying automatically.',
  health_warning: false,
  is_fallback: true,
  hourly_forecast: [],
  best_window: null,
  worst_window: null,
  trend: 'unknown',
  trend_message: '',
  fetched_at: null,
  observed_at: null,
});

/** Fetch the latest snapshot for the selected place. Never throws. */
async function fetchSnapshot() {
  try {
    return await fetchAirSnapshot(state.location, hasSensitivity(state.profile));
  } catch {
    return unavailableSnapshot(state.location);
  }
}

function scheduleNext() {
  state.nextRefreshAt = Date.now() + state.refreshSeconds * 1000;
}

function updateLiveBar() {
  const snapshot = state.snapshot;
  let updated = 'Updated —';
  if (snapshot?.fetched_at) {
    const measured = snapshot.observed_at ? ` · measured ${hourLabel(snapshot.observed_at)} local` : '';
    updated = `Updated ${timeAgo(snapshot.fetched_at)}${measured}`;
  } else if (snapshot) {
    updated = 'Live data unavailable — retrying';
  }
  setText(byId('liveUpdated'), updated);

  const remaining = (state.nextRefreshAt - Date.now()) / 1000;
  setText(byId('liveCountdown'), state.autoRefresh ? `Next update in ${formatCountdown(remaining)}` : 'Auto-refresh paused');

  const bar = byId('liveBar');
  bar.classList.toggle('is-paused', !state.autoRefresh);
  bar.classList.toggle('is-stale', Boolean(snapshot?.is_fallback));
}

/** @param {Record<string, any>} snapshot */
function applySnapshot(snapshot) {
  state.snapshot = snapshot;
  if (snapshot.refresh_seconds) state.refreshSeconds = snapshot.refresh_seconds;
  renderAqiCard(snapshot, state.location);
  renderForecast(snapshot);
  updateLiveBar();
}

/** @param {Record<string, any> | null} previous @param {Record<string, any>} next */
function announceChange(previous, next, manual) {
  if (state.planSnapshot && categoryChanged(state.planSnapshot, next)) {
    setText(byId('changeText'), `Air quality changed to "${next.aqi_label}" (AQI ${Math.round(next.aqi)}) since your plan was made.`);
    show(byId('changeBanner'));
  }
  const aqiMoved = previous?.aqi != null && next.aqi != null && Math.round(previous.aqi) !== Math.round(next.aqi);
  if (aqiMoved) setText(byId('liveAnnouncer'), `Live update: AQI is now ${Math.round(next.aqi)}, ${next.aqi_label}.`);
  else if (manual) setText(byId('liveAnnouncer'), 'Air quality data refreshed.');
}

/** Load the first snapshot for a newly selected place. */
export async function loadLiveData() {
  hide(byId('changeBanner'));
  applySnapshot(await fetchSnapshot());
  scheduleNext();
}

/** Refresh now (auto or manual). Concurrent calls are ignored. */
export async function refreshLiveData({ manual = false } = {}) {
  if (!state.location || state.refreshing) return;
  state.refreshing = true;
  const button = /** @type {HTMLButtonElement} */ (byId('refreshBtn'));
  button.disabled = true;
  try {
    const previous = state.snapshot;
    const next = await fetchSnapshot();
    applySnapshot(next);
    announceChange(previous, next, manual);
  } finally {
    state.refreshing = false;
    button.disabled = false;
    scheduleNext();
    updateLiveBar();
  }
}

const isDue = () => state.autoRefresh && !document.hidden && state.nextRefreshAt > 0 && Date.now() >= state.nextRefreshAt;

/**
 * Start the refresh clock and wire the live-bar controls.
 * @param {() => void} onUpdatePlan Called when the user asks to regenerate a stale plan.
 */
export function initLive(onUpdatePlan) {
  setInterval(() => {
    if (!state.snapshot) return;
    if (isDue()) refreshLiveData();
    updateLiveBar();
  }, TICK_MS);

  // Catch up immediately when the tab becomes visible again.
  document.addEventListener('visibilitychange', () => {
    if (isDue()) refreshLiveData();
  });

  byId('refreshBtn').addEventListener('click', () => refreshLiveData({ manual: true }));
  byId('autoRefreshToggle').addEventListener('change', (event) => {
    state.autoRefresh = /** @type {HTMLInputElement} */ (event.target).checked;
    if (state.autoRefresh) scheduleNext();
    updateLiveBar();
  });
  byId('regenPlanBtn').addEventListener('click', onUpdatePlan);
}
