import { checkConnection, loadSettings, originPattern } from './shared.js';

const $ = (id) => document.getElementById(id);
const s = await loadSettings();
for (const k of ['apiUrl', 'appUrl', 'token']) $(k).value = s[k];

$('form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const next = { apiUrl: $('apiUrl').value.trim(), appUrl: $('appUrl').value.trim(), token: $('token').value.trim() };
  const status = $('status');
  status.classList.remove('error');
  try {
    // The extension may only call the server you name here, and only after Chrome asks you.
    const granted = await chrome.permissions.request({ origins: [originPattern(next.apiUrl)] });
    if (!granted) throw new Error('Chrome needs permission to reach that server.');
    await chrome.storage.local.set(next);
    const usage = await checkConnection({ ...s, ...next });
    status.textContent = `Connected. ${usage.analysesToday} of ${usage.dailyQuota} analyses used today.`;
  } catch (err) {
    status.textContent = err.message || String(err);
    status.classList.add('error');
  }
});
