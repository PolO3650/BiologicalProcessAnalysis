// Admin, "Raw data": what is stored in the database, as the API returns it.
import { api, query } from '../api.js';
import { $, $$, html, options, plural, show, showPager } from '../ui.js';

const PAGE_SIZE = 20;
const yesNo = (value) => value ? 'Yes' : 'No';
// For each type: its columns, and the values of a row (the first one is the id).
const COLLECTIONS = {
  pathways: [['ID', 'Name', 'Category', 'Version'], (item) => [item.st_id, item.name, item.category, item.version]],
  reactions: [['ID', 'Name', 'Has a backup', 'Version'], (item) => [item.st_id, item.name, yesNo(item.has_backup), item.version]],
  molecules: [['ID', 'Name', 'Type', 'Common'], (item) => [item.mol_id, item.name, item.kind === 'protein' ? 'Protein' : 'Small molecule', yesNo(item.is_common)]],
  genes: [['ID', 'Symbol', 'Chromosome', 'Version'], (item) => [item.gene_id, item.symbol, item.chromosome ?? '–', item.version]],
};

export async function showRaw(panel) {
  let collection = 'pathways';
  show(panel, html`<div class="row apart" style="margin-bottom: 14px"><div class="options" id="collections" role="radiogroup" aria-label="Type of element">${options('collection', [['pathways', 'Pathways'], ['reactions', 'Reactions'], ['molecules', 'Molecules'], ['genes', 'Genes']], collection)}</div><strong class="muted" id="total" style="font-weight: 600"></strong></div><div id="raw"></div>`);
  const place = $('#raw', panel);
  let asked; // The last thing asked for: older answers are ignored.

  async function showPage(page) {
    const path = `/${collection}${query({ limit: PAGE_SIZE, offset: page * PAGE_SIZE })}`;
    asked = path;
    let data;
    try {
      data = await api(path);
    } catch (error) {
      return show(place, html`<p role="alert">${error.message}</p>`);
    }
    if (asked !== path) return;
    const [heads, cells] = COLLECTIONS[collection];
    $('#total', panel).textContent = plural(data.total, collection.slice(0, -1));
    show(place, html`<div class="table-box"><table class="lit"><thead><tr>${heads.map((name) => html`<th scope="col">${name}</th>`)}</tr></thead>
      <tbody>${data.items.map((item) => {
        const [id, ...rest] = cells(item);
        return html`<tr class="raw-row"><th scope="row" style="white-space: nowrap"><button type="button" aria-expanded="false">${id}</button></th>${rest.map((value) => html`<td style="overflow-wrap: anywhere">${value}</td>`)}</tr>`;
      })}</tbody></table></div><div></div>`);
    $$('.raw-row', place).forEach((row, i) => row.addEventListener('click', () => toggle(row, data.items[i])));
    showPager(place.lastElementChild, page, data.total, PAGE_SIZE, showPage);
  }

  // The list already brings every field, so opening a row doesn't need another request.
  function toggle(row, item) {
    const button = $('button', row), open = button.getAttribute('aria-expanded') !== 'true';
    button.setAttribute('aria-expanded', open);
    if (!open) return row.nextElementSibling.remove();
    row.insertAdjacentHTML('afterend', html`<tr><td colspan="4" style="padding: 0 0 16px"><pre class="json" tabindex="0" aria-label="JSON of ${button.textContent}">${JSON.stringify(item, null, 2)}</pre></td></tr>`);
  }

  $('#collections', panel).addEventListener('change', (event) => { collection = event.target.value; showPage(0); });
  await showPage(0);
}
