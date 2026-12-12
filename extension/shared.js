// Settings live in chrome.storage.local (not sync), so the API token never leaves this browser profile.
export const DEFAULTS = { apiUrl: 'http://localhost:8000', appUrl: 'http://localhost:5173', token: '', mode: 'auto' };

export async function loadSettings() {
  return { ...DEFAULTS, ...(await chrome.storage.local.get(Object.keys(DEFAULTS))) };
}

export const trimSlash = (u) => u.replace(/\/+$/, '');

/** Host permission pattern for the API origin, asked for once from the options page. */
export function originPattern(apiUrl) {
  const u = new URL(apiUrl);
  return `${u.protocol}//${u.hostname}/*`;
}

async function api(settings, path, init = {}) {
  const res = await fetch(`${trimSlash(settings.apiUrl)}/api/v1${path}`, {
    ...init,
    headers: { ...(init.headers || {}), ...(settings.token ? { Authorization: `Bearer ${settings.token}` } : {}) },
  });
  const body = res.status === 204 ? null : await res.json().catch(() => null);
  if (!res.ok) throw new Error(body?.error?.message || `The server answered ${res.status}.`);
  return body;
}

/** Upload a PNG data URL, start an analysis, and return the URL of its results page. */
export async function analyse(settings, dataUrl, filename) {
  const blob = await (await fetch(dataUrl)).blob();
  const form = new FormData();
  form.append('file', blob, filename);
  const image = await api(settings, '/images', { method: 'POST', body: form });
  const run = await api(settings, '/analyses', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ image_id: image.id, mode: settings.mode }),
  });
  return `${trimSlash(settings.appUrl)}/analyses/${run.analysis_id}`;
}

export const checkConnection = (settings) => api(settings, '/usage');

export function filenameFor(tab) {
  const base = (tab.title || new URL(tab.url || 'https://page').hostname || 'tab')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
    .slice(0, 60);
  return `${base || 'tab'}.png`;
}
