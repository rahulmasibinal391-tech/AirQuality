/**
 * Requests a plan for the current location/profile/mode and renders it.
 * @module plan
 */

import { fetchPlan } from './api.js';
import { byId, hide, hideError, setText, show, showError } from './dom.js';
import { renderPlan } from './render-plan.js';
import { planMode, state } from './state.js';

/** Fetch and render a plan. Resolves to true on success; never throws. */
export async function loadPlan() {
  const errorEl = byId('profileError');
  hideError(errorEl);
  show(byId('planLoading'));
  hide(byId('planCards'));

  try {
    state.plan = await fetchPlan(state.location, state.profile, planMode());
    state.planSnapshot = state.snapshot;
    hide(byId('changeBanner'));
    renderPlan(state.plan);
    setText(byId('liveAnnouncer'), 'Your personalised plan is ready.');
    return true;
  } catch (error) {
    hide(byId('planLoading'));
    showError(errorEl, `Could not load your plan: ${error.message}`);
    return false;
  }
}

/** Short plan summary sent to the chat for context. */
export function planSummary() {
  const top = state.plan?.potential_impact?.top_actions;
  return top?.length ? `Top actions: ${top.join('; ')}` : null;
}
