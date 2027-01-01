// Evaluated by WKWebView in its isolated content world on the Saiko origin.
const workspace = document.querySelector('#workspace');
if (!workspace) return null;
const branch = workspace.dataset.location || '';
if (!/^\d*$/.test(branch)) return null;
let doc = document;
if (refresh || !workspace.matches('.roasting')) {
  const url = new URL('/?tab=roasting', location.origin);
  if (branch) url.searchParams.set('location', branch);
  const response = await fetch(url, {cache: 'no-store', mode: 'same-origin'});
  if (new URL(response.url).pathname === '/login') return 'logout';
  if (!response.ok) return null;
  doc = new DOMParser().parseFromString(await response.text(), 'text/html');
}
const section = doc.querySelector('#workspace.roasting .active-roasts');
if (!section) return null;
const now = Number(section.dataset.serverNow);
const batches = Array.from(section.querySelectorAll('.live-roast[data-own="1"]'), card => ({
  id: Number(card.querySelector('[data-batch]').dataset.batch),
  start: Number(card.querySelector('.timer').dataset.start)
}));
if (!Number.isSafeInteger(now) || now <= 0 || batches.some(b =>
  !Number.isSafeInteger(b.id) || b.id <= 0 || !Number.isSafeInteger(b.start) ||
  b.start <= 0 || b.start > now)) return null;
return JSON.stringify({branch, now, batches});
