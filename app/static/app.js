/**
 * AirWise — app.js
 * Vanilla JS SPA: geocode, air data, plan generation, follow-up chat.
 * Security: all model text rendered via textContent (never innerHTML).
 * Accessibility: ARIA combobox, aria-live, focus management.
 */

'use strict';

// ============================================================
// Shared pure helpers (aqi-utils.js)
// ============================================================

const {
  categoriseAqi, fmt, debounce, safeText, timeAgo, formatCountdown,
  hourLabel, trendInfo, buildChartModel, categoryChanged,
} = window.AirWiseUtils;

const DEBOUNCE_MS = 300;
const DEFAULT_REFRESH_SECONDS = 300;
const MAX_HISTORY_TURNS = 6;
const SVG_NS = 'http://www.w3.org/2000/svg';

// ============================================================
// App State
// ============================================================

const state = {
  selectedLocation: null,  // { name, country, lat, lon, admin1 }
  airSnapshot: null,
  planSnapshot: null,      // snapshot the current plan was generated from
  currentPlan: null,
  profileData: null,
  communityMode: false,
  chatHistory: [],         // [{ role: 'user'|'assistant', text }]
  autoRefresh: true,
  refreshSeconds: DEFAULT_REFRESH_SECONDS,
  nextRefreshAt: 0,
  refreshing: false,
};

// ============================================================
// DOM Helpers
// ============================================================

const $ = (id) => document.getElementById(id);
const show = (el) => el.classList.remove('hidden');
const hide = (el) => el.classList.add('hidden');
const setText = (el, text) => { el.textContent = safeText(text); };

function showError(el, msg) {
  el.textContent = msg;
  show(el);
}

function hideError(el) {
  el.textContent = '';
  hide(el);
}

// ============================================================
// Theme Toggle
// ============================================================

(function initTheme() {
  let saved = null;
  try { saved = localStorage.getItem('airwise-theme'); } catch { /* storage unavailable */ }
  const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
  const theme = saved || (prefersDark ? 'dark' : 'light');
  document.documentElement.setAttribute('data-theme', theme);
  updateThemeIcon(theme);
})();

function updateThemeIcon(theme) {
  const icon = $('themeIcon');
  if (icon) icon.textContent = theme === 'dark' ? '☀️' : '🌙';
}

$('themeToggle').addEventListener('click', () => {
  const current = document.documentElement.getAttribute('data-theme') || 'dark';
  const next = current === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', next);
  try { localStorage.setItem('airwise-theme', next); } catch { /* ignore */ }
  updateThemeIcon(next);
});

// ============================================================
// Geocode Combobox
// ============================================================

const locationInput = $('locationInput');
const locationResults = $('locationResults');
let geocodeResults = [];
let selectedResultIndex = -1;

const debouncedGeocode = debounce(doGeocode, DEBOUNCE_MS);

locationInput.addEventListener('input', () => {
  const q = locationInput.value.trim();
  hideError($('locationError'));
  if (q.length < 2) {
    closeAutocomplete();
    return;
  }
  debouncedGeocode(q);
});

locationInput.addEventListener('keydown', (e) => {
  if (!geocodeResults.length) return;
  if (e.key === 'ArrowDown') {
    e.preventDefault();
    selectedResultIndex = Math.min(selectedResultIndex + 1, geocodeResults.length - 1);
    updateActiveDescendant();
  } else if (e.key === 'ArrowUp') {
    e.preventDefault();
    selectedResultIndex = Math.max(selectedResultIndex - 1, 0);
    updateActiveDescendant();
  } else if (e.key === 'Enter') {
    e.preventDefault();
    if (selectedResultIndex >= 0) selectLocation(geocodeResults[selectedResultIndex]);
  } else if (e.key === 'Escape') {
    closeAutocomplete();
  }
});

locationInput.addEventListener('blur', () => {
  // Delay to allow click on list items
  setTimeout(closeAutocomplete, 150);
});

async function doGeocode(q) {
  try {
    const res = await fetch(`/api/geocode?q=${encodeURIComponent(q)}`);
    if (!res.ok) throw new Error('Geocode failed');
    geocodeResults = await res.json();
    renderAutocomplete(geocodeResults);
  } catch {
    closeAutocomplete();
  }
}

