/**
 * Step 2: household profile form — collection and accessible validation.
 * @module profile
 */

import { byId, hideError, showError } from './dom.js';

const NUMERIC_FIELDS = Object.freeze([
  { id: 'adults', min: 0, label: 'adults' },
  { id: 'children', min: 0, label: 'children' },
  { id: 'elderly', min: 0, label: 'elderly people' },
]);
const MAX_PEOPLE = 20;

/** @param {string} name */
const checkedValue = (name) =>
  /** @type {HTMLInputElement | null} */ (document.querySelector(`input[name="${name}"]:checked`))?.value;

/** @param {string} id */
const selectValue = (id) => /** @type {HTMLSelectElement} */ (byId(id)).value;

/** @param {HTMLElement} field @param {boolean} invalid */
const markInvalid = (field, invalid) => field.setAttribute('aria-invalid', String(invalid));

/**
 * Read and validate the form. On error, shows the message, marks the field
 * invalid and moves focus to it, then returns null.
 * @returns {Record<string, any> | null}
 */
export function collectProfile() {
  const errorEl = byId('profileError');
  hideError(errorEl);

  /** @param {HTMLElement} field @param {string} message */
  const fail = (field, message) => {
    markInvalid(field, true);
    showError(errorEl, message);
    field.focus();
    return null;
  };

  const counts = {};
  for (const { id, min, label } of NUMERIC_FIELDS) {
    const field = /** @type {HTMLInputElement} */ (byId(id));
    const value = Number.parseInt(field.value, 10);
    if (!Number.isInteger(value) || value < min || value > MAX_PEOPLE) {
      return fail(field, `Please enter a number of ${label} between ${min} and ${MAX_PEOPLE}.`);
    }
    markInvalid(field, false);
    counts[id] = value;
  }

  if (counts.adults + counts.children + counts.elderly === 0) {
    return fail(byId('adults'), 'Your household needs at least one person.');
  }

  const sensitivities = [...document.querySelectorAll('input[name="sensitivity"]:checked')].map(
    (box) => /** @type {HTMLInputElement} */ (box).value,
  );
  const firstSensitivity = /** @type {HTMLElement} */ (document.querySelector('input[name="sensitivity"]'));
  if (!sensitivities.length) {
    return fail(firstSensitivity, 'Please select at least one health sensitivity option.');
  }

  return {
    ...counts,
    health_sensitivities: sensitivities,
    commute_mode: selectValue('commuteMode'),
    home_type: selectValue('homeType'),
    has_air_purifier: checkedValue('has_air_purifier') === 'true',
    cooking_fuel: selectValue('cookingFuel'),
    heating_method: selectValue('heatingMethod'),
    budget_level: selectValue('budgetLevel'),
    mode: checkedValue('plan_mode') || 'family',
  };
}

/** "No sensitivities" is mutually exclusive with every other option. */
export function initSensitivityExclusivity() {
  const boxes = /** @type {NodeListOf<HTMLInputElement>} */ (document.querySelectorAll('input[name="sensitivity"]'));
  boxes.forEach((box) =>
    box.addEventListener('change', () => {
      if (!box.checked) return;
      boxes.forEach((other) => {
        const conflicts = box.value === 'none' ? other.value !== 'none' : other.value === 'none';
        if (conflicts) other.checked = false;
      });
    }),
  );
}

/** @param {Record<string, any> | null} profile */
export const hasSensitivity = (profile) =>
  (profile?.health_sensitivities ?? []).some((value) => value !== 'none');
