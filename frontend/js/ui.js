// Pieces of interface shared by the pages: safe HTML, the header, texts, paging and errors.
import { api, currentPage, getSession } from './api.js';

export const $ = (selector, parent = document) => parent.querySelector(selector);
export const $$ = (selector, parent = document) => [...parent.querySelectorAll(selector)];

// ---------- Safe HTML ----------
// html`<p>${text}</p>` escapes every value, so a name with "<" can't break the page or run code.
// The only values that aren't escaped are the results of other html`` calls (and lists of them).
class Html {
  constructor(text) { this.text = text; }
  toString() { return this.text; }
}
const escape = (value) => String(value).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const toHtml = (value) => {
  if (value === null || value === undefined || value === false) return '';
  if (Array.isArray(value)) return value.map(toHtml).join('');
  return value instanceof Html ? value.text : escape(value);
};
export function html(parts, ...values) {
  return new Html(parts.map((part, i) => part + (i < values.length ? toHtml(values[i]) : '')).join(''));
}
export function show(target, content) {
  const element = typeof target === 'string' ? $(target) : target;
  element.innerHTML = toHtml(content);
  return element;
}

// Reactome's texts come with HTML inside (<br>, <i>, links...): keeps only the text and the new lines.
export function plainText(text) {
  const parsed = new DOMParser().parseFromString(text.replace(/<br\s*\/?>|<\/p>/gi, '\n'), 'text/html');
  return parsed.body.textContent.replace(/[ \t]+/g, ' ').replace(/\s*\n\s*/g, '\n').trim();
}

// ---------- Header ----------
export function startPage(active) {
  const session = getSession();
  const link = (name, page) => html`<a href="${session ? page : `login.html?next=${page}`}" ${active === page ? html`aria-current="page"` : ''}>${name}</a>`;
  show('#header', html`<div class="site-header">
    <a class="brand" href="index.html" aria-label="BioTrace, go to the home page">BioTrace</a>
    <nav aria-label="Main">${link('Explorer', 'explorer.html')}${link('Analysis', 'analysis.html')}${session?.role === 'admin' ? link('Admin', 'admin.html') : ''}</nav>
    ${session
      ? html`<a class="button profile" href="profile.html" ${active === 'profile.html' ? html`aria-current="page"` : ''}><svg viewBox="0 0 28 28" width="28" height="28" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="14" cy="14" r="12.5"></circle><circle cx="14" cy="10.5" r="3.8"></circle><path d="M7.5 21.5C7.5 15.8 20.5 15.8 20.5 21.5"></path></svg>Profile</a>`
      : html`<div class="account"><a class="button" href="signup.html">Sign up</a><a class="button main" href="login.html">Log in</a></div>`}
  </div>`);
}

// For the pages that need a session. Returns false if the browser is being sent to the login page.
export function requireLogin(active) {
  if (!getSession()) {
    location.replace(`login.html?next=${encodeURIComponent(currentPage())}`);
    return false;
  }
  startPage(active);
  return true;
}

