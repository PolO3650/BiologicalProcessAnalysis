import { startAnalysis } from '../analysis-page.js';
import { api, getList, query } from '../api.js';
import { $, html, plural, round, show, sourcesText } from '../ui.js';

const FEW = 5; // The groups with fewer enzymes than this are faded.
const form = $('#filters').elements;

async function run(filters) {
  const { groups, without_data: without, sources } = await api(`/analytics/backups-diseases${query(filters)}`);
  const total = groups.reduce((sum, group) => sum + group.enzymes, 0);
  const pathway = form.pathway_id.selectedOptions[0].textContent;
  const range = (group) => html`${round(group.min_coverage)}–<wbr>${round(group.max_coverage)}%`; // <wbr> lets it use two lines if it doesn't fit.
  const enzymes = (group) => group.enzymes ? plural(group.enzymes, 'enzyme') : 'No enzymes';
  const isFew = (group) => group.enzymes > 0 && group.enzymes < FEW;
  $('#sources').textContent = sourcesText(['reactome', 'uniprot'], sources);
  show('#result', html`<h2 style="margin-bottom: 24px">${pathway}: ${total ? plural(total, 'enzyme') : 'no enzymes'} in ${groups.length} groups</h2>
    <div role="img" aria-label="Bar chart with the percentage of enzymes linked to a disease in each group. The table below has the same data.">
      <div class="axis-title" style="margin-bottom: 38px">% of enzymes linked to a disease in each group</div>
      <div class="plot" style="margin-left: 60px">
        ${[0, 25, 50, 75, 100].map((value) => html`<div class="tick ${value ? '' : 'zero'}" style="bottom: ${value}%"><span>${value}%</span></div>`)}
        <div class="areas">${groups.map((group, i) => html`<div class="area ${isFew(group) ? 'faded' : ''}">${group.enzymes ? html`<div class="column">
          <div class="fill" style="height: ${group.disease_percentage}%"></div><div class="percent" style="bottom: ${group.disease_percentage}%">${round(group.disease_percentage)}%</div>
          <div class="tip ${i < groups.length / 2 ? '' : 'left'}"><strong>${round(group.disease_percentage)}% linked to a disease</strong><br>${enzymes(group)}<br>${round(group.average_diseases, 2)} diseases per enzyme on average</div></div>` : ''}</div>`)}</div></div>
      <div class="groups" style="margin-left: 60px">${groups.map((group) => html`<div><strong>${range(group)}</strong><span>${enzymes(group)}</span></div>`)}</div>
      <div class="axis-title" style="margin: 14px 0 0 60px; text-align: center">% of reactions catalysed by the same enzyme that have a backup</div></div>
    ${groups.some(isFew) ? html`<p style="margin-top: 28px; font-size: 17px">Faded groups have fewer than ${FEW} enzymes (they are less important).</p>` : ''}
    <div class="table-box" style="max-width: 820px; margin-top: 32px"><table><thead><tr><th scope="col">Reactions with a backup</th><th scope="col" class="number">Enzymes</th><th scope="col" class="number">Linked to a disease</th><th scope="col" class="number">Average diseases</th></tr></thead>
      <tbody>${groups.map((group) => html`<tr><th scope="row">${range(group)}</th><td class="number">${group.enzymes}</td><td class="number">${group.enzymes ? `${round(group.disease_percentage)}%` : '–'}</td><td class="number">${group.enzymes ? round(group.average_diseases, 2) : '–'}</td></tr>`)}</tbody></table></div>
    ${without ? html`<p style="margin-top: 24px; font-size: 17px">${plural(without, 'enzyme')} ${without === 1 ? 'was left out because it has' : 'were left out because they have'} no UniProt data.</p>` : ''}`);
}

startAnalysis({
  read: () => ({ pathway_id: form.pathway_id.value, groups: form.groups.value }),
  fill: async (filters) => {
    if (filters.groups) form.groups.value = filters.groups;
    const pathways = await getList('pathway').catch((error) => { $('#pathway_id-error').textContent = error.message; return []; });
    form.pathway_id.insertAdjacentHTML('beforeend', html`${pathways.map(({ id, name }) => html`<option value="${id}">${name}</option>`)}`);
    if (filters.pathway_id) form.pathway_id.value = filters.pathway_id;
    if (form.pathway_id.selectedIndex < 0) form.pathway_id.selectedIndex = 0;
  },
  run,
  missing: "This pathway isn't in BioTrace.",
});
