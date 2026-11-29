/**
 * Follow-up chat grounded in the live snapshot, plan and recent turns.
 * @module chat
 */

import { askQuestion } from './api.js';
import { MAX_HISTORY_TURNS, MAX_QUESTION_LENGTH, MAX_TEXT_LENGTH } from './config.js';
import { byId, createEl, hideError, setBusy, showError } from './dom.js';
import { planSummary } from './plan.js';
import { state } from './state.js';

const ROLE_CLASS = Object.freeze({ user: 'user', ai: 'ai', thinking: 'thinking' });

/**
 * @param {string} text
 * @param {'user' | 'ai' | 'thinking'} role
 * @returns {HTMLElement}
 */
function appendMessage(text, role) {
  const log = byId('chatMessages');
  const message = createEl('div', { className: `chat-msg chat-msg-${ROLE_CLASS[role]}`, text });
  if (role === 'ai') message.setAttribute('aria-label', `AirWise: ${text}`);
  log.appendChild(message);
  log.scrollTop = log.scrollHeight;
  return message;
}

/** @param {string} question @param {string} answer */
function remember(question, answer) {
  state.chatHistory.push(
    { role: 'user', text: question.slice(0, MAX_TEXT_LENGTH) },
    { role: 'assistant', text: answer.slice(0, MAX_TEXT_LENGTH) },
  );
  state.chatHistory = state.chatHistory.slice(-MAX_HISTORY_TURNS);
}

/** Clear the conversation (e.g. when the location changes). */
export function resetChat() {
  state.chatHistory = [];
  byId('chatMessages').replaceChildren();
}

async function send() {
  const input = /** @type {HTMLTextAreaElement} */ (byId('chatInput'));
  const errorEl = byId('chatError');
  const question = input.value.trim();
  hideError(errorEl);
  if (!question) return;

  if (!state.location || !state.snapshot || !state.profile) {
    showError(errorEl, 'Please complete the location and profile steps first.');
    return;
  }
  if (question.length > MAX_QUESTION_LENGTH) {
    showError(errorEl, `Questions must be ${MAX_QUESTION_LENGTH} characters or fewer.`);
    return;
  }

  appendMessage(question, 'user');
  input.value = '';
  const thinking = appendMessage('Thinking…', 'thinking');
  const busyParts = {
    button: /** @type {HTMLButtonElement} */ (byId('chatSendBtn')),
    spinner: byId('chatSendSpinner'),
    label: byId('chatSendText'),
  };
  setBusy(busyParts, true, 'Sending…');

  try {
    const { answer } = await askQuestion({
      question,
      place: state.location,
      profile: state.profile,
      snapshot: state.snapshot,
      planSummary: planSummary(),
      history: state.chatHistory.slice(-MAX_HISTORY_TURNS),
    });
    appendMessage(answer, 'ai');
    remember(question, String(answer ?? ''));
  } catch (error) {
    appendMessage(`Sorry — ${error.message}`, 'ai');
  } finally {
    thinking.remove();
    setBusy(busyParts, false, 'Send');
    input.focus();
  }
}

export function initChat() {
  byId('chatSendBtn').addEventListener('click', send);
  byId('chatInput').addEventListener('keydown', (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      send();
    }
  });
  document.querySelectorAll('.chat-chips .chip').forEach((chip) =>
    chip.addEventListener('click', () => {
      /** @type {HTMLTextAreaElement} */ (byId('chatInput')).value = /** @type {HTMLElement} */ (chip).dataset.q ?? '';
      send();
    }),
  );
}