// The page to open after logging in. Only pages of this website are accepted, never other addresses.
export function nextPage() {
  const next = new URLSearchParams(location.search).get('next') ?? '';
  return /^[a-z-]+\.html(\?[^#]*)?$/.test(next) ? next : 'index.html';
}

// ---------- Texts ----------
const DAY = { day: 'numeric', month: 'long', year: 'numeric' };
export const dayText = (date) => new Date(date).toLocaleDateString('en-GB', DAY);
export const hourText = (date) => new Date(date).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
export const momentText = (date) => `${dayText(date)}, ${hourText(date)}`;
export const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);
export const plural = (count, one, many = `${one}s`) => `${count} ${count === 1 ? one : many}`;
export const round = (number, digits = 1) => Number(number.toFixed(digits));

export const KINDS = {
  pathway: { label: 'Pathway', a: 'a pathway', page: 'pathway.html', color: 'var(--pathway)' },
  reaction: { label: 'Reaction', a: 'a reaction', page: 'reaction.html', color: 'var(--reaction)' },
  protein: { label: 'Protein', a: 'a protein', page: 'molecule.html', color: 'var(--protein)' },
  small_molecule: { label: 'Small molecule', a: 'a small molecule', page: 'molecule.html', color: 'var(--small-molecule)' },
  gene: { label: 'Gene', a: 'a gene', page: 'gene.html', color: 'var(--gene)' },
};
export const pageOf = (kind, id) => `${KINDS[kind].page}?id=${encodeURIComponent(id)}`;
export const moleculePage = (id) => pageOf('protein', id); // Proteins and small molecules share their page.
export const kindOfMolecule = (id) => id.startsWith('CHEBI:') ? 'small_molecule' : 'protein';

// ---------- Where the data comes from ----------
const SOURCE_NAMES = { ensembl: 'Ensembl', reactome: 'Reactome', uniprot: 'UniProt' };
const releaseText = (source, state) => SOURCE_NAMES[source] + (state?.release ? `, release ${state.release}` : '');

// "Data from Reactome, release 99, and UniProt, release 2026_04. Last checked on 26 December 2026."
export function sourcesText(names, states, extra = '') {
  const checks = names.map((name) => states[name]?.last_checked).filter(Boolean).sort();
  const list = names.map((name) => releaseText(name, states[name]));
  const text = list.length > 1 ? `${list.slice(0, -1).join(', ')}, and ${list.at(-1)}` : list[0];
  return `Data from ${text}${extra}.${checks.length ? ` Last checked on ${dayText(checks[0])}.` : ''}`; // The oldest check.
}

// Fills the bottom line of the pages whose answers don't include the state of the sources. It isn't essential, so its errors are ignored.
export async function showSources(names, extra) {
  const { sources } = await api('/health').catch(() => ({ sources: {} }));
  $('#sources').textContent = sourcesText(names, sources, extra);
}
export async function showAllSources() {
  const { sources } = await api('/health').catch(() => ({ sources: {} }));
  show('#sources', html`<strong>Data sources</strong><ul class="plain-list">${Object.keys(SOURCE_NAMES).map((name) => html`<li>${releaseText(name, sources[name])}.${sources[name]?.last_checked ? ` Last checked on ${dayText(sources[name].last_checked)}.` : ''}</li>`)}</ul>`);
}

// ---------- Long texts and lists ----------
// Four lines and a "Read more" button, which only appears if the text is really longer.
export function longText(text) {
  return html`<div data-long><p class="clamped closed">${text}</p><button type="button" class="text-button" aria-expanded="false" hidden>Read more</button></div>`;
}
export function activateLongTexts(parent = document) {
  for (const box of $$('[data-long]', parent)) {
    const text = $('p', box), button = $('button', box);
    const check = () => { if (text.classList.contains('closed')) button.hidden = text.scrollHeight <= text.clientHeight + 1; };
    new ResizeObserver(check).observe(text);
    button.addEventListener('click', () => {
      const closed = text.classList.toggle('closed');
      button.textContent = closed ? 'Read more' : 'Read less';
      button.setAttribute('aria-expanded', !closed);
    });
  }
}

// The first 5 items and a button to see the rest.
const SHOWN = 5;
export function shortList(items) {
  return html`<div data-short><ul class="plain-list stack">${items.map((item, i) => html`<li ${i >= SHOWN ? html`hidden data-extra` : ''}>${item}</li>`)}</ul>
    ${items.length > SHOWN ? html`<button type="button" class="text-button" aria-expanded="false">Show all ${items.length}</button>` : ''}</div>`;
}
export function activateShortLists(parent = document) {
  for (const box of $$('[data-short]', parent)) {
    const button = $('button', box);
    button?.addEventListener('click', () => {
      const open = button.getAttribute('aria-expanded') !== 'true', extra = $$('[data-extra]', box);
      extra.forEach((item) => { item.hidden = !open; });
      button.setAttribute('aria-expanded', open);
      button.textContent = open ? 'Show fewer' : `Show all ${extra.length + SHOWN}`;
    });
  }
}

// ---------- Paging ----------
// Draws "Previous, Page 1 of 3, Next" inside the target and calls go(page) with the new page (the first one is 0).
export function showPager(target, page, total, size, go) {
  const pages = Math.max(1, Math.ceil(total / size));
  const nav = show(target, html`<nav class="pager" aria-label="Pages"><button type="button" class="button" ${page === 0 ? 'disabled' : ''}>Previous</button><span aria-live="polite">Page ${page + 1} of ${pages}</span><button type="button" class="button" ${page >= pages - 1 ? 'disabled' : ''}>Next</button></nav>`);
  const [previous, next] = $$('button', nav);
  previous.addEventListener('click', () => go(page - 1));
  next.addEventListener('click', () => go(page + 1));
}

// ---------- Forms ----------
export const options = (name, list, selected) => html`${list.map(([value, label]) => html`<label><input type="radio" name="${name}" value="${value}" ${value === selected ? 'checked' : ''}>${label}</label>`)}`;

// Sliders show their value beside them.
export function activateSliders(parent = document) {
  for (const input of $$('.slider input', parent)) {
    const update = () => { $('output', input.parentElement).textContent = input.value + (input.dataset.unit ?? ''); };
    input.addEventListener('input', update);
    update();
  }
}

// Shows (or removes) the error under a field.
export function fieldError(input, message = '') {
  input.setAttribute('aria-invalid', message !== '');
  document.getElementById(`${input.id}-error`).textContent = message;
}

// Runs a task that depends on the API, showing "Loading…" and the possible error inside the target.
export async function load(target, task, missing = "This element isn't in BioTrace.") {
  show(target, html`<p class="muted" role="status">Loading…</p>`);
  try {
    await task();
  } catch (error) {
    if (!(error.status >= 0)) console.error(error); // Not from the API: a mistake in the code.
    show(target, html`<p role="alert">${error.status === 404 || error.status === 422 ? missing : error.status >= 0 ? error.message : 'Something went wrong. Reload the page to try again.'}</p>`);
  }
}

// Loads a library that isn't a module (Ideogram.js and 3Dmol.js), only on the pages that need it.
export function loadScript(address) {
  return new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = address;
    script.onload = resolve;
    script.onerror = () => reject(new Error(`${address} could not be loaded`));
    document.head.append(script);
  });
}