function renderAutocomplete(results) {
  locationResults.innerHTML = '';
  selectedResultIndex = -1;
  locationInput.setAttribute('aria-expanded', 'false');

  if (!results.length) {
    hide(locationResults);
    return;
  }

  results.forEach((r, i) => {
    const li = document.createElement('li');
    li.setAttribute('role', 'option');
    li.setAttribute('id', `loc-opt-${i}`);
    li.setAttribute('aria-selected', 'false');
    li.textContent = r.display || `${r.name}, ${r.country}`;
    // mousedown fires before the input's blur, so the click is never lost
    li.addEventListener('mousedown', (e) => { e.preventDefault(); selectLocation(r); });
    li.addEventListener('keydown', (e) => { if (e.key === 'Enter') selectLocation(r); });
    locationResults.appendChild(li);
  });

  show(locationResults);
  locationInput.setAttribute('aria-expanded', 'true');
}

function updateActiveDescendant() {
  const items = locationResults.querySelectorAll('li');
  items.forEach((li, i) => {
    li.setAttribute('aria-selected', i === selectedResultIndex ? 'true' : 'false');
  });
  if (selectedResultIndex >= 0) {
    locationInput.setAttribute('aria-activedescendant', `loc-opt-${selectedResultIndex}`);
    items[selectedResultIndex]?.scrollIntoView({ block: 'nearest' });
  }
}

function closeAutocomplete() {
  hide(locationResults);
  locationInput.setAttribute('aria-expanded', 'false');
  locationInput.removeAttribute('aria-activedescendant');
  geocodeResults = [];
  selectedResultIndex = -1;
}

function selectLocation(loc) {
  const changed = !state.selectedLocation
    || state.selectedLocation.lat !== loc.lat || state.selectedLocation.lon !== loc.lon;
  state.selectedLocation = loc;
  if (changed) {
    state.chatHistory = [];
    $('chatMessages').innerHTML = '';
  }
  locationInput.value = loc.display || `${loc.name}, ${loc.country}`;
  closeAutocomplete();
  hideError($('locationError'));
  // Proceed to profile
  show($('profileSection'));
  $('profileSection').scrollIntoView({ behavior: 'smooth', block: 'start' });
  $('adults').focus();
}

// ============================================================
// Geolocation
// ============================================================

$('geolocateBtn').addEventListener('click', async () => {
  if (!navigator.geolocation) {
    showError($('locationError'), 'Geolocation is not supported by your browser.');
    return;
  }

  const btn = $('geolocateBtn');
  btn.disabled = true;
  const statusEl = $('locationStatus');
  show(statusEl);
  setText(statusEl, '📍 Getting your location…');

  navigator.geolocation.getCurrentPosition(
    async (pos) => {
      const { latitude: lat, longitude: lon } = pos.coords;
      let loc;
      try {
        const res = await fetch(`/api/reverse-geocode?lat=${lat}&lon=${lon}`);
        if (!res.ok) throw new Error('reverse geocode failed');
        loc = await res.json();
      } catch {
        loc = { name: 'Your location', country: '', lat, lon, display: `Your location (${lat.toFixed(3)}, ${lon.toFixed(3)})` };
      }
      loc.lat = lat; loc.lon = lon; // keep precise GPS coordinates
      selectLocation(loc);
      hide(statusEl);
      btn.disabled = false;
    },
    (err) => {
      hide(statusEl);
      btn.disabled = false;
      showError($('locationError'), `Could not get location: ${err.message}`);
    },
    { timeout: 10000, maximumAge: 300000 }
  );
});

// ============================================================
// Profile Form
// ============================================================

$('profileForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  if (!state.selectedLocation) {
    showError($('locationError'), 'Please select a location first.');
    return;
  }
  hideError($('profileError'));

  const profile = collectProfile();
  if (!profile) return;

  state.profileData = profile;
  state.communityMode = profile.mode === 'community';
  $('communityToggle').checked = state.communityMode;
  $('communityToggle').setAttribute('aria-checked', state.communityMode ? 'true' : 'false');

  // Show results section, scroll to it
  show($('resultsSection'));
  $('resultsSection').scrollIntoView({ behavior: 'smooth', block: 'start' });

  // Disable submit to prevent duplicate requests
  const submitBtn = $('submitBtn');
  submitBtn.disabled = true;
  show($('submitSpinner'));
  setText($('submitBtnText'), 'Loading…');

  await loadAirAndPlan();

  submitBtn.disabled = false;
  hide($('submitSpinner'));
  setText($('submitBtnText'), '✨ Refresh Plan');
});

