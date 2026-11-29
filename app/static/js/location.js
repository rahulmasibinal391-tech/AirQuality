/**
 * Step 1: location search (ARIA 1.2 combobox) and "My Location" geolocation.
 * @module location
 */

import { debounce } from './aqi-utils.js';
import { reverseGeocode, searchPlaces } from './api.js';
import { GEOCODE_DEBOUNCE_MS, GEOLOCATION_OPTIONS, MIN_QUERY_LENGTH } from './config.js';
import { byId, createEl, hide, hideError, setText, show, showError } from './dom.js';

/** @typedef {import('./state.js').Place} Place */

/**
 * Wire up the location step.
 * @param {(place: Place) => void} onSelect Called when the user picks a place.
 */
export function initLocation(onSelect) {
  const input = /** @type {HTMLInputElement} */ (byId('locationInput'));
  const list = byId('locationResults');
  const errorEl = byId('locationError');
  const statusEl = byId('locationStatus');
  const geoButton = /** @type {HTMLButtonElement} */ (byId('geolocateBtn'));

  /** @type {Place[]} */
  let results = [];
  let activeIndex = -1;

  const label = (place) => place.display || `${place.name}, ${place.country}`;

  function close() {
    hide(list);
    list.replaceChildren();
    input.setAttribute('aria-expanded', 'false');
    input.removeAttribute('aria-activedescendant');
    results = [];
    activeIndex = -1;
  }

  /** @param {Place} place */
  function choose(place) {
    input.value = label(place);
    close();
    hideError(errorEl);
    onSelect(place);
  }

  function highlight(index) {
    activeIndex = index;
    [...list.children].forEach((li, i) => li.setAttribute('aria-selected', String(i === index)));
    const active = list.children[index];
    if (active) {
      input.setAttribute('aria-activedescendant', active.id);
      active.scrollIntoView({ block: 'nearest' });
    }
  }

  /** @param {Place[]} places */
  function render(places) {
    close();
    results = places;
    if (!places.length) {
      setText(statusEl, 'No matching places found.');
      show(statusEl);
      return;
    }
    hide(statusEl);
    places.forEach((place, i) => {
      const li = createEl('li', { text: label(place) });
      li.id = `loc-opt-${i}`;
      li.setAttribute('role', 'option');
      li.setAttribute('aria-selected', 'false');
      // mousedown fires before the input's blur, so the choice is never lost
      li.addEventListener('mousedown', (event) => {
        event.preventDefault();
        choose(place);
      });
      list.appendChild(li);
    });
    show(list);
    input.setAttribute('aria-expanded', 'true');
  }

  const search = debounce(async (query) => {
    try {
      render(await searchPlaces(query));
    } catch {
      close();
      showError(errorEl, 'Location search is unavailable right now. Please try again.');
    }
  }, GEOCODE_DEBOUNCE_MS);

  input.addEventListener('input', () => {
    const query = input.value.trim();
    hideError(errorEl);
    if (query.length < MIN_QUERY_LENGTH) close();
    else search(query);
  });

  input.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') return close();
    if (!results.length) return undefined;
    const moves = { ArrowDown: 1, ArrowUp: -1 };
    if (event.key in moves) {
      event.preventDefault();
      highlight(Math.min(Math.max(activeIndex + moves[event.key], 0), results.length - 1));
    } else if (event.key === 'Enter' && activeIndex >= 0) {
      event.preventDefault();
      choose(results[activeIndex]);
    }
    return undefined;
  });

  input.addEventListener('blur', close);

  geoButton.addEventListener('click', () => {
    if (!navigator.geolocation) {
      showError(errorEl, 'Geolocation is not supported by your browser.');
      return;
    }
    geoButton.disabled = true;
    setText(statusEl, 'Getting your location…');
    show(statusEl);

    const finish = () => {
      hide(statusEl);
      geoButton.disabled = false;
    };

    navigator.geolocation.getCurrentPosition(
      async ({ coords: { latitude: lat, longitude: lon } }) => {
        let place;
        try {
          place = await reverseGeocode(lat, lon);
        } catch {
          place = { name: 'Your location', country: '', display: `Your location (${lat.toFixed(3)}, ${lon.toFixed(3)})` };
        }
        finish();
        choose({ ...place, lat, lon }); // keep the precise GPS coordinates
      },
      (error) => {
        finish();
        showError(errorEl, `Could not get your location: ${error.message}`);
      },
      GEOLOCATION_OPTIONS,
    );
  });
}
