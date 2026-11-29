/**
 * Renders the live AQI card and health warning.
 * @module render-aqi
 */

import { categoriseAqi, fmt } from './aqi-utils.js';
import { byId, setText, toggle } from './dom.js';

const METRICS = Object.freeze([
  ['metricPm25', 'pm25', 1],
  ['metricPm10', 'pm10', 1],
  ['metricTemp', 'temperature', 1],
  ['metricWind', 'wind_speed', 1],
  ['metricHumidity', 'humidity', 0],
  ['metricNO2', 'nitrogen_dioxide', 1],
]);

/**
 * @param {Record<string, any>} snapshot
 * @param {import('./state.js').Place} place
 */
export function renderAqiCard(snapshot, place) {
  const category = categoriseAqi(snapshot.aqi);
  byId('aqiCard').className = `aqi-card ${category.cssClass}`;

  setText(byId('aqiCardTitle'), place.display || place.name || 'Your location');
  setText(byId('aqiIcon'), snapshot.aqi_icon || category.icon);
  setText(byId('aqiLabel'), snapshot.aqi_label || category.label);
  setText(byId('aqiSummary'), snapshot.plain_summary || '');
  setText(byId('aqiValue'), snapshot.aqi === null || snapshot.aqi === undefined ? '—' : Math.round(snapshot.aqi));
  for (const [id, field, decimals] of METRICS) setText(byId(id), fmt(snapshot[field], decimals));

  const warn = Boolean(snapshot.health_warning && snapshot.health_warning_message);
  setText(byId('healthWarningText'), warn ? snapshot.health_warning_message : '');
  toggle(byId('healthWarning'), warn);
}
