/**
 * Single shared, mutable application state.
 * @module state
 */

import { DEFAULT_REFRESH_SECONDS } from './config.js';

/**
 * @typedef {{ name: string, country: string, lat: number, lon: number, admin1?: string | null, display?: string }} Place
 * @typedef {{ role: 'user' | 'assistant', text: string }} ChatTurn
 */

export const state = {
  /** @type {Place | null} */ location: null,
  /** @type {Record<string, any> | null} */ profile: null,
  /** @type {Record<string, any> | null} */ snapshot: null,
  /** Snapshot the current plan was generated from (detects stale plans). */
  /** @type {Record<string, any> | null} */ planSnapshot: null,
  /** @type {Record<string, any> | null} */ plan: null,
  communityMode: false,
  /** @type {ChatTurn[]} */ chatHistory: [],
  autoRefresh: true,
  refreshSeconds: DEFAULT_REFRESH_SECONDS,
  nextRefreshAt: 0,
  refreshing: false,
};

/** @returns {'family' | 'community'} */
export const planMode = () => (state.communityMode ? 'community' : 'family');
