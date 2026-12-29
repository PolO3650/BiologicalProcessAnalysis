import { api, getSession } from '../api.js';
import { $, $$, load, requireLogin, show } from '../ui.js';
import { showRaw } from './admin-raw.js';
import { showSourcesTab } from './admin-sources.js';
import { showUsage } from './admin-usage.js';
import { showUsers } from './admin-users.js';

const TABS = { sources: showSourcesTab, users: showUsers, usage: showUsage, raw: showRaw };

// Opening a tab stops what the previous one was doing (the questions about the runs in progress).
let leave = null;
function openTab(name) {
  leave?.abort();
  leave = new AbortController();
  history.replaceState(null, '', `?tab=${name}`);
  $$('.tabs button').forEach((button) => button.setAttribute('aria-selected', button.id === `tab-${name}`));
  // Each tab draws in its own element, so an answer that arrives late can't write over the next tab.
  const panel = document.createElement('div');
  show('#panel', '').append(panel);
  $('#panel').setAttribute('aria-labelledby', `tab-${name}`);
  load(panel, () => TABS[name](panel, leave.signal));
}

async function start() {
  // The role saved in the browser could be old or changed by hand, so the API has the last word.
  const user = await api('/auth/me');
  if (user.role !== 'admin') return location.replace('index.html');
  $('#admin').hidden = false;
  $$('.tabs button').forEach((button) => button.addEventListener('click', () => openTab(button.id.slice(4))));
  const wanted = new URLSearchParams(location.search).get('tab');
  openTab(wanted in TABS ? wanted : 'sources');
}

if (getSession() && getSession().role !== 'admin') location.replace('index.html');
else if (requireLogin('admin.html')) start().catch((error) => show('main', error.message));
