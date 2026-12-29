import { displayError, passwordError, repeatError, usernameError } from '../account-rules.js';
import { api, getSession, login } from '../api.js';
import { $, fieldError, nextPage, startPage } from '../ui.js';

if (getSession()) location.replace('index.html');
startPage('signup.html');

const hasNext = new URLSearchParams(location.search).has('next');
const next = hasNext ? `next=${encodeURIComponent(nextPage())}` : '';
$('#login-link').href = `login.html${next && `?${next}`}`;

$('#form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const { username, display, password, repeat } = event.target.elements, button = $('#form button');
  const errors = [
    [username, usernameError(username.value)], [display, displayError(display.value.trim())],
    [password, passwordError(password.value)], [repeat, repeatError(password.value, repeat.value)],
  ];
  errors.forEach(([input, message]) => fieldError(input, message));
  const wrong = errors.find(([, message]) => message);
  if (wrong) return wrong[0].focus();
  button.disabled = true;
  try {
    await api('/auth/register', { method: 'POST', json: { username: username.value, password: password.value, display_name: display.value.trim() } });
  } catch (error) {
    fieldError(username, error.status === 409 ? 'That username is taken. Try another one.' : error.message);
    password.value = '';
    repeat.value = '';
    button.disabled = false;
    return username.focus();
  }
  // The account exists now: log in with it. If that fails, the person can do it from the login page.
  try {
    await login(username.value, password.value);
    location.replace(nextPage());
  } catch {
    location.replace(`login.html?message=account-created${next && `&${next}`}`);
  }
});
