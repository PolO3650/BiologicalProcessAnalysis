import { startAnalysis } from '../analysis-page.js';
import { api, query } from '../api.js';
import { ElementPicker } from '../search-box.js';
import { $, html, show, sourcesText } from '../ui.js';

const TYPES = ['pathway', 'reaction', 'protein'];
const COLORS = ['#FFC94D', '#7FE0F5']; // One per element.
const form = $('#filters').elements;
let first, second = null;

// ---------- Second element ----------
function addSecond(kind, id) {
  $('#second').hidden = false;
  $('#compare').hidden = true;
  second = new ElementPicker($('#second-picker'), 'kind2', 'Second element', TYPES, kind, id);
}
$('#compare').addEventListener('click', () => { addSecond(); second.search.input.focus({ preventScroll: true }); });
$('#remove').addEventListener('click', () => {
  second = null;
  $('#second').hidden = true;
  $('#compare').hidden = false;
});

// ---------- Filters ----------
function readYears() {
  const { start_year: start, end_year: end } = form;
  const wrong = (input) => input.validity.badInput || (input.value !== '' && !(Number.isInteger(Number(input.value)) && input.value >= 1900 && input.value <= 2030));
  let message = '';
  if (wrong(start) || wrong(end)) message = 'Use years between 1900 and 2030.';
  else if (start.value && end.value && Number(start.value) > Number(end.value)) message = "The first year can't be after the last one.";
  $('#years-error').textContent = message;
  return message ? null : { start_year: start.value, end_year: end.value };
}

function read() {
  const years = readYears(), one = first.value(), two = second?.value();
  if (!years || !one || (second && !two)) return null;
  return { kind: one.kind, element_id: one.id, kind2: two?.kind, element_id2: two?.id, ...years };
}

// ---------- Result ----------
// Whole steps for the vertical axis (1, 2, 5, 10, 20...), five at most.
function wholeStep(highest) {
  for (let size = 1; ; size *= 10) for (const n of [1, 2, 5]) if (highest / (n * size) <= 5) return n * size;
}

async function run(filters) {
  const { start_year, end_year } = filters;
  const wanted = [[filters.kind, filters.element_id], [filters.kind2, filters.element_id2]].filter(([, id]) => id);
  const answers = await Promise.all(wanted.map(([kind, element_id]) => api(`/analytics/papers${query({ kind, element_id, start_year, end_year })}`)));
  const series = answers.map(({ name, items }, i) => ({ name, color: COLORS[i], papers: new Map(items.map(({ year, count }) => [year, count])) }));
  const sources = Object.assign({}, ...answers.map((answer) => answer.sources));
  $('#sources').textContent = sourcesText(Object.keys(sources).sort(), sources);

  const years = series.flatMap(({ papers }) => [...papers.keys()]);
  const range = start_year && end_year ? ` between ${start_year} and ${end_year}` : start_year ? ` from ${start_year} on` : end_year ? ` until ${end_year}` : '';
  if (!years.length) return show('#result', html`<p role="status">There are no papers about ${series.map(({ name }) => name).join(' or ')}${range}.</p>`);

  // Without limits, from the first to the last year with papers. The years without papers count as zero.
  const from = Number(start_year) || Math.min(...years);
  const to = Math.max(...years, Math.min(Number(end_year) || 0, new Date().getFullYear())), total = to - from + 1;
  const highest = Math.max(...series.flatMap(({ papers }) => [...papers.values()])), step = wholeStep(highest), top = Math.ceil(highest / step) * step;
  const rows = Array.from({ length: total }, (_, i) => ({ year: from + i, counts: series.map(({ papers }) => papers.get(from + i) ?? 0) }));
  const height = (count) => (100 * count) / top;

  const labelEvery = total <= 12 ? 1 : total <= 85 ? 5 : 10, size = total > 80 ? 8 : 11;
  const lines = series.map(({ color }, s) => html`<polyline points="${rows.map(({ counts }, i) => `${(100 * (i + 0.5)) / total},${100 - height(counts[s])}`).join(' ')}" fill="none" stroke="${color}" stroke-width="2" stroke-linejoin="round" vector-effect="non-scaling-stroke"></polyline>`);
  const areas = rows.map(({ year, counts }, i) => {
    const same = counts.length === 2 && counts[0] === counts[1]; // Then the first dot is bigger, so that both can be seen.
    const dotSize = (s) => same ? (s ? size - 3 : size + 5) : size;
    return html`<div class="area">${counts.map((count, s) => html`<span class="point" style="bottom: ${height(count)}%; width: ${dotSize(s)}px; height: ${dotSize(s)}px; background: ${COLORS[s]}"></span>`)}
      ${year % labelEvery === 0 ? html`<span class="year">${year}</span>` : ''}
      <div class="tip ${i < total / 2 ? '' : 'left'}"><strong>${year}</strong>${counts.map((count, s) => html`<div><strong>${count}</strong> ${series[s].name}</div>`)}</div></div>`;
  });

  // The table is split into blocks to use the width of the page.
  const blocks = Math.min(series.length === 1 ? 4 : 3, Math.ceil(total / 8)), length = Math.ceil(total / blocks);
  const heads = series.map(({ name, color }) => html`<th scope="col" title="${name}"><span><i class="dot" style="--dot: ${color}"></i><b>${name}</b></span></th>`);
  const tables = Array.from({ length: blocks }, (_, b) => html`<table><thead><tr><th scope="col">Year</th>${heads}</tr></thead>
    <tbody>${rows.slice(b * length, (b + 1) * length).map(({ year, counts }) => html`<tr><th scope="row">${year}</th>${counts.map((count) => html`<td>${count}</td>`)}</tr>`)}</tbody></table>`);
  const without = series.find(({ papers }) => !papers.size);

  show('#result', html`<div class="row apart" style="margin-bottom: 24px"><h2 style="margin: 0">${total === 1 ? `Papers in ${from}` : `Papers from ${from} to ${to}`}</h2>
      <div class="legend">${series.map(({ name, color }) => html`<span><span class="dot" style="--dot: ${color}"></span>${name}</span>`)}</div></div>
    <div role="img" aria-label="Line chart with the papers published each year. The table below has the same data.">
      <div class="axis-title" style="margin-bottom: 26px">Papers published each year</div>
      <div class="plot" style="margin-left: 44px">${Array.from({ length: top / step + 1 }, (_, i) => html`<div class="tick ${i ? '' : 'zero'}" style="bottom: ${height(i * step)}%"><span>${i * step}</span></div>`)}
        <svg class="lines" viewBox="0 0 100 100" preserveAspectRatio="none">${lines}</svg><div class="areas">${areas}</div></div>
      <div class="axis-title" style="margin: 44px 0 0 44px; text-align: center">Year</div></div>
    ${without ? html`<p style="margin-top: 24px; font-size: 17px">There are no papers about ${without.name}${range}, so all its values are zero.</p>` : ''}
    <div class="year-tables" style="grid-template-columns: repeat(auto-fill, minmax(min(100%, ${series.length === 1 ? 200 : 320}px), 1fr))">${tables}</div>`);
}

startAnalysis({
  read,
  fill: (filters) => {
    const valid = (kind) => TYPES.includes(kind) ? kind : TYPES[0];
    first = new ElementPicker($('#first-picker'), 'kind', 'Type', TYPES, valid(filters.kind), filters.element_id);
    if (filters.element_id2) addSecond(valid(filters.kind2), filters.element_id2);
    form.start_year.value = filters.start_year ?? '';
    form.end_year.value = filters.end_year ?? '';
  },
  run,
});
