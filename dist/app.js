/* REPAIR platform. Python owns all simulation decisions. */
'use strict';

(() => {
  const $ = id => document.getElementById(id);
  const SERVICE_KEYS = ['power', 'water', 'telecom'];
  const SERVICES = {power: 'الكهرباء', water: 'المياه', telecom: 'الاتصالات'};
  const COLORS = {power: '#edc765', water: '#83bdf0', telecom: '#e48a88', depot: '#93afa1'};
  const PARTS = {electrical: 'كهربائية', mechanical: 'ميكانيكية', telecom: 'اتصالات'};
  const TEAM_COLORS = ['#9db4ed', '#78dcaf', '#f1a98b', '#bca8e9'];
  const PRESETS = {
    recovery: ['Recovery', 'تسليم إصلاح بعد تعطّل فريق'],
    demo: ['Normal', 'تشغيل الشبكة بالموارد العادية'],
    charging: ['Charging', 'الفرق تبدأ ببطاريات منخفضة'],
    shortage: ['Shortage', 'المخزن بدون قطع ميكانيكية'],
    dependency: ['Dependency', 'عطل كهرباء يوقف الخدمات التلاتة']
  };
  const PRESET_IDS = Object.keys(PRESETS);
  const MODES = {IDLE: 'متاح', TO_DEPOT: 'إلى المخزن', TO_TASK: 'إلى موقع العطل',
    REPAIRING: 'بيصلّح', RETURNING: 'راجع للمخزن', WAITING_CHARGE: 'منتظر الشحن',
    CHARGING: 'بيشحن', AWAITING_RESOURCES: 'حجز قطعة', AWAITING_START: 'منتظر التفويض'};
  const TASK_STATES = {OPEN: 'بانتظار تكليف', AWARDED: 'في انتظار القبول',
    COMMITTED: 'مكلّفة', IN_PROGRESS: 'قيد الإصلاح', COMPLETED: 'مكتملة'};
  const EVENTS = {
    SERVICE_STATUS: 'تغيّرت حالة الخدمة', TASK_ANNOUNCED: 'إعلان مهمة', DEPENDENCY_WAIT: 'انتظار الكهرباء',
    BID_SENT: 'عرض من فريق', BID_REFUSED: 'الفريق لم يقدّم عرضًا', AWARD_SELECTED: 'اختيار فريق',
    AWARD_ACCEPTED: 'قبول التكليف', RESOURCE_RESERVED: 'حجز قطعة', RESOURCE_DENIED: 'القطعة غير متاحة',
    ASSIGNMENT_COMMITTED: 'اعتماد التكليف', PART_PICKED_UP: 'استلام قطعة', ARRIVED: 'وصول الفريق',
    PART_CONSUMED: 'استخدام قطعة', REPAIR_STARTED: 'بدء الإصلاح', TASK_COMPLETED: 'اكتمل الإصلاح',
    REPORT_RECEIVED: 'استلام تقرير الإصلاح', TASK_REOPENED: 'إعادة فتح المهمة', FAILURE_INJECTED: 'توقّف فريق',
    TEAM_OFFLINE: 'الفريق خارج الخدمة', RECOVERY_PROGRESS: 'استئناف الإصلاح', RETURN_INJECTED: 'رجوع فريق',
    SENSOR_PERCEPT:'تحديث اعتقاد الحرارة', COOLING_CONFIRMED:'تأكيد التبريد', SAFETY_DECISION:'قرار وكيل الكهرباء', SENSOR_UNAVAILABLE:'قراءة غير متاحة', WAREHOUSE_ACK:'تأكيد إنذار المخزن', ROUND_CLOSED:'إغلاق جولة', BID_LATE:'وصول عرض متأخر', BDI_REVIEW:'مراجعة النية',
    TEAM_ONLINE: 'الفريق متاح مجددًا', LOCAL_ABORT: 'انتهت صلاحية التكليف القديم', TEAM_IDLE: 'فريق متاح',
    CHARGE_REQUESTED: 'طلب شحن', CHARGE_ALLOCATED: 'تخصيص مكان شحن', CHARGE_STARTED: 'بدء الشحن',
    CHARGE_FINISHED: 'اكتمل الشحن', THERMAL_TRIPPED: 'فصل حراري', THERMAL_RESET: 'إعادة التوصيل',
    THERMAL_RESET_BLOCKED: 'الفصل الحراري مستمر', ACTION_REJECTED: 'المحرك رفض الإجراء'
  };
  const RECOVERY_EVENTS = new Set(['FAILURE_INJECTED', 'TEAM_OFFLINE', 'TASK_REOPENED', 'RECOVERY_PROGRESS',
    'RETURN_INJECTED', 'TEAM_ONLINE', 'LOCAL_ABORT']);
  const REPAIR_EVENTS = new Set(['ASSIGNMENT_COMMITTED', 'PART_PICKED_UP', 'PART_CONSUMED',
    'REPAIR_STARTED', 'TASK_COMPLETED', 'SERVICE_STATUS']);
  const RECORDING_SCHEMA = 'repair-dashboard-recording/1';
  const EXPERIMENT_SCHEMA = 'repair-experiment/1';
  const MAX_BYTES = 24 * 1024 * 1024;
  const pages = ['simulation', 'scenarios', 'lab','challenge','arena','aria','reports', 'hardware'];

  const icons = {
    brand: '<path d="M5 19V5h8a4 4 0 1 1 0 8H5m5 0 8 6"/><circle cx="19" cy="6" r=".8"/>',
    network: '<rect x="3" y="6" width="4" height="4" rx="1"/><rect x="17" y="3" width="4" height="4" rx="1"/><rect x="17" y="17" width="4" height="4" rx="1"/><path d="M7 8h5m5-3h-2l-3 3v8l3 3h2"/><circle cx="12" cy="8" r="1"/>',
    flask: '<path d="M9 3h6m-5 0v7l-5 8a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-8V3M8 14h8"/>',
    report: '<path d="M7 3h7l4 4v14H6V3zM14 3v5h4M9 12h6m-6 4h6"/>',
    chip: '<rect x="6" y="6" width="12" height="12" rx="2"/><rect x="9" y="9" width="6" height="6" rx="1"/><path d="M10 3v3m4-3v3m-4 12v3m4-3v3M3 10h3m-3 4h3m12-4h3m-3 4h3"/>',
    upload: '<path d="M12 16V4m-4 4 4-4 4 4M5 16v4h14v-4"/>',
    download: '<path d="M12 4v12m-4-4 4 4 4-4M5 17v3h14v-3"/>',
    play: '<path d="m9 5 11 7-11 7z" fill="currentColor" stroke="none"/>',
    pause: '<path d="M9 5v14m6-14v14"/>',
    step: '<path d="m6 6 9 6-9 6z" fill="currentColor" stroke="none"/><path d="M18 6v12"/>',
    undo: '<path d="M5 10a7 7 0 1 1 1.5 8M5 10V5m0 5h5"/>',
    expand: '<path d="M9 4H4v5m11-5h5v5m-5 11h5v-5M4 15v5h5"/>',
    close: '<path d="m6 6 12 12M18 6 6 18"/>',
    power: '<path d="m13 2-8 12h6l-1 8 9-12h-6z"/>',
    water: '<path d="M12 3c2 4 6 7.7 6 11a6 6 0 0 1-12 0c0-3.3 4-7 6-11z"/>',
    telecom: '<path d="M12 12v8m-4 0h8M8 7a6 6 0 0 0 0 7m8-7a6 6 0 0 1 0 7M5 4a10 10 0 0 0 0 13M19 4a10 10 0 0 1 0 13"/><circle cx="12" cy="10" r="2"/>',
    teams: '<circle cx="9" cy="8" r="3"/><path d="M3 20v-2a6 6 0 0 1 12 0v2M16 5a3 3 0 0 1 0 6m1 3a5 5 0 0 1 4 5"/>',
    thermal: '<path d="M10 13V5a2 2 0 0 1 4 0v8a4 4 0 1 1-4 0zM12 9v7"/><circle cx="12" cy="17" r="1"/>',
    compare: '<path d="M4 5h16M4 12h16M4 19h16M9 3v4m6 3v4m-5 3v4"/>'
  };
  const svgIcon = name => '<svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" ' +
    'stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">' +
    (icons[name] || '') + '</svg>';
  const icon = name => '<span data-icon="' + name + '">' + svgIcon(name) + '</span>';
  const esc = value => String(value ?? '').replace(/[&<>"']/g, char =>
    ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[char]));
  const numeric = value => typeof value === 'number' && Number.isFinite(value);
  const num = value => numeric(value) ? value.toLocaleString('en-US', {maximumFractionDigits: 2}) : '—';
  const tick = value => String(value ?? 0).padStart(3, '0');
  const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
  const object = value => Boolean(value) && typeof value === 'object' && !Array.isArray(value);

  const state = {
    page: 'simulation', mode: 'recording', liveAvailable: false, ready: false, busy: false, running: false,
    generation: 0, timer: null, frame: null, map: null, data: null, frames: [], index: 0, config: {},
    outcome: 'ready', experiment: null, name: null, provenance: 'preset', thermal: null,
    telemetry: null, hardware: {}, serialArmed: false, report: null, revision: 0,
    runId: null, engineRevision: null, reportRevision: null, canStep: false, formConfig: {}, manualThermal: false
  };
  let drawnMap = null;
  let mapNodes = new Map();
  let mapTeams = new Map();
  let mapNodeStyles = new Map();

  function notify(message, error = false) {
    const box = $('notice');
    box.hidden = !message;
    box.classList.toggle('error', error);
    box.textContent = message || '';
  }

  async function request(path, payload) {
    const options = {cache: 'no-store', credentials: 'same-origin'};
    if (payload !== undefined) {
      options.method = 'POST';
      options.headers = {'Content-Type': 'application/json'};
      options.body = JSON.stringify(payload);
    }
    const response = await fetch(path, options);
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.error || 'تعذّر الطلب (' + response.status + ').');
    }
    return response;
  }

  async function api(path, payload) {
    return (await request('api/' + path, payload)).json();
  }

  function requiredLive() {
    if (!state.liveAvailable) throw new Error('شغّل START_WINDOWS.bat أو dashboard_server.py للوصول لمحرك Python.');
  }

  function canonical(value) {
    if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
    if (object(value)) return '{' + Object.keys(value).sort().map(key =>
      JSON.stringify(key) + ':' + canonical(value[key])).join(',') + '}';
    return JSON.stringify(value);
  }

  function validateSnapshot(data) {
    if (!object(data) || !object(data.summary) || !object(data.config) || !object(data.teams)
        || !Array.isArray(data.tasks) || !Array.isArray(data.events) || !Array.isArray(data.messages)) {
      throw new Error('الملف لازم يكون نتيجة REPAIR أو تجربة بصيغة repair-experiment/1.');
    }
    const summary = data.summary;
    for (const key of ['ticks', 'tasks_completed', 'tasks_total', 'services_restored', 'energy_used',
      'messages_sent', 'messages_delivered', 'invariant_checks', 'invariant_violations', 'service_loss_area', 'reassignments']) {
      if (!numeric(summary[key]) || summary[key] < 0) throw new Error('قيم نتائج المحاكاة غير صالحة.');
    }
    if (!Number.isInteger(summary.ticks) || summary.ticks > 2000 || data.tasks.length > 100
        || data.events.length > 60000 || data.messages.length > 60000 || Object.keys(data.teams).length > 20
        || !PRESET_IDS.includes(summary.scenario) || !numeric(data.config.energy_capacity) || data.config.energy_capacity <= 0
        || !object(summary.services) || SERVICE_KEYS.some(key => typeof summary.services[key] !== 'boolean')) {
      throw new Error('إعدادات التجربة أو حجمها غير صالح.');
    }
    for (const t of data.tasks) {
      if (!object(t) || typeof t.id !== 'string' || typeof t.node !== 'string' || !SERVICE_KEYS.includes(t.service)
          || !numeric(t.duration) || t.duration < 1 || !numeric(t.progress) || t.progress < 0 || t.progress > t.duration
          || !numeric(t.epoch) || typeof t.state !== 'string') throw new Error('بيانات مهام الإصلاح غير صالحة.');
    }
    for (const team of Object.values(data.teams)) {
      if (!object(team) || typeof team.position !== 'string' || typeof team.enabled !== 'boolean'
          || !numeric(team.battery) || team.battery < 0 || team.battery > data.config.energy_capacity
          || !Array.isArray(team.skills)) throw new Error('بيانات فرق الإصلاح غير صالحة.');
    }
    if (data.events.some(e => !object(e) || !Number.isInteger(e.tick) || e.tick < 0 || e.tick > summary.ticks
        || typeof e.kind !== 'string' || typeof e.actor !== 'string' || typeof e.text !== 'string')) {
      throw new Error('سجل الأحداث غير صالح.');
    }
    if (data.messages.some(m=>!object(m)||typeof m.kind!=='string'||typeof m.sender!=='string'||
        typeof m.receiver!=='string'||!object(m.payload)||!Number.isInteger(m.sent_tick)||
        (m.deliveries!=null&&(!Array.isArray(m.deliveries)||m.deliveries.some(d=>!object(d)||!Number.isInteger(d.tick))))||
        (m.consumed!=null&&(!Array.isArray(m.consumed)||m.consumed.some(d=>!object(d)||!Number.isInteger(d.tick)))))) {
      throw new Error('سجل الرسائل غير صالح.');
    }
    if(data.decisions!=null&&(!object(data.decisions)||Object.values(data.decisions).some(d=>d!=null&&
       (!object(d)||!object(d.beliefs)||!Array.isArray(d.beliefs.skills)||!Array.isArray(d.beliefs.offers)||
        d.beliefs.offers.some(o=>!object(o))||!Array.isArray(d.desires)||!Array.isArray(d.plan)||!Array.isArray(d.reconsideration))))) {
      throw new Error('سجل قرار الفريق غير صالح.');
    }
    const round=data.depot?.last_round;
    if(round&&(!object(round)||!['fifo','priority','vcg'].includes(round.policy)||!Array.isArray(round.winners)||
       !Array.isArray(round.waiting)||!Array.isArray(round.rows)||round.rows.some(r=>!object(r)))) {
      throw new Error('سجل تخصيص الشحن غير صالح.');
    }
    return data;
  }

  function validateRecording(data) {
    validateSnapshot(data);
    const d = data.dashboard;
    if (!object(d) || d.schema !== RECORDING_SCHEMA || !Array.isArray(d.frames)
        || d.frames.length !== data.summary.ticks + 1 || !object(d.map)
        || !Array.isArray(d.map.nodes) || !Array.isArray(d.map.edges) || d.map.nodes.length > 100
        || d.map.edges.length > 500) throw new Error('خطوات العرض أو الخريطة غير صالحة.');
    const ids = new Set();
    for (const n of d.map.nodes) {
      if (!object(n) || typeof n.id !== 'string' || ids.has(n.id) || !numeric(n.x) || !numeric(n.y)
          || n.x < 0 || n.x > 950 || n.y < 0 || n.y > 450) throw new Error('موقع غير صالح على خريطة الطرق.');
      ids.add(n.id);
    }
    for (const e of d.map.edges) {
      if (!object(e) || !ids.has(e.from) || !ids.has(e.to) || !numeric(e.cost) || e.cost <= 0) {
        throw new Error('طريق غير صالح في الخريطة.');
      }
    }
    let eventCursor = 0;
    let messageCursor = 0;
    for (const [i, frame] of d.frames.entries()) {
      if (!object(frame) || frame.tick !== i || frame.summary?.ticks !== i || !Array.isArray(frame.assignments)
          || !Number.isInteger(frame.event_cursor) || frame.event_cursor < eventCursor || frame.event_cursor > data.events.length
          || !Number.isInteger(frame.message_cursor) || frame.message_cursor < messageCursor
          || frame.message_cursor > data.messages.length) throw new Error('ترتيب خطوات العرض غير صالح.');
      validateSnapshot({...frame, config: data.config, events: [], messages: []});
      if (frame.assignments.some(a => !object(a) || typeof a.team_id !== 'string' || typeof a.task_id !== 'string')
          || Object.values(frame.teams).some(t => !ids.has(t.position) || (t.transit_target && !ids.has(t.transit_target)))) {
        throw new Error('حالة تكليف أو موقع فريق غير صالح.');
      }
      eventCursor = frame.event_cursor;
      messageCursor = frame.message_cursor;
    }
    if (canonical(d.frames.at(-1).summary) !== canonical(data.summary) ||
        eventCursor !== data.events.length || messageCursor !== data.messages.length) {
      throw new Error('ملخّص النتيجة مختلف عن آخر خطوة مسجّلة.');
    }
    return data;
  }

  function atEnd() {
    if (state.mode === 'live') return !state.canStep;
    return state.mode === 'snapshot' || state.index >= state.frames.length - 1;
  }

  function pause() {
    state.running = false;
    state.generation++;
    clearTimeout(state.timer);
    renderControls();
  }

  function setLive(data) {
    if (data.source !== 'python-live' || !data.frame || !data.map) throw new Error('رد محرك Python غير صالح.');
    const mapChanged = state.mode !== 'live' || state.frame?.summary.scenario !== data.frame.summary.scenario;
    if (state.mode !== 'live' || state.runId !== data.run_id) state.report = null;
    state.mode = 'live';
    state.runId = data.run_id;
    state.engineRevision = data.revision;
    state.data = data;
    state.frame = data.frame;
    if (mapChanged || !state.map) state.map = data.map;
    state.config = data.config;
    state.outcome = data.outcome;
    state.canStep = data.can_step;
    state.experiment = data.experiment;
    state.name = data.name;
    state.thermal = data.thermal;
    state.telemetry = data.telemetry;
    state.serialArmed = data.serial_armed;
    state.frames = [];
    state.index = data.frame.tick;
    state.ready = true;
    render();
  }

  function setRecording(data, provenance, showEnd = false) {
    validateRecording(data);
    pause();
    state.mode = 'recording';
    state.provenance = provenance;
    state.data = data;
    state.config = data.config;
    state.map = data.dashboard.map;
    state.outcome = data.dashboard.outcome || (data.summary.tasks_completed === data.summary.tasks_total ? 'completed' : 'incomplete');
    state.experiment = data.experiment;
    state.name = data.experiment?.name;
    state.serialArmed = false;
    state.frames = data.dashboard.frames;
    state.index = showEnd ? state.frames.length - 1 : 0;
    state.frame = state.frames[state.index];
    state.thermal = state.frame.thermal;
    state.ready = true;
    state.report = null;
    render();
    sendMaquette();
  }

  function setSnapshot(data) {
    validateSnapshot(data);
    pause();
    state.mode = 'snapshot';
    state.provenance = 'snapshot';
    state.data = data;
    state.config = data.config;
    const summary = data.summary;
    state.outcome = summary.tasks_completed === summary.tasks_total && SERVICE_KEYS.every(key => summary.services[key])
      ? 'completed' : 'incomplete';
    state.experiment = data.experiment;
    state.name = data.experiment?.name;
    state.frames = [];
    state.frame = {...data, tick: data.summary.ticks, event_cursor: data.events.length, message_cursor: data.messages.length};
    state.thermal = null;
    state.serialArmed = false;
    state.ready = true;
    state.report = null;
    render();
    sendMaquette();
  }

  function maquettePayload() {
    state.revision = Math.max(state.revision + 1, Date.now() * 1024);
    const live = state.mode === 'live';
    return {mode: live ? 'live' : 'replay', revision: state.revision,
      services: state.frame?.summary.services || null, alarm: Boolean(state.thermal?.active),
      warehouse: Boolean(state.frame?.warehouse?.active)};
  }

  let pendingOutput = null;
  let sendingOutput = false;
  function sendMaquette() {
    if (!state.liveAvailable) return;
    pendingOutput = maquettePayload();
    if (sendingOutput) return;
    sendingOutput = true;
    void (async () => {
      try {
        while (pendingOutput) {
          const payload = pendingOutput;
          pendingOutput = null;
          await api('hardware/output', payload);
        }
      } catch (error) {
        if (state.page === 'hardware') notify(error.message, true);
      } finally {
        sendingOutput = false;
        if (pendingOutput) sendMaquette();
      }
    })();
  }

  function go(page) {
    if (!pages.includes(page)) page = 'simulation';
    if (location.hash !== '#' + page && (location.hash || page !== 'simulation')) {
      location.hash = page;
      return;
    }
    state.page = page;
    for (const item of pages) {
      $(item + '-page').hidden = item !== page;
      const link = document.querySelector('[data-nav="' + item + '"]');
      if (item === page) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    }
    document.title = 'REPAIR | ' + $(page + '-title').textContent;
    window.scrollTo(0, 0);
    if (page === 'aria') { pause();window.AriaUI?.refresh(); }
    if (page === 'lab') window.RepairLab.render();
    if (page === 'challenge') { pause(); window.RepairChallenge.open(); }
    if (page === 'arena') { pause(); window.RepairArena.open(); }
    else window.RepairArena.pause();
    if (page === 'reports') {
      void updateReport().catch(error => notify(error.message, true));
    }
    if (page === 'hardware') {
      renderHardware();
      if (state.liveAvailable) {
        void refreshPorts().catch(error => notify(error.message, true));
        void pollTelemetry();
      }
    }
  }

  async function loadPreset(scenario) {
    if (!PRESET_IDS.includes(scenario)) throw new Error('اختار سيناريو معروف.');
    pause();
    if (state.liveAvailable) {
      setLive(await api('reset', {scenario}));
      sendMaquette();
    } else setRecording(await (await request('data/' + scenario + '.json')).json(), 'preset');
    notify('');
    go('simulation');
  }

  async function startExperiment(experiment, navigate = true) {
    requiredLive();
    pause();
    setLive(await api('reset', {experiment}));
    sendMaquette();
    if (navigate) go('simulation');
  }

  async function returnLive() {
    requiredLive();
    pause();
    setLive(await api('state'));
    await api('hardware/output', maquettePayload());
    notify('');
    go('simulation');
  }

  function chooseFrame(index) {
    if (state.mode !== 'recording' || !Number.isInteger(index) || index < 0 || index >= state.frames.length) {
      throw new Error('اختار خطوة محفوظة في Replay.');
    }
    state.index = index;
    state.frame = state.frames[index];
    state.thermal = state.frame.thermal;
    render();
    sendMaquette();
  }

  async function reset() {
    if (state.mode === 'recording') {
      pause();
      chooseFrame(0);
    } else if (state.mode === 'live') {
      if (state.experiment) await startExperiment(state.experiment, false);
      else {
        pause();
        setLive(await api('reset', {scenario: state.frame.summary.scenario, config: state.config}));
        sendMaquette();
      }
    }
  }

  async function advance() {
    if (!state.ready || atEnd()) return false;
    if (state.mode === 'live') setLive(await api('step', {count: 1}));
    else chooseFrame(state.index + 1);
    return !atEnd();
  }

  async function start() {
    if (!state.ready || state.running || state.mode === 'snapshot') return;
    if (atEnd()) await reset();
    if (atEnd()) return;
    state.running = true;
    const generation = ++state.generation;
    renderControls();
    const loop = async () => {
      if (!state.running || generation !== state.generation) return;
      if (state.busy) {
        state.timer = setTimeout(loop, 50);
        return;
      }
      state.busy = true;
      try {
        const more = await advance();
        if (!more) pause();
      } catch (error) {
        pause();
        notify(error.message, true);
      } finally {
        state.busy = false;
        renderControls();
      }
      if (state.running && generation === state.generation) {
        state.timer = setTimeout(loop, 1000 / Number($('speed').value));
      }
    };
    state.timer = setTimeout(loop, 0);
  }

  function renderControls() {
    const ready = state.ready && Boolean(state.frame);
    $('play-button').disabled = !ready || state.running || state.busy || state.mode === 'snapshot';
    $('pause-button').disabled = !state.running;
    $('step-button').disabled = !ready || state.running || state.busy || atEnd();
    $('reset-button').disabled = !ready || state.busy || state.mode === 'snapshot';
    $('scenario').disabled = !ready || state.busy;
    $('import-button').disabled = state.busy;
    $('return-live').hidden = !state.liveAvailable || state.mode === 'live';
    $('return-live').disabled = state.busy;
    $('export-button').disabled = !ready || state.busy;
    $('report-button').disabled = !ready || state.busy || !state.liveAvailable;
    $('live-report-hint').hidden = state.liveAvailable;
    $('map-fullscreen').disabled = !ready || !state.map;
    $('play-label').textContent = ready && atEnd() && state.mode !== 'snapshot' ? 'إعادة التشغيل' : 'تشغيل';
    $('tick-count').textContent = tick(state.frame?.tick);
    $('map-step-number').textContent = tick(state.frame?.tick);
    $('map-play').disabled = $('play-button').disabled;
    $('map-pause').disabled = $('pause-button').disabled;
    $('map-step').disabled = $('step-button').disabled;
    $('run-status').textContent = state.running ? 'قيد التشغيل' : !ready || state.frame.tick === 0 ? 'جاهز'
      : atEnd() ? state.outcome === 'completed' ? 'اكتمل' : 'توقّف' : 'متوقف مؤقتًا';
    $('source-badge').classList.toggle('live', ready && state.mode === 'live');
    $('source-badge').classList.toggle('replay', ready && state.mode !== 'live');
    $('source-label').textContent = !ready ? 'جارٍ الاتصال…' : state.mode === 'live' ? 'محرك Python متصل'
      : state.mode === 'snapshot' ? 'حالة نهائية من JSON' : 'إعادة عرض محفوظة';
    $('map-mode').textContent = state.mode === 'live' ? 'LIVE' : state.mode === 'snapshot' ? 'SNAPSHOT' : 'REPLAY';
    $('timeline').disabled = state.mode !== 'recording' || state.frames.length < 2 || state.busy;
    $('timeline-wrap').hidden = !(state.mode === 'recording' && state.frames.length > 1);
    $('timeline').max = Math.max(1, state.frames.length - 1, state.frame?.tick ?? 0);
    $('timeline').value = state.index;
    $('timeline-start').textContent = '000';
    $('timeline-end').textContent = tick(state.mode === 'recording' ? state.frames.at(-1)?.tick : state.frame?.tick);
    if (ready) {
      const scenario = state.experiment ? 'custom' : state.frame.summary.scenario;
      $('scenario').value = scenario;
      $('scenario').querySelector('[value="custom"]').disabled = !state.experiment;
      $('run-name').textContent = state.name || 'اختار سيناريو وتابع قرارات فرق الإصلاح على الخريطة.';
    }
  }

  function renderServices(frame) {
    $('service-strip').innerHTML = SERVICE_KEYS.map(key => {
      const up = frame.summary.services[key];
      return '<div class="service ' + key + (up ? ' up' : '') + '">' + icon(key) + SERVICES[key] +
        '<span class="service-state"><i class="dot"></i>' + (up ? 'متاحة' : 'متوقفة') + '</span></div>';
    }).join('');
  }

  function metric(label, value, unit = '') {
    return '<div class="metric"><span>' + esc(label) + '</span><strong class="mono" dir="ltr">' + esc(value) +
      '</strong>' + (unit ? '<small>' + esc(unit) + '</small>' : '') + '</div>';
  }

  function renderFleet(frame) {
    const teams = Object.entries(frame.teams);
    $('fleet-caption').textContent = teams.filter(([, team]) => team.enabled).length;
    $('team-cards').innerHTML = teams.map(([id, team], index) => {
      const assignment = frame.assignments?.find(item => item.team_id === id);
      const battery = clamp(Math.round(team.battery * 100 / state.config.energy_capacity), 0, 100);
      const chargeColor = battery < 25 ? 'var(--red)' : battery < 50 ? 'var(--gold)' : 'var(--green)';
      const color = TEAM_COLORS[index % TEAM_COLORS.length];
      const position = team.transit_target ? team.position + ' → ' + team.transit_target : team.position;
      const detail = assignment ? assignment.task_id : team.skills.map(skill => PARTS[skill] || skill).join(' + ');
      return '<article class="team-card' + (team.enabled ? '' : ' offline') + '" title="' + esc(team.last_decision) +
        '"><div class="team-line"><span class="team-name"><i class="team-number mono" style="color:' + color +
        '">' + (index + 1) + '</i> فريق ' + (index + 1) + '</span><span class="team-mode">' +
        esc(team.enabled ? MODES[team.mode] || team.mode : 'متوقف') +
        '</span></div><div class="team-detail"><span dir="auto">' + esc(detail) + '</span><span class="mono" dir="ltr">' +
        esc(position) + '</span></div><div class="battery-row"><span class="mono">' + battery +
        '%</span><span class="battery-track"><i style="width:' + battery + '%;--track:' + chargeColor +
        '"></i></span></div></article>';
    }).join('');
    const depot = frame.depot;
    const charging = Array.isArray(depot?.charging) ? depot.charging.length : '—';
    $('charge-count').textContent = charging + ' / ' + (depot?.charge_slots ?? state.config.charge_slots ?? 2);
    $('inventory').innerHTML = Object.entries(PARTS).map(([key, label]) =>
      '<div><b class="mono">' + num(frame.summary.available_stock?.[key]) + '</b><small>' + label + '</small></div>').join('');
    $('charge-queue').textContent = Array.isArray(depot?.queue)
      ? (depot.queue.length ? 'في انتظار الشحن · ' + depot.queue.map(id => String(id).replace('team_', 'فريق ')).join('، ')
        : 'طابور الشحن فاضي') : 'طابور الشحن غير متاح في اللقطة';
  }

  function renderTasks(frame) {
    $('task-caption').textContent = frame.tasks.length + ' مهام';
    $('task-rows').innerHTML = frame.tasks.map(t => {
      const assignment = frame.assignments?.find(entry => entry.task_id === t.id);
      const complete = t.state === 'COMPLETED';
      return '<tr><td><b class="mono" dir="ltr">' + esc(t.id) + '</b></td><td>' + SERVICES[t.service] +
        '</td><td>' + (assignment ? esc(assignment.team_id.replace('team_', 'فريق ')) : '—') +
        '</td><td class="task-progress"><span class="mono" dir="ltr">' + t.progress + '/' + t.duration +
        '</span><span class="progress-track"><i style="width:' + (100 * t.progress / t.duration) +
        '%"></i></span></td><td class="' + (complete ? 'task-done' : t.state === 'IN_PROGRESS' ? 'task-active' : '') +
        '">' + esc(TASK_STATES[t.state] || t.state) + '</td></tr>';
    }).join('') || '<tr><td colspan="5">التجربة دي مفيهاش مهام إصلاح.</td></tr>';
    const s = frame.summary;
    $('integrity-text').innerHTML = '<bdi>' + num(s.invariant_checks) + '</bdi> فحص أثناء التشغيل · <bdi>' +
      num(s.invariant_violations) + '</bdi> مخالفات';
  }

  function renderEvents() {
    if (!state.frame) return;
    const events = state.data.events.slice(0, state.frame.event_cursor ?? state.data.events.length);
    const filter = $('event-filter').value;
    const chosen = events.filter(e => filter === 'all' ||
      (filter === 'recovery' && RECOVERY_EVENTS.has(e.kind)) ||
      (filter === 'thermal' && (e.kind.startsWith('THERMAL_')||['SENSOR_PERCEPT','COOLING_CONFIRMED','SAFETY_DECISION','SENSOR_UNAVAILABLE'].includes(e.kind))) ||
      (filter === 'charging' && e.kind.startsWith('CHARGE_')) ||
      (filter === 'repair' && REPAIR_EVENTS.has(e.kind)));
    $('event-list').innerHTML = chosen.slice(-100).reverse().map(e => {
      const marked = RECOVERY_EVENTS.has(e.kind) || (e.kind.startsWith('THERMAL_')||['SENSOR_PERCEPT','COOLING_CONFIRMED','SAFETY_DECISION','SENSOR_UNAVAILABLE'].includes(e.kind));
      const detail = (e.kind.startsWith('THERMAL_')||['SENSOR_PERCEPT','COOLING_CONFIRMED','SAFETY_DECISION','SENSOR_UNAVAILABLE'].includes(e.kind)) && numeric(e.data?.temp_c)
        ? e.text + ' · ' + num(e.data.temp_c) + ' °C' : e.text;
      return '<div class="event' + (marked ? ' marked' : '') + '"><span class="event-tick mono" dir="ltr">' +
        tick(e.tick) + '</span><div class="event-detail"><div class="event-title"><strong>' +
        esc(EVENTS[e.kind] || e.kind) + '</strong><small class="mono" dir="ltr">' + esc(e.actor) +
        '</small></div><p dir="auto">' + esc(detail) + '</p></div></div>';
    }).join('') || '<p class="empty">مفيش أحداث في العرض الحالي.</p>';
    $('event-count').textContent = num(chosen.length) + ' حدث · الأحدث الأول · الرقم Event Tick';
  }


  function svgElement(tag, attributes = {}, contents = '') {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    if (contents) node.textContent = contents;
    return node;
  }

  function drawMap(map) {
    const svg = $('network-map');
    svg.replaceChildren();
    mapNodes = new Map(map.nodes.map(node => [node.id, node]));
    mapTeams = new Map();
    mapNodeStyles = new Map();
    const oldMap = map.nodes.some(node => node.x > 810 || node.y > 351);
    svg.setAttribute('viewBox', oldMap ? '0 0 950 450' : '0 0 865 414');
    for (const road of map.edges) {
      const a = mapNodes.get(road.from);
      const b = mapNodes.get(road.to);
      if (!a || !b) continue;
      const points = {x1: a.x, y1: a.y, x2: b.x, y2: b.y};
      svg.append(svgElement('line', {...points, stroke: '#344039', 'stroke-width': 11, 'stroke-linecap': 'round'}));
      svg.append(svgElement('line', {...points, stroke: '#627063', 'stroke-width': 1.25,
        'stroke-dasharray': '7 7', 'stroke-linecap': 'round'}));
      const x = (a.x + b.x) / 2 + (a.x === b.x ? 16 : 0);
      const y = (a.y + b.y) / 2 - (a.y === b.y ? 0 : 10);
      svg.append(svgElement('rect', {x: x - 11, y: y - 10, width: 22, height: 20, rx: 5,
                                      fill: '#232b25', stroke: '#3e4a40'}));
      svg.append(svgElement('text', {x, y: y + 4, 'text-anchor': 'middle', fill: '#c6cec2',
        'font-family': 'monospace', 'font-size': 12}, road.cost));
    }
    for (const n of map.nodes) {
      const group = svgElement('g', {transform: 'translate(' + n.x + ' ' + n.y + ')'});
      group.append(svgElement('title', {}, n.label || n.id));
      if (n.kind === 'junction') {
        group.append(svgElement('circle', {r: 8, fill: '#313d35', stroke: '#8d9d90', 'stroke-width': 2}));
        group.append(svgElement('text', {x: 0, y: 24, 'text-anchor': 'middle', fill: '#aeb8ad',
          'font-family': 'monospace', 'font-size': 12}, n.id));
      } else {
        const color = COLORS[n.service] || COLORS.depot;
        const width = n.kind === 'depot' ? 94 : 78;
        const rect = svgElement('rect', {x: -width / 2, y: -23, width, height: 46, rx: 9,
          fill: '#202622', stroke: color, 'stroke-width': 1.5});
        group.append(rect);
        group.append(svgElement('text', {'text-anchor': 'middle', y: 5, fill: color,
          'font-family': 'monospace', 'font-weight': 'bold', 'font-size': 17}, n.id));
        group.append(svgElement('text', {'text-anchor': 'middle', y: 42, fill: '#bec5b9',
          'font-family': 'Noto Sans Arabic, sans-serif', 'font-size': 12}, n.label || n.id));
        if (n.kind !== 'depot') {
          const status = svgElement('circle', {cx: width / 2 - 4, cy: -20, r: 5.5,
            fill: '#59665d', stroke: '#141714', 'stroke-width': 2});
          group.append(status);
          mapNodeStyles.set(n.id, {rect, status, color});
        }
      }
      svg.append(group);
    }
    drawnMap = map;
  }

  function renderMap(frame) {
    if (!state.map) return;
    if (drawnMap !== state.map) drawMap(state.map);
    const byNode = new Map(frame.tasks.map(task => [task.node, task]));
    for (const [id, style] of mapNodeStyles) {
      const task = byNode.get(id);
      const available = frame.summary.services[mapNodes.get(id).service];
      const statusColor = task && task.state !== 'COMPLETED' ? '#ff9691'
        : available ? '#7edab0' : '#819083';
      style.status.setAttribute('fill', statusColor);
      style.rect.setAttribute('stroke', frame.thermal?.active && mapNodes.get(id).service === 'power'
        ? '#ff9691' : style.color);
    }
    const teams = Object.entries(frame.teams);
    for (const [id, marker] of mapTeams) {
      if (!Object.hasOwn(frame.teams, id)) {
        marker.element.remove();
        mapTeams.delete(id);
      }
    }
    const offsets = [[-16, -13], [16, -13], [-16, 13], [16, 13]];
    teams.forEach(([id, team], index) => {
      const from = mapNodes.get(team.position);
      const to = mapNodes.get(team.transit_target);
      if (!from) return;
      let x = from.x;
      let y = from.y;
      if (to) {
        const road = state.map.edges.find(e => (e.from === from.id && e.to === to.id) ||
          (e.to === from.id && e.from === to.id));
        const fraction = road && numeric(team.transit_remaining)
          ? clamp(1 - team.transit_remaining / road.cost, 0, 1) : 0;
        x += (to.x - from.x) * fraction;
        y += (to.y - from.y) * fraction;
      }
      const offset = offsets[index % offsets.length];
      let marker = mapTeams.get(id);
      if (!marker) {
        const element = svgElement('g');
        const badge = svgElement('circle', {r: 11.5, stroke: '#161b17', 'stroke-width': 2.5});
        const title = svgElement('title', {}, id);
        const label = svgElement('text', {y: 3.8, 'text-anchor': 'middle', 'font-family': 'monospace',
          'font-weight': 'bold', 'font-size': 11, fill: '#19211c'}, index + 1);
        element.append(title, badge, label);
        $('network-map').append(element);
        marker = {element, badge, title};
        mapTeams.set(id, marker);
      }
      marker.element.setAttribute('transform', 'translate(' + (x + offset[0]) + ' ' + (y + offset[1]) + ')');
      marker.badge.setAttribute('fill', team.enabled ? TEAM_COLORS[index % TEAM_COLORS.length] : '#ff9691');
      marker.title.textContent = id + ' · ' + (team.enabled ? MODES[team.mode] || team.mode || '' : 'متوقف');
    });
  }

  function render() {
    renderControls();
    if (!state.frame) return;
    const f = state.frame;
    const summary = f.summary;
    renderServices(f);
    renderMap(f);
    renderFleet(f);
    renderTasks(f);
    renderEvents();
    if (state.page==='lab') window.RepairLab.render();
    $('live-metrics').innerHTML =
      metric('المهام المكتملة', summary.tasks_completed + ' / ' + summary.tasks_total) +
      metric('الخدمات المتاحة', summary.services_restored + ' / 3') +
      metric('الطاقة المستخدمة', num(summary.energy_used), 'وحدة') +
      metric('الرسائل المرسلة', num(summary.messages_sent));
    $('simulation-alarm').hidden = !state.thermal?.active;
    if (state.page === 'hardware') renderHardware();
    if (state.page === 'reports') {
      const record = state.reportRevision === state.engineRevision ? state.report : null;
      renderReport(record);
    }
  }

  async function importResults(input) {
    pause();
    const data = typeof input === 'string' ? JSON.parse(input) : input;
    if (object(data) && data.schema === EXPERIMENT_SCHEMA) {
      await startExperiment(data);
      fillForm(state.experiment);
      notify('تم تحميل إعدادات التجربة. اضغط تشغيل لما تكون جاهز.');
      return;
    }
    validateSnapshot(data);
    if (data.dashboard?.schema === RECORDING_SCHEMA) {
      setRecording(data, 'replay', true);
      notify('تم استيراد Replay. استخدم الـTimeline علشان ترجع لأي خطوة.');
    } else {
      let candidate;
      if (state.liveAvailable) {
        try { candidate = await api('prepare-replay', data); } catch { candidate = null; }
      } else {
        try {
          const recorded = await (await request('data/' + data.summary.scenario + '.json')).json();
          const {dashboard, ...core} = recorded;
          if (canonical(core) === canonical(data)) candidate = recorded;
        } catch { candidate = null; }
      }
      if (candidate) {
        setRecording(candidate, 'verified', true);
        notify('تمت مطابقة JSON القديم مع المحرك. كل خطوات الـReplay متاحة.');
      } else {
        setSnapshot(data);
        notify('تم استيراد الحالة النهائية. سجل الخطوات يحتاج Recording مطابق.');
      }
    }
    go('simulation');
  }

  function download(blob, filename) {
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function downloadJSON(data, filename) {
    download(new Blob([JSON.stringify(data, null, 2)], {type: 'application/json'}), filename);
  }

  function formExperiment() {
    if (!$('experiment-form').reportValidity()) throw new Error('راجع إعدادات التجربة الأول.');
    let overrides;
    try { overrides = JSON.parse($('experiment-overrides').value || '{}'); }
    catch { throw new Error('محرّر التعديلات فيه JSON غير صالح.'); }
    if (!object(overrides) || Object.keys(overrides).some(key => !['tasks','stock','events','initial_batteries','charge_priorities','bid_overrides','network_faults'].includes(key))) {
      throw new Error('راجع حقول التعديلات: tasks, stock, events, initial_batteries, charge_priorities, bid_overrides, network_faults.');
    }
    return {schema: EXPERIMENT_SCHEMA, name: $('experiment-name').value,
      scenario: $('experiment-scenario').value, policy: $('policy').value, charging_policy:$('charging-policy').value,
      config: {...state.formConfig, seed: $('seed').valueAsNumber, max_ticks: $('max-ticks').valueAsNumber,
        max_message_delay: $('message-delay').valueAsNumber, duplicate_rate: $('duplicate-rate').valueAsNumber},
      thermal_threshold_c: $('comparison-threshold').valueAsNumber,
      manual_thermal: state.manualThermal, ...overrides};
  }

  function fillForm(experiment) {
    if (!experiment) return;
    $('experiment-name').value = experiment.name;
    $('experiment-scenario').value = experiment.scenario;
    $('policy').value = experiment.policy;
    $('charging-policy').value=experiment.charging_policy||'fifo';
    $('seed').value = experiment.config.seed;
    $('max-ticks').value = experiment.config.max_ticks;
    $('message-delay').value = experiment.config.max_message_delay;
    $('duplicate-rate').value = experiment.config.duplicate_rate;
    $('comparison-threshold').value = experiment.thermal_threshold_c;
    state.formConfig = {...experiment.config};
    state.manualThermal = Boolean(experiment.manual_thermal);
    $('experiment-overrides').value = JSON.stringify(Object.fromEntries(
      ['tasks','stock','events','initial_batteries','charge_priorities','bid_overrides','network_faults'].filter(key => experiment[key] != null).map(key => [key, experiment[key]])), null, 2);
  }

  function showComparison(data) {
    const [utility, first] = data.runs;
    const us = utility.summary;
    const fs = first.summary;
    const rows = [
      ['مهام مكتملة', us.tasks_completed + '/' + us.tasks_total, fs.tasks_completed + '/' + fs.tasks_total],
      ['خدمات متاحة', us.services_restored, fs.services_restored],
      ['مدة التشغيل', us.ticks, fs.ticks],
      ['أول خطوة الكهرباء متاحة', utility.first_available_steps.power, first.first_available_steps.power],
      ['أول خطوة المياه متاحة', utility.first_available_steps.water, first.first_available_steps.water],
      ['أول خطوة الاتصالات متاحة', utility.first_available_steps.telecom, first.first_available_steps.telecom],
      ['Service loss', us.service_loss_area, fs.service_loss_area],
      ['الطاقة المستخدمة', us.energy_used, fs.energy_used],
      ['وقت الاستئناف', us.recovery_time_ticks, fs.recovery_time_ticks],
      ['المخالفات', us.invariant_violations, fs.invariant_violations]
    ];
    $('comparison-results').innerHTML =
      '<div class="table-wrap"><table><thead><tr><th>المقياس</th><th dir="ltr">Utility</th><th dir="ltr">First Eligible</th></tr></thead><tbody>' +
      rows.map(row => '<tr>' + row.map((item, i) => '<td' + (i ? ' class="mono" dir="ltr"' : '') + '>' +
        esc(typeof item === 'string' ? item : num(item)) + '</td>').join('') + '</tr>').join('') +
      '</tbody></table></div><p class="compare-note" dir="auto">' + esc(data.experiment.name) + ' · Seed ' +
      data.experiment.config.seed + ' · نتائج التجربة دي</p>' +
      '<div class="actions-row comparison-actions"><button class="button quiet small" data-comparison="0">اعرض Utility</button>' +
      '<button class="button quiet small" data-comparison="1">اعرض First Eligible</button></div>';
    for (const button of $('comparison-results').querySelectorAll('[data-comparison]')) {
      button.addEventListener('click', () => run(async () => {
        const record = data.runs[Number(button.dataset.comparison)].recording;
        setRecording(record, 'replay', true);
        notify('');
        go('reports');
      }));
    }
  }

  async function loadCurrentRecord() {
    return state.mode === 'live' ? api('export') : state.data;
  }

  function renderReport(record) {
    if (state.mode !== 'live') record = state.data;
    const s = record?.summary || state.frame?.summary;
    if (!s) return;
    const frames = record?.dashboard?.frames;
    $('report-caption').textContent = (state.name || PRESETS[s.scenario][0]) +
      (state.mode === 'recording' ? ' · التقرير من التسجيل الكامل' :
        state.mode === 'snapshot' ? ' · التقرير من لقطة النهاية' : ' · التقرير من حالة التشغيل الحالية');
    $('report-metrics').innerHTML =
      metric('مدة التشغيل', num(s.ticks), 'ticks') + metric('المهام المكتملة', s.tasks_completed + ' / ' + s.tasks_total) +
      metric('Service loss', num(s.service_loss_area), 'demand-ticks') + metric('مدة الاستئناف', num(s.recovery_time_ticks), 'ticks');
    const facts = [
      ['الخدمات المتاحة', s.services_restored + ' / 3'], ['الطاقة المستخدمة', num(s.energy_used)],
      ['الرسائل', num(s.messages_sent)], ['إعادة فتح المهام', num(s.reassignments)],
      ['فحوص التشغيل', num(s.invariant_checks)], ['المخالفات', num(s.invariant_violations)],
      ['سياسة التكليف', (record?.experiment || state.experiment)?.policy === 'first_eligible' ? 'First Eligible' : 'Utility']
    ];
    $('report-details').innerHTML = facts.map(([label, item]) => '<div><dt>' + esc(label) +
      '</dt><dd class="mono" dir="ltr">' + esc(item) + '</dd></div>').join('');
    $('chart-caption').textContent = frames?.length > 1 ? 'ألوان الخدمات تبيّن أوقات الإتاحة عبر خطوات التشغيل.' :
      state.mode === 'snapshot' ? 'الملف فيه لقطة النهاية.' : 'شغّل المحاكاة عشان يتكوّن خط زمني.';
    if (!frames || frames.length < 2) {
      $('outage-chart').replaceChildren();
      return;
    }
    const total = frames.length - 1;
    $('outage-chart').innerHTML = SERVICE_KEYS.map(key => {
      const segments = [];
      for (let i = 0; i < total; i++) {
        const isUp = frames[i].summary.services[key];
        if (segments.length && segments.at(-1).isUp === isUp) segments.at(-1).end++;
        else segments.push({isUp, start: i, end: i + 1});
      }
      const down = segments.reduce((sum, segment) => sum + (segment.isUp ? 0 : segment.end - segment.start), 0);
      const spans = segments.map(segment => '<i class="' + (segment.isUp ? 'up' : 'down') +
        '" title="Steps ' + segment.start + '–' + segment.end + '" style="width:' +
        (100 * (segment.end - segment.start) / total) + '%"></i>').join('');
      return '<div class="outage-row"><span>' + SERVICES[key] + '</span><div class="outage-lane" ' +
        'style="--service-color:' + COLORS[key] + '" role="img" aria-label="' + SERVICES[key] + '، ' +
        down + ' ticks انقطاع">' + spans + '</div><span title="مدة الانقطاع بالـTicks"><bdi class="mono">' + down +
        '</bdi> ticks</span></div>';
    }).join('') + '<div class="chart-legend"><span><i class="dot" style="color:#814c44"></i> متوقفة</span>' +
      '<span><i class="dot" style="color:#7edab0"></i> متاحة</span></div>';
  }

  async function updateReport() {
    if (!state.ready) return;
    const mode = state.mode;
    const data = state.data;
    const response = mode === 'live' ? await request('api/export') : null;
    const revision = response ? Number(response.headers.get('X-REPAIR-Revision')) : null;
    const record = response ? await response.json() : data;
    if (mode === state.mode && (mode === 'live' ? revision === state.engineRevision : data === state.data)) {
      state.report = record;
      state.reportRevision = revision;
      renderReport(record);
    }
  }

  async function reportDownload() {
    requiredLive();
    const response = state.mode === 'live' ? await request('api/report')
      : await request('api/report', {record: state.data, provenance: state.provenance});
    const name = response.headers.get('content-disposition')?.match(/filename="([^"]+)"/)?.[1] || 'REPAIR_Report.docx';
    download(await response.blob(), name);
    notify('تقرير Word جاهز للتنزيل.');
  }

  const readingSource = {esp32: 'حساس SHT31 عبر ESP32', script: 'JSON', virtual: 'قراءة تجريبية'};
  function renderHardware() {
    const hardware = state.hardware;
    const thermal = state.thermal;
    const enabled = Boolean(thermal && state.mode === 'live' && state.frame.tick < state.config.max_ticks);
    $('serial-status').textContent = hardware.error ? 'تعذّر الاتصال · ' + hardware.error :
      !state.liveAvailable ? 'شغّل المحرك المحلي لتوصيل ESP32.' :
      hardware.serial_available === false ? 'وصّل ESP32 بالنسخة اللي بتشتغل على اللابتوب.' :
      hardware.connected ? hardware.ready ? 'ESP32 متصل · بروتوكول REPAIR/1' : 'المنفذ متصل · في انتظار Firmware REPAIR' :
      hardware.port ? 'جارٍ فتح ' + hardware.port + '…' : hardware.installed === false ?
        'ثبّت pyserial عشان تظهر منافذ USB.' : 'اختار منفذ USB ووصل البوردة.';
    $('hardware-temp').textContent = hardware.sample ? num(hardware.sample.temp_c) + ' °C' : '—';
    $('hardware-humidity').textContent = hardware.sample ? num(hardware.sample.humidity_pct) + '%' : '—';
    $('hardware-age').textContent = hardware.sensor_error ? 'الحساس أبلغ عن خطأ' :
      hardware.age_s == null ? '—' : num(hardware.age_s) + ' ثانية' + (hardware.fresh ? '' : ' · قراءة قديمة');
    $('hardware-output').textContent = (hardware.output_mode || (state.mode === 'live' ? 'live' : 'replay')) === 'live'
      ? 'Live' : 'Replay';
    $('connect-button').disabled = !state.liveAvailable || hardware.installed === false || ! $('ports').value || state.busy;
    $('disconnect-button').disabled = !hardware.port || state.busy;
    $('arm-button').disabled = state.busy || (!state.serialArmed && (!enabled || !hardware.fresh));
    $('arm-button').innerHTML = icon('chip') + (state.serialArmed ? 'أوقف تحكم ESP32 بالحرارة' : 'فعّل تحكم ESP32 بالحرارة');
    $('thermal-start').disabled = !state.liveAvailable || state.busy;
    $('send-temperature').disabled = !enabled || state.serialArmed || state.busy;
    $('send-cool').disabled = !enabled || state.serialArmed || state.busy;
    $('thermal-reset').disabled = !enabled || !thermal?.active || !thermal?.cooled || state.busy;
    $('thermal-status').classList.toggle('alarm', Boolean(thermal?.active));
    $('thermal-status').textContent = !thermal ? 'ابدأ تجربة حرارية علشان تفعّل القاعدة.' :
      thermal.active ? 'فصل حراري نشط · إعادة التوصيل عند ⁦' + num(thermal.reset_below_c) + ' °C⁩ أو أقل'
      : 'القاعدة جاهزة · الفصل عند ⁦' + num(thermal.threshold_c) + ' °C⁩';
    const d=thermal?.decision;
    $('thermal-cycle').textContent=d?'وكيل الكهرباء · '+(readingSource[d.source]||d.source)+' · '+(thermal.belief||'—')+' → '+d.decision+' → '+d.action+' · Tick '+d.tick:'لم يُسجَّل قرار حراري في هذه الخطوة.';
    const u=hardware.uno||{},w=state.frame?.warehouse;
    $('uno-status').textContent=u.error?'تعذّر الاتصال · '+u.error:u.connected?(u.ready?'Arduino Uno متصل':'المنفذ مفتوح؛ بانتظار تأكيد سكيتش Uno'):u.port?'جارٍ فتح '+u.port:hardware.serial_available===false?'المنافذ متاحة في التشغيل المحلي فقط':'غير متصل';
    $('uno-confirmed').textContent=u.connected&&u.ack?(u.ack.active?'اللمبة منوّرة':'اللمبة مطفية'):'لم يصل تأكيد من البوردة.';
    $('uno-state').textContent=w?(w.active?'إنذار نشط · '+w.task+' · '+w.reason:'الإنذار غير نشط'):'التسجيل القديم لا يحتوي حالة المخزن.';
    $('uno-connect').disabled=state.busy||!state.liveAvailable||hardware.installed===false||!$('uno-port').value||$('uno-port').value===hardware.port;
    $('uno-disconnect').disabled=state.busy||!u.port;
    $('uno-ack').disabled=state.busy||state.mode!=='live'||!w?.active;
    if($('ports').value&&$('ports').value===u.port)$('connect-button').disabled=true;
    const current = thermal?.latest_temperature;
    $('thermal-reading').textContent = numeric(current)
      ? 'آخر قراءة في التجربة · ⁦' + num(current) + ' °C⁩ · ' + (readingSource[thermal.source] || thermal.source || '')
      : 'آخر قراءة في التجربة · —';
  }

  async function refreshPorts() {
    requiredLive();
    const data = await api('ports');
    const select = $('ports');
    const previous = select.value || state.hardware.port;
    const entries = data.ports.map(port => {
      const option = document.createElement('option');
      option.value = port.device;
      option.textContent = port.device + (port.description ? ' · ' + port.description : '');
      return option;
    });
    const prompt = document.createElement('option');
    prompt.value = '';
    prompt.textContent = data.ports.length ? 'اختار المنفذ' : 'مفيش منافذ USB متاحة';
    select.replaceChildren(prompt, ...entries);
    select.value = data.ports.some(port => port.device === previous) ? previous :
      data.ports.length === 1 ? data.ports[0].device : '';
    const uno=$('uno-port'), prior=uno.value||state.hardware.uno?.port||'';
    uno.replaceChildren(new Option(data.ports.length?'اختار منفذ Uno':'مفيش منافذ USB متاحة',''),...data.ports.map(p=>new Option(p.device+(p.description?' · '+p.description:''),p.device)));
    uno.value=data.ports.some(p=>p.device===prior)?prior:'';
    state.hardware.installed = data.installed;
    if (typeof data.serial_available === 'boolean') state.hardware.serial_available = data.serial_available;
    renderHardware();
  }

  let polling = false;
  async function pollTelemetry() {
    if (!state.liveAvailable || polling || state.busy) return;
    polling = true;
    const currentData = state.data;
    try {
      const live = await api('telemetry');
      state.hardware = {...state.hardware, ...live.hardware};
      if (state.mode === 'live' && state.data === currentData && !state.busy &&
          (live.run_id !== state.runId || live.frame.tick >= state.frame.tick)) {
        state.serialArmed = live.serial_armed;
        state.thermal = live.thermal;
        state.telemetry = live.telemetry;
        const changed = live.revision !== state.engineRevision;
        if (changed) {
          const data = await api('state');
          if (state.data === currentData && !state.busy) setLive(data);
        }
      }
      if (state.page === 'hardware') renderHardware();
      if (state.page === 'reports' && state.mode === 'live' &&
          state.reportRevision !== state.engineRevision) await updateReport();
    } catch {
      if (state.page === 'hardware') $('serial-status').textContent = 'جارٍ إعادة محاولة الاتصال بالمحرك المحلي…';
    } finally {
      polling = false;
    }
  }

  async function startThermal() {
    if (!$('threshold').reportValidity()) throw new Error('راجع قيمة عتبة الحرارة.');
    await startExperiment({schema: EXPERIMENT_SCHEMA, scenario: 'dependency',
      name: 'Thermal interlock demo', thermal_threshold_c: $('threshold').valueAsNumber,
      manual_thermal: true, tasks: []}, false);
    notify('التجربة جاهزة والخدمات متاحة. ابعت قراءة تجريبية أو فعّل قراءة ESP32.');
  }

  async function virtualSample(temp) {
    requiredLive();
    setLive(await api('thermal/sample', {temp_c: temp}));
    notify('');
  }

  async function toggleMap() {
    const panel = $('map-panel');
    if (document.fullscreenElement === panel) {
      await document.exitFullscreen();
    } else if (panel.classList.contains('map-maximized')) {
      panel.classList.remove('map-maximized');
      $('map-controls').hidden = true;
    } else if (document.fullscreenEnabled && panel.requestFullscreen) {
      try { await panel.requestFullscreen(); }
      catch { panel.classList.add('map-maximized'); $('map-controls').hidden = false; }
    } else {
      panel.classList.add('map-maximized');
      $('map-controls').hidden = false;
    }
  }

  async function run(action, propagate = false) {
    if (state.busy) return;
    state.busy = true;
    renderControls();
    if (state.page === 'hardware') renderHardware();
    try { return await action(); }
    catch (error) {
      pause();
      notify(error.message || 'تعذّر الإجراء.', true);
      if (propagate) throw error;
    }
    finally {
      state.busy = false;
      renderControls();
      if (state.page === 'hardware') renderHardware();
    }
  }

  async function jump(n){
    pause();
    if(state.mode==='live'){
      if(state.canStep)setLive(await api('step',{count:n}));
    } else if(state.mode==='recording') chooseFrame(Math.min(state.index+n,state.frames.length-1));
  }
  window.AriaSim={
    snapshot(){return {mode:state.mode,frame:state.frame,events: (state.data?.events||[]).slice(0,state.frame?.event_cursor).slice(-300)};},
    async view(scenario){const r=await api('aria-replay',{scenario});setRecording(r,'replay',false);if(scenario==='recovery') chooseFrame(Math.min(50,state.frames.length-1));go('simulation');}
  };
  window.RepairLab.attach({state,api,run,pause,advance,jump,experiment:startExperiment,replay:setRecording,frame:chooseFrame,
                           download:downloadJSON,formExperiment,notify});

  async function init() {
    for (const element of document.querySelectorAll('[data-icon]')) {
      element.innerHTML = svgIcon(element.dataset.icon);
    }
    $('preset-list').innerHTML = Object.entries(PRESETS).map(([key, [name, description]]) =>
      '<button class="preset" type="button" data-preset="' + key + '"><strong dir="ltr">' + name +
      '</strong><small>' + description + '</small></button>').join('');
    for (const button of document.querySelectorAll('[data-preset]')) {
      button.addEventListener('click', () => run(() => loadPreset(button.dataset.preset)));
    }
    window.addEventListener('hashchange', () => go(location.hash.slice(1)));
    go(location.hash.slice(1));
    try {
      const health = await api('health');
      if (!health.ok) throw new Error('Python unavailable');
      state.liveAvailable = true;
      setLive(await api('state'));
      sendMaquette();
      if (state.page === 'hardware') {
        await refreshPorts();
        void pollTelemetry();
      }
      if (state.page === 'reports') await updateReport();
    } catch {
      state.liveAvailable = false;
      try { setRecording(await (await request('data/recovery.json')).json(), 'preset'); }
      catch (error) { notify('تعذّر فتح المحاكاة · ' + error.message, true); }
    }
    setInterval(pollTelemetry, 800);
    registerTools();
    window.dispatchEvent(new CustomEvent('repair-ready'));
  }

  $('play-button').addEventListener('click', () => run(start));
  $('pause-button').addEventListener('click', pause);
  $('step-button').addEventListener('click', () => run(advance));
  $('reset-button').addEventListener('click', () => run(reset));
  $('scenario').addEventListener('change', () => run(() => loadPreset($('scenario').value)));
  $('return-live').addEventListener('click', () => run(returnLive));
  $('event-filter').addEventListener('change', renderEvents);
  $('timeline').addEventListener('input', () => {
    if (state.mode === 'recording' && !state.busy) { pause(); chooseFrame($('timeline').valueAsNumber); }
  });
  $('import-button').addEventListener('click', () => $('import-file').click());
  $('import-file').addEventListener('change', () => {
    const file = $('import-file').files[0];
    if (!file) return;
    void run(async () => {
      if (file.size > MAX_BYTES) throw new Error('اختار JSON حجمه لحد 24 MB.');
      await importResults(await file.text());
    });
    $('import-file').value = '';
  });
  $('experiment-form').addEventListener('submit', event => {
    event.preventDefault();
    void run(() => startExperiment(formExperiment()));
  });
  $('save-experiment').addEventListener('click', () => run(() => downloadJSON(formExperiment(), 'REPAIR_Experiment.json')));
  $('copy-sample').addEventListener('click', () => run(async () => {
    const sample = await (await request('data/thermal_experiment.json')).json();
    fillForm({policy: 'utility', config: {seed: 7, max_ticks: 240, max_message_delay: 1, duplicate_rate: 0}, ...sample});
    notify('مثال العطل الحراري موجود دلوقتي في المحرّر.');
  }));
  $('compare-button').addEventListener('click', () => run(async () => {
    requiredLive();
    showComparison(await api('compare', formExperiment()));
    notify('');
  }));
  $('export-button').addEventListener('click', () => run(async () =>
    downloadJSON(await loadCurrentRecord(), 'REPAIR_Run_' + tick(state.frame.tick) + '.json')));
  $('report-button').addEventListener('click', () => run(reportDownload));
  $('uno-port').addEventListener('change',renderHardware);
  $('uno-refresh').addEventListener('click',()=>run(refreshPorts));
  $('uno-connect').addEventListener('click',()=>run(async()=>{state.hardware={...state.hardware,...await api('uno/connect',{port:$('uno-port').value})};renderHardware();}));
  $('uno-disconnect').addEventListener('click',()=>run(async()=>{state.hardware={...state.hardware,...await api('uno/disconnect',{})};renderHardware();}));
  $('uno-ack').addEventListener('click',()=>run(async()=>{setLive(await api('uno/ack',{}));}));
  $('refresh-ports').addEventListener('click', () => run(refreshPorts));
  $('ports').addEventListener('change', renderHardware);
  $('connect-button').addEventListener('click', () => run(async () => {
    requiredLive();
    state.hardware = {...state.hardware, ...await api('hardware/connect', {port: $('ports').value})};
    notify('');
  }));
  $('disconnect-button').addEventListener('click', () => run(async () => {
    state.hardware = {...state.hardware, ...await api('hardware/disconnect', {})};
    state.serialArmed = false;
    notify('تم فصل منفذ ESP32.');
  }));
  $('arm-button').addEventListener('click', () => run(async () => {
    setLive(await api('hardware/arm', {enabled: !state.serialArmed}));
    notify('');
  }));
  $('thermal-start').addEventListener('click', () => run(startThermal));
  $('send-temperature').addEventListener('click', () => run(async () => {
    if (!$('virtual-temp').reportValidity()) throw new Error('راجع قيمة الحرارة.');
    await virtualSample($('virtual-temp').valueAsNumber);
  }));
  $('send-cool').addEventListener('click', () => run(() => virtualSample(state.thermal.reset_below_c - 1)));
  $('thermal-reset').addEventListener('click', () => run(async () => {
    setLive(await api('thermal/reset', {}));
    notify('انتهى الفصل الحراري. حالة الخدمات اتحدثت.');
  }));
  $('map-fullscreen').addEventListener('click', () => run(toggleMap));
  $('map-close').addEventListener('click', () => run(toggleMap));
  $('map-play').addEventListener('click', () => run(start));
  $('map-pause').addEventListener('click', pause);
  $('map-step').addEventListener('click', () => run(advance));
  document.addEventListener('fullscreenchange', () => {
    $('map-controls').hidden = document.fullscreenElement !== $('map-panel');
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && $('map-panel').classList.contains('map-maximized')) void run(toggleMap);
  });

  const publicAPI = {
    getStatus: () => ({mode: state.mode, python_connected: state.liveAvailable, running: state.running,
      tick: state.frame?.tick ?? null, outcome: state.outcome, summary: state.frame?.summary ?? null}),
    step: () => run(advance, true), reset: () => run(reset, true), start: () => run(start, true), pause,
    importData: input => run(() => importResults(input), true),
    chooseScenario: scenario => run(() => loadPreset(scenario), true),
    seek(index) { pause(); chooseFrame(index); return publicAPI.getStatus(); }
  };
  globalThis.REPAIRDashboard = publicAPI;

  function registerTools() {
    const context = document.modelContext;
    if (!context?.registerTool) return;
    const actions = ['start', 'pause', 'reset', 'step'];
    const lifecycle = new AbortController();
    window.addEventListener('pagehide', () => lifecycle.abort(), {once: true});
    const tools = [
      {name: 'get_repair_status', title: 'حالة محاكاة REPAIR',
        description: 'Read the displayed REPAIR simulation state and metrics.',
        inputSchema: {type: 'object', properties: {}, additionalProperties: false},
        annotations: {readOnlyHint: true, untrustedContentHint: true},
        execute(input) {
          if (!object(input) || Object.keys(input).length) throw new Error('Expected an empty object');
          return publicAPI.getStatus();
        }},
      {name: 'control_repair_simulation', title: 'التحكم في المحاكاة',
        description: 'Operate the local REPAIR playback controls.',
        inputSchema: {type: 'object', properties: {action: {type: 'string', enum: actions}},
          required: ['action'], additionalProperties: false},
        annotations: {readOnlyHint: false, untrustedContentHint: true},
        async execute(input) {
          if (!object(input) || Object.keys(input).length !== 1 || !actions.includes(input.action)) {
            throw new Error('Invalid action');
          }
          if (state.busy) throw new Error('Simulation is busy');
          await publicAPI[input.action]();
          return publicAPI.getStatus();
        }}
    ];
    for (const tool of tools) {
      try { Promise.resolve(context.registerTool(tool, {signal: lifecycle.signal})).catch(() => {}); }
      catch { /* The browser can provide the dashboard without an agent tool registry. */ }
    }
  }
  void init();
})();

