import { api, getAll, getElement, query } from '../api.js';
import { $, activateLongTexts, activateShortLists, html, load, loadScript, longText, pageOf, requireLogin, shortList, show, showSources } from '../ui.js';

// Where the molecule takes part, separated by what it does in each reaction.
function usedSection(id, reactions) {
  const groups = [
    ['As an input', reactions.filter((reaction) => reaction.inputs.includes(id))],
    ['As an output', reactions.filter((reaction) => reaction.outputs.includes(id))],
    ['As an enzyme', reactions.filter((reaction) => reaction.catalysts.some((group) => group.members.includes(id)))],
  ].filter(([, list]) => list.length);
  return html`<section class="section"><h2>Where it's used</h2><div class="used-groups">${groups.map(([title, list]) => html`<section><h3>${title} (${list.length})</h3>
    ${shortList(list.map((reaction) => html`<a class="link-box" href="${pageOf('reaction', reaction.st_id)}">${reaction.name}</a>`))}</section>`)}</div></section>`;
}

function showSmallMolecule(molecule, reactions) {
  show('#content', html`<div class="row" style="gap: 10px 20px; margin-bottom: 28px"><h1 style="margin: 0; color: var(--small-molecule)">${molecule.name}</h1>${molecule.is_common ? html`<span class="badge">Common molecule</span>` : ''}</div>
    <div class="small-molecule-layout"><dl class="facts"><dt>ChEBI entry</dt><dd><a href="https://www.ebi.ac.uk/chebi/${molecule.mol_id}">${molecule.mol_id}</a></dd></dl>
      <figure class="drawing"><div class="paper"><img src="${molecule.structure_image_url}" alt="Structure of ${molecule.name}"></div><figcaption>Structure from ChEBI.</figcaption></figure>
      ${usedSection(molecule.mol_id, reactions)}</div>`);
  $('.small-molecule-layout .section').style.marginTop = '12px';
  $('.drawing img').addEventListener('error', () => $('.drawing').remove()); // Some molecules don't have a drawing.
}

async function showProtein(molecule, reactions) {
  const { protein } = molecule;
  // The gene may not be stored: then the link goes to Ensembl.
  const gene = protein?.gene_id && await getElement('genes', protein.gene_id).catch(() => null);
  const geneLink = gene ? pageOf('gene', gene.gene_id) : `https://www.ensembl.org/Homo_sapiens/Gene/Summary?g=${protein?.gene_id}`;
  show('#content', html`<h1 style="color: var(--protein)">${molecule.name}</h1>
    <div class="columns"><div><dl class="facts">
        ${protein ? html`<dt>Full name</dt><dd>${protein.full_name}</dd>` : ''}
        <dt>UniProt entry</dt><dd><a href="https://www.uniprot.org/uniprotkb/${molecule.mol_id}">${molecule.mol_id}</a></dd>
        ${protein?.gene_id ? html`<dt>Gene</dt><dd><a href="${geneLink}">${gene?.symbol ?? protein.gene_id}</a></dd>` : ''}
        ${protein?.locations.length ? html`<dt>Locations</dt><dd>${protein.locations.join(', ')}</dd>` : ''}
        ${protein ? html`<dt>Length</dt><dd>${protein.length.toLocaleString('en-GB')} amino acids</dd>` : ''}</dl>
      ${protein ? longText(protein.function) : html`<p class="panel">There's no UniProt data for this protein in BioTrace. You can still open its UniProt entry above.</p>`}</div>
      ${protein ? html`<figure class="wide" id="structure"><div class="structure" role="img" aria-label="3D structure of the protein"></div><figcaption>Structure predicted by AlphaFold. Drag it to rotate it, or <a href="${protein.structure_page_url}">see it in AlphaFold</a>.</figcaption></figure>` : ''}</div>
    ${usedSection(molecule.mol_id, reactions)}
    ${protein?.diseases.length ? html`<section class="section"><h2>Diseases</h2><ul style="margin: 0; padding-left: 22px">${protein.diseases.map((disease) => html`<li style="padding: 3px 0">${disease}</li>`)}</ul></section>` : ''}
    ${protein ? html`<a class="button papers-link" href="papers.html${query({ kind: 'protein', element_id: molecule.mol_id })}">See its papers over the years</a>` : ''}`);
  if (protein) show3D(protein);
}

// AlphaFold's API says where the file with the structure is, and 3Dmol.js draws it.
async function show3D(protein) {
  try {
    const [entry] = await (await fetch(`https://alphafold.ebi.ac.uk/api/prediction/${protein.protein_id}`)).json();
    const file = await fetch(entry.pdbUrl);
    if (!file.ok) throw new Error('The file of the structure could not be loaded');
    const model = await file.text();
    await loadScript('vendor/3Dmol-min.js');
    const place = $('.structure');
    // Without this, the wheel would zoom the protein instead of moving the page.
    place.addEventListener('wheel', (event) => event.stopPropagation(), { capture: true });
    const viewer = window.$3Dmol.createViewer(place, { backgroundColor: '#2A1B5E' });
    viewer.addModel(model, 'pdb');
    viewer.setStyle({}, { cartoon: { color: 'spectrum' } });
    viewer.zoomTo();
    viewer.render();
  } catch (error) {
    console.warn(error);
    const box = $('#structure');
    box.className = 'panel wide';
    show(box, html`<p>The 3D structure couldn't be loaded here. You can <a href="${protein.structure_page_url}">see it in AlphaFold</a>.</p>`);
  }
}

async function showMolecule(id) {
  const [molecule, reactions] = await Promise.all([api(`/molecules/${encodeURIComponent(id)}`), getAll('/reactions', { mol_id: id })]);
  document.title = `${molecule.name} | BioTrace`;
  if (molecule.kind === 'protein') await showProtein(molecule, reactions.items);
  else showSmallMolecule(molecule, reactions.items);
  activateLongTexts();
  activateShortLists();
  if (molecule.protein) showSources(['uniprot'], `, entry version ${molecule.protein.version}`);
  else showSources(['reactome']);
}

if (requireLogin('explorer.html')) load('#content', () => showMolecule(new URLSearchParams(location.search).get('id') ?? ''), "This molecule isn't in BioTrace.");
