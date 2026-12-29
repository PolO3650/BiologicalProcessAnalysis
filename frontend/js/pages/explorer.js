import { api, query } from '../api.js';
import { $, html, load, options, plainText, requireLogin, show, showAllSources } from '../ui.js';

const pathways = new Map(); // Category -> its pathways, to ask for each one only once.

async function showCategory(category) {
  history.replaceState(null, '', query({ category }));
  if (!pathways.has(category)) pathways.set(category, (await api(`/pathways${query({ category, limit: 100 })}`)).items);
  if ($('#categories :checked').value !== category) return; // Another category was chosen while this one was loading.
  show('#pathways', html`<div class="cards">${pathways.get(category).map((pathway) => html`<a class="card" href="pathway.html?id=${pathway.st_id}">
    <h2 style="color: var(--pathway)">${pathway.name}</h2><p class="clamped">${plainText(pathway.summary)}</p></a>`)}</div>`);
}

if (requireLogin('explorer.html')) {
  showAllSources();
  load('#pathways', async () => {
    const { items } = await api('/categories');
    if (!items.length) return show('#pathways', html`<p>There are no pathways in BioTrace yet.</p>`);
    const wanted = new URLSearchParams(location.search).get('category');
    const first = items.includes(wanted) ? wanted : items[0];
    show('#categories', options('category', items.map((name) => [name, name]), first));
    $('#categories').addEventListener('change', (event) => load('#pathways', () => showCategory(event.target.value)));
    await showCategory(first);
  });
}
