import { api, getElement } from '../api.js';
import { $, activateShortLists, html, load, loadScript, moleculePage, pageOf, requireLogin, round, shortList, show, showSources } from '../ui.js';

const MITOCHONDRIAL = 16569; // Nucleotides of the human mitochondrial DNA.

// The mitochondrial DNA is a circle, which Ideogram.js can't draw: this draws it with the gene marked.
function ring(gene) {
  const centre = [280, 100], radius = 62;
  const point = (position, distance = radius) => {
    const angle = (position / MITOCHONDRIAL) * 2 * Math.PI - Math.PI / 2;
    return [centre[0] + Math.cos(angle) * distance, centre[1] + Math.sin(angle) * distance].map((value) => value.toFixed(1));
  };
  const from = point(gene.start), to = point(gene.start + gene.length - 1), label = point(gene.start + gene.length / 2, radius + 22);
  return html`<svg viewBox="0 0 560 200" role="img" aria-label="Mitochondrial DNA, a circle, with the position of ${gene.symbol} marked"><g fill="none" stroke-width="15"><circle cx="${centre[0]}" cy="${centre[1]}" r="${radius}" stroke="#A596DB"></circle><path d="M${from.join(' ')}A${radius} ${radius} 0 0 1 ${to.join(' ')}" stroke="#7FE0F5" stroke-width="19"></path></g>
    <text x="${label[0]}" y="${label[1]}" text-anchor="${label[0] < centre[0] ? 'end' : 'start'}" dominant-baseline="middle" font-size="17" font-weight="800">${gene.symbol}</text></svg>`;
}

async function drawChromosome(gene) {
  if (gene.chromosome === 'MT') return show('.chromosome', ring(gene));
  await loadScript('vendor/ideogram/ideogram.min.js');
  const place = $('.chromosome');
  new window.Ideogram({
    container: '.chromosome', organism: 'human', dataDir: 'vendor/ideogram/', chromosomes: [gene.chromosome], orientation: 'horizontal',
    chrHeight: Math.max(240, place.clientWidth - 110), chrWidth: 26, chrLabelSize: 16, annotationHeight: 8, annotationsColor: '#7FE0F5', rotatable: false, showAnnotTooltip: false,
    annotations: [{ name: gene.symbol, chr: gene.chromosome, start: gene.start, stop: gene.start + gene.length - 1 }],
  });
}

function similarGene(gene) {
  const identity = round(gene.identity), href = gene.stored ? pageOf('gene', gene.gene_id) : `https://www.ensembl.org/Homo_sapiens/Gene/Summary?g=${gene.gene_id}`;
  return html`<a class="link-box similar" href="${href}"><span>${gene.symbol ?? gene.gene_id}${gene.stored ? '' : html`<span class="outside">Opens in Ensembl</span>`}</span>
    <span class="track" aria-hidden="true"><span style="width: ${identity}%"></span></span><span class="number">${identity}% similarity</span></a>`;
}

async function showGene(id) {
  const gene = await api(`/genes/${encodeURIComponent(id)}`);
  const proteins = await Promise.all(gene.proteins.map((mol) => getElement('molecules', mol).then(({ name }) => ({ id: mol, name }), () => ({ id: mol, name: mol }))));
  const similar = [...gene.paralogues].sort((a, b) => b.identity - a.identity), mitochondrial = gene.chromosome === 'MT';
  document.title = `${gene.symbol} | BioTrace`;
  show('#content', html`<h1 style="color: var(--gene)">${gene.symbol}</h1>
    <div class="columns"><div><dl class="facts"><dt>Chromosome</dt><dd>${mitochondrial ? 'Mitochondrial DNA' : gene.chromosome ?? 'Not on a standard chromosome'}</dd>
        <dt>Length</dt><dd>${gene.length.toLocaleString('en-GB')} nucleotides</dd><dt>Ensembl entry</dt><dd><a href="${gene.gene_page_url}">${gene.gene_id}</a></dd></dl>
      ${proteins.length ? html`<section style="margin-top: 32px"><h2 style="font-size: 28px">Proteins</h2>${shortList(proteins.map(({ id: mol, name }) => html`<a class="link-box" href="${moleculePage(mol)}">${name}</a>`))}</section>` : ''}</div>
      ${gene.chromosome ? html`<figure class="wide"><div class="panel chromosome"></div>${mitochondrial ? html`<figcaption>Mitochondrial DNA is a small circle, separate from the chromosomes.</figcaption>` : ''}</figure>` : ''}</div>
    <section class="section"><h2>Similar genes</h2>${similar.length ? shortList(similar.map(similarGene)) : html`<p class="muted">Ensembl doesn't list any similar human genes for this one.</p>`}</section>`);
  activateShortLists();
  // The page is complete without the drawing, so a failure only removes it.
  if (gene.chromosome) drawChromosome(gene).catch((error) => { console.warn(error); $('#content figure').remove(); });
}

if (requireLogin('explorer.html')) {
  load('#content', () => showGene(new URLSearchParams(location.search).get('id') ?? ''), "This gene isn't in BioTrace.");
  showSources(['ensembl']);
}