function collectProfile() {
  const adults = parseInt($('adults').value, 10);
  const children = parseInt($('children').value, 10);
  const elderly = parseInt($('elderly').value, 10);

  if (isNaN(adults) || adults < 0) {
    showError($('profileError'), 'Please enter a valid number of adults.');
    return null;
  }

  const sensBoxes = document.querySelectorAll('input[name="sensitivity"]:checked');
  const sensitivities = Array.from(sensBoxes).map(cb => cb.value);
  if (!sensitivities.length) {
    showError($('profileError'), 'Please select at least one health sensitivity option.');
    return null;
  }

  const purifierRadio = document.querySelector('input[name="has_air_purifier"]:checked');
  const planModeRadio = document.querySelector('input[name="plan_mode"]:checked');

  return {
    adults: isNaN(adults) ? 1 : adults,
    children: isNaN(children) ? 0 : children,
    elderly: isNaN(elderly) ? 0 : elderly,
    health_sensitivities: sensitivities,
    commute_mode: $('commuteMode').value,
    home_type: $('homeType').value,
    has_air_purifier: purifierRadio?.value === 'true',
    cooking_fuel: $('cookingFuel').value,
    heating_method: $('heatingMethod').value,
    budget_level: $('budgetLevel').value,
    mode: planModeRadio?.value || 'family',
  };
}

// Sensitivity checkbox: "none" is mutually exclusive
document.querySelectorAll('input[name="sensitivity"]').forEach(cb => {
  cb.addEventListener('change', () => {
    const noneBox = document.querySelector('input[name="sensitivity"][value="none"]');
    if (cb.value === 'none' && cb.checked) {
      document.querySelectorAll('input[name="sensitivity"]').forEach(c => {
        if (c.value !== 'none') c.checked = false;
      });
    } else if (cb.value !== 'none' && cb.checked) {
      if (noneBox) noneBox.checked = false;
    }
  });
});

// ============================================================
// Back Button
// ============================================================

$('backBtn').addEventListener('click', () => {
  $('profileSection').scrollIntoView({ behavior: 'smooth' });
});

// ============================================================
// Community Mode Toggle
// ============================================================

$('communityToggle').addEventListener('change', async (e) => {
  state.communityMode = e.target.checked;
  e.target.setAttribute('aria-checked', state.communityMode ? 'true' : 'false');
  if (state.profileData) {
    state.profileData.mode = state.communityMode ? 'community' : 'family';
    // Re-fetch plan
    show($('planLoading'));
    hide($('planCards'));
    await fetchAndRenderPlan();
  }
});

// ============================================================
// Live air data (real-time refresh)
// ============================================================

function unknownSnapshot(loc) {
  return {
    lat: loc.lat, lon: loc.lon,
    aqi: null, aqi_category: 'unknown', aqi_label: 'Unknown', aqi_icon: '❓',
    pm25: null, pm10: null, temperature: null, wind_speed: null, humidity: null,
    nitrogen_dioxide: null, ozone: null,
    plain_summary: 'Live air quality data could not be loaded. Retrying automatically.',
    health_warning: false, health_warning_message: '', is_fallback: true,
    hourly_forecast: [], best_window: null, worst_window: null, trend: 'unknown', trend_message: '',
    fetched_at: null, observed_at: null,
  };
}

/** Fetch the live snapshot for the selected location. Never throws. */
async function fetchAir() {
  const loc = state.selectedLocation;
  const hasSensitivity = (state.profileData?.health_sensitivities || []).some(s => s !== 'none');
  try {
    const res = await fetch(`/api/air?lat=${loc.lat}&lon=${loc.lon}&has_sensitivity=${hasSensitivity}`);
    if (!res.ok) throw new Error(`Air data fetch failed (${res.status})`);
    return await res.json();
  } catch {
    return unknownSnapshot(loc);
  }
}

function applySnapshot(snapshot) {
  state.airSnapshot = snapshot;
  if (snapshot.refresh_seconds) state.refreshSeconds = snapshot.refresh_seconds;
  renderAqiCard(snapshot, state.selectedLocation);
  renderForecast(snapshot);
  updateLiveBar();
}

