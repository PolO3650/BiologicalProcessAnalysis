// Admin, "Usage": how many requests the API has received, by endpoint and by user.
import { api, getAll, query } from '../api.js';
import { $, html, momentText, options, round, show } from '../ui.js';

const PERIODS = [['24', '24 hours'], ['168', '7 days'], ['720', '30 days']];
const number = (value) => value.toLocaleString('en-GB');
const errorRate = (rows) => {
  const sum = (field) => rows.reduce((total, row) => total + row[field], 0), requests = sum('requests');
  return `${(requests ? (100 * (sum('client_errors') + sum('server_errors'))) / requests : 0).toFixed(1)}%`;
};

export async function showUsage(panel) {
  let hours = '24';
  show(panel, html`<div class="options" id="period" role="radiogroup" aria-label="Period">${options('period', PERIODS, hours)}</div><div id="usage"></div>`);
  const place = $('#usage', panel);
  // The statistics only have usernames: the display names come from the list of users.
  const names = getAll('/users').then(({ items }) => new Map(items.map((user) => [user.username, user.display_name])), () => new Map());

  async function showPeriod() {
    const asked = hours;
    let data;
    try {
      data = await Promise.all([api(`/admin/usage/routes${query({ hours })}`), api(`/admin/usage/users${query({ hours })}`), names]);
    } catch (error) {
      return show(place, html`<p class="message" role="alert">${error.message}</p>`);
    }
    if (asked !== hours) return;
    const [routes, users, displayNames] = data, total = routes.reduce((sum, route) => sum + route.requests, 0);
    show(place, html`<dl class="totals"><div><dt>requests</dt><dd>${number(total)}</dd></div><div><dt>ended in an error (4xx or 5xx)</dt><dd>${errorRate(routes)}</dd></div></dl>
      <h2>By endpoint</h2><div class="table-box"><table><thead><tr><th scope="col">Method</th><th scope="col">Route</th><th scope="col" class="number">Requests</th><th scope="col" class="number">4xx</th><th scope="col" class="number">5xx</th><th scope="col" class="number">Average time</th></tr></thead>
        <tbody>${routes.map((route) => html`<tr><td style="font-weight: 600">${route.method}</td><th scope="row" style="overflow-wrap: anywhere">${route.route === 'unmatched' ? 'Unknown routes' : route.route}</th><td class="number">${number(route.requests)}</td><td class="number">${number(route.client_errors)}</td>
          <td class="number" ${route.server_errors ? html`style="font-weight: 800; color: var(--error)"` : ''}>${number(route.server_errors)}</td><td class="number">${number(round(route.avg_ms, route.avg_ms < 10 ? 1 : 0))} ms</td></tr>`)}</tbody></table></div>
      <h2 style="margin-top: 44px">By user</h2><div class="table-box"><table><thead><tr><th scope="col">Name</th><th scope="col">Username</th><th scope="col" class="number">Requests</th><th scope="col" class="number">Error rate</th><th scope="col" class="number">Last activity</th></tr></thead>
        <tbody>${users.map((user) => html`<tr><th scope="row">${user.username === null ? 'Not logged in' : displayNames.get(user.username) || '–'}</th><td>${user.username ?? '–'}</td><td class="number">${number(user.requests)}</td><td class="number">${errorRate([user])}</td><td class="number" style="white-space: nowrap">${momentText(user.last_seen)}</td></tr>`)}</tbody></table></div>`);
  }
  $('#period', panel).addEventListener('change', (event) => { hours = event.target.value; showPeriod(); });
  await showPeriod();
}
