import { getSession, login } from '../api.js';
import { $, fieldError, nextPage, startPage } from '../ui.js';

if (getSession()) location.replace('index.html');
startPage('login.html');

const search = new URLSearchParams(location.search);
$('#signup-link').href = `signup.html${search.has('next') ? `?next=${encodeURIComponent(nextPage())}` : ''}`;
$('#changed').hidden = search.get('message') !== 'password-changed';
$('#created').hidden = search.get('message') !== 'account-created';

$('#form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const { username, password } = event.target.elements, button = $('#form button');
  fieldError(username, username.value ? '' : 'Enter your username.');
  fieldError(password, password.value ? '' : 'Enter your password.');
  if (!username.value || !password.value) return;
  button.disabled = true;
  try {
    await login(username.value, password.value);
    location.replace(nextPage());
  } catch (error) {
    fieldError(password, error.status === 401 ? 'Incorrect username or password.' : error.message);
    password.value = '';
    button.disabled = false;
    password.focus();
  }
});