/** Auto/manual refresh: updates the dashboard and flags plan staleness. */
async function refreshAir({ manual = false } = {}) {
  if (!state.selectedLocation || state.refreshing) return;
  state.refreshing = true;
  const btn = $('refreshBtn');
  btn.disabled = true;
  try {
    const prev = state.airSnapshot;
    const next = await fetchAir();
    applySnapshot(next);

    if (state.planSnapshot && categoryChanged(state.planSnapshot, next)) {
      setText($('changeText'),
        `Air quality changed to "${next.aqi_label}" (AQI ${Math.round(next.aqi)}) since your plan was made.`);
      show($('changeBanner'));
    }
    const msg = prev && prev.aqi != null && next.aqi != null && Math.round(prev.aqi) !== Math.round(next.aqi)
      ? `Live update: AQI is now ${Math.round(next.aqi)}, ${next.aqi_label}.`
      : (manual ? 'Air quality data refreshed.' : '');
    if (msg) setText($('liveAnnouncer'), msg);
  } finally {
    state.refreshing = false;
    btn.disabled = false;
    scheduleNextRefresh();
  }
}

function scheduleNextRefresh() {
  state.nextRefreshAt = Date.now() + state.refreshSeconds * 1000;
  updateLiveBar();
}

function updateLiveBar() {
  const snap = state.airSnapshot;
  const updated = $('liveUpdated');
  if (snap && snap.fetched_at) {
    const measured = snap.observed_at ? ` · measured ${hourLabel(snap.observed_at)} local` : '';
    setText(updated, `Updated ${timeAgo(snap.fetched_at)}${measured}`);
  } else {
    setText(updated, snap ? 'Live data unavailable — retrying' : 'Updated —');
  }
  const countdown = $('liveCountdown');
  if (state.autoRefresh && state.nextRefreshAt) {
    setText(countdown, `Next update in ${formatCountdown((state.nextRefreshAt - Date.now()) / 1000)}`);
  } else {
    setText(countdown, 'Auto-refresh paused');
  }
  $('liveBar').classList.toggle('is-paused', !state.autoRefresh);
  $('liveBar').classList.toggle('is-stale', !!(snap && snap.is_fallback));
}

// One clock drives the countdown and triggers refreshes
setInterval(() => {
  if (!state.selectedLocation || !state.airSnapshot) return;
  if (state.autoRefresh && !document.hidden && state.nextRefreshAt && Date.now() >= state.nextRefreshAt) {
    refreshAir();
  }
  updateLiveBar();
}, 1000);

// When the tab comes back into view, refresh immediately if we're overdue
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && state.autoRefresh && state.nextRefreshAt && Date.now() >= state.nextRefreshAt) {
    refreshAir();
  }
});

$('refreshBtn').addEventListener('click', () => refreshAir({ manual: true }));
$('autoRefreshToggle').addEventListener('change', (e) => {
  state.autoRefresh = e.target.checked;
  if (state.autoRefresh) scheduleNextRefresh();
  updateLiveBar();
});
$('regenPlanBtn').addEventListener('click', async () => {
  hide($('changeBanner'));
  show($('planLoading'));
  hide($('planCards'));
  await fetchAndRenderPlan();
});

// ============================================================
// Air + Plan loading
// ============================================================

async function loadAirAndPlan() {
  applySnapshot(await fetchAir());
  scheduleNextRefresh();

  show($('planLoading'));
  hide($('planCards'));
  await fetchAndRenderPlan();
}

function locationPayload(loc) {
  return {
    name: (loc.name || 'Your location').slice(0, 200),
    country: (loc.country || '').slice(0, 100),
    lat: loc.lat,
    lon: loc.lon,
    admin1: loc.admin1 || null,
  };
}

function profilePayload(profile) {
  return {
    adults: profile.adults ?? 1,
    children: profile.children ?? 0,
    elderly: profile.elderly ?? 0,
    health_sensitivities: profile.health_sensitivities ?? ['none'],
    commute_mode: profile.commute_mode ?? 'public_transport',
    home_type: profile.home_type ?? 'apartment',
    has_air_purifier: profile.has_air_purifier ?? false,
    cooking_fuel: profile.cooking_fuel ?? 'lpg',
    heating_method: profile.heating_method ?? 'none',
    budget_level: profile.budget_level ?? 'medium',
  };
}

async function readError(res) {
  if (res.status === 429) return 'Too many requests — please wait a minute and try again.';
  const data = await res.json().catch(() => ({}));
  return data.error || `Server error ${res.status}`;
}

