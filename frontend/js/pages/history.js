import { api, getElement, getList, getSession, query } from '../api.js';
import { $, $$, capital, html, KINDS, load, momentText, plural, requireLogin, show, showPager } from '../ui.js';

const PAGE_SIZE = 10;

// ---------- Names ----------
// The history only has ids: this finds the name and the type of each element. If it can't, it leaves the id.
async function describe(id, kind) {
  try {
    if (id.startsWith('ENSG')) return `${(await getElement('genes', id)).symbol} (gene)`;
    if (!id.startsWith('R-HSA-')) return `${(await getElement('molecules', id)).name} (${id.startsWith('CHEBI:') ? 'small molecule' : 'protein'})`;
    const pathway = (await getList('pathway')).find((item) => item.id === id);
    if (pathway) return `${pathway.name} (pathway)`;
    return `${(await getElement('reactions', id)).name} (reaction)`;
  } catch {
    return kind ? `${id} (${KINDS[kind].label.toLowerCase()})` : id;
  }
}

// ---------- The analyses ----------
// For each type: its question, its page, and its filters in words (the default values included).
const common = (p) => `common molecules ${p.include_common ? 'included' : 'not included'}`;
const ANALYSES = {
  'hubs': ['Which molecules show up the most?', 'hubs.html', async (p) => {
    const by = p.sort_by === 'pathways' ? 'pathway' : 'reaction';
    return [`sorted by ${by}s`, p.kind === 'protein' ? 'only proteins' : p.kind ? 'only small molecules' : 'all types', `at least ${plural(p.min_count, by)}`, common(p)];
  }],
  'backups-diseases': ['Are enzymes without a backup linked to more diseases?', 'backups.html', async (p) =>
    [p.pathway_id ? (await describe(p.pathway_id)).replace(' (pathway)', '') : 'all the pathways', `${p.groups} groups`]],
  'papers': ['How has research evolved?', 'papers.html', async (p) => {
    const { start_year: start, end_year: end } = p;
    return [await describe(p.element_id, p.kind), start && end ? `from ${start} to ${end}` : start ? `from ${start}` : end ? `until ${end}` : 'all years'];
  }],
  'backup-genes': ["Which genes could cover for another's malfunction?", 'backup-genes.html', async (p) => [`minimum similarity of ${p.min_identity}%`]],
  'connection': ['How are two elements connected?', 'connection.html', async (p) => {
    const [start, goal] = await Promise.all([describe(p.start), describe(p.goal)]);
    return [`from ${start} to ${goal}`, `${plural(p.max_depth, 'step')} at most`, common(p)];
  }],
};

async function showPage(page) {
  const history = `/users/${getSession().username}/history`;
  const { items, total } = await api(history + query({ limit: PAGE_SIZE, offset: page * PAGE_SIZE }));
  if (!items.length && page > 0) return showPage(Math.max(0, Math.ceil(total / PAGE_SIZE) - 1)); // The last one of this page was deleted.
  if (!total) return show('#content', html`<p style="margin: 16px 0 28px; font-size: 19px">You haven't run any analyses yet.</p><a class="button main" href="analysis.html">See the analyses</a>`);
  const words = await Promise.all(items.map((item) => ANALYSES[item.kind][2](item.params)));
  show('#content', html`<p class="lead" style="margin-bottom: 20px">Choose one to run it again with the same filters.</p>
    <ul class="plain-list history-list">${items.map((item, i) => {
      const [question, address] = ANALYSES[item.kind], text = capital(words[i].join(', '));
      return html`<li><a href="${address}${query(item.params)}"><span><strong>${question}</strong><span class="words">${text}</span></span><time datetime="${item.run_at}">${momentText(item.run_at)}</time></a>
        <button type="button" class="icon-button" data-id="${item.analysis_id}" title="Delete from your history" aria-label="Delete from your history: ${question} ${text}"><svg aria-hidden="true" width="22" height="22" viewBox="0 0 22 22"><path d="M3.5 6h15M8.5 6V3.5h5V6M5.5 6l1 12.5h9l1-12.5M9.2 9.5v5.5M12.8 9.5v5.5" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"></path></svg></button></li>`;
    })}</ul><p class="error-text" id="delete-error" role="alert"></p><div id="pager"></div>`);
  const fail = (error) => { $('#delete-error').textContent = error.message; };
  showPager('#pager', page, total, PAGE_SIZE, (next) => showPage(next).then(() => scrollTo(0, 0), fail));
  for (const button of $$('.icon-button')) button.addEventListener('click', async () => {
    button.disabled = true;
    try {
      await api(`${history}/${button.dataset.id}`, { method: 'DELETE' }).catch((error) => { if (error.status !== 404) throw error; }); // 404: already deleted in another tab.
      await showPage(page);
    } catch (error) {
      button.disabled = false;
      fail(error);
    }
  });
}

if (requireLogin('profile.html')) load('#content', () => showPage(0));
