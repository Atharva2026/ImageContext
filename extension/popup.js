import { analyse, filenameFor, loadSettings } from './shared.js';

const $ = (id) => document.getElementById(id);
const settings = await loadSettings();
$('mode').value = settings.mode;
$('server').textContent = new URL(settings.apiUrl).host;
$('mode').addEventListener('change', () => chrome.storage.local.set({ mode: $('mode').value }));

const say = (text, error = false) => {
  $('status').textContent = text;
  $('status').classList.toggle('error', error);
};

if (!settings.token) say('Add your server and API token in Settings first.', true);

$('go').addEventListener('click', async () => {
  $('go').disabled = true;
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    say('Capturing…');
    const dataUrl = await chrome.tabs.captureVisibleTab(tab.windowId, { format: 'png' });
    say('Uploading and starting the analysis…');
    const url = await analyse({ ...settings, mode: $('mode').value }, dataUrl, filenameFor(tab));
    await chrome.tabs.create({ url, index: tab.index + 1 });
    window.close();
  } catch (e) {
    say(e.message || String(e), true);
    $('go').disabled = false;
  }
});