async function fetchAndRenderPlan() {
  const mode = state.communityMode ? 'community' : 'family';
  hideError($('profileError'));

  try {
    const res = await fetch('/api/plan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        location: locationPayload(state.selectedLocation),
        profile: profilePayload(state.profileData),
        mode,
      }),
    });
    if (!res.ok) throw new Error(await readError(res));

    state.currentPlan = await res.json();
    state.planSnapshot = state.airSnapshot;
    hide($('changeBanner'));
    hide($('planLoading'));
    renderPlan(state.currentPlan);
  } catch (err) {
    hide($('planLoading'));
    showError($('profileError'), `Could not load plan: ${err.message}`);
  }
}

// ============================================================
// Render AQI Card
// ============================================================

function renderAqiCard(snapshot, loc) {
  const cat = categoriseAqi(snapshot.aqi);
  const card = $('aqiCard');
  card.className = `aqi-card ${cat.cssClass}`;

  setText($('aqiCardTitle'), loc.display || loc.name || 'Your Location');
  setText($('aqiIcon'), snapshot.aqi_icon || cat.icon);
  setText($('aqiLabel'), snapshot.aqi_label || cat.label);
  setText($('aqiSummary'), snapshot.plain_summary || '');
  setText($('aqiValue'), snapshot.aqi != null ? Math.round(snapshot.aqi) : '—');
  setText($('metricPm25'), fmt(snapshot.pm25));
  setText($('metricPm10'), fmt(snapshot.pm10));
  setText($('metricTemp'), fmt(snapshot.temperature));
  setText($('metricWind'), fmt(snapshot.wind_speed));
  setText($('metricHumidity'), fmt(snapshot.humidity, 0));
  setText($('metricNO2'), fmt(snapshot.nitrogen_dioxide));

  const warningEl = $('healthWarning');
  if (snapshot.health_warning && snapshot.health_warning_message) {
    setText($('healthWarningText'), snapshot.health_warning_message);
    show(warningEl);
  } else {
    hide(warningEl);
  }
}

// ============================================================
// Render 24-hour forecast (SVG built with DOM APIs — CSP-safe)
// ============================================================

function svgEl(tag, attrs) {
  const el = document.createElementNS(SVG_NS, tag);
  Object.entries(attrs).forEach(([k, v]) => el.setAttribute(k, String(v)));
  return el;
}

function renderForecast(snapshot) {
  const points = snapshot.hourly_forecast || [];
  const svg = $('forecastChart');
  const tbody = $('forecastTableBody');
  svg.replaceChildren();
  tbody.replaceChildren();

  // Trend chip
  const trend = trendInfo(snapshot.trend);
  const chip = $('trendChip');
  chip.className = `trend-chip trend-${snapshot.trend || 'unknown'}`;
  setText(chip, `${trend.icon} ${trend.text}`);
  chip.title = snapshot.trend_message || '';

  const best = snapshot.best_window;
  const worst = snapshot.worst_window;
  setText($('bestWindow'), best ? `${best.label} · AQI ~${Math.round(best.avg_aqi)}` : '—');
  setText($('worstWindow'), worst ? `${worst.label} · AQI ~${Math.round(worst.avg_aqi)}` : '—');

  if (!points.length) {
    hide($('chartWrap'));
    show($('forecastEmpty'));
    setText($('forecastChartDesc'), '');
    return;
  }
  show($('chartWrap'));
  hide($('forecastEmpty'));

  const W = 720, H = 180;
  const { bars, max } = buildChartModel(points, { width: W, height: H });
  const bestTimes = new Set();
  if (best) {
    const i0 = points.findIndex(p => p.time === best.start);
    const i1 = points.findIndex(p => p.time === best.end);
    if (i0 >= 0 && i1 >= i0) for (let i = i0; i <= i1; i++) bestTimes.add(points[i].time);
  }

  // Guide lines at AQI 50/100/150...
  for (let v = 50; v < max; v += 50) {
    const y = 18 + (H - 18 - 22) * (1 - v / max);
    svg.appendChild(svgEl('line', { x1: 0, x2: W, y1: y, y2: y, class: 'chart-grid' }));
    const t = svgEl('text', { x: 4, y: y - 3, class: 'chart-axis' });
    t.textContent = String(v);
    svg.appendChild(t);
  }

  bars.forEach((b, i) => {
    if (bestTimes.has(b.time)) {
      svg.appendChild(svgEl('rect', { x: i * (W / bars.length), y: 0, width: W / bars.length, height: H - 20, class: 'chart-best' }));
    }
    const rect = svgEl('rect', { x: b.x, y: b.y, width: b.width, height: b.height, rx: 2, class: `chart-bar ${b.cssClass}` });
    const title = svgEl('title', {});
    title.textContent = `${b.label}: AQI ${b.value ?? 'n/a'}`;
    rect.appendChild(title);
    svg.appendChild(rect);
    if (i % 3 === 0) {
      const lbl = svgEl('text', { x: b.x + b.width / 2, y: H - 6, class: 'chart-label', 'text-anchor': 'middle' });
      lbl.textContent = i === 0 ? 'Now' : b.label;
      svg.appendChild(lbl);
    }

    // Accessible table row
    const tr = document.createElement('tr');
    const p = points[i];
    [i === 0 ? `${b.label} (now)` : b.label, b.value ?? '—', fmt(p.pm25), categoriseAqi(p.aqi).label]
      .forEach((val) => {
        const td = document.createElement('td');
        td.textContent = safeText(val);
        tr.appendChild(td);
      });
    if (bestTimes.has(b.time)) tr.className = 'row-best';
    tbody.appendChild(tr);
  });

  const vals = bars.map(b => b.value).filter(v => v != null);
  setText($('forecastChartDesc'),
    `Bar chart of hourly US AQI for the next ${bars.length} hours. ` +
    `Lowest ${Math.min(...vals)}, highest ${Math.max(...vals)}. ` +
    (best ? `Best time outside: ${best.label}. ` : '') + (snapshot.trend_message || ''));
}

