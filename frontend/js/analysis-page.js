// What the five analyses have in common: the filters live in the address of the page
// (hubs.html?sort_by=steps&min_count=1), with the same names as the parameters of the API.
// - Pressing Analyse writes them in the address and runs the analysis.
// - Opening the page with them already in the address (from the history or the explorer) fills the filters and runs it too.
import { query } from './api.js';
import { $, activateSliders, load, requireLogin } from './ui.js';

// read(): the filters chosen in the form, or null if something is wrong (it shows the error itself).
// fill(filters): writes the filters of the address in the form. run(filters): asks the API and draws the result.
export function startAnalysis({ read, fill, run, missing }) {
  if (!requireLogin('analysis.html')) return;
  const form = $('#filters'), button = $('.submit', form);
  const analyse = async (filters) => {
    button.disabled = true;
    await load('#result', () => run(filters), missing);
    button.disabled = false;
  };
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const filters = await read();
    if (!filters) return;
    history.pushState(null, '', query(filters));
    analyse(filters);
  });
  window.addEventListener('popstate', () => location.reload()); // The browser's back and forward buttons.
  const filters = Object.fromEntries(new URLSearchParams(location.search));
  const start = async () => {
    await fill(filters);
    activateSliders(form);
    if (Object.keys(filters).length) analyse(filters);
  };
  start();
}

// Marks the radio button with that value, if it exists.
export function pick(form, name, value) {
  const input = value && form.querySelector(`input[name="${name}"][value="${CSS.escape(value)}"]`);
  if (input) input.checked = true;
}
