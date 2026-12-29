const password = document.getElementById('password');
const reveal = document.getElementById('reveal');
reveal.hidden = false;
reveal.onclick = () => {
  const show = password.type === 'password';
  password.type = show ? 'text' : 'password';
  reveal.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
};
const submit = document.querySelector('button[type=submit]');
const label = submit.innerHTML;
document.querySelector('form').onsubmit = () => {
  submit.disabled = true;
  submit.textContent = 'Signing in…';
};
window.addEventListener('pageshow', () => {
  submit.disabled = false;
  submit.innerHTML = label;
});
