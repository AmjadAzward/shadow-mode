const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct = x => Math.round(x * 100) + '%';
const clock = ts => new Date(ts * 1000).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit', second: '2-digit'});
const hm = ts => new Date(ts * 1000).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'});
const BLURB = ['Predicts silently', 'Shows proposals', 'Prepares the reply', 'Acts after a click', 'Acts, recallable', 'Acts and logs'];
const TABS = [['pending', 'Inbox'], ['exception', 'Needs a person'], ['awaiting_approval', 'Approvals'], ['held', 'Auto-handled'], ['done', 'Done'], ['follow_up', 'Follow-up']];
const STATUS = {pending: ['Waiting for you', 'plain'], exception: ['Needs a person', 'warn'], awaiting_approval: ['Awaiting approval', 'plain'],
  held: ['Held, can be recalled', 'warn'], done: ['Done', 'ok']};

let S = null, tab = 'pending', sel = null, detailKey = '', chosen = null, tplText = '', insight = 'report';
let queueSearch = '', searchTimer;

const savedTheme = localStorage.getItem('shadow-theme');
if (savedTheme) {
  document.documentElement.dataset.theme = savedTheme;
  document.documentElement.style.colorScheme = savedTheme;
}

function updateThemeButton() {
  const theme = document.documentElement.dataset.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
  const button = $('#theme');
  if (button) button.setAttribute('aria-label', `Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`);
}
updateThemeButton();
document.addEventListener('click', e => {
  if (e.target.closest('#theme')) {
    const current = document.documentElement.dataset.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
    const next = current === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    document.documentElement.style.colorScheme = next;
    localStorage.setItem('shadow-theme', next);
    updateThemeButton();
  }
});

const resetDialog = $('#reset-dialog');
resetDialog.addEventListener('cancel', e => {
  e.preventDefault();
  resetDialog.close('cancel');
});
resetDialog.addEventListener('close', () => {
  if (resetDialog.returnValue === 'reset') {
    sel = null;
    run(() => api('/reset', 'POST'));
  }
});

const hue = n => { let h = 0; for (const c of n) h = (h * 31 + c.charCodeAt(0)) % 360; return h; };
const avatar = (name, big) => `<span class="av ${big ? 'lg' : ''}" style="--h:${hue(name)}">${esc(name.split(' ').map(w => w[0]).slice(0, 2).join(''))}</span>`;
const tag = (label, extra = '') => `<span class="tag l-${esc(label)}">${esc(label)}${extra}</span>`;

async function api(path, method = 'GET', body) {
  const r = await fetch('/api' + path, {method, headers: {'Content-Type': 'application/json'}, body: body ? JSON.stringify(body) : undefined});
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
function toast(msg) {
  const t = $('#toast'); t.textContent = msg; t.classList.add('show');
  clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove('show'), 2800);
}
async function run(fn) { try { await fn(); } catch (e) { toast(e.message); } await refresh(true); }

