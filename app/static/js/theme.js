/**
 * Light/dark theme toggle, persisted in localStorage when available.
 * @module theme
 */

import { THEME_STORAGE_KEY } from './config.js';
import { byId } from './dom.js';

/** @returns {string | null} */
function readSavedTheme() {
  try {
    return localStorage.getItem(THEME_STORAGE_KEY);
  } catch {
    return null; // storage disabled (private mode, sandboxed iframe)
  }
}

/** @param {'light' | 'dark'} theme */
function applyTheme(theme) {
  document.documentElement.setAttribute('data-theme', theme);
  byId('themeIcon').textContent = theme === 'dark' ? '☀️' : '🌙';
  byId('themeToggle').setAttribute('aria-pressed', String(theme === 'dark'));
}

export function initTheme() {
  const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
  const saved = readSavedTheme();
  applyTheme(saved === 'dark' || saved === 'light' ? saved : prefersDark ? 'dark' : 'light');

  byId('themeToggle').addEventListener('click', () => {
    const next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    applyTheme(next);
    try {
      localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      /* preference just won't persist */
    }
  });
}
