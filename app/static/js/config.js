/**
 * Front-end constants. Server-side limits live in app/constants.py.
 * @module config
 */

export const GEOCODE_DEBOUNCE_MS = 300;
export const MIN_QUERY_LENGTH = 2;
export const DEFAULT_REFRESH_SECONDS = 300;
export const MAX_HISTORY_TURNS = 6;
export const MAX_QUESTION_LENGTH = 500;
export const MAX_TEXT_LENGTH = 2000;
export const GEOLOCATION_OPTIONS = Object.freeze({ timeout: 10_000, maximumAge: 300_000 });
export const THEME_STORAGE_KEY = 'airwise-theme';
