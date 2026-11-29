/**
 * AirWise entry point: wires the steps together.
 *   1. Location  →  2. Household profile  →  3. Live data + AI plan + chat
 * @module main
 */

import { initChat, resetChat } from './chat.js';
import { byId, focusEl, scrollToEl, setBusy, show } from './dom.js';
import { initLive, loadLiveData } from './live.js';
import { initLocation } from './location.js';
import { loadPlan } from './plan.js';
import { collectProfile, initSensitivityExclusivity } from './profile.js';
import { state } from './state.js';
import { initTheme } from './theme.js';

/** @param {import('./state.js').Place} place */
function onPlaceSelected(place) {
  const moved = state.location?.lat !== place.lat || state.location?.lon !== place.lon;
  state.location = place;
  if (moved) resetChat();

  const profileSection = byId('profileSection');
  show(profileSection);
  scrollToEl(profileSection);
  byId('adults').focus({ preventScroll: true });
}

/** @param {SubmitEvent} event */
async function onProfileSubmit(event) {
  event.preventDefault();
  if (!state.location) {
    byId('locationInput').focus();
    return;
  }
  const profile = collectProfile();
  if (!profile) return;

  state.profile = profile;
  state.communityMode = profile.mode === 'community';
  /** @type {HTMLInputElement} */ (byId('communityToggle')).checked = state.communityMode;

  const results = byId('resultsSection');
  show(results);
  scrollToEl(results);
  focusEl(byId('resultsHeading'));

  const busy = {
    button: /** @type {HTMLButtonElement} */ (byId('submitBtn')),
    spinner: byId('submitSpinner'),
    label: byId('submitBtnText'),
  };
  setBusy(busy, true, 'Loading…');
  await loadLiveData();
  await loadPlan();
  setBusy(busy, false, '✨ Refresh Plan');
}

function initModeToggle() {
  byId('communityToggle').addEventListener('change', (event) => {
    state.communityMode = /** @type {HTMLInputElement} */ (event.target).checked;
    if (!state.profile) return;
    state.profile.mode = state.communityMode ? 'community' : 'family';
    const radio = /** @type {HTMLInputElement | null} */ (document.querySelector(`input[name="plan_mode"][value="${state.profile.mode}"]`));
    if (radio) radio.checked = true;
    loadPlan();
  });
}

function init() {
  initTheme();
  initLocation(onPlaceSelected);
  initSensitivityExclusivity();
  byId('profileForm').addEventListener('submit', onProfileSubmit);
  byId('backBtn').addEventListener('click', () => {
    const profile = byId('profileSection');
    scrollToEl(profile);
    focusEl(byId('profileHeading'));
  });
  initModeToggle();
  initLive(() => loadPlan());
  initChat();
}

init();
