import { passwordError, repeatError } from '../account-rules.js';
import { api, clearSession, logout } from '../api.js';
import { $, dayText, fieldError, html, load, requireLogin, show } from '../ui.js';

let user;
const path = () => `/users/${user.username}`;

// ---------- Display name ----------
function showName() {
  show('#name', html`<div class="row apart"><span style="font-weight: 800; overflow-wrap: anywhere">${user.display_name || 'No display name'}</span><button type="button" class="button" id="edit" aria-label="Edit the display name">Edit</button></div>`);
  $('#edit').addEventListener('click', editName);
}

function editName() {
  show('#name', html`<form class="row"><input class="field" id="display" maxlength="60" aria-label="Display name" autocomplete="nickname" value="${user.display_name}" style="flex: 1 1 220px; width: auto">
    <button class="button main">Save</button><button type="button" class="button" id="cancel">Cancel</button><p class="error-text" id="display-error" role="alert" style="flex: 1 1 100%; margin: 0"></p></form>`);
  const input = $('#display');
  input.focus();
  $('#cancel').addEventListener('click', showName);
  input.addEventListener('keydown', (event) => { if (event.key === 'Escape') showName(); });
  $('#name form').addEventListener('submit', async (event) => {
    event.preventDefault();
    try {
      user = await api(path(), { method: 'PUT', json: { display_name: input.value.trim() } });
      showName();
    } catch (error) {
      fieldError(input, error.message);
    }
  });
}

// ---------- Password, log out and delete ----------
function activateSettings() {
  const form = $('#password-form'), open = $('#open-password'), confirm = $('#confirm-delete'), openDelete = $('#open-delete');
  const togglePassword = (shown) => { form.hidden = !shown; open.hidden = shown; form.reset(); fieldError(form.password); fieldError(form.repeat); if (shown) form.password.focus(); };
  open.addEventListener('click', () => togglePassword(true));
  $('#cancel-password').addEventListener('click', () => togglePassword(false));
  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const { password, repeat } = form, wrong = passwordError(password.value), different = repeatError(password.value, repeat.value);
    fieldError(password, wrong);
    fieldError(repeat, different);
    if (wrong || different) return;
    try {
      await api(path(), { method: 'PUT', json: { password: password.value } });
    } catch (error) {
      return fieldError(password, error.message);
    }
    clearSession(); // The API has closed every session.
    location.replace('login.html?message=password-changed');
  });

  $('#log-out').addEventListener('click', async () => { await logout(); location.replace('index.html'); });

  if (!confirm) return; // Administrators can't delete their own account.
  const toggleDelete = (shown) => { confirm.hidden = !shown; openDelete.hidden = shown; if (shown) $('#cancel-delete').focus(); };
  openDelete.addEventListener('click', () => toggleDelete(true));
  $('#cancel-delete').addEventListener('click', () => toggleDelete(false));
  $('#delete').addEventListener('click', async () => {
    try {
      await api(path(), { method: 'DELETE' });
    } catch (error) {
      $('#delete-error').textContent = error.message;
      return;
    }
    clearSession();
    location.replace('index.html');
  });
}

async function showProfile() {
  user = await api('/auth/me');
  const admin = user.role === 'admin';
  const field = (id, label, rule) => html`<div><label class="form-label" for="${id}">${label}</label><input class="field" id="${id}" name="${id}" type="password" autocomplete="new-password" aria-describedby="${id}-error">${rule ? html`<p class="rule">${rule}</p>` : ''}<p class="error-text" id="${id}-error" role="alert"></p></div>`;
  show('#content', html`<dl class="panel details"><div><dt>Display name</dt><dd id="name"></dd></div><div><dt>Username</dt><dd>${user.username}</dd></div>
      <div><dt>Role</dt><dd>${admin ? 'Administrator' : 'User'}</dd></div><div><dt>Member since</dt><dd>${dayText(user.created_at)}</dd></div></dl>
    <section class="setting"><div><h2>Your analyses</h2><p class="muted">Everything you've run, ready to open again.</p></div><a class="button" href="history.html">See your analyses</a></section>
    <section class="setting"><div><h2>Password</h2><p class="muted">Changing it closes your session on every device, this one included.</p></div><button type="button" class="button" id="open-password">Change password</button>
      <form class="password-form" id="password-form" novalidate hidden>${field('password', 'New password', '8 to 128 characters.')}${field('repeat', 'Repeat the new password')}
        <div class="row"><button class="button main">Change password</button><button type="button" class="button" id="cancel-password">Cancel</button></div></form></section>
    <section class="setting"><div><h2>Log out</h2><p class="muted">Closes your session on this device.</p></div><button type="button" class="button" id="log-out">Log out</button></section>
    ${admin ? '' : html`<section class="setting"><div><h2>Delete account</h2><p class="muted">Deletes your account forever.</p></div><button type="button" class="button danger" id="open-delete">Delete account</button>
      <div class="confirm danger" id="confirm-delete" role="alertdialog" aria-labelledby="delete-title" hidden><h3 id="delete-title" style="margin-bottom: 6px">Are you sure you want to delete your account?</h3>
        <p style="margin-bottom: 18px">This can't be undone, and nobody will be able to use the username <strong>${user.username}</strong> again, not even you.</p>
        <div class="row"><button type="button" class="button danger main" id="delete">Delete my account</button><button type="button" class="button" id="cancel-delete">Cancel</button></div><p class="error-text" id="delete-error" role="alert"></p></div></section>`}`);
  showName();
  activateSettings();
}

if (requireLogin('profile.html')) load('#content', showProfile);
