import { pick, startAnalysis } from '../analysis-page.js';
import { api, query } from '../api.js';
import { $, html, KINDS, moleculePage, plural, show, showPager, sourcesText } from '../ui.js';

const PAGE_SIZE = 20;
const form = $('#filters').elements;

function nameMinimum() {
  $('#minimum-label').textContent = form.sort_by.value === 'pathways' ? 'Minimum pathways' : 'Minimum reactions';
}
$('#filters').addEventListener('change', nameMinimum);

async function run(filters) {
  const byPathways = filters.sort_by === 'pathways';
  const [main, other] = byPathways ? ['pathway_count', 'step_count'] : ['step_count', 'pathway_count'];
  let highest = 0; // The first molecule of the whole ranking: every page uses the same scale.

  async function showPage(page) {
    const { items, total, sources } = await api(`/analytics/hubs${query({ ...filters, limit: PAGE_SIZE, offset: page * PAGE_SIZE })}`);
    $('#sources').textContent = sourcesText(['reactome'], sources);
    if (!total) return show('#result', html`<p role="status">No molecules match these filters. Try a lower minimum.</p>`);
    if (page === 0) highest = items[0][main];
    const count = (item, field) => plural(item[field], field === 'step_count' ? 'reaction' : 'pathway');
    show('#result', html`<div class="row apart" style="margin-bottom: 12px"><h2 style="margin: 0">${plural(total, 'molecule')} sorted by number of ${byPathways ? 'pathways' : 'reactions'}</h2>
        <div class="legend">${['protein', 'small_molecule'].map((kind) => html`<span><span class="dot" style="--dot: ${KINDS[kind].color}"></span>${KINDS[kind].label}s</span>`)}</div></div>
      <div class="table-box" style="overflow: visible"><table class="fixed lit"><thead><tr><th scope="col" style="width: 9%">Position</th><th scope="col" style="width: 27%">Molecule</th><th scope="col">${byPathways ? 'Pathways' : 'Reactions'}</th></tr></thead>
        <tbody>${items.map((item, i) => {
          const width = (100 * item[main]) / highest;
          return html`<tr><td class="muted">${page * PAGE_SIZE + i + 1}</td><th scope="row"><a href="${moleculePage(item.mol_id)}">${item.name}</a></th>
            <td><div class="bar-cell"><div class="space"><div class="bar" style="width: ${width}%; background: ${KINDS[item.kind].color}"></div>
              <div class="tip" style="left: ${Math.min(Math.max(width / 2, 12), 88)}%"><strong>${count(item, main)}</strong><br>in ${count(item, other)}<br>${KINDS[item.kind].label}</div></div><span class="value">${item[main]}</span></div></td></tr>`;
        })}</tbody></table></div><div id="pager"></div>`);
    showPager('#pager', page, total, PAGE_SIZE, (next) => showPage(next).then(() => $('#result').scrollIntoView(), (error) => show('#pager', html`<p class="error-text" role="alert">${error.message}</p>`)));
  }
  await showPage(0);
}

startAnalysis({
  read: () => {
    const minimum = Math.max(1, Math.floor(Number(form.min_count.value)) || 1);
    form.min_count.value = minimum;
    return { sort_by: form.sort_by.value, kind: form.kind.value, min_count: minimum, include_common: form.include_common.checked };
  },
  fill: (filters) => {
    pick($('#filters'), 'sort_by', filters.sort_by);
    pick($('#filters'), 'kind', filters.kind);
    if (filters.min_count) form.min_count.value = filters.min_count;
    form.include_common.checked = filters.include_common === 'true';
    nameMinimum();
  },
  run,
});
