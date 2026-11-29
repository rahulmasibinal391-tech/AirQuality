/**
 * Small DOM helpers. Text is only ever written with textContent.
 * @module dom
 */

import { safeText } from './aqi-utils.js';

/**
 * @param {string} id
 * @returns {HTMLElement}
 */
export const byId = (id) => {
  const el = document.getElementById(id);
  if (!el) throw new Error(`Missing element #${id}`);
  return el;
};

/** @param {HTMLElement} el */
export const show = (el) => el.classList.remove('hidden');

/** @param {HTMLElement} el */
export const hide = (el) => el.classList.add('hidden');

/**
 * @param {HTMLElement} el
 * @param {boolean} visible
 */
export const toggle = (el, visible) => el.classList.toggle('hidden', !visible);

/**
 * @param {HTMLElement} el
 * @param {unknown} text
 */
export const setText = (el, text) => {
  el.textContent = safeText(text);
};

/**
 * Show an error message in an alert region.
 * @param {HTMLElement} el
 * @param {string} message
 */
export function showError(el, message) {
  setText(el, message);
  show(el);
}

/** @param {HTMLElement} el */
export function hideError(el) {
  setText(el, '');
  hide(el);
}

/**
 * Create an element with an optional class and text.
 * @param {string} tag
 * @param {{ className?: string, text?: unknown }} [options]
 * @returns {HTMLElement}
 */
export function createEl(tag, { className, text } = {}) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = safeText(text);
  return el;
}

const prefersReducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/**
 * Scroll an element into view, respecting the user's reduced-motion preference.
 * @param {HTMLElement} el
 */
export function scrollToEl(el) {
  el.scrollIntoView({ behavior: prefersReducedMotion() ? 'auto' : 'smooth', block: 'start' });
}

/**
 * Move keyboard/screen-reader focus to an element without scrolling twice.
 * @param {HTMLElement} el
 */
export function focusEl(el) {
  if (!el.hasAttribute('tabindex')) el.setAttribute('tabindex', '-1');
  el.focus({ preventScroll: true });
}

/**
 * Toggle a button's busy state (disabled + spinner + label).
 * @param {{ button: HTMLButtonElement, spinner: HTMLElement, label: HTMLElement }} parts
 * @param {boolean} busy
 * @param {string} text
 */
export function setBusy({ button, spinner, label }, busy, text) {
  button.disabled = busy;
  button.setAttribute('aria-busy', String(busy));
  toggle(spinner, busy);
  setText(label, text);
}
