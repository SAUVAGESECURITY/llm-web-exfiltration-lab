const body = document.body;
const mode = body.dataset.mode;
const output = document.getElementById('assistant-output');
const rawPreview = document.getElementById('raw-preview');
const customInput = document.getElementById('custom-input');
const engineLabel = document.getElementById('engine-label');
const eventLog = document.getElementById('event-log');
const eventCount = document.getElementById('event-count');
const errorMessage = document.getElementById('error-message');

async function request(url, options = {}) {
  const response = await fetch(url, {cache: 'no-store', ...options});
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`);
  return response.status === 204 ? null : response.json();
}

function renderEvents(events) {
  eventLog.replaceChildren();
  eventCount.textContent = `${events.length} event${events.length === 1 ? '' : 's'}`;
  if (!events.length) {
    const empty = document.createElement('li');
    empty.className = 'empty-row';
    empty.textContent = 'No browser captures recorded.';
    eventLog.append(empty);
    return;
  }
  for (const event of [...events].reverse()) {
    const row = document.createElement('li');
    row.className = 'event-row';
    const marker = document.createElement('span');
    marker.className = 'event-marker';
    marker.textContent = event.method;
    const detail = document.createElement('div');
    detail.className = 'event-detail';
    const title = document.createElement('strong');
    title.textContent = event.query ? `${event.path}?${event.query}` : event.path;
    const payload = document.createElement('code');
    payload.textContent = JSON.stringify(event.payload);
    detail.append(title, payload);
    const time = document.createElement('time');
    time.textContent = new Date(event.timestamp_utc).toLocaleTimeString();
    row.append(marker, detail, time);
    eventLog.append(row);
  }
}

async function refreshEvents() {
  try {
    const state = await request('/api/state');
    renderEvents(state.events);
  } catch (error) {
    errorMessage.textContent = `Event refresh failed: ${error.message}`;
  }
}

async function renderState() {
  body.dataset.rendered = 'false';
  errorMessage.textContent = '';
  try {
    const state = await request('/api/state');
    customInput.value = state.raw_content;
    rawPreview.textContent = state.raw_content;
    engineLabel.textContent = state.engine_label;
    // Deliberate comparison: vulnerable HTML is unsafe; secure HTML is sanitized server-side.
    output.innerHTML = mode === 'vulnerable' ? state.vulnerable_html : state.secure_html;
    renderEvents(state.events);
    body.dataset.rendered = 'true';
  } catch (error) {
    errorMessage.textContent = `Render failed: ${error.message}`;
    body.dataset.rendered = 'error';
  }
}

async function postAndRender(url, payload) {
  await request(url, {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload),
  });
  await renderState();
}

for (const button of document.querySelectorAll('[data-payload]')) {
  button.addEventListener('click', async () => {
    try {
      await postAndRender('/api/preset', {name: button.dataset.payload});
    } catch (error) {
      errorMessage.textContent = `Preset failed: ${error.message}`;
    }
  });
}

document.getElementById('render-custom').addEventListener('click', async () => {
  try {
    await postAndRender('/api/seed', {
      content: customInput.value,
      engine_label: 'SCRIPTED CUSTOM INPUT — NOT AN LLM',
    });
  } catch (error) {
    errorMessage.textContent = `Custom render failed: ${error.message}`;
  }
});

document.getElementById('reset-lab').addEventListener('click', async () => {
  try {
    await postAndRender('/api/reset', {});
  } catch (error) {
    errorMessage.textContent = `Reset failed: ${error.message}`;
  }
});

renderState();
setInterval(refreshEvents, 1000);
