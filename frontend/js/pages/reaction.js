import { api, getElement, query } from '../api.js';
import { $, $$, activateLongTexts, activateShortLists, capital, html, kindOfMolecule, KINDS, load, longText, moleculePage, pageOf, plainText, requireLogin, shortList, show, showSources } from '../ui.js';

// The reaction only has the ids of its molecules, pathways and steps, so their names are requested together.
// A name that can't be loaded doesn't stop the rest: its id is shown instead.
async function withNames(collection, ids) {
  const results = await Promise.allSettled(ids.map((id) => getElement(collection, id)));
  return results.map((result, i) => ({ id: ids[i], name: result.value?.name ?? ids[i], missing: result.reason?.status === 404 }));
}

const moleculeBox = ({ id, name }) => html`<li><a class="molecule" href="${moleculePage(id)}"><span class="dot" style="--dot: ${KINDS[kindOfMolecule(id)].color}"></span>${name}</a></li>`;
const moleculeList = (title, molecules) => html`<div><h2>${title}</h2>${molecules.length ? html`<ul class="plain-list stack">${molecules.map(moleculeBox)}</ul>` : html`<p class="muted">None.</p>`}</div>`;

// One protein links to its page. Sets and complexes have a button that loads the names of their members.
function enzymeBox(group, i) {
  if (group.members.length === 1) return html`<div class="enzyme"><a class="name" href="${moleculePage(group.members[0])}">${group.name}</a></div>`;
  return html`<div class="enzyme"><div class="name">${group.name}</div><div class="muted small-text">${capital(group.kind)} of ${group.members.length} members</div>
    <button type="button" class="text-button" data-group="${i}" aria-expanded="false">See the ${group.members.length} members</button><div data-members hidden></div></div>`;
}

function activateGroups(catalysts) {
  for (const button of $$('[data-group]')) {
    const place = $('[data-members]', button.parentElement), { members } = catalysts[button.dataset.group];
    button.addEventListener('click', async () => {
      const open = button.getAttribute('aria-expanded') !== 'true';
      button.setAttribute('aria-expanded', open);
      button.textContent = open ? 'Hide the members' : `See the ${members.length} members`;
      place.hidden = !open;
      if (!open || place.dataset.loaded) return;
      place.dataset.loaded = 'yes';
      show(place, html`<p class="muted small-text" role="status">Loading the members…</p>`);
      const names = await withNames('molecules', members);
      show(place, html`<ul class="plain-list members">${names.map(({ id, name }) => html`<li><a href="${moleculePage(id)}">${name}</a></li>`)}</ul>`);
    });
  }
}

// "Before" and "After". Reactome lists some previous steps that aren't in the chosen pathways: those link to its website.
function stepsSection(title, steps, empty) {
  const stored = steps.filter((step) => !step.missing), missing = steps.filter((step) => step.missing);
  return html`<section><h2>${title}</h2>${steps.length ? '' : html`<p class="muted">${empty}</p>`}
    ${shortList(stored.map(({ id, name }) => html`<a class="link-box" href="${pageOf('reaction', id)}">${name}</a>`))}
    ${missing.length ? html`<p class="muted small-text row" style="margin-top: 12px; gap: 0 14px"><span>Only in Reactome:</span>${missing.map(({ id }) => html`<a href="https://reactome.org/content/detail/${id}">${id}</a>`)}</p>` : ''}</section>`;
}

async function showReaction(id) {
  const reaction = await api(`/reactions/${encodeURIComponent(id)}`);
  const [pathways, inputs, outputs, before, after] = await Promise.all([withNames('pathways', reaction.pathway_ids), withNames('molecules', reaction.inputs),
    withNames('molecules', reaction.outputs), withNames('reactions', reaction.preceding), withNames('reactions', reaction.following)]);
  document.title = `${reaction.name} | BioTrace`;
  show('#content', html`<h1 style="font-size: 40px; color: var(--reaction)">${reaction.name}</h1>
    <div class="columns"><div>
      <dl class="facts"><dt>${pathways.length === 1 ? 'Pathway' : 'Pathways'}</dt><dd class="row" style="gap: 0 20px">${pathways.map((pathway) => html`<a href="${pageOf('pathway', pathway.id)}">${pathway.name}</a>`)}</dd>
        ${reaction.compartments.length ? html`<dt>Compartments</dt><dd>${capital(reaction.compartments.join(', '))}</dd>` : ''}
        <dt>Reactome entry</dt><dd><a href="https://reactome.org/content/detail/${reaction.st_id}">${reaction.st_id}</a></dd></dl>
      ${longText(plainText(reaction.summary))}</div>
    <figure class="wide"><a class="diagram" href="${reaction.image_url}" target="_blank" rel="noopener" aria-label="Open the diagram at full size"><img src="${reaction.image_url}" alt="Diagram of the reaction"></a>
      <figcaption>Diagram from Reactome. Click it to open it at full size.</figcaption></figure></div>
    <section class="panel equation" aria-label="The reaction">${moleculeList('Inputs', inputs)}
      <div class="middle">${reaction.has_backup ? html`<p class="backup">Several enzymes can do this step</p>` : ''}${reaction.catalysts.map(enzymeBox)}
        <svg class="arrow" viewBox="0 0 400 28" preserveAspectRatio="xMaxYMid slice" aria-hidden="true" fill="none" stroke="#F3EEFF" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"><path d="M4 14H394M382 4L394 14L382 24"></path></svg></div>
      ${moleculeList('Outputs', outputs)}</section>
    <div class="cards" style="grid-template-columns: repeat(auto-fit, minmax(min(100%, 380px), 1fr)); gap: 32px 40px; margin-top: 36px">
      ${stepsSection('Before', before, 'No steps before this one.')}${stepsSection('After', after, 'No steps after this one.')}</div>
    <a class="button papers-link" href="papers.html${query({ kind: 'reaction', element_id: id })}">See its papers over the years</a>`);
  $('.diagram img').addEventListener('error', () => $('#content figure').remove());
  activateGroups(reaction.catalysts);
  activateLongTexts();
  activateShortLists();
}

if (requireLogin('explorer.html')) {
  load('#content', () => showReaction(new URLSearchParams(location.search).get('id') ?? ''), "This reaction isn't in BioTrace.");
  showSources(['reactome']);
}
