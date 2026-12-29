import { startAnalysis } from '../analysis-page.js';
import { getAll } from '../api.js';
import { $, html, moleculePage, pageOf, plural, round, show, showPager, sourcesText } from '../ui.js';

const PAGE_SIZE = 20;
const form = $('#filters').elements;
let only = false; // "Only the possible backups". It is kept when another minimum is analysed.

const TICK = html`<svg role="img" aria-label="Yes" width="22" height="22" viewBox="0 0 22 22"><path d="M4 12l5 5L18 5" fill="none" stroke="#8FE3B5" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"></path></svg>`;
const CROSS = html`<svg role="img" aria-label="No" width="22" height="22" viewBox="0 0 22 22"><path d="M5 5l12 12M17 5L5 17" fill="none" stroke="#CFC4F2" stroke-width="3" stroke-linecap="round"></path></svg>`;

function geneCells(gene, minimum) {
  if (!gene) return html`<td class="muted">None</td><td></td>`;
  const identity = round(gene.identity), href = gene.stored ? pageOf('gene', gene.gene_id) : `https://www.ensembl.org/Homo_sapiens/Gene/Summary?g=${gene.gene_id}`;
  return html`<td style="line-height: 1.25"><a href="${href}" style="font-weight: 600; color: var(--text); overflow-wrap: anywhere">${gene.symbol ?? gene.gene_id}</a>${gene.stored ? '' : html`<span class="outside">Opens in Ensembl</span>`}</td>
    <td><div class="similarity"><div class="track"><span style="width: ${identity}%"></span><i class="mark" style="left: ${minimum}%"></i></div><span class="value">${identity}%</span></div></td>`;
}

async function run(filters) {
  // The whole result is loaded, so the pages and the switch don't need more requests.
  const { items, total, without_data: without, sources } = await getAll('/analytics/backup-genes', filters);
  const backups = items.filter((item) => item.possible_backup), minimum = Number(filters.min_identity);
  $('#sources').textContent = sourcesText(['ensembl', 'uniprot'], sources);
  show('#result', html`<h2>${backups.length} of ${plural(total, 'protein')} linked to diseases ${backups.length === 1 ? 'has' : 'have'} a gene that could cover for theirs</h2>
    <label class="switch" style="display: inline-flex"><input type="checkbox" role="switch" id="only" ${only ? 'checked' : ''}>Only the possible backups</label><div id="rows"></div>
    ${without ? html`<p style="margin-top: 28px; font-size: 17px">${plural(without, 'protein')} ${without === 1 ? 'was left out because its' : 'were left out because their'} UniProt or Ensembl data is missing.</p>` : ''}`);

  function showPage(page) {
    const shown = only ? backups : items;
    if (!shown.length) return show('#rows', html`<p role="status" style="margin-top: 16px">${items.length ? 'No gene reaches this similarity. Try a lower minimum.' : 'There are no proteins linked to diseases in BioTrace.'}</p>`);
    show('#rows', html`<div class="table-box"><table class="lit"><thead><tr><th scope="col" style="width: 15%">Protein</th><th scope="col" style="width: 11%">Diseases</th><th scope="col" style="width: 22%">Most similar gene</th>
        <th scope="col" style="width: 38%"><span class="row apart" style="flex-wrap: nowrap; gap: 12px">Similarity<span><i class="mark-key"></i>Minimum: ${minimum}%</span></span></th><th scope="col" style="width: 14%">Possible backup</th></tr></thead>
      <tbody>${shown.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE).map((item) => html`<tr><th scope="row"><a href="${moleculePage(item.protein_id)}">${item.name}</a></th><td>${item.disease_count}</td>${geneCells(item.most_similar, minimum)}<td>${item.possible_backup ? TICK : CROSS}</td></tr>`)}</tbody></table></div><div id="pager"></div>`);
    showPager('#pager', page, shown.length, PAGE_SIZE, (next) => { showPage(next); $('#result').scrollIntoView(); });
  }
  $('#only').addEventListener('change', (event) => { only = event.target.checked; showPage(0); });
  showPage(0);
}

startAnalysis({
  read: () => ({ min_identity: form.min_identity.value }),
  fill: (filters) => { if (filters.min_identity) form.min_identity.value = filters.min_identity; },
  run,
});
