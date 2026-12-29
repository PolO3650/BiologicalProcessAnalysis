// Admin, "Sources": the state of each source, the button to run its ETL and the history of runs.
import { api, query } from '../api.js';
import { $, $$, html, momentText, options, plural, show, showPager } from '../ui.js';

const SOURCES = { reactome: 'Reactome', uniprot: 'UniProt', ensembl: 'Ensembl' }; // In the order in which they depend on each other.
const STATES = { running: 'Running', succeeded: 'Succeeded', partial: 'Partial', skipped: 'Skipped', failed: 'Failed' };
const PAGE_SIZE = 10;
const EVERY = 3000; // How often the page asks about a run in progress.
const TOO_LONG = 15 * 60 * 1000; // After this time it stops asking.

const stateBadge = (state) => state ? html`<span class="state ${state}"><span class="dot"></span>${STATES[state]}</span>` : html`<span class="muted">Never run</span>`;

function duration(run) {
  if (!run.finished_at) return '–';
  const seconds = Math.max(1, Math.round((new Date(run.finished_at) - new Date(run.started_at)) / 1000));
  return seconds < 60 ? `${seconds} s` : `${Math.floor(seconds / 60)} min ${seconds % 60} s`;
}

export async function showSourcesTab(panel, signal) {
  let shown = 'reactome', page = 0; // The source and the page of the history.
  const alive = () => !signal.aborted;

  show(panel, html`<p class="lead" style="margin-bottom: 20px">Run them in this order, because each one uses the data of the one before.</p>
    <div class="source-cards">${Object.keys(SOURCES).map((source) => html`<section class="panel source-card" data-source="${source}" aria-label="${SOURCES[source]}"></section>`)}</div>
    <div class="row apart" style="margin: 44px 0 14px"><h2 style="margin: 0">History of runs</h2><div class="options" id="history-of" role="radiogroup" aria-label="Source">${options('history-of', Object.entries(SOURCES), shown)}</div></div><div id="runs"></div>`);

  // ---------- Cards ----------
  function drawCard(source, health, { running = false, note = '' } = {}) {
    const card = $(`[data-source=${source}]`, panel), force = $('input', card)?.checked;
    const fact = (name, value) => html`<div><dt class="muted">${name}</dt><dd>${value}</dd></div>`;
    show(card, html`<div class="row apart" style="gap: 4px 16px; margin-bottom: 16px"><h2 style="margin: 0">${SOURCES[source]}</h2><span role="status">${stateBadge(running ? 'running' : health?.last_run_status)}</span></div>
      <dl>${fact('Release', health?.release ?? '–')}${fact('Last checked', health?.last_checked ? momentText(health.last_checked) : 'Never')}${fact('Last changed', health?.last_changed ? momentText(health.last_changed) : 'Never')}</dl>
      <div class="last-error"><span class="muted">Last error</span><div style="font-weight: 600; ${health?.last_error ? 'color: var(--error)' : ''}">${health?.last_error ?? 'None'}</div></div>
      <div class="actions"><div class="row apart"><label class="check"><input type="checkbox" ${force ? 'checked' : ''} ${running ? 'disabled' : ''}>Force</label><button type="button" class="button main" ${running ? 'disabled' : ''}>${running ? 'Running…' : 'Run now'}</button></div>
        <p class="muted small-text">Force runs it even if nothing has changed.</p>${note ? html`<p class="small-text" role="alert" style="margin-top: 12px; font-weight: 600; color: var(--action)">${note}</p>` : ''}</div>`);
    $('button', card).addEventListener('click', () => start(source, health));
  }

  async function start(source, health) {
    const force = $(`[data-source=${source}] input`, panel).checked;
    drawCard(source, health, { running: true });
    try {
      const run = await api(`/etl/${source}/run${query({ force })}`, { method: 'POST' });
      if (!alive()) return;
      showHistory(source);
      follow(source, run, health);
    } catch (error) {
      if (alive()) drawCard(source, health, { note: error.message });
    }
  }

  // Asks about a run every 3 seconds until it ends, or until it has been running for too long.
  async function follow(source, run, health) {
    drawCard(source, health, { running: true });
    while (run.status === 'running') {
      if (Date.now() - new Date(run.started_at) > TOO_LONG) {
        return drawCard(source, health, { note: 'Still running after 15 minutes, so the page has stopped checking it. It may be stuck: you can run it again.' });
      }
      await new Promise((resolve) => setTimeout(resolve, EVERY));
      if (!alive()) return;
      // If one question fails (for example, the connection was lost for a moment), it is asked again in the next round.
      run = await api(`/etl/${source}/runs/${run.run_id}`).catch(() => run);
      if (!alive()) return;
    }
    const { sources } = await api('/health').catch(() => ({ sources: { [source]: health } }));
    if (!alive()) return;
    drawCard(source, sources[source]);
    if (shown === source) showHistory(source, page);
  }

  // ---------- History ----------
  async function showHistory(source, newPage = 0) {
    shown = source;
    page = newPage;
    $$('#history-of input', panel).forEach((input) => { input.checked = input.value === source; });
    const place = $('#runs', panel);
    let runs;
    try {
      runs = await api(`/etl/${source}/history${query({ limit: PAGE_SIZE, offset: page * PAGE_SIZE })}`);
    } catch (error) {
      return show(place, html`<p role="alert">${error.message}</p>`);
    }
    if (!alive() || shown !== source || page !== newPage) return; // Something else was chosen while this was loading.
    if (!runs.total) return show(place, html`<p class="muted">This source has never been run.</p>`);
    const number = (value) => html`<td class="number">${value}</td>`;
    show(place, html`<div class="table-box"><table><thead><tr>${['Started', 'State', 'Release', 'Force'].map((name) => html`<th scope="col">${name}</th>`)}${['Items', 'Fetched', 'Inserted', 'Updated', 'Missing', 'Duration', 'Errors'].map((name) => html`<th scope="col" class="number">${name}</th>`)}</tr></thead>
      <tbody>${runs.items.map((run) => html`<tr><th scope="row" style="white-space: nowrap">${momentText(run.started_at)}</th><td>${stateBadge(run.status)}</td><td>${run.release ?? '–'}</td><td>${run.force ? 'Yes' : 'No'}</td>
          ${[run.items, run.fetched, run.inserted, run.updated, run.missing].map(number)}<td class="number" style="white-space: nowrap">${duration(run)}</td>
          <td class="number">${run.errors.length ? html`<button type="button" class="button danger compact" aria-expanded="false">${plural(run.errors.length, 'error')}</button>` : 0}</td></tr>
        ${run.errors.length ? html`<tr hidden><td colspan="11" class="unfolded" style="background: var(--panel)"><ul>${run.errors.map((error) => html`<li>${error}</li>`)}</ul></td></tr>` : ''}`)}</tbody></table></div><div></div>`);
    for (const button of $$('button', place)) button.addEventListener('click', () => {
      const errors = button.closest('tr').nextElementSibling;
      errors.hidden = !errors.hidden;
      button.setAttribute('aria-expanded', !errors.hidden);
    });
    showPager(place.lastElementChild, page, runs.total, PAGE_SIZE, (next) => showHistory(source, next));
  }
  $('#history-of', panel).addEventListener('change', (event) => showHistory(event.target.value));

  // ---------- Start ----------
  // /health doesn't say if a source is running now, so the latest run of each one is needed too (404 if there isn't any).
  const { sources } = await api('/health');
  const latest = await Promise.all(Object.keys(SOURCES).map((source) => api(`/etl/${source}/results`).catch(() => null)));
  if (!alive()) return;
  Object.keys(SOURCES).forEach((source, i) => {
    if (latest[i]?.status === 'running') follow(source, latest[i], sources[source]);
    else drawCard(source, sources[source]);
  });
  await showHistory(shown);
}
