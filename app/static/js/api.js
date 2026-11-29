/**
 * Thin client for the AirWise JSON API.
 * Every function throws an Error with a user-friendly message on failure.
 * @module api
 */

import { MAX_TEXT_LENGTH } from './config.js';

const JSON_HEADERS = Object.freeze({ 'Content-Type': 'application/json' });

/**
 * @param {Response} res
 * @returns {Promise<string>}
 */
async function errorMessage(res) {
  if (res.status === 429) return 'Too many requests — please wait a minute and try again.';
  const body = await res.json().catch(() => ({}));
  return body.error || `Server error ${res.status}`;
}

/**
 * @param {string} url
 * @param {RequestInit} [init]
 * @returns {Promise<any>}
 */
async function requestJson(url, init) {
  const res = await fetch(url, init);
  if (!res.ok) throw new Error(await errorMessage(res));
  return res.json();
}

/** @param {string} url @param {unknown} body */
const postJson = (url, body) =>
  requestJson(url, { method: 'POST', headers: JSON_HEADERS, body: JSON.stringify(body) });

/**
 * Build the location payload accepted by the API.
 * @param {import('./state.js').Place} place
 */
export function toLocationPayload(place) {
  return {
    name: (place.name || 'Your location').slice(0, 200),
    country: (place.country || '').slice(0, 100),
    lat: place.lat,
    lon: place.lon,
    admin1: place.admin1 || null,
  };
}

/**
 * Strip UI-only fields from the profile before sending it.
 * @param {Record<string, any>} profile
 */
export function toProfilePayload(profile) {
  const { mode: _mode, ...payload } = profile;
  return payload;
}

/** @param {string} query */
export const searchPlaces = (query) => requestJson(`/api/geocode?q=${encodeURIComponent(query)}`);

/** @param {number} lat @param {number} lon */
export const reverseGeocode = (lat, lon) => requestJson(`/api/reverse-geocode?lat=${lat}&lon=${lon}`);

/**
 * @param {import('./state.js').Place} place
 * @param {boolean} hasSensitivity
 */
export const fetchAirSnapshot = (place, hasSensitivity) =>
  requestJson(`/api/air?lat=${place.lat}&lon=${place.lon}&has_sensitivity=${hasSensitivity}`);

/**
 * @param {import('./state.js').Place} place
 * @param {Record<string, any>} profile
 * @param {'family' | 'community'} mode
 */
export const fetchPlan = (place, profile, mode) =>
  postJson('/api/plan', {
    location: toLocationPayload(place),
    profile: toProfilePayload(profile),
    mode,
  });

/**
 * @param {{ question: string, place: import('./state.js').Place, profile: Record<string, any>,
 *           snapshot: Record<string, any>, planSummary: string | null,
 *           history: import('./state.js').ChatTurn[] }} args
 */
export const askQuestion = ({ question, place, profile, snapshot, planSummary, history }) =>
  postJson('/api/chat', {
    question,
    location: toLocationPayload(place),
    profile: toProfilePayload(profile),
    air_snapshot: snapshot,
    plan_summary: planSummary ? planSummary.slice(0, MAX_TEXT_LENGTH) : null,
    history,
  });