/* ---------- ladder ---------- */
function renderLadder() {
  const g = S.gate, L = S.level;
  $('#levelpill').textContent = `Level ${L} · ${S.level_name}`;
  const steps = S.levels.map((n, i) => {
    const cls = i < L ? 'earned' : i === L ? 'current' : 'shadow';
    return `<div class="step ${cls}" style="height:${94 + i * 18}px"${i === L ? ' aria-current="step"' : ''}><span class="num">${i}</span><b>${esc(n)}</b><small>${BLURB[i]}</small></div>`;
  }).join('');
  let gate;
  if (g.final) gate = `<div class="gate-copy"><div class="big">Top of the ladder</div><p class="muted">Every action is still logged and accuracy is still watched. If it slips, the workflow steps back on its own.</p></div>`;
  else {
    const p = Math.round(Math.min(1, g.n / g.need_n) * 100);
    const rateOk = g.n && g.rate >= g.need_rate - 1e-9;
    gate = `<div class="gatehead"><div class="ring ${g.ready ? 'ready' : ''}" style="--p:${p}"><div><b>${g.n}</b><small>of ${g.need_n}</small></div></div>
      <div class="gate-copy"><div class="big">${g.ready ? 'Ready for level ' + g.next : 'Earning level ' + g.next}</div>
      <span class="muted">${g.n ? pct(g.rate) + ' right so far, needs ' + pct(g.need_rate) : 'Needs ' + pct(g.need_rate) + ' right over ' + g.need_n + ' items'}</span></div></div>
      <div class="bar ${rateOk ? 'ok' : ''}" title="Accuracy so far"><i style="width:${g.n ? pct(g.rate) : '0%'}"></i></div>
      <div class="muted" style="font-size:12.5px">Judged on the last ${g.window} items at this level.</div>`;
  }
  const drops = Array.from({length: L}, (_, i) => `<option value="${i}">Level ${i} · ${esc(S.levels[i])}</option>`).join('');
  $('#ladder').innerHTML = `<div class="ladder-main"><div class="section-heading"><span class="eyebrow">AUTONOMY FRAMEWORK</span><h2>Trust, earned step by step</h2></div><div class="steps">${steps}</div></div>
    <div class="gatecol">${gate}<div class="gate-actions">
      ${g.final ? '' : `<button class="primary" data-act="promote" ${g.ready ? '' : 'disabled'}>Promote to level ${g.next}</button>`}
      ${L ? `<select id="drop" aria-label="Step back to a lower level"><option value="">Step back to…</option>${drops}</select>` : ''}
    </div></div>`;
  const cur = $('.step.current');
  if (cur && cur.parentElement.scrollWidth > cur.parentElement.clientWidth) cur.parentElement.scrollLeft = Math.max(0, cur.offsetLeft - 12);
}

/* ---------- queue ---------- */
const EMPTY_ICON = '<svg width="44" height="44" viewBox="0 0 32 32" aria-hidden="true"><rect x="3" y="21" width="8" height="8" rx="2" fill="currentColor"/><rect x="12" y="14" width="8" height="15" rx="2" fill="currentColor" opacity=".6"/><rect x="21" y="7" width="8" height="22" rx="2" fill="none" stroke="currentColor" stroke-width="2" stroke-dasharray="3 3"/></svg>';
function filterQueueItems(items, search) {
  const query = search.trim().toLocaleLowerCase();
  return query ? items.filter(it =>
    [it.subject, it.name, it.sender, it.body].some(value => String(value || '').toLocaleLowerCase().includes(query))
  ) : items;
}

function csvCell(value) {
  let text = String(value ?? '');
  if (/^[\s]*[=+\-@]/.test(text)) text = "'" + text;
  return `"${text.replace(/"/g, '""')}"`;
}

