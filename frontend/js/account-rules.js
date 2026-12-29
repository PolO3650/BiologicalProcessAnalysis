// The rules of the API for the user's data. Each function returns the error, or '' if the value is right.
export function usernameError(value) {
  if (!value) return 'Enter a username.';
  return /^[a-z0-9_]{3,30}$/.test(value) ? '' : 'Use 3 to 30 lowercase letters, numbers or _.';
}
export function displayError(value) {
  return value.length > 60 ? 'Use 60 characters at most.' : '';
}
export function passwordError(value) {
  if (!value) return 'Enter a password.';
  if (value.length < 8) return 'Use at least 8 characters.';
  return value.length > 128 ? 'Use 128 characters at most.' : '';
}
export function repeatError(password, repeat) {
  return password === repeat ? '' : "The passwords don't match.";
}