// ============================================================
// Render Plan
// ============================================================

function renderPlan(plan) {
  // Fallback banner
  const fallbackBanner = $('fallbackBanner');
  if (plan.is_fallback) {
    setText($('fallbackText'), plan.fallback_reason || 'Showing rule-based guidance — AI service not available.');
    show(fallbackBanner);
  } else {
    hide(fallbackBanner);
  }

  // Daily routines
  const dr = plan.daily_routines;
  setText($('bestTimeBanner'), dr.best_outdoor_time || '');
  setText($('commuteBanner'), dr.school_commute_advice || '');
  renderActions($('morningActions'), dr.morning || []);
  renderActions($('afternoonActions'), dr.afternoon || []);
  renderActions($('eveningActions'), dr.evening || []);

  // Indoor hacks
  const ih = plan.indoor_hacks;
  renderActions($('ventilationAction'), [ih.ventilation_timing]);
  renderActions($('fixesActions'), ih.fixes || []);
  renderActions($('cookingActions'), ih.cooking_tips || []);
  const purifierSec = $('purifierSection');
  if (ih.purifier_guidance) {
    renderActions($('purifierAction'), [ih.purifier_guidance]);
    show(purifierSec);
  } else {
    hide(purifierSec);
  }

  // Sustainable alternatives
  const sa = plan.sustainable_alternatives;
  renderActions($('transportActions'), sa.transport || []);
  renderActions($('cookingAltActions'), sa.cooking || []);
  renderActions($('heatingActions'), sa.heating || []);
  renderActions($('communityActions'), sa.community_actions || []);

  // Impact summary
  const pi = plan.potential_impact;
  setText($('exposureReduction'), pi.exposure_reduction_estimate || '');
  setText($('co2Avoided'), pi.co2_pm_avoided_estimate || '');
  const topList = $('topActions');
  topList.innerHTML = '';
  (pi.top_actions || []).slice(0, 3).forEach(action => {
    const li = document.createElement('li');
    li.textContent = safeText(action);
    topList.appendChild(li);
  });

  show($('planCards'));
  $('planCards').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

/**
 * Render suggestion items into a container element.
 * Uses textContent exclusively — no innerHTML with untrusted data.
 * @param {HTMLElement} container
 * @param {Array} suggestions
 */
function renderActions(container, suggestions) {
  container.innerHTML = '';
  if (!suggestions || !suggestions.length) {
    const p = document.createElement('p');
    p.className = 'action-text';
    p.textContent = 'No suggestions available.';
    container.appendChild(p);
    return;
  }

  suggestions.forEach(s => {
    if (!s) return;
    const item = document.createElement('div');
    item.className = 'action-item';

    const actionText = document.createElement('p');
    actionText.className = 'action-text';
    actionText.textContent = safeText(s.action);

    const whyText = document.createElement('p');
    whyText.className = 'action-why';
    // "Why this helps" label
    const whyLabel = document.createElement('strong');
    whyLabel.textContent = 'Why this helps: ';
    whyText.appendChild(whyLabel);
    whyText.appendChild(document.createTextNode(safeText(s.impact)));

    const estimateText = document.createElement('p');
    estimateText.className = 'action-estimate';
    estimateText.textContent = `📊 ${safeText(s.impact_estimate)}`;

    const badges = document.createElement('div');
    badges.className = 'action-badges';

    badges.appendChild(makeBadge('effort', s.effort));
    badges.appendChild(makeBadge('cost', s.cost));
    badges.appendChild(makeBadge('confidence', s.confidence));

    item.appendChild(actionText);
    item.appendChild(whyText);
    item.appendChild(estimateText);
    item.appendChild(badges);
    container.appendChild(item);
  });
}

function makeBadge(type, value) {
  const badge = document.createElement('span');
  const labels = {
    effort: { low: '🟢 Low effort', medium: '🟡 Medium effort', high: '🔴 High effort' },
    cost:   { free: '🆓 Free', low: '💲 Low cost', medium: '💰 Mid cost', high: '💎 High cost' },
    confidence: { low: '⚠️ Low confidence', medium: '📊 Medium confidence', high: '✅ High confidence' },
  };
  badge.className = `badge badge-${type}-${value}`;
  badge.textContent = labels[type]?.[value] || value;
  badge.setAttribute('aria-label', `${type}: ${value}`);
  return badge;
}

// ============================================================
// Follow-up Chat
// ============================================================

$('chatSendBtn').addEventListener('click', sendChat);
$('chatInput').addEventListener('keydown', (e) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    sendChat();
  }
});

