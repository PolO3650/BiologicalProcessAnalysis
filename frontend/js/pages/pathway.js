import { api, getAll, query } from '../api.js';
import { $, activateLongTexts, activateShortLists, capital, html, load, longText, pageOf, plainText, requireLogin, shortList, show, showSources } from '../ui.js';

// Orders the steps from the first ones, following the "following" steps of each one.
function inOrder(steps, first) {
  const byId = new Map(steps.map((step) => [step.st_id, step]));
  const ordered = new Set();
  const visit = (start) => {
    const waiting = [start];
    while (waiting.length) {
      const id = waiting.shift();
      if (!byId.has(id) || ordered.has(id)) continue;
      ordered.add(id);
      waiting.push(...byId.get(id).following);
    }
  };
  [...first, ...byId.keys()].forEach(visit); // The ones that can't be reached from the first steps go at the end.
  return [...ordered].map((id) => byId.get(id));
}

async function showPathway(id) {
  const [pathway, reactions] = await Promise.all([api(`/pathways/${encodeURIComponent(id)}`), getAll('/reactions', { pathway_id: id })]);
  document.title = `${pathway.name} | BioTrace`;
  const link = (step) => html`<a class="link-box" href="${pageOf('reaction', step.st_id)}">${step.name}</a>`;
  const steps = inOrder(reactions.items, pathway.entry_steps);
  const first = steps.filter((step) => pathway.entry_steps.includes(step.st_id));
  show('#content', html`<h1 style="color: var(--pathway)">${pathway.name}</h1>
    <div class="columns"><div>
      <dl class="facts"><dt>Category</dt><dd><a href="explorer.html${query({ category: pathway.category })}">${pathway.category}</a></dd>
        ${pathway.compartments.length ? html`<dt>Compartments</dt><dd>${capital(pathway.compartments.join(', '))}</dd>` : ''}
        <dt>Reactome entry</dt><dd><a href="https://reactome.org/content/detail/${pathway.st_id}">${pathway.st_id}</a></dd></dl>
      ${longText(plainText(pathway.summary))}
      <section class="panel" style="margin-top: 20px"><h2 style="margin-bottom: 10px">Start here</h2>
        ${pathway.entry_rule === 'first_listed' ? html`<p class="muted small-text" style="margin-bottom: 14px">The steps of this pathway form a loop, so there's no clear first one. This is the one Reactome lists first.</p>` : ''}
        ${shortList(first.map(link))}
        <details style="margin-top: 18px"><summary style="padding: 8px 0; font-weight: 600; cursor: pointer">See all the steps (${steps.length})</summary>
          <ul class="plain-list stack" style="margin-top: 8px">${steps.map((step) => html`<li>${link(step)}</li>`)}</ul></details></section>
      <a class="button papers-link" href="papers.html${query({ kind: 'pathway', element_id: id })}">See its papers over the years</a>
    </div>
    <figure class="wide"><a class="diagram" href="${pathway.diagram_url}" target="_blank" rel="noopener" aria-label="Open the diagram at full size"><img src="${pathway.diagram_url}" alt="Diagram of ${pathway.name}"></a>
      <figcaption>Diagram from Reactome. Click it to open it at full size.</figcaption></figure></div>`);
  $('.diagram img').addEventListener('error', () => $('#content figure').remove());
  activateLongTexts();
  activateShortLists();
}

if (requireLogin('explorer.html')) {
  load('#content', () => showPathway(new URLSearchParams(location.search).get('id') ?? ''), "This pathway isn't in BioTrace.");
  showSources(['reactome']);
}
