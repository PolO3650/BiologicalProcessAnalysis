import { startAnalysis } from '../analysis-page.js';
import { api, getList, query } from '../api.js';
import { ElementPicker } from '../search-box.js';
import { $, html, KINDS, pageOf, plural, show, sourcesText } from '../ui.js';

const form = $('#filters').elements;
const TYPES = Object.keys(KINDS);
let from, to;

// The drawing of each type, inside a square of 28 x 28.
const ICONS = {
  pathway: 'M7 18.5L12 10M16 10l5 8.5M9 21h10M14 4.5a2.5 2.5 0 1 0 0 5a2.5 2.5 0 1 0 0-5M6 18.5a2.5 2.5 0 1 0 0 5a2.5 2.5 0 1 0 0-5M22 18.5a2.5 2.5 0 1 0 0 5a2.5 2.5 0 1 0 0-5',
  reaction: 'M4 10h19M18 5l5 5M24 18H5M10 23l-5-5',
  protein: 'M4 19C4 8 11 8 11 14S17 20 17 14 24 8 24 19',
  small_molecule: 'M12 6l7 4v8l-7 4-7-4v-8zM19 10l5-3',
  gene: 'M9 3C9 10 19 10 19 14S9 18 9 25M19 3C19 10 9 10 9 14S19 18 19 25M10.5 6h7M10.5 22h7',
};

// Each step has an arrow (with the relation) from the one before, and its own box.
function chainStep(step, i, steps) {
  const { color, label } = KINDS[step.kind];
  return html`<li style="--color: ${color}; --before: ${i ? KINDS[steps[i - 1].kind].color : color}; animation-delay: ${i * 0.12}s">
    ${i ? html`<div class="link"><span class="line"></span><svg class="head" aria-hidden="true" width="24" height="16" viewBox="0 0 24 16"><path d="M3 2h18l-9 12z" style="fill: var(--color); stroke: var(--color)" stroke-width="3" stroke-linejoin="round"></path></svg><span class="relation">${step.relation}</span></div>` : ''}
    <a href="${pageOf(step.kind, step.entity_id)}"><span class="icon" aria-hidden="true"><svg width="34" height="34" viewBox="0 0 28 28"><path d="${ICONS[step.kind]}" fill="none" stroke="#1D1145" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"></path></svg></span>
      <span style="min-width: 0"><span class="kind">${label}</span><span class="name">${step.name}</span></span></a></li>`;
}

const message = (title, advice, more = '') => show('#result', html`<div role="status"><h2 style="margin-bottom: 10px">${title}</h2><p>${advice}</p>${more}</div>`);

// Two examples to click when both elements are the same. They are searched by name, in case they aren't stored.
async function showExamples() {
  message('Both elements are the same', "There's nothing to search between them. Choose two different ones or try one of these examples:", html`<div class="row" id="examples" style="margin-top: 20px"></div>`);
  const pairs = [[['small_molecule', 'Glucose'], ['protein', 'HK1']], [['pathway', 'Glycolysis'], ['small_molecule', 'Pyruvate']]];
  const find = async ([kind, name]) => (await getList(kind)).find((item) => item.name.toLowerCase() === name.toLowerCase());
  const found = await Promise.all(pairs.map(async (pair) => [pair, await Promise.all(pair.map(find))]));
  show('#examples', html`${found.filter(([, ends]) => ends.every(Boolean)).map(([, [start, goal]]) => html`<a class="button" href="connection.html${query({ start: start.id, goal: goal.id, max_depth: 10, include_common: false })}">${start.name} and ${goal.name}</a>`)}`);
}

async function run(filters) {
  if (filters.start === filters.goal) return showExamples(); // No request is needed.
  const { found, cutoff, steps, sources } = await api(`/analytics/connection${query(filters)}`);
  $('#sources').textContent = sourcesText(['ensembl', 'reactome', 'uniprot'], sources);
  const depth = Number(filters.max_depth), common = filters.include_common === true || filters.include_common === 'true' ? '' : ' You can also include the common molecules.';
  if (found) show('#result', html`<h2 style="margin: 4px 0 28px; font-size: 30px; text-align: center">Connected in ${plural(steps.length - 1, 'step')}</h2><ol class="chain">${steps.map(chainStep)}</ol>`);
  else if (cutoff) message(`No connection found in ${plural(depth, 'step')} or fewer`, `Either they aren't connected or the path is longer.${depth < 20 ? ' Try a higher maximum.' : ''}${common}`);
  else message("These two elements aren't connected", `Every possible path was checked, so a higher maximum won't help.${common}`);
}

// The address only has the ids, so this finds out the type of each one.
async function kindOf(id) {
  if (!id) return TYPES[0];
  if (id.startsWith('ENSG')) return 'gene';
  if (id.startsWith('CHEBI:')) return 'small_molecule';
  if (!id.startsWith('R-HSA-')) return 'protein';
  return (await getList('pathway').catch(() => [])).some((pathway) => pathway.id === id) ? 'pathway' : 'reaction';
}

$('#swap').addEventListener('click', () => {
  const [one, two] = [from, to].map((picker) => ({ kind: picker.kind, id: picker.search.value()?.id }));
  from.setKind(two.kind, two.id);
  to.setKind(one.kind, one.id);
});

startAnalysis({
  read: () => {
    const start = from.value(), goal = to.value();
    return start && goal && { start: start.id, goal: goal.id, max_depth: form.max_depth.value, include_common: form.include_common.checked };
  },
  fill: async (filters) => {
    if (filters.max_depth) form.max_depth.value = filters.max_depth;
    form.include_common.checked = filters.include_common === 'true';
    const [startKind, goalKind] = await Promise.all([kindOf(filters.start), kindOf(filters.goal)]);
    from = new ElementPicker($('#from'), 'from', 'From', TYPES, startKind, filters.start);
    to = new ElementPicker($('#to'), 'to', 'To', TYPES, goalKind, filters.goal);
  },
  run,
  missing: "One of these elements isn't in BioTrace.",
});
