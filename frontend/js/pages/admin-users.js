// Admin, "Users": the list of users, creating them, changing their role and deleting them.
import { displayError, passwordError, usernameError } from '../account-rules.js';
import { api, getSession, query } from '../api.js';
import { $, $$, dayText, fieldError, html, options, show, showPager } from '../ui.js';

const PAGE_SIZE = 20;

export async function showUsers(panel) {
  let role = '', page = 0;
  const field = (id, label, type, rule) => html`<div><label class="form-label" for="${id}">${label}</label><input class="field" id="${id}" name="${id}" type="${type}" autocomplete="${type === 'password' ? 'new-password' : 'off'}" aria-describedby="${id}-error"><p class="rule">${rule}</p><p class="error-text" id="${id}-error" role="alert"></p></div>`;
  show(panel, html`<div class="row apart" style="margin-bottom: 20px"><div class="options" id="roles" role="radiogroup" aria-label="Role">${options('filter', [['', 'All'], ['user', 'Users'], ['admin', 'Administrators']], role)}</div><button type="button" class="button main" id="open-form">Create a user</button></div>
    <form class="panel" id="create" novalidate hidden style="margin-bottom: 24px"><h2>Create a user</h2>
      <div class="create-fields">${field('new-username', 'Username', 'text', '3 to 30 characters: lowercase letters, numbers and _.')}${field('new-display', 'Display name (optional)', 'text', 'Up to 60 characters.')}${field('new-password', 'Password', 'password', '8 to 128 characters.')}</div>
      <div class="row apart" style="align-items: flex-end"><div><div class="form-label">Role</div><div class="options" role="radiogroup" aria-label="Role of the new user">${options('role', [['user', 'User'], ['admin', 'Administrator']], 'user')}</div></div>
        <div class="row"><button type="button" class="button" id="close-form">Cancel</button><button class="button main">Create</button></div></div></form>
    <div role="status" id="message"></div><div id="users"></div>`);

  const notify = (text, wrong = false) => show($('#message', panel), text && html`<p class="notice" style="margin-bottom: 16px; ${wrong ? 'border-color: var(--error)' : ''}">${text}</p>`);

  // ---------- Create ----------
  const form = $('#create', panel), [username, display, password] = ['new-username', 'new-display', 'new-password'].map((name) => form.elements[name]);
  const toggleForm = (open) => {
    form.hidden = !open;
    $('#open-form', panel).hidden = open;
    form.reset();
    [username, display, password].forEach((input) => fieldError(input));
    if (open) { notify(''); username.focus(); }
  };
  $('#open-form', panel).addEventListener('click', () => toggleForm(true));
  $('#close-form', panel).addEventListener('click', () => toggleForm(false));
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const errors = [[username, usernameError(username.value)], [display, displayError(display.value.trim())], [password, passwordError(password.value)]];
    errors.forEach(([input, message]) => fieldError(input, message));
    if (errors.some(([, message]) => message)) return;
    const name = username.value, admin = form.elements.role.value === 'admin', button = $('.button.main', form);
    button.disabled = true;
    try {
      await api('/auth/register', { method: 'POST', json: { username: name, password: password.value, display_name: display.value.trim() } });
    } catch (error) {
      return fieldError(username, error.status === 409 ? 'That username is taken. Try another one.' : error.message);
    } finally {
      button.disabled = false;
    }
    toggleForm(false);
    // Everyone registers as a normal user, so an administrator needs a second request.
    try {
      if (admin) await setRole(name, 'admin');
      notify(`${name} was created${admin ? ' as an administrator' : ''}.`);
    } catch (error) {
      notify(`${name} was created, but only as a normal user: ${error.message}`, true);
    }
    showPage(page);
  });

  // ---------- Change role and delete ----------
  const setRole = (name, newRole) => api(`/users/${name}/role`, { method: 'PUT', json: { role: newRole } });
  const QUESTIONS = {
    makeAdmin: (name) => ({ title: `Make ${name} an administrator?`, text: 'They will be able to manage the sources and the users, you included.', button: 'Change role', run: () => setRole(name, 'admin'), done: `${name} is now an administrator.` }),
    makeUser: (name) => ({ title: `Make ${name} a normal user?`, text: "They won't be able to open the Admin page any more.", button: 'Change role', run: () => setRole(name, 'user'), done: `${name} is now a normal user.` }),
    remove: (name) => ({ title: `Delete ${name}?`, text: "This can't be undone, and the username can't be used again.", button: 'Delete', danger: true, run: () => api(`/users/${name}`, { method: 'DELETE' }), done: `${name} was deleted.` }),
  };

  // The confirmation is a new row under the user's row.
  function ask(row, question) {
    $('.asking', panel)?.remove();
    notify('');
    const kind = question.danger ? 'danger' : '';
    row.insertAdjacentHTML('afterend', html`<tr class="asking"><td colspan="5" style="padding: 12px 0 16px"><div class="confirm ${kind} row apart" role="alertdialog" aria-label="${question.title}"><div style="flex: 1 1 420px"><strong>${question.title}</strong><p>${question.text}</p></div>
      <div class="row"><button type="button" class="button">Cancel</button><button type="button" class="button main ${kind}">${question.button}</button></div></div></td></tr>`);
    const asking = $('.asking', panel), [cancel, confirm] = $$('button', asking);
    cancel.focus();
    cancel.addEventListener('click', () => asking.remove());
    confirm.addEventListener('click', async () => {
      confirm.disabled = true;
      try {
        await question.run();
        notify(question.done);
      } catch (error) {
        notify(error.message, true);
      }
      showPage(page);
    });
  }

  // ---------- List ----------
  async function showPage(newPage) {
    page = newPage;
    const asked = role, place = $('#users', panel);
    let users;
    try {
      users = await api(`/users${query({ role, limit: PAGE_SIZE, offset: page * PAGE_SIZE })}`);
    } catch (error) {
      return show(place, html`<p role="alert">${error.message}</p>`);
    }
    if (asked !== role || page !== newPage) return; // Something else was chosen while this was loading.
    if (!users.items.length && page > 0) return showPage(page - 1); // The last one of this page was deleted.
    const me = getSession()?.username;
    show(place, html`<div class="table-box"><table><thead><tr><th scope="col">Username</th><th scope="col">Display name</th><th scope="col">Role</th><th scope="col">Member since</th><th scope="col"><span class="visually-hidden">Actions</span></th></tr></thead>
      <tbody>${users.items.map((user) => {
        const admin = user.role === 'admin';
        return html`<tr><th scope="row" style="font-weight: 800">${user.username}</th><td style="overflow-wrap: anywhere">${user.display_name || '–'}</td><td style="font-weight: 600; ${admin ? 'color: var(--action)' : ''}">${admin ? 'Administrator' : 'User'}</td><td>${dayText(user.created_at)}</td>
          <td class="number" style="height: 56px">${user.username === me ? html`<span class="muted">You</span>` : html`<span style="display: inline-flex; gap: 10px"><button type="button" class="button compact" data-name="${user.username}" data-ask="${admin ? 'makeUser' : 'makeAdmin'}">${admin ? 'Make user' : 'Make administrator'}</button><button type="button" class="button compact danger" data-name="${user.username}" data-ask="remove" aria-label="Delete ${user.username}">Delete</button></span>`}</td></tr>`;
      })}</tbody></table></div><div></div>`);
    for (const button of $$('[data-ask]', place)) button.addEventListener('click', () => ask(button.closest('tr'), QUESTIONS[button.dataset.ask](button.dataset.name)));
    showPager(place.lastElementChild, page, users.total, PAGE_SIZE, showPage);
  }
  $('#roles', panel).addEventListener('change', (event) => { role = event.target.value; showPage(0); });
  await showPage(0);
}