async function exportCurrentQueue() {
  const items = await api('/items?status=' + encodeURIComponent(tab));
  const filtered = filterQueueItems(items, queueSearch);
  const rows = [
    ['ID', 'Name', 'Email', 'Subject', 'Message', 'Status', 'Category', 'Received at'],
    ...filtered.map(it => [
      it.id, it.name, it.sender, it.subject, it.body, STATUS[it.status]?.[0] || it.status,
      it.label || it.suggest || '', new Date(it.received_at * 1000).toISOString(),
    ]),
  ];
  const csv = '\uFEFF' + rows.map(row => row.map(csvCell).join(',')).join('\r\n');
  const url = URL.createObjectURL(new Blob([csv], {type: 'text/csv;charset=utf-8'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = `shadow-mode-${tab}-${new Date().toISOString().slice(0, 10)}.csv`;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
  toast(`Exported ${filtered.length} email${filtered.length === 1 ? '' : 's'} as CSV`);
}

async function renderQueue() {
  const c = S.counts;
  const activeCount = c.pending + c.exception + c.awaiting_approval + c.held;
  const tabs = TABS.map(([k, n]) => `<button class="tab" role="tab" data-tab="${k}" aria-selected="${k === tab}">${n}<span class="n">${c[k] || 0}</span></button>`).join('');
  const items = await api('/items?status=' + tab);
  const query = queueSearch.trim().toLocaleLowerCase();
  const filtered = filterQueueItems(items, queueSearch);
  const rows = filtered.map(it => {
    let b = '';
    if (it.status === 'exception') b = it.suggest ? tag(it.suggest, ` <span class="pct">${pct(it.confidence)}</span>`) : '<span class="badge warn">review</span>';
    else if (it.status === 'awaiting_approval') b = tag(it.suggest, ` <span class="pct">${pct(it.confidence)}</span>`);
    else if (it.status === 'held') b = `<span class="badge warn" data-release="${it.release_at}">hold</span>`;
    else if (it.label) b = tag(it.label);
    else if (it.suggest && S.level > 0) b = tag(it.suggest, ` <span class="pct">${pct(it.confidence)}</span>`);
    return `<button class="item" data-item="${it.id}" aria-current="${it.id === sel}">${avatar(it.name)}
      <span class="txt"><span class="subj">${esc(it.subject)}</span><span class="who">${esc(it.name)} · ${hm(it.received_at)}</span></span>${b}
      ${it.follow_up ? '<span class="follow-mark">Follow-up</span>' : ''}</button>`;
  }).join('') || `<div class="empty">${EMPTY_ICON}${query ? `No emails match “${esc(queueSearch.trim())}”.` : `Nothing here yet.${tab === 'pending' ? '<br>Use “Add 5 emails” to bring in more.' : ''}`}</div>`;
  const searchFocused = document.activeElement?.id === 'queue-search';
  const cursor = searchFocused ? $('#queue-search').selectionStart : null;
  $('#queue').innerHTML = `<div class="queue-heading"><div><span class="eyebrow">CUSTOMER SUPPORT</span><h2>Queues</h2></div>
    <div class="queue-actions"><span class="queue-total"><i></i>${query ? `${filtered.length} matches` : `${activeCount} active`}</span>
      <button class="export-button" type="button" data-act="export" title="Export the current queue as CSV" aria-label="Export current queue as CSV">
        <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 2.5v9m0 0 3.5-3.5M10 11.5 6.5 8M3 13v3.5h14V13" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg><span>Export CSV</span>
      </button>
    </div></div>
    <label class="queue-search"><svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="8.5" cy="8.5" r="5.5"></circle><path d="m13 13 4 4"></path></svg>
      <input id="queue-search" type="search" value="${esc(queueSearch)}" placeholder="Search name, subject, or message" aria-label="Search current queue">
      <kbd>/</kbd>${query ? '<button type="button" class="search-clear" data-act="clear-search" aria-label="Clear search">×</button>' : ''}</label>
    <div class="tabs" role="tablist">${tabs}</div>${rows}`;
  if (searchFocused) {
    const input = $('#queue-search');
    input.focus({preventScroll: true});
    input.setSelectionRange(cursor, cursor);
  }
}

/* ---------- detail ---------- */
async function renderDetail(force) {
  if (!sel) { $('#detail').innerHTML = `<div class="empty">${EMPTY_ICON}Choose an email on the left to see what the system thinks and decide what happens next.</div>`; return; }
  const d = await api('/items/' + sel);
  const it = d.item, p = d.prediction;
  const key = [sel, it.status, it.follow_up, it.internal_note, d.level, d.action && d.action.status, d.action && d.action.outbox].join('|');
  if (!force && key === detailKey) return;
  detailKey = key; tplText = '';
  chosen = it.label || (p && d.level >= 1 ? p.label : null);
  const log = d.events.map(e => `<li><time>${clock(e.ts)}</time>${esc(e.message)}</li>`).join('');
  const [stText, stCls] = STATUS[it.status] || ['', 'plain'];
  let panel = '';
  const chips = S.labels.map(l => `<button class="chip l-${l} ${p && p.label === l && !d.hidden_prediction ? 'sug' : ''}" data-chip="${l}" aria-pressed="${chosen === l}"><i></i>${esc(l)}</button>`).join('');

  if (['pending', 'exception', 'awaiting_approval'].includes(it.status)) {
    let info = '';
    if (d.hidden_prediction) info = `<div class="box shadowbox"><h4>Shadow prediction recorded, hidden for now</h4><div class="muted">At level 0 the system only watches. After you decide, it scores what it would have done.</div></div>`;
    else {
      const probs = Object.entries(p.probs).sort((a, b) => b[1] - a[1]).slice(0, 3).map(([l, v]) => `<span>${esc(l)}</span><div class="bar"><i style="width:${pct(v)}"></i></div><span>${pct(v)}</span>`).join('');
      info = `<div class="box ${it.status === 'exception' ? 'warnbox' : ''}"><h4>${it.status === 'exception' ? 'Why this needs you' : 'What the system thinks'}</h4>
        <div>${esc(it.route_reason || '')}</div><div class="muted" style="margin-top:4px">${esc(p.reason)}</div><div class="probs">${probs}</div></div>`;
    }
    if (d.dry_run) info += `<div class="box"><h4>Dry run: what changes if you approve</h4><table class="diff">${d.dry_run.changes.map(c => `<tr><th>${esc(c.field)}</th><td>${esc(c.to)}</td></tr>`).join('')}</table><div class="muted" style="margin-top:6px">${esc(d.dry_run.undo)}</div></div>`;
    const prefill = d.level >= 2 && p ? p.draft : '';
    const sendLabel = it.status === 'awaiting_approval' ? 'Send (unchanged counts as approval)' : 'Send reply and close';
    panel = `${info}<h3 class="sect" style="margin-top:20px">Your decision</h3><div class="chips" role="group" aria-label="Category">${chips}</div>
      <textarea id="reply" aria-label="Reply">${esc(prefill)}</textarea>
      <div class="actions"><button class="primary" data-act="resolve">${sendLabel}</button>
      <button data-act="template">Insert standard reply</button></div>`;
  } else if (it.status === 'held') {
    panel = `<div class="box warnbox"><h4>Handled automatically as ${tag(it.label)}</h4>The reply is held back. <b data-release="${d.action.release_at}"></b> to undo it.
      <div class="muted" style="margin-top:4px">${esc(it.route_reason)}</div></div>
      <div class="box"><h4>Reply waiting to go out</h4><div class="mail">${esc(it.final_reply)}</div>
      <div class="actions"><button class="primary" data-act="undo" data-id="${d.action.id}">Undo and take over</button></div></div>`;
  } else {
    panel = `<div class="box"><h4>${tag(it.label)} ${it.resolved_by === 'engine' ? 'handled automatically' : 'handled by a person'}
      ${d.action && d.action.status === 'undone' ? '<span class="badge bad">undone</span>' : ''}</h4>
      <div class="mail">${esc(it.final_reply)}</div>
      ${d.action && it.resolved_by === 'engine' && d.action.status === 'applied' ? `<div class="actions"><button data-act="undo" data-id="${d.action.id}">Mark as wrong and take over</button></div>` : ''}</div>`;
  }
  $('#detail').innerHTML = `<div class="dhead"><div class="who">${avatar(it.name, true)}<div><h2>${esc(it.subject)}</h2><div class="meta">${esc(it.name)} · ${esc(it.sender)} · ${hm(it.received_at)}</div></div></div>
    <div class="detail-tools"><button class="follow-toggle ${it.follow_up ? 'active' : ''}" type="button" data-act="follow-up" aria-pressed="${!!it.follow_up}">
      <svg viewBox="0 0 20 20" aria-hidden="true"><path d="m10 2.5 2.25 4.56 5.03.73-3.64 3.55.86 5.01L10 14l-4.5 2.36.86-5.01-3.64-3.55 5.03-.73L10 2.5Z"/></svg>
      ${it.follow_up ? 'Saved for follow-up' : 'Add to follow-up'}</button><span class="badge ${stCls}">${stText}</span></div></div>
    <div class="mail">${esc(it.body)}</div>${panel}
    <section class="internal-note" aria-labelledby="internal-note-title">
      <div class="note-heading"><label id="internal-note-title" for="internal-note">Internal note</label><span>Not included in customer replies</span></div>
      <textarea id="internal-note" maxlength="2000" aria-label="Internal note">${esc(it.internal_note || '')}</textarea>
      <div class="note-footer"><span id="note-count" class="note-count">${(it.internal_note || '').length}/2000</span>
        <button type="button" data-act="save-note">Save note</button></div>
    </section>
    <h3 class="sect">Why log</h3><ul class="log">${log}</ul>`;
}

/* ---------- insights ---------- */
async function renderInsights() {
  const tabs = [['report', 'Report'], ['rules', 'What it has learned'], ['audit', 'Audit log']]
    .map(([k, n]) => `<button class="tab" data-insight="${k}" aria-selected="${insight === k}">${n}</button>`).join('');
  let body = '';
  if (insight === 'report') {
    const r = await api('/report');
    body = `<div class="stats">
      <div class="stat"><b>${r.total_items}</b>emails seen</div>
      <div class="stat"><b>${r.handled_by_system}</b>sent automatically and kept</div>
      <div class="stat"><b>${r.mistakes_caught}</b>mistakes caught before they stuck</div>
      <div class="stat"><b>${r.hours_saved}h</b>estimated time saved</div></div>
      <div class="card"><h3>Track record, oldest to newest</h3>
      ${r.series.length ? `<div class="track" role="img" aria-label="Right and wrong outcomes">${r.series.map(s => `<i class="${s.ok ? 'y' : 'n'}" title="level ${s.level}: ${s.ok ? 'right' : 'wrong'}"></i>`).join('')}</div><div class="muted" style="margin-top:6px;font-size:13px">Tall green bars were right, short red bars were wrong.</div>` : '<p class="muted">Nothing scored yet. Handle a few emails to start the record.</p>'}</div>
      <div class="card"><h3>Accuracy by level</h3><table class="t"><tr><th>Level</th><th>Items scored</th><th style="width:40%">Right</th></tr>
      ${r.by_level.map(l => `<tr><td>${l.level} · ${esc(l.name)}</td><td>${l.n}</td><td><div class="bar ${l.ok / l.n >= .95 ? 'ok' : ''}"><i style="width:${pct(l.ok / l.n)}"></i></div>${pct(l.ok / l.n)}</td></tr>`).join('') || '<tr><td colspan="3" class="muted">Nothing scored yet.</td></tr>'}</table></div>`;
  } else if (insight === 'rules') {
    const m = await api('/model');
    body = `<div class="card"><p class="muted" style="margin-bottom:8px">Habits it has picked up from your decisions, in plain words.</p>
      ${m.map(x => `<div class="rule-line">${tag(x.label)} <span class="muted">${x.examples} examples</span><br>${x.words.length ? 'I treat messages with ' + x.words.map(w => '“' + esc(w) + '”').join(', ') + ' as ' + esc(x.label) + '.' : '<span class="muted">Not enough examples yet.</span>'}</div>`).join('')}</div>`;
  } else {
    const ev = await api('/events?limit=80');
    body = `<div class="card"><ul class="log">${ev.map(e => `<li><time>${clock(e.ts)}</time>${e.item_id ? '#' + e.item_id + ' · ' : ''}${esc(e.message)}</li>`).join('')}</ul></div>`;
  }
  $('#insights').innerHTML = `<div class="itabs" role="tablist">${tabs}</div>${body}`;
}

/* ---------- wiring ---------- */
async function refresh(force) {
  S = await api('/state');
  renderLadder();
  await renderQueue();
  await renderDetail(force);
  if (force || insight !== 'report') await renderInsights();
  tickTimers();
}
function tickTimers() {
  document.querySelectorAll('[data-release]').forEach(el => {
    const left = Math.max(0, Math.round(+el.dataset.release - Date.now() / 1000));
    el.textContent = left ? left + 's left' : 'sending…';
  });
}
document.addEventListener('click', e => {
  const t = e.target.closest('button');
  if (!t) return;
  if (t.dataset.act === 'clear-search') {
    queueSearch = '';
    renderQueue().then(() => $('#queue-search').focus()).catch(error => toast(error.message));
    return;
  }
  if (t.dataset.act === 'export') {
    exportCurrentQueue().catch(error => toast(error.message));
    return;
  }
  if (t.dataset.act === 'save-note') {
    const note = $('#internal-note').value;
    api(`/items/${sel}/note`, 'POST', {note}).then(() => {
      toast(note.trim() ? 'Internal note saved' : 'Internal note cleared');
      return refresh(true);
    }).catch(error => toast(error.message));
    return;
  }
  if (t.dataset.tab) { tab = t.dataset.tab; return refresh(); }
  if (t.dataset.insight) { insight = t.dataset.insight; return renderInsights(); }
  if (t.dataset.item) { sel = +t.dataset.item; return refresh(true); }
  if (t.dataset.chip) {
    chosen = t.dataset.chip;
    document.querySelectorAll('.chip').forEach(c => c.setAttribute('aria-pressed', c.dataset.chip === chosen));
    const ta = $('#reply');
    if (ta && (!ta.value.trim() || ta.value === tplText)) return api(`/items/${sel}/template?label=${chosen}`).then(r => { ta.value = tplText = r.reply; });
    return;
  }
  const a = t.dataset.act;
  if (a === 'follow-up') {
    const enabled = t.getAttribute('aria-pressed') !== 'true';
    run(async () => {
      await api(`/items/${sel}/follow-up`, 'POST', {follow_up: enabled});
      toast(enabled ? 'Added to follow-up' : 'Removed from follow-up');
      if (!enabled && tab === 'follow_up') sel = null;
    });
  }
  if (a === 'ingest') run(() => api('/ingest', 'POST', {count: 5}));
  if (a === 'human') run(async () => { const r = await api('/demo/human', 'POST', {count: 5}); toast(`Handled ${r.handled}, undid ${r.undone}`); });
  if (a === 'skip') run(() => api('/demo/skip-hold', 'POST'));
  if (a === 'reset') {
    resetDialog.returnValue = '';
    resetDialog.showModal();
  }
  if (a === 'promote') run(() => api('/promote', 'POST'));
  if (a === 'undo') run(async () => { const r = await api(`/actions/${t.dataset.id}/undo`, 'POST'); toast(r.note); });
  if (a === 'template') { if (!chosen) return toast('Pick a category first'); api(`/items/${sel}/template?label=${chosen}`).then(r => { $('#reply').value = tplText = r.reply; }); }
  if (a === 'resolve') {
    if (!chosen) return toast('Pick a category first');
    run(async () => { const r = await api(`/items/${sel}/resolve`, 'POST', {label: chosen, reply: $('#reply').value}); if (r.kind) toast(r.ok ? 'Scored as right' : 'Scored as wrong. It will learn from this.'); sel = null; });
  }
});
document.addEventListener('input', e => {
  if (e.target.id === 'internal-note') {
    $('#note-count').textContent = `${e.target.value.length}/2000`;
    return;
  }
  if (e.target.id !== 'queue-search') return;
  queueSearch = e.target.value;
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => renderQueue().catch(error => toast(error.message)), 160);
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && resetDialog.open) {
    e.preventDefault();
    resetDialog.close('cancel');
    return;
  }
  const search = $('#queue-search');
  if (e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey &&
      !['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName) && !e.target.isContentEditable) {
    e.preventDefault();
    search?.focus();
  } else if (e.key === 'Escape' && e.target === search) {
    if (queueSearch) {
      queueSearch = '';
      renderQueue().then(() => $('#queue-search').focus()).catch(error => toast(error.message));
    } else search.blur();
  }
});
document.addEventListener('change', e => { if (e.target.id === 'drop' && e.target.value !== '') run(() => api('/level', 'POST', {level: +e.target.value})); });
setInterval(() => { if (document.hidden) return; refresh().catch(() => {}); }, 4000);
setInterval(tickTimers, 1000);
refresh(true);
