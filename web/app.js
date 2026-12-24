'use strict';
const $ = id => document.getElementById(id);
const esc = x => String(x ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const time = n => n === 1440 ? '24:00' : String(Math.floor(n / 60)).padStart(2, '0') + ':' + String(n % 60).padStart(2, '0');
const minutes = t => Number(t.split(':')[0]) * 60 + Number(t.split(':')[1]);
const slotLabel = id => { const s = plan?.slots.find(s => s.id === id); return s ? time(s.start) + '–' + time(s.end) : id ? 'Former slot' : 'Waitlisted'; };
let hostelId = 'boys', hostel = null, role = 'student', selectedId = '';
let plan = null, version = 0, published = null, preview = null, busy = false, dirty = true, advisor = null, suggestions = null;
const drafts = new Map();
const celebrations = new Set();
let individualReplayOptimised = false, roomReplayOptimised = false;
function celebrationKey(day, id) { return JSON.stringify([hostelId, day, id]); }
function queueCelebrations(next, prior, day) {
  for (const [id, sid] of Object.entries(next?.assignments || {})) {
    if (sid != null && prior?.assignments?.[id] == null) celebrations.add(celebrationKey(day, id));
  }
}
function maybeCelebrate() {
  if (role !== 'student' || dirty || !preview?.published || !published?.assignments?.[selectedId]) { $('confetti').innerHTML = ''; return; }
  const key = celebrationKey(dayState.day || 1, selectedId);
  if (!celebrations.delete(key)) return;
  const colors = ['#e9ae62', '#b95f35', '#315a44', '#a4c5d9', '#f3d28e'];
  $('confetti').innerHTML = Array.from({ length: 22 }, (_, i) => '<i style="--x:' + ((i * 37) % 100) + '%;--dx:' + ((i % 7 - 3) * 12) + 'px;--delay:' + ((i % 5) * 45) + 'ms;--spin:' + ((i % 2 ? 1 : -1) * (180 + i * 17)) + 'deg;--piece:' + colors[i % colors.length] + '"></i>').join('');
}
function capacityTrack(capacity, used, closed = false) {
  const pct = capacity > 0 ? Math.max(0, Math.min(100, 100 * used / capacity)) : 0;
  return '<div class="capacity-track' + (closed ? ' closed' : '') + (capacity > 0 && used >= capacity ? ' filled' : '') + '" aria-hidden="true"><span style="width:' + pct + '%"></span></div>';
}
function renderReplay(group = false) {
  const result = group ? (roomDirty ? null : roomResult?.result) : (dirty ? null : preview?.result);
  const baseline = group ? roomResult?.baseline : preview?.baseline;
  const inputs = group ? roomPlan : plan;
  const panel = $(group ? 'roomReplay' : 'individualReplay'), btn = $(group ? 'replayRoom' : 'replayStudent'), out = $(group ? 'roomReplayResults' : 'studentReplayResults');
  // Recovery and legacy rosters can lack a comparable baseline; never fabricate one.
  if (!result || !baseline || !inputs || !baseline.assignments) { panel.hidden = true; out.innerHTML = ''; return; }
  panel.hidden = false;
  const optimised = group ? roomReplayOptimised : individualReplayOptimised;
  const chosen = optimised ? result : baseline;
  const count = x => group ? x.residents_allocated : x.served;
  const total = group ? result.residents_total : result.total;
  const label = group ? 'First-come baseline' : inputs.requests.some(x => x.previous != null) ? 'Greedy repair baseline' : 'First-come baseline';
  const size = id => group ? (inputs.rooms.find(r => r.id === id)?.size || 0) : 1;
  const display = id => group ? esc(id) + ' · ' + size(id) : esc(nameOf(id));
  const changed = id => optimised && baseline.assignments[id] !== result.assignments[id];
  const chip = id => '<span class="seat replay-chip' + (changed(id) ? ' replay-changed' : '') + '">' + display(id) + '</span>';
  const gain = count(result) - count(baseline);
  btn.textContent = optimised ? 'Show baseline' : 'Show optimised';
  btn.setAttribute('aria-pressed', String(optimised));
  out.innerHTML = '<div class="replay-summary"><span class="replay-label">' + (optimised ? 'Optimised result' : label) + '</span><strong>' + esc(count(chosen)) + ' / ' + esc(total) + ' allocated</strong><span class="muted">' + esc(total - count(chosen)) + ' waitlisted' + (optimised ? ' · ' + (gain >= 0 ? '+' : '') + gain + ' vs baseline' : '') + '</span></div><div class="replay-slots">' + inputs.slots.map(s => {
    const ids = Object.keys(chosen.assignments).filter(id => chosen.assignments[id] === s.id);
    const used = ids.reduce((n, id) => n + size(id), 0);
    return '<div class="replay-lane"><div class="replay-lane-title"><strong>' + time(s.start) + '</strong><span>' + used + '/' + s.capacity + (s.closed ? ' · Closed' : '') + '</span></div>' + capacityTrack(s.capacity, used, s.closed) + '<div class="seats">' + ids.map(chip).join('') + '</div></div>';
  }).join('') + '</div><div class="replay-wait"><strong>Waitlist</strong><div class="seats">' + (Object.keys(chosen.assignments).filter(id => chosen.assignments[id] == null).map(chip).join('') || '<span class="muted">None</span>') + '</div></div>';
}
$('replayStudent').addEventListener('click', () => { individualReplayOptimised = !individualReplayOptimised; renderReplay(); });
$('replayRoom').addEventListener('click', () => { roomReplayOptimised = !roomReplayOptimised; renderReplay(true); });

let roomMode = false, roomPlan = null, roomVersion = 0, roomResult = null, roomDirty = true, roomSaved = false, roomCommitted = {};
let dayState = { day: 1, history: [], released: {}, clock: 0 }, recovery = null;
let endpoint = window.GARAM_PANI_API_URL || '/api', token = '', demoToken = '';
$('endpoint').value = endpoint;
const nameOf = id => id === hostel?.student.id ? hostel.student.name : id;
function notice(msg, error = false) { $('notice').textContent = msg; $('notice').classList.toggle('error', error); }
function resetState() { individualReplayOptimised = false; roomReplayOptimised = false; $('confetti').innerHTML = ''; roomMode = false; roomPlan = null; roomVersion = 0; roomResult = null; roomDirty = true; roomSaved = false; roomCommitted = {}; if ($('closeConfirmed')) $('closeConfirmed').checked = false; dayState = { day: 1, history: [], released: {}, clock: 0 }; recovery = null; hostel = null; plan = null; version = 0; published = null; preview = null; dirty = true; advisor = null; suggestions = null; selectedId = ''; }
function markDirty() { recovery = null; dirty = true; advisor = null; suggestions = null; render(); notice('Inputs changed. Optimise to preview the updated roster.'); }
function payload() { const toggle = $('fairnessToggle'); return { plan: { ...plan, fairness_enabled: toggle ? toggle.checked : true }, base_version: version }; }
async function api(path, method = 'GET', body = null) {
  const response = await fetch(endpoint + '/hostels/' + hostelId + path, { method, headers: { ...(body ? { 'Content-Type': 'application/json' } : {}), ...(token ? { Authorization: 'Bearer ' + token } : demoToken ? { Authorization: 'Demo ' + demoToken } : {}) }, ...(body ? { body: JSON.stringify(body) } : {}) });
  let data;
  try { data = await response.json(); } catch { throw Error('Unable to read the API response. Check the backend connection.'); }
  if (!response.ok) throw Error(data.error || 'Request failed (' + response.status + ')');
  return data;
}
async function run(action) {
  if (busy) return; busy = true; renderControls();
  try { await action(); } catch (e) { notice(e.message, true); } finally { busy = false; renderControls(); }
}
function renderControls() {
  const view = !!plan;
  $('studentHome').hidden = !view || role !== 'student';
  $('guideWarden').textContent = role === 'warden' ? 'See student view' : 'See warden dashboard'; $('guideWarden').disabled = busy || !view;
  $('workspace').hidden = !view || role !== 'warden';
  $('individualWorkspace').hidden = roomMode; $('roomWorkspace').hidden = !roomMode;
  $('individualMode').disabled = busy; $('roomMode').disabled = busy;
  for (const [id, active] of [['individualMode', !roomMode], ['roomMode', roomMode]]) { $(id).setAttribute('aria-pressed', String(active)); $(id).classList.toggle('active', active); }
  $('roomPreview').disabled = busy || !roomPlan; $('roomSave').disabled = busy || roomDirty || roomSaved || roomResult?.verification?.passed !== true;
  for (const [id, value] of [['studentTab', 'student'], ['wardenTab', 'warden']]) {
    $(id).classList.toggle('active', role === value); $(id).setAttribute('aria-pressed', String(role === value)); $(id).disabled = busy;
  }
  $('hostelSwitch').querySelectorAll('button').forEach(b => {
    const active = b.dataset.hostel === hostelId; b.classList.toggle('active', active);
    b.setAttribute('aria-pressed', String(active)); b.disabled = busy;
  });
  document.querySelectorAll('#workspace input,#workspace select,#workspace button,#studentHome input,#studentHome select,#studentHome button,#connection input,#connection button').forEach(el => el.disabled = busy || el.dataset.disabled === 'true');
  const frozen = Object.keys(dayState.released || {}).length > 0;
  $('preview').disabled = busy || !view || frozen;
  $('reload').disabled = busy || frozen || dayState.day > 1;
  $('approve').disabled = busy || dirty || !preview || !!preview?.published || preview?.verification?.passed !== true;
  if ($('copyRoster')) $('copyRoster').disabled = busy || !preview?.published;
  $('exam').disabled = busy || frozen || !published || dirty || !preview?.published || !plan?.slots.length;
  $('planState').textContent = dirty ? 'Inputs changed' : preview?.published ? 'Published · v' + version : 'Draft preview';
  $('studentPlanState').textContent = $('planState').textContent;
  $('availabilityForm').querySelector('button').disabled = busy || frozen || !selectedId || !plan?.requests.some(r => r.id === selectedId);
  document.querySelectorAll('#roster input,#requestRows input,#requestRows button,#addRequest input,#addRequest button,#advisor button,#availabilityForm input,#studentStatus button').forEach(el => { if (frozen) el.disabled = true; });
  $('roomPreview').disabled = busy || !roomPlan; $('roomSave').disabled = busy || roomDirty || roomSaved || roomResult?.verification?.passed !== true;
  maybeCelebrate();
  if ($('releasePreview')) {
    const ready = !!published && !dirty && !!preview?.published;
    $('releasePreview').disabled = busy || !ready || !$('releaseStudent').value;
    $('nextDay').disabled = busy || !ready || !$('closeConfirmed').checked;
    const confirm = $('confirmRelease'); if (confirm) confirm.disabled = busy || !$('releaseConsent').checked;
  }
}
async function loadDemo(reset = false) {
  const d = await api('/demo');
  hostel = d.hostel; version = d.current.version; published = d.current.result; dayState = d.current; recovery = null;
  plan = structuredClone(!reset && d.current.plan ? d.current.plan : d.plan);
  selectedId = hostel.student.id;
  preview = !reset && published ? { result: published, baseline: d.current.baseline || null, verification: d.current.verification, recommendations: d.current.recommendations, published: true } : null;
  dirty = !preview; advisor = null; suggestions = null; render();
  $('connectionState').textContent = '· Connected';
  if (!preview) await optimise();
  else notice(hostel.name + ' · Published roster v' + version + ' loaded.');
}
async function optimise() {
  individualReplayOptimised = false;
  preview = await api(version ? '/rosters/repair' : '/rosters/generate', 'POST', payload());
  plan = structuredClone(preview.plan); preview.published = false; dirty = false; advisor = null; suggestions = null; render();
  notice(hostel.name + ' · Preview ready. Warden approval is required.');
}
function saveDraft() {
  if (plan) drafts.set(hostelId, { hostel, plan, version, published, preview, dirty, advisor, suggestions, selectedId, dayState });
}
async function switchHostel(id) {
  if (id === hostelId && plan) return;
  saveDraft(); hostelId = id; resetState();
  const cached = drafts.get(id);
  if (cached) {
    ({ hostel, plan, version, published, preview, dirty, advisor, suggestions, selectedId, dayState } = cached);
    render(); notice(hostel.name + ' · ' + (preview?.published ? 'Published roster' : 'Session draft restored') + '.');
  } else { renderControls(); await loadDemo(); }
}
function render() {
  if (!plan) { renderControls(); return; }
  const r = dirty ? null : preview?.result;
  $('wardenContext').textContent = 'WARDEN · ' + hostel.block.toUpperCase() + ' · DAY ' + (dayState.day || 1);
  $('wardenTitle').textContent = hostel.name + ' roster';
  $('studentContext').textContent = hostel.block.toUpperCase() + ' · ' + hostel.name.toUpperCase() + ' · DAY ' + (dayState.day || 1);
  $('metrics').innerHTML = [['Residents allocated', r ? r.served + ' / ' + r.total : '—', 'Feasible bookings, not attendance'], ['First-come baseline', r && preview?.baseline ? preview.baseline.served + ' / ' + r.total : '—', plan.requests.some(x => x.previous != null) ? 'Greedy repair baseline' : 'Earliest compatible booking'], ['Waitlisted', r ? r.waitlisted : '—', 'Unmatched requests'], ['Moved bookings', r ? r.movements : '—', 'Previously assigned residents']].map(([label, val, sub]) => '<div class="metric"><div class="label">' + label + '</div><strong>' + esc(val) + '</strong><small>' + sub + '</small></div>').join('');
  renderReview(r); renderReplay();
  $('roster').innerHTML = plan.slots.map((s, i) => {
    const people = r ? Object.entries(r.assignments).filter(([, v]) => v === s.id).map(([k]) => k) : [];
    const open = s.closed ? 0 : Math.max(0, s.capacity - people.length);
    return '<div class="slot"><div class="slot-title"><strong>' + time(s.start) + ' – ' + time(s.end) + '</strong><label>Capacity <input aria-label="Capacity ' + time(s.start) + '" type="number" min="0" max="250" value="' + s.capacity + '" data-cap="' + i + '"></label></div><div class="slot-count">' + (r ? people.length + ' of ' + s.capacity + ' assigned' + (s.closed ? ' · Closed to new bookings' : '') : 'Capacity: ' + s.capacity) + '</div><div class="seats">' + (r ? people.map(p => '<span class="seat">' + esc(nameOf(p)) + '</span>').join('') + Array.from({ length: Math.min(open, 12) }, () => '<span class="seat open">Open</span>').join('') + (open > 12 ? '<span class="seat open">+' + (open - 12) + '</span>' : '') : '') + '</div></div>';
  }).join('') + (r ? '<div class="slot"><div class="slot-title"><strong>Waitlist</strong></div><div class="seats">' + (r.waitlisted ? Object.entries(r.assignments).filter(([, v]) => v === null).map(([k]) => '<span class="seat wait">' + esc(nameOf(k)) + '</span>').join('') : '<span class="muted">No waitlisted students</span>') + '</div></div>' : '') + (r?.changes.length ? '<div class="change">' + r.changes.map(c => esc(nameOf(c.id)) + ': ' + esc(slotLabel(c.from)) + ' → ' + esc(slotLabel(c.to))).join('<br>') + '</div>' : '');
  $('bottlenecks').innerHTML = r?.recovery_note ? '<p class="muted">' + esc(r.recovery_note) + '</p>' : !r ? '<div class="placeholder">Optimise to identify compatible capacity shortages.</div>' : r.bottlenecks.length ? r.bottlenecks.map(b => '<div class="warning"><strong>' + b.deficit + ' ' + (b.deficit === 1 ? 'student' : 'students') + ' cannot be served</strong><p>' + b.demand + ' requests compete for ' + b.capacity + ' compatible positions' + (b.slots.length ? ' (' + b.slots.map(s => esc(slotLabel(s))).join(', ') + ')' : '') + '.</p></div>').join('') : '<div class="clear">All active requests have a compatible slot.</div>';
  $('advisor').innerHTML = advisor ? advisor.options.map((o, i) => '<div class="option"><div><strong>' + esc(slotLabel(o.slot_id)) + '</strong><br><span class="muted">' + o.served + ' served · ' + o.movements + ' moved</span></div><span class="gain ' + (!o.gain ? 'zero' : '') + '">' + (o.gain ? '+' + o.gain : 'No gain') + '</span><button data-apply="' + i + '" data-disabled="' + (!o.gain) + '" class="secondary">Preview +1</button></div>').join('') : '<button id="analyze" class="secondary" data-disabled="' + (!r) + '">Compare capacity changes</button>';
  if (!plan.requests.some(x => x.id === selectedId) && !Object.hasOwn(dayState.released || {}, selectedId)) selectedId = plan.requests[0]?.id || '';
  $('studentPicker').innerHTML = [...plan.requests, ...Object.keys(dayState.released || {}).map(id => ({ id }))].map(x => '<option value="' + esc(x.id) + '">' + esc(nameOf(x.id)) + (nameOf(x.id) !== x.id ? ' · ' + esc(x.id) : '') + '</option>').join('');
  $('studentPicker').value = selectedId;
  renderStudent();
  $('requestRows').innerHTML = plan.requests.map((x, i) => '<tr><td><strong>' + esc(nameOf(x.id)) + '</strong>' + (nameOf(x.id) !== x.id ? ' <span class="muted">(' + esc(x.id) + ')</span>' : '') + '</td><td><input aria-label="' + esc(x.id) + ' start" type="time" data-row="' + i + '" data-field="start" value="' + time(x.start) + '"></td><td><input aria-label="' + esc(x.id) + ' end" type="time" data-row="' + i + '" data-field="end" value="' + time(x.end) + '"></td><td><strong>' + esc(x.history || 0) + '</strong></td><td><button data-remove="' + i + '" class="delete" aria-label="Remove ' + esc(x.id) + '">Remove</button></td></tr>').join('');
  renderDaily(); renderFairnessGrid(); renderControls();
}

function renderFairnessGrid() {
  const el = $('fairnessGrid');
  if (!el) return;
  const fh = (dayState.fairness_history || []).slice(-7);
  if (!fh.length) { el.innerHTML = '<p class="muted compact">No approved days recorded yet.</p>'; return; }
  const ids = plan.requests.map(r => r.id);
  const head = '<tr><th>Student</th>' + fh.map(d => '<th>' + esc(d.date) + '</th>').join('') + '</tr>';
  const rows = ids.map(id => {
    const cells = fh.map(d => {
      const s = d.scores?.[id];
      if (s === undefined) return '<td class="muted">—</td>';
      if (s === 0) return '<td style="background:#d4edda;color:#155724">Preferred</td>';
      if (s >= 10) return '<td style="background:#f8d7da;color:#721c24">Unassigned</td>';
      return '<td style="background:#fff3cd;color:#856404">Other slot</td>';
    }).join('');
    return '<tr><td><strong>' + esc(nameOf(id)) + '</strong></td>' + cells + '</tr>';
  }).join('');
  el.innerHTML = '<div class="table-scroll"><table><thead>' + head + '</thead><tbody>' + rows + '</tbody></table></div>';
}


function roomSlotLabel(sid) {
  const s = roomPlan?.slots.find(s => s.id === sid);
  return s ? time(s.start) + '–' + time(s.end) : 'Waitlisted';
}
function roomRender() {
  if (!roomPlan) return;
  const r = roomDirty ? null : roomResult?.result, b = roomResult?.baseline;
  renderReplay(true);
  $('roomTitle').textContent = hostel.name + ' · room planner';
  $('roomMetrics').innerHTML = [['Residents allocated', r ? r.residents_allocated + ' / ' + r.residents_total : '—', 'Whole-room groups'], ['First-come baseline', r ? b.residents_allocated + ' / ' + r.residents_total : '—', 'Same groups and capacity'], ['Rooms allocated', r ? r.rooms_allocated + ' / ' + r.rooms_total : '—', 'All or nothing'], ['Moved rooms', r ? r.movements : '—', 'Previously saved groups']].map(([label, val, sub]) => '<div class="metric"><div class="label">' + label + '</div><strong>' + esc(val) + '</strong><small>' + sub + '</small></div>').join('');
  $('roomImpact').innerHTML = r ? '<strong>' + esc((r.residents_allocated - b.residents_allocated) >= 0 ? '+' + (r.residents_allocated - b.residents_allocated) : r.residents_allocated - b.residents_allocated) + ' residents vs first-come</strong><small>Exact group optimiser · bounded dynamic programming</small>' : '<strong>Review updated room inputs</strong><small>Optimise to calculate the allocation.</small>';
  const cert = !roomDirty && roomResult?.verification;
  $('roomVerificationTitle').textContent = cert?.passed ? '✓ 4 checks passed' : 'Verification pending';
  $('roomVerification').classList.toggle('verified', !!cert?.passed);
  $('roomChecks').innerHTML = cert?.passed ? cert.checks.map(c => '<div>✓ ' + esc(c) + '</div>').join('') : '<small>Capacity, time and whole-group constraints are checked before saving.</small>';
  $('roomState').textContent = roomDirty ? 'Inputs changed' : roomSaved ? 'Saved · v' + roomVersion : 'Verified draft';
  $('roomSlots').innerHTML = roomPlan.slots.map((s, i) => {
    const groups = r ? Object.entries(r.assignments).filter(([, sid]) => sid === s.id).map(([id]) => roomPlan.rooms.find(x => x.id === id)) : [];
    const used = groups.reduce((n, g) => n + g.size, 0);
    return '<div class="slot"><div class="slot-title"><strong>' + esc(roomSlotLabel(s.id)) + '</strong><label>Positions <input aria-label="Room capacity ' + esc(roomSlotLabel(s.id)) + '" type="number" min="0" max="12" data-room-cap="' + i + '" value="' + s.capacity + '"></label></div><div class="slot-count">' + (r ? used + ' / ' + s.capacity + ' positions allocated' : s.capacity + ' positions available') + '</div><div class="seats">' + groups.map(g => '<span class="seat">' + esc(g.id) + ' · ' + g.size + ' ' + (g.size === 1 ? 'person' : 'people') + '</span>').join('') + '</div></div>';
  }).join('');
  $('roomWaitlist').innerHTML = !r ? '<p class="muted">Optimise to see whole-room shortages.</p>' : r.waitlist.length ? r.waitlist.map(w => '<div class="warning"><strong>' + esc(w.room_id) + ' · ' + w.size + ' residents</strong><p>' + (w.reason === 'no_common_slot' ? 'No complete slot fits the agreed window.' : w.eligible.map(s => esc(roomSlotLabel(s.slot_id)) + ' has ' + s.free + ' free').join('; ') + '. Needs ' + w.size + ' positions together in the chosen roster.') + '</p></div>').join('') : '<div class="clear">All rooms fit. No groups waitlisted.</div>';
  $('roomRows').innerHTML = roomPlan.rooms.map((g, i) => '<tr><td><strong>' + esc(g.id) + '</strong></td><td><input aria-label="' + esc(g.id) + ' residents" type="number" min="1" max="12" data-room-row="' + i + '" data-room-field="size" value="' + g.size + '"></td><td><input aria-label="' + esc(g.id) + ' common start" type="time" data-room-row="' + i + '" data-room-field="start" value="' + time(g.start) + '"></td><td><input aria-label="' + esc(g.id) + ' common end" type="time" data-room-row="' + i + '" data-room-field="end" value="' + time(g.end) + '"></td><td>' + (r ? esc(roomSlotLabel(r.assignments[g.id])) : '—') + '</td><td><button data-room-remove="' + i + '" data-disabled="' + String(roomCommitted[g.id] != null || roomPlan.rooms.length === 1) + '" class="delete">Remove</button></td></tr>').join('');
  renderControls();
}
function roomChanged() { roomDirty = true; roomSaved = false; roomRender(); notice('Room inputs changed. Optimise to see a new scenario.'); }
async function roomOptimise() {
  roomReplayOptimised = false;
  roomResult = await api('/rooms/preview', 'POST', { base_version: roomVersion, plan: roomPlan });
  roomPlan = structuredClone(roomResult.plan); roomDirty = false; roomSaved = false; roomRender(); notice('Room scenario verified. Save it separately from the student roster.');
}
$('individualMode').addEventListener('click', () => { roomMode = false; renderControls(); notice('Individual student roster restored unchanged.'); });
$('roomMode').addEventListener('click', () => run(async () => {
  roomMode = true; renderControls();
  if (roomPlan) { roomRender(); return; }
  const d = await api('/rooms/demo'); roomVersion = d.current.version; roomPlan = structuredClone(d.current.plan || d.plan); roomCommitted = d.current.result?.assignments || {};
  roomResult = d.current.result ? d.current : null; roomDirty = !roomResult; roomSaved = !!roomResult;
  if (roomDirty) await roomOptimise(); else roomRender();
}));
$('roomPreview').addEventListener('click', () => run(roomOptimise));
$('roomSave').addEventListener('click', () => run(async () => {
  if (roomDirty || roomSaved) return;
  const r = await api('/rooms/save', 'POST', { base_version: roomVersion, plan: roomPlan });
  roomVersion = r.version; roomPlan = r.plan; roomResult = r; roomCommitted = r.result.assignments; roomDirty = false; roomSaved = true; roomRender(); notice('Room scenario saved independently. Individual bookings are unchanged.');
}));
$('roomSlots').addEventListener('change', e => {
  const i = e.target.dataset.roomCap; if (i === undefined) return;
  const n = Number(e.target.value); if (e.target.value === '' || !Number.isInteger(n) || n < 0 || n > 12) { notice('Room capacity must be 0–12.', true); roomRender(); return; }
  roomPlan.slots[+i].capacity = n; roomChanged();
});
$('roomRows').addEventListener('change', e => {
  const i = e.target.dataset.roomRow, f = e.target.dataset.roomField; if (i === undefined) return;
  const v = f === 'size' ? Number(e.target.value) : minutes(e.target.value);
  const g = roomPlan.rooms[+i]; if (!Number.isInteger(v) || (f === 'size' && (v < 1 || v > 12)) || e.target.value === '') { notice('Enter valid room size or time.', true); roomRender(); return; }
  g[f] = v; roomChanged();
});
$('roomRows').addEventListener('click', e => { const i = e.target.dataset.roomRemove; if (i === undefined) return; const g = roomPlan.rooms[+i]; if (roomCommitted[g.id] != null || roomPlan.rooms.length === 1) return; roomPlan.rooms.splice(+i, 1); roomChanged(); });
$('roomAdd').addEventListener('submit', e => {
  e.preventDefault(); const id = $('newRoomId').value.trim(), size = Number($('newRoomSize').value), start = minutes($('newRoomStart').value), end = minutes($('newRoomEnd').value);
  if (!id || roomPlan.rooms.some(r => r.id === id) || !Number.isInteger(size) || size < 1 || size > 12 || !Number.isInteger(start) || !Number.isInteger(end) || start >= end || roomPlan.rooms.length >= 12) { notice('Enter a unique room, 1–12 residents and a valid common window (max 12 rooms).', true); return; }
  roomPlan.rooms.push({ id, size, start, end }); roomChanged();
});

function renderReview(result) {
  const baseline = preview?.baseline, cert = preview?.verification;
  const gain = result && baseline ? result.served - baseline.served : null;
  $('impactSummary').innerHTML = result ? '<strong>' + (gain === null ? 'Roster outcome' : gain > 0 ? '+' + gain + ' more residents allocated' : gain === 0 ? 'Same coverage as baseline' : esc(gain) + ' allocations vs baseline') + '</strong><small>' + (baseline ? 'Compared with first-compatible ' + (plan.requests.some(x => x.previous != null) ? 'greedy repair' : 'booking order') + '.' : 'Current recovery roster; no like-for-like FCFS comparison.') + '</small>' : '<strong>Review new inputs</strong><small>Optimise to compare coverage and verify the roster.</small>';
  $('verificationTitle').textContent = !dirty && cert?.passed ? '✓ ' + cert.checks.length + ' checks passed' : dirty ? 'Verification pending' : 'Legacy roster · not certified';
  $('verificationPanel').classList.toggle('verified', !dirty && cert?.passed === true);
  $('verificationChecks').innerHTML = !dirty && cert?.passed ? cert.checks.map(c => '<div>✓ ' + esc(c.label) + '</div>').join('') + '<small>Independent constraint checks; not an optimality or physical-capacity certificate.</small>' : '<small>New drafts are independently checked on the server; publishing reruns the checks.</small>';
  const rec = preview?.recommendations;
  if (!result) { $('recommendations').innerHTML = '<p class="muted">Optimise to see measured interventions.</p>'; return; }
  if (rec?.status === 'all_allocated') { $('recommendations').innerHTML = '<div class="clear">All requests can be allocated. No extra capacity needed.</div>'; return; }
  if (rec?.status === 'recovery') { $('recommendations').innerHTML = '<p class="muted">Recovery is active. Record releases or close the day; protected bookings stay fixed.</p>'; return; }
  if (!rec) { $('recommendations').innerHTML = '<p class="muted">Run a fresh optimisation for recommendations.</p>'; return; }
  $('recommendations').innerHTML = rec.options.map((o, i) => o.kind === 'capacity' ?
    '<div class="recommend"><div><strong>Add 1 service position · ' + esc(slotLabel(o.slot_id)) + '</strong><span class="gain">+' + o.gain + ' allocated</span></div><p>' + o.movements + ' existing draft bookings moved in this simulation. Confirm physical capacity before changing the plan.</p><label><input type="checkbox" data-cap-consent="' + i + '"> Capacity confirmed by warden</label><button class="secondary" data-rec-cap="' + i + '" data-disabled="true">Preview capacity change</button></div>' :
    '<div class="recommend"><div><strong>Ask ' + esc(nameOf(o.student_id)) + ' to extend availability</strong><span class="gain">+' + o.gain + ' allocated</span></div><p>Proposed ' + esc(time(o.start) + '–' + time(o.end)) + ' availability → ' + esc(slotLabel(o.slot_id)) + ' booking. ' + o.movements + ' moves, no extra capacity.</p><button class="secondary" data-rec-student="' + i + '">Review in student view</button></div>').join('') +
    (rec.options.length ? '<p class="muted compact">Each option is tested separately against this roster; gains are not additive. No change is applied automatically.</p>' : '<p class="muted">No gain found in the tested one-position or up-to-30-minute extension scenarios. Review constraints manually.</p>');
}
$('recommendations').addEventListener('change', e => {
  const i = e.target.dataset.capConsent; if (i === undefined) return;
  const button = $('recommendations').querySelector('[data-rec-cap="' + i + '"]');
  button.dataset.disabled = String(!e.target.checked); button.disabled = busy || !e.target.checked;
});
$('recommendations').addEventListener('click', e => {
  if (e.target.dataset.recCap !== undefined) run(async () => {
    const i = e.target.dataset.recCap, o = preview.recommendations.options[+i];
    if (!$('recommendations').querySelector('[data-cap-consent="' + i + '"]').checked) return;
    plan.slots.find(s => s.id === o.slot_id).capacity += o.added; markDirty(); await optimise();
  });
  if (e.target.dataset.recStudent !== undefined) run(async () => {
    const o = preview.recommendations.options[+e.target.dataset.recStudent];
    selectedId = o.student_id; role = 'student'; $('studentPicker').value = selectedId;
    const data = await api('/rosters/alternatives', 'POST', { ...payload(), student_id: selectedId });
    suggestions = { id: selectedId, options: data.options }; renderStudent(); renderControls(); notice('Student must accept a proposed extension before warden approval.');
  });
});
$('guideWarden').addEventListener('click', () => { role = role === 'warden' ? 'student' : 'warden'; renderControls(); });

function renderStudent(){
  const id=selectedId, req=plan.requests.find(x=>x.id===id), r=dirty?null:preview?.result, name=id?nameOf(id):'student';
  $('greeting').textContent='Good morning, '+name+'.';
  $('avatar').textContent=name[0].toUpperCase();
  $('profileName').textContent=name;
  $('profileHostel').textContent=hostel.name+' · '+hostel.block;
  $('studentStart').value=req?time(req.start):'';
  $('studentEnd').value=req?time(req.end):'';
  $('studentHistory').textContent=(req?.history??(dayState.history||[]).filter(d=>d.missed.includes(id)).length)+' / 7 days';
  const starts=plan.slots.map(s=>s.start),ends=plan.slots.map(s=>s.end);
  $('studentHours').textContent=starts.length?time(Math.min(...starts))+' – '+time(Math.max(...ends)):'No morning service';
  $('confetti').innerHTML='';
  const selectedSlot=r?.assignments?.[id];
  $('studentTimeline').innerHTML=r?plan.slots.map(s=>{
    const used=Object.values(r.assignments).filter(v=>v===s.id).length;
    return '<div class="timeline-row'+(selectedSlot===s.id?' your-slot':'')+'"><div class="timeline-time"><strong>'+time(s.start)+'</strong><span>'+used+'/'+s.capacity+(s.closed?' · Closed':selectedSlot===s.id?' · Your slot':'')+'</span></div>'+capacityTrack(s.capacity,used,s.closed)+'</div>';
  }).join(''):'<p class="muted">Optimise to see planned capacity.</p>';
  const released=dayState.released?.[id];
  if(released){$('studentStatus').innerHTML='<div class="booking waiting"><div class="booking-state">'+(released.reason==='no_show'?'Confirmed no-show':'Cancelled')+'</div><p>No active booking today. Your cancellation/no-show does not increase waitlist priority.</p></div>';return;}
  if(!id||!r){$('studentStatus').innerHTML='<p class="placeholder">'+(id?'Your availability has changed. Optimise a new roster.':'No resident requests in this hostel.')+'</p>';return;}
  const sid=r.assignments[id], b=r.bottlenecks.find(b=>b.waitlisted.includes(id));
  const s=preview.published?'Published':'Proposed';
  const improved=(preview.fairness_improved||[]).includes(id);
  const fairNote=(sid&&req&&req.history>0&&plan.fairness_enabled!==false)?(improved?' Priority given based on past dissatisfaction.':' Your past history was considered.'):'';
  $('studentStatus').innerHTML=sid?
    '<div class="booking '+(preview.published?'confirmed':'proposed')+'"><div class="booking-state"><span class="state-dot"></span>'+s+' allocation</div><div class="booking-time">'+esc(slotLabel(sid))+'</div><p>15 minutes · '+esc(hostel.name)+'</p><div class="booking-note">'+(preview.published?'Your slot is in the published roster.':'This slot fits your availability. Awaiting warden approval.')+fairNote+'</div></div>':
    '<div class="booking waiting"><div class="booking-state"><span class="state-dot"></span>'+s+' waitlist</div><div class="booking-time wait-title">No slot yet</div><p>'+esc(b?b.demand+' requests compete for '+b.capacity+' compatible positions.':'No compatible service position is available.')+'</p><div class="booking-note">'+(b?.slots.length?'Limited service at '+b.slots.map(v=>esc(slotLabel(v))).join(', ')+'.':'Try widening your availability.')+'</div></div><button id="findAlt" class="primary full">Find another time</button>';
  if(Object.keys(dayState.released||{}).length&& !sid){$('studentStatus').insertAdjacentHTML('beforeend','<p class="muted">Recovery is managed by the warden for this service day.</p>');}
  if(!sid&&suggestions?.id===id){
    $('studentStatus').insertAdjacentHTML('beforeend',suggestions.options.length?'<div class="alternatives"><h3>Available alternatives</h3>'+suggestions.options.map((o,i)=>'<div class="option"><div><strong>'+esc(slotLabel(o.slot_id))+'</strong><br><span class="muted">Extend to '+time(o.start)+'–'+time(o.end)+' · '+o.extension_minutes+' min more<br>Tested with zero booking moves</span></div><button data-alternative="'+i+'" class="secondary">Accept & preview</button></div>').join('')+'</div>':'<p class="muted">No tested extension improves coverage without moving an existing booking.</p>');
  }
}
$('studentTab').addEventListener('click', () => { role = 'student'; renderControls(); });
$('wardenTab').addEventListener('click', () => { role = 'warden'; renderControls(); });
$('hostelSwitch').addEventListener('click', e => { const id = e.target.closest('[data-hostel]')?.dataset.hostel; if (id) run(() => switchHostel(id)); });
$('connection').addEventListener('submit', e => {
  e.preventDefault(); let url = $('endpoint').value.trim().replace(/\/$/, '');
  try { if (url != '/api') { const u = new URL(url); if (u.protocol !== 'https:' || u.username || u.password || u.search || u.hash) throw Error(); } }
  catch { notice('Enter /api locally or the HTTPS AWS API endpoint.', true); return; }
  endpoint = url; token = $('token').value; demoToken = ''; drafts.clear(); celebrations.clear(); resetState(); $('connectionState').textContent = '· Connecting'; renderControls();
  run(async () => { await loadDemo(); $('connectionDetails').open = false; });
});
$('reload').addEventListener('click', () => run(() => loadDemo(true)));
$('preview').addEventListener('click', () => run(optimise));
if ($('copyRoster')) $('copyRoster').addEventListener('click', async () => {
  if (!preview?.published || !preview?.result) return;
  const r = preview.result;
  const lines = [hostel.name + ' (v' + version + ')'];
  for (const s of plan.slots) {
    const names = Object.entries(r.assignments).filter(([, v]) => v === s.id).map(([k]) => nameOf(k));
    lines.push(slotLabel(s.id) + ': ' + (names.length ? names.join(', ') : 'None'));
  }
  const wait = Object.entries(r.assignments).filter(([, v]) => v === null).map(([k]) => nameOf(k));
  lines.push('Waitlist: ' + (wait.length ? wait.join(', ') : 'None'));
  try { await navigator.clipboard.writeText(lines.join('\n')); notice('Approved roster copied to clipboard.'); }
  catch { notice('Copy failed; clipboard permission denied.', true); }
});
$('approve').addEventListener('click', () => run(async () => {
  if (dirty || !preview || preview.published) return;
  const data = await api('/rosters/approve', 'POST', payload());
  queueCelebrations(data.result, published, data.day || 1);
  dayState = data; recovery = null; version = data.version; published = data.result; plan = data.plan; preview = { result: data.result, baseline: data.baseline || preview.baseline, verification: data.verification, recommendations: data.recommendations, published: true }; dirty = false; advisor = null; suggestions = null; render(); notice(hostel.name + ' · Roster v' + version + ' published.');
}));
$('exam').addEventListener('click', () => run(async () => {
  const s = plan.slots[0], last = plan.slots.at(-1);
  const rid = Object.keys(published.assignments).find(k => k.startsWith('E') && published.assignments[k] === s?.id);
  if (!rid || !last || last.id === s.id) throw Error('Load and approve the original synthetic example first.');
  const r = plan.requests.find(r => r.id === rid); r.start = last.start; r.end = last.end; markDirty(); await optimise(); notice(nameOf(rid) + ' changed availability. Review the repair before publishing.');
}));
$('roster').addEventListener('change', e => { const i = e.target.dataset.cap; if (i !== undefined) { const n = Number(e.target.value); if (e.target.value === '' || !Number.isInteger(n) || n < 0 || n > 250) { notice('Capacity must be between 0 and 250.', true); render(); return; } plan.slots[+i].capacity = n; markDirty(); } });
$('requestRows').addEventListener('change', e => { const { row, field } = e.target.dataset; if (row === undefined) return; const r = plan.requests[+row]; const value = field === 'history' ? Number(e.target.value) : minutes(e.target.value); if (!Number.isInteger(value) || (field === 'history' && (value < 0 || value > 7))) { notice('Invalid request value.', true); render(); return; } r[field] = value; markDirty(); });
$('requestRows').addEventListener('click', e => { if (e.target.dataset.remove !== undefined) { plan.requests.splice(+e.target.dataset.remove, 1); markDirty(); } });
$('addRequest').addEventListener('submit', e => { e.preventDefault(); const id = $('newId').value.trim(), start = minutes($('newStart').value), end = minutes($('newEnd').value); if (!id || plan.requests.some(r => r.id === id) || !(start < end)) { notice('Enter a unique student ID and valid availability.', true); return; } plan.requests.push({ id, start, end, history: 0 }); e.target.reset(); markDirty(); });
$('advisor').addEventListener('click', e => {
  if (e.target.id === 'analyze') run(async () => { advisor = await api('/rosters/what-if', 'POST', payload()); render(); notice('Capacity scenarios evaluated; no service capacity has been changed.'); });
  else if (e.target.dataset.apply !== undefined) run(async () => { const o = advisor.options[+e.target.dataset.apply]; plan.slots.find(s => s.id === o.slot_id).capacity += o.added; markDirty(); await optimise(); });
});
$('studentPicker').addEventListener('change', () => { selectedId = $('studentPicker').value; suggestions = null; renderStudent(); renderControls(); });
$('availabilityForm').addEventListener('submit', e => {
  e.preventDefault(); const start = minutes($('studentStart').value), end = minutes($('studentEnd').value);
  if (!(start < end)) { notice('Your availability must end after it starts.', true); return; }
  run(async () => { const req = plan.requests.find(r => r.id === selectedId); if (!req) return; req.start = start; req.end = end; markDirty(); await optimise(); });
});
$('studentStatus').addEventListener('click', e => {
  if (e.target.id === 'findAlt') run(async () => { const id = selectedId; const d = await api('/rosters/alternatives', 'POST', { ...payload(), student_id: id }); suggestions = { id, options: d.options }; renderStudent(); notice('Alternative windows tested. Nothing has been changed.'); });
  else if (e.target.dataset.alternative !== undefined) run(async () => { const o = suggestions.options[+e.target.dataset.alternative], r = plan.requests.find(r => r.id === suggestions.id); r.start = o.start; r.end = o.end; markDirty(); await optimise(); });
});

function renderDaily() {
  if (!$('dailyPanel')) return;
  $('dayBadge').textContent = 'Day ' + (dayState.day || 1);
  const released = dayState.released || {};
  $('dailySummary').textContent = Object.keys(released).length ? 'Recovery active · regular edits paused until next day.' : 'Publish a roster, then record releases and close the service day.';
  const last = dayState.last_day || (dayState.history || []).at(-1);
  $('dayOutcome').innerHTML = (last ? '<p class="muted">Day ' + last.day + ' closed · ' + last.missed.length + ' unmet requests added to fairness history.</p>' : '') +
    Object.entries(released).map(([id, x]) => '<p class="muted">' + esc(nameOf(id)) + ' · ' + esc(x.reason === 'no_show' ? 'Confirmed no-show' : 'Cancelled') + ' at ' + time(x.clock) + '</p>').join('');
  const old = $('releaseStudent').value;
  $('releaseStudent').innerHTML = Object.entries(published?.assignments || {}).map(([id, sid]) => '<option value="' + esc(id) + '">' + esc(nameOf(id)) + ' · ' + esc(slotLabel(sid)) + '</option>').join('');
  if (Object.hasOwn(published?.assignments || {}, old)) $('releaseStudent').value = old;
  if (dayState.clock && minutes($('releaseTime').value) < dayState.clock) $('releaseTime').value = time(Math.min(dayState.clock, 1439));
  $('releaseReview').hidden = !recovery;
  if (recovery) {
    $('releaseReview').innerHTML = '<div class="warning"><strong>' + recovery.offers.length + ' replacement offer(s)</strong><p>Existing bookings remain unchanged. Consent is verified again before publication.</p>' + recovery.offers.map((o, i) => '<p><label><input type="checkbox" data-offer="' + i + '"> ' + esc(nameOf(o.student_id)) + ' · ' + esc(slotLabel(o.slot_id)) + ' (consent received)</label></p>').join('') + '<label><input type="checkbox" id="releaseConsent"> Confirm release. Unchecked offers remain waitlisted.</label> <button id="confirmRelease" class="primary">Publish recovery</button></div>';
    $('releaseConsent').addEventListener('change', renderControls);
    $('confirmRelease').addEventListener('click', () => run(async () => {
      const r = await api('/rosters/release-confirm', 'POST', { ...recovery.input, confirmed: true, accepted_offers: [...$('releaseReview').querySelectorAll('[data-offer]:checked')].map(el => recovery.offers[Number(el.dataset.offer)]) });
      queueCelebrations(r.result, published, r.day || 1);
      dayState = r; recovery = null; $('closeConfirmed').checked = false; version = r.version; published = r.result; plan = r.plan; preview = { result: r.result, baseline: r.baseline, verification: r.verification, recommendations: r.recommendations, published: true }; dirty = false; advisor = null; suggestions = null; render(); notice('Release recorded. Recovery published; existing bookings preserved.');
    }));
  }
}
if ($('dailyPanel')) {
  $('releaseForm').addEventListener('submit', e => {
    e.preventDefault(); run(async () => {
      const input = { base_version: version, student_id: $('releaseStudent').value, reason: $('releaseReason').value, clock: minutes($('releaseTime').value) };
      const data = await api('/rosters/release-preview', 'POST', input);
      recovery = { ...data, input }; renderDaily(); renderControls(); notice('Review proposed recovery before recording consent and publishing.');
    });
  });
  ['releaseStudent', 'releaseReason', 'releaseTime'].forEach(id => $(id).addEventListener('change', () => { recovery = null; $('releaseReview').hidden = true; renderControls(); }));
  $('closeConfirmed').addEventListener('change', renderControls);
  $('nextDay').addEventListener('click', () => run(async () => {
    const data = await api('/rosters/next-day', 'POST', { base_version: version, confirmed: true });
    dayState = data; version = data.version; published = null; plan = data.plan; preview = null; dirty = true; recovery = null; advisor = null; suggestions = null; $('closeConfirmed').checked = false; $('releaseTime').value = '05:55';
    await optimise(); notice('Day ' + dayState.day + ' draft ready. Fairness history updated; approve the new roster.');
  }));
}

async function startPublicDemo(reset = false) {
  if (reset) { sessionStorage.removeItem('garam-demo'); drafts.clear(); celebrations.clear(); resetState(); }
  token = '';
  if (endpoint != '/api') {
    let saved;
    try { saved = JSON.parse(sessionStorage.getItem('garam-demo') || 'null'); } catch { }
    if (!saved || saved.endpoint !== endpoint || saved.expires <= Date.now() + 5000) {
      const res = await fetch(endpoint + '/demo-session', { method: 'POST' });
      if (!res.ok) throw Error('Unable to start public demo. Please retry.');
      const data = await res.json();
      saved = { token: data.token, endpoint, expires: Date.now() + data.expires_in * 1000 };
      sessionStorage.setItem('garam-demo', JSON.stringify(saved));
    }
    demoToken = saved.token;
  }
  await loadDemo();
  $('connectionDetails').open = false;
}
$('resetDemo')?.addEventListener('click', () => run(() => startPublicDemo(true)));
run(async () => { try { await startPublicDemo(); } catch (e) { $('connectionState').textContent = '· Not connected'; throw e; } });