document.querySelectorAll('.chat-chips .chip').forEach((chip) => {
  chip.addEventListener('click', () => {
    $('chatInput').value = chip.dataset.q || '';
    sendChat();
  });
});

async function sendChat() {
  const input = $('chatInput');
  const question = input.value.trim();
  if (!question) return;

  hideError($('chatError'));

  if (!state.selectedLocation || !state.airSnapshot || !state.profileData) {
    showError($('chatError'), 'Please complete the location and profile steps first.');
    return;
  }
  if (question.length > 500) {
    showError($('chatError'), 'Question must be 500 characters or fewer.');
    return;
  }

  appendChatMsg(question, 'user');
  input.value = '';
  const thinkingEl = appendChatMsg('Thinking…', 'thinking');

  const sendBtn = $('chatSendBtn');
  sendBtn.disabled = true;
  show($('chatSendSpinner'));
  setText($('chatSendText'), '');

  try {
    let planSummary = null;
    const top = state.currentPlan?.potential_impact?.top_actions;
    if (top && top.length) {
      planSummary = ('Top actions: ' + top.join('; ')).slice(0, 2000);
    }
    const snap = state.airSnapshot;

    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        question,
        location: locationPayload(state.selectedLocation),
        profile: profilePayload(state.profileData),
        // Send the full live snapshot (incl. forecast) so answers use real-time data
        air_snapshot: snap,
        plan_summary: planSummary,
        history: state.chatHistory.slice(-MAX_HISTORY_TURNS),
      }),
    });

    thinkingEl.remove();
    if (!res.ok) throw new Error(await readError(res));

    const data = await res.json();
    appendChatMsg(data.answer, 'ai');
    state.chatHistory.push({ role: 'user', text: question.slice(0, 2000) });
    state.chatHistory.push({ role: 'assistant', text: String(data.answer || '').slice(0, 2000) });
    state.chatHistory = state.chatHistory.slice(-MAX_HISTORY_TURNS);
  } catch (err) {
    thinkingEl.remove();
    appendChatMsg(`Sorry — ${err.message}`, 'ai');
  } finally {
    sendBtn.disabled = false;
    hide($('chatSendSpinner'));
    setText($('chatSendText'), 'Send');
  }
}

function appendChatMsg(text, role) {
  const msgs = $('chatMessages');
  const div = document.createElement('div');
  div.className = `chat-msg chat-msg-${role === 'user' ? 'user' : role === 'thinking' ? 'thinking' : 'ai'}`;
  // Always use textContent — never innerHTML
  div.textContent = safeText(text);
  msgs.appendChild(div);
  msgs.scrollTop = msgs.scrollHeight;
  return div;
}
