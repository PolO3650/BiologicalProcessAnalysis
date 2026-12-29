// Everything related to calling the API: the session (tokens), the requests and the errors.

// nginx serves the pages and sends every address that starts with /api to the API.
// With "python -m http.server 5173" (without Docker) there is no nginx, so the API is called directly.
const API = location.port === '5173' ? `http://${location.hostname}:8000` : '/api';
const SESSION = 'biotrace-session';

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status; // 0 if the API didn't answer at all.
  }
}

// ---------- Session ----------
// { access, refresh, role, username } in localStorage, so every tab shares it.
export function getSession() {
  try { return JSON.parse(localStorage.getItem(SESSION)); } catch { return null; }
}

function saveSession(tokens, username) {
  localStorage.setItem(SESSION, JSON.stringify({ access: tokens.access_token, refresh: tokens.refresh_token, role: tokens.role, username }));
}

export function clearSession() {
  localStorage.removeItem(SESSION);
}

export async function login(username, password) {
  // The login endpoint expects a form (OAuth2), not JSON.
  const tokens = await send('/auth/login', { method: 'POST', body: new URLSearchParams({ username, password }) });
  saveSession(tokens, username);
}

export async function logout() {
  const session = getSession();
  clearSession();
  // If this fails the session is still closed in this browser, so the error can be ignored.
  if (session) await send('/auth/logout', { method: 'POST', json: { refresh_token: session.refresh } }).catch(() => {});
}

// ---------- Requests ----------
// One request, without dealing with expired tokens.
async function send(path, { method = 'GET', json, body, token } = {}) {
  const headers = {};
  if (json !== undefined) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(json); }
  if (token) headers.Authorization = `Bearer ${token}`;
  let response;
  try {
    response = await fetch(API + path, { method, headers, body });
  } catch {
    throw new ApiError(0, "BioTrace isn't answering. Check your connection and try again.");
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null); // Some errors (500) are not JSON.
  // The only useful answer with an error code: /health answers 503 when the database is down.
  if (response.ok || (path === '/health' && data)) return data;
  throw new ApiError(response.status, errorText(response.status, data));
}

// The API sends a text for its own errors, and a list for the ones detected by FastAPI (422).
function errorText(status, data) {
  if (typeof data?.detail === 'string') return data.detail;
  if (Array.isArray(data?.detail)) return data.detail.map((error) => error.msg).join('. ');
  return status >= 500 ? 'Something went wrong in BioTrace. Try again later.' : `The request failed (${status}).`;
}

// Exchanges the refresh token for a new pair. Each refresh token only works once, so if several requests
// (or several tabs) need it at the same time, only the first one asks and the others use its result.
function refreshSession(expired) {
  const refresh = async () => {
    const session = getSession();
    if (!session) throw new ApiError(401, 'Your session has ended.');
    if (session.access !== expired) return session.access; // Someone else has already renewed it.
    const tokens = await send('/auth/refresh', { method: 'POST', json: { refresh_token: session.refresh } });
    saveSession(tokens, session.username);
    return tokens.access_token;
  };
  if (navigator.locks) return navigator.locks.request('biotrace-refresh', refresh);
  renewing ??= refresh().finally(() => { renewing = null; });
  return renewing;
}
let renewing = null;

// The function that the pages use: adds the token, and renews it if it has expired.
export async function api(path, options = {}) {
  const token = getSession()?.access;
  try {
    return await send(path, { ...options, token });
  } catch (error) {
    if (error.status !== 401 || !token) throw error;
  }
  let renewed;
  try {
    renewed = await refreshSession(token);
  } catch (error) {
    if (error.status === 401) { // The session can't be renewed: log in again and come back here.
      clearSession();
      location.replace(`login.html?next=${encodeURIComponent(currentPage())}`);
      return new Promise(() => {}); // The page is changing, so nothing else should run.
    }
    throw error;
  }
  return send(path, { ...options, token: renewed });
}

export function currentPage() {
  return (location.pathname.split('/').pop() || 'index.html') + location.search;
}

// Builds "?a=1&b=2", leaving out the empty values.
export function query(params) {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value !== null && value !== undefined && value !== '') search.set(key, value);
  return search.size ? `?${search}` : '';
}

// Every item of a paginated list: the first page says how many there are, and the rest are requested together.
export async function getAll(path, params = {}) {
  const limit = 100; // The maximum of the API.
  const first = await api(path + query({ ...params, limit, offset: 0 }));
  const offsets = [];
  for (let offset = limit; offset < first.total; offset += limit) offsets.push(offset);
  const rest = await Promise.all(offsets.map((offset) => api(path + query({ ...params, limit, offset }))));
  return { ...first, items: [first, ...rest].flatMap((page) => page.items) };
}

// ---------- Elements ----------
// Requests the same element only once per page.
const elements = new Map();
export function getElement(collection, id) {
  const path = `/${collection}/${encodeURIComponent(id)}`;
  if (!elements.has(path)) elements.set(path, api(path));
  return elements.get(path);
}

// Lists of { id, name } for the search boxes, sorted by name.
const lists = new Map();
const LISTS = {
  pathway: ['/pathways', {}, (item) => ({ id: item.st_id, name: item.name })],
  reaction: ['/reactions', {}, (item) => ({ id: item.st_id, name: item.name })],
  protein: ['/molecules', { kind: 'protein' }, (item) => ({ id: item.mol_id, name: item.name })],
  small_molecule: ['/molecules', { kind: 'small_molecule' }, (item) => ({ id: item.mol_id, name: item.name })],
  gene: ['/genes', {}, (item) => ({ id: item.gene_id, name: item.symbol })],
};
export function getList(kind) {
  if (!lists.has(kind)) {
    const [path, params, simplify] = LISTS[kind];
    const list = getAll(path, params).then(({ items }) => items.map(simplify).sort((a, b) => a.name.localeCompare(b.name)));
    list.catch(() => lists.delete(kind)); // If it fails, the next time it is requested again.
    lists.set(kind, list);
  }
  return lists.get(kind);
}
