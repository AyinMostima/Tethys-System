/**
 * Tethys Harmony Studio - application logic.
 *
 * Load order: i18n.js (dictionaries, t()), studio_views.js (canvas renderers and
 * shared constants), then this file (state, API calls, WebAudio audition synth,
 * DOM rendering and interaction).
 *
 * The server stays English-only. Fixed vocabularies it returns (quality flags,
 * transition codes, scale families, mode names) are localised here for display.
 */

const EXPORT_GROUPS = [
  ["ex.gDaw", ["midi", "reaper_csv", "audition_csv", "cues_txt"]],
  ["ex.gScore", ["musicxml", "excel", "markdown", "csv"]],
  ["ex.gAudio", ["stems_zip"]],
  ["ex.gFigure", ["figure_png", "figure_svg", "figure_pdf", "report_html"]],
  ["ex.gData", ["cues_json", "json"]],
];
const GLOSSARY_IDS = ["fb", "dh", "win", "chroma", "q", "chords", "plr", "tonnetz", "forte", "homo", "fid", "basket"];
const AUDIO_EXT_RE = /\.(wav|mp3|flac|ogg|m4a)$/i;
const NOTE_TABLE_LIMIT = 200;
const WINDOW_TABLE_LIMIT = 600;
const LISTEN_MODES = ["original", "overlay", "rebuilt", "duet"];
// Accepted spellings of ?mode= in deep links
const LISTEN_ALIASES = {
  original: "original",
  orig: "original",
  source: "original",
  overlay: "overlay",
  harmony: "overlay",
  harmonic: "overlay",
  chords: "overlay",
  rebuilt: "rebuilt",
  melody: "rebuilt",
  iso: "rebuilt",
  duet: "duet",
};
// Mix of the generated audio used by each generated listening mode
const LISTEN_MIX = { rebuilt: "melody_solo", duet: "duet_with_source" };
const LAST_AUDIO_KEY = "tethys.harmony.audio";
const ADVANCED_KEY = "tethys.harmony.advanced";

const ANALYSIS_DEFAULTS = {
  sliderWinSec: "3.0",
  sliderHopSec: "2.0",
  inputBarsPerWindow: "1",
  inputBeatsPerBar: "4",
  sliderMinWin: "0.5",
  sliderMaxWin: "6",
  sliderSigma: "3",
  sliderProminence: "0.12",
  sliderTranspose: "0",
  aggModeSelect: "frame_robust",
  normModeSelect: "l2",
};

class HarmonyAuditionSynth {
  constructor() {
    this.ctx = null;
    this.timbre = "warm_pad";
    this.syncEnabled = false;
    this.lastPlayedWinId = -1;
    this.masterVolume = 0.75;
    this.prevMidiNotes = null;
  }

  _ensureCtx() {
    if (!this.ctx) {
      const AudioCtx = window.AudioContext || window.webkitAudioContext;
      this.ctx = new AudioCtx();
    }
    if (this.ctx.state === "suspended") {
      this.ctx.resume();
    }
  }

  midiToFreq(midiNote) {
    return 440.0 * Math.pow(2.0, (midiNote - 69.0) / 12.0);
  }

  triggerNote(midiNote, durationSec = 1.2, velocity = 0.7, f4Tension = 0.3, delaySec = 0.0) {
    this._ensureCtx();
    const now = this.ctx.currentTime + delaySec;
    const freq = this.midiToFreq(midiNote);
    const masterGain = this.ctx.createGain();
    masterGain.connect(this.ctx.destination);

    const peakGain = Math.min(0.32, Math.max(0.01, velocity * 0.28 * this.masterVolume));

    if (this.timbre === "warm_pad") {
      const osc1 = this.ctx.createOscillator();
      const osc2 = this.ctx.createOscillator();
      osc1.type = "sawtooth";
      osc2.type = "sawtooth";
      osc1.frequency.setValueAtTime(freq * 0.997, now);
      osc2.frequency.setValueAtTime(freq * 1.003, now);

      const filter = this.ctx.createBiquadFilter();
      filter.type = "lowpass";
      const cutoff = 650.0 + Math.min(1.0, Math.max(0.0, f4Tension)) * 2800.0;
      filter.frequency.setValueAtTime(cutoff, now);
      filter.Q.setValueAtTime(2.2, now);

      masterGain.gain.setValueAtTime(0.0001, now);
      masterGain.gain.linearRampToValueAtTime(peakGain, now + 0.12);
      masterGain.gain.exponentialRampToValueAtTime(0.0001, now + durationSec);

      osc1.connect(filter);
      osc2.connect(filter);
      filter.connect(masterGain);
      osc1.start(now);
      osc2.start(now);
      osc1.stop(now + durationSec + 0.05);
      osc2.stop(now + durationSec + 0.05);
    } else if (this.timbre === "rhodes_ep") {
      const carrier = this.ctx.createOscillator();
      const mod = this.ctx.createOscillator();
      const modGain = this.ctx.createGain();
      carrier.type = "sine";
      mod.type = "sine";
      carrier.frequency.setValueAtTime(freq, now);
      mod.frequency.setValueAtTime(freq * 2.0, now);
      modGain.gain.setValueAtTime(freq * 1.6, now);
      modGain.gain.exponentialRampToValueAtTime(1.0, now + durationSec * 0.8);

      masterGain.gain.setValueAtTime(0.0001, now);
      masterGain.gain.linearRampToValueAtTime(peakGain, now + 0.015);
      masterGain.gain.exponentialRampToValueAtTime(0.0001, now + durationSec);

      mod.connect(modGain);
      modGain.connect(carrier.frequency);
      carrier.connect(masterGain);
      carrier.start(now);
      mod.start(now);
      carrier.stop(now + durationSec + 0.05);
      mod.stop(now + durationSec + 0.05);
    } else if (this.timbre === "string_ensemble") {
      [-0.005, 0.0, 0.005].forEach((det) => {
        const osc = this.ctx.createOscillator();
        osc.type = "sawtooth";
        osc.frequency.setValueAtTime(freq * (1.0 + det), now);
        const flt = this.ctx.createBiquadFilter();
        flt.type = "lowpass";
        flt.frequency.setValueAtTime(1900.0, now);
        osc.connect(flt);
        flt.connect(masterGain);
        osc.start(now);
        osc.stop(now + durationSec + 0.08);
      });
      masterGain.gain.setValueAtTime(0.0001, now);
      masterGain.gain.linearRampToValueAtTime(peakGain * 0.75, now + Math.min(0.28, durationSec * 0.35));
      masterGain.gain.exponentialRampToValueAtTime(0.0001, now + durationSec);
    } else {
      [1.0, 2.0, 3.0].forEach((harm, idx) => {
        const osc = this.ctx.createOscillator();
        const g = this.ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(freq * harm, now);
        g.gain.setValueAtTime(peakGain / (idx * 1.8 + 1.0), now);
        g.gain.exponentialRampToValueAtTime(0.0001, now + durationSec / (idx + 1.0));
        osc.connect(g);
        g.connect(masterGain);
        osc.start(now);
        osc.stop(now + durationSec + 0.05);
      });
    }
  }

  playWindowChord(winObj, durationSec = 1.5, voicingMode = null) {
    if (!winObj) return;
    const pcs = winObj.chord_pcs && winObj.chord_pcs.length ? winObj.chord_pcs : [0, 4, 7];
    const f4 = (winObj.forces_norm && (winObj.forces_norm["4"] || winObj.forces_norm[4])) || winObj.F12_4_norm || 0.3;
    const wArr = winObj.pc_weights_l1 || winObj.pc_weights_norm || [];
    const maxW = Math.max(1e-6, ...wArr);
    const vSel = document.getElementById("voicingModeSelect");
    const vMode = voicingMode || (vSel && vSel.value) || "drop_2_voice_leading";
    const rootPc = pcs[0] % 12;

    const velFor = (pc, baseVel) => {
      const normW = wArr.length >= 12 ? (wArr[pc % 12] || 0) / maxW : 0.7;
      if (vMode === "fourier_weighted") return Math.min(1.0, Math.max(0.32, 0.35 + 0.65 * normW));
      return Math.min(1.0, Math.max(0.4, baseVel));
    };

    let notes = [];
    if (vMode === "open_fifth_cinematic") {
      const thirdPc = pcs[1] !== undefined ? pcs[1] % 12 : (rootPc + 4) % 12;
      const fifthPc = pcs[2] !== undefined ? pcs[2] % 12 : (rootPc + 7) % 12;
      const ninthPc = (rootPc + 2) % 12;
      notes = [
        [36 + rootPc, velFor(rootPc, 0.8)],
        [36 + rootPc + ((fifthPc - rootPc + 12) % 12), velFor(fifthPc, 0.68)],
        [48 + rootPc, velFor(rootPc, 0.7)],
        [60 + thirdPc, velFor(thirdPc, 0.66)],
        [60 + fifthPc + (fifthPc < thirdPc ? 12 : 0), velFor(fifthPc, 0.62)],
        [72 + ninthPc, velFor(ninthPc, 0.52)],
      ];
    } else if (vMode === "drop_2_voice_leading" && this.prevMidiNotes && this.prevMidiNotes.length >= 3) {
      let bass = 48 + rootPc;
      if (bass > 55) bass -= 12;
      const upperPrev = this.prevMidiNotes.filter((n) => n >= 53);
      notes.push([bass, velFor(rootPc, 0.78)]);
      pcs.forEach((pc, idx) => {
        const ref = upperPrev[Math.min(idx, upperPrev.length - 1)] || 64;
        let bestN = 60 + (pc % 12);
        let bestD = 999;
        for (let cand = 53; cand <= 80; cand++) {
          if (cand % 12 === pc % 12 && Math.abs(cand - ref) < bestD) {
            bestD = Math.abs(cand - ref);
            bestN = cand;
          }
        }
        notes.push([bestN, velFor(pc, 0.68)]);
      });
    } else {
      notes.push([48 + rootPc, velFor(rootPc, 0.76)]);
      pcs.forEach((pc, idx) => {
        const note = 60 + (pc % 12) + (pc < rootPc && idx > 0 ? 12 : 0);
        notes.push([note, velFor(pc, 0.68)]);
      });
    }

    this.prevMidiNotes = notes.map((x) => x[0]);
    notes.forEach(([midiNote, vel], idx) => {
      this.triggerNote(midiNote, durationSec, vel, f4, idx * 0.018);
    });
  }

  playScaleArpeggio(winObj) {
    if (!winObj) return;
    const adv = winObj.advisor || {};
    const pcs = adv.recommended_pcs || winObj.church_mode_pcs || [0, 2, 4, 5, 7, 9, 11];
    const f4 = (winObj.forces_norm && (winObj.forces_norm["4"] || winObj.forces_norm[4])) || winObj.F12_4_norm || 0.3;
    pcs.forEach((pc, idx) => {
      const midi = 60 + (pc % 12) + (idx > 0 && pc < pcs[0] ? 12 : 0);
      this.triggerNote(midi, 0.45, 0.72, f4, idx * 0.15);
    });
  }
}

const state = {
  compassFifthsOrder: true,
  view2Streamgraph: false,
  view2AutoScale: true,
  hiddenBalances: new Set(),
  activeAudioId: null,
  fileName: "",
  sampleRate: 0,
  latencyMs: null,
  analysis: null,
  views: null,
  sessions: [],
  conda: null,
  basket: null,
  selectedWindowId: 0,
  hoverWindowId: null,
  loopWindowId: null,
  filteredWindowIds: null,
  brushDrag: null,
  customIntervals: [],
  windowMode: "fixed_sliding",
  variationMode: "iso_balance_exact",
  mixMode: "full_arrangement",
  // Showcase: which source is audible (original | overlay | rebuilt | duet)
  listenMode: "original",
  listenToken: 0,
  showcase: { cases: [], summaries: {}, activeCaseId: null, primed: null },
  showcaseCue: null,
  advancedOpen: false,
  activeComposition: null,
  variationsBatch: [],
  melodyStatus: "idle",
  melodyError: "",
  synth: new HarmonyAuditionSynth(),
  sliderTimer: null,
  analysisInFlight: false,
  analysisQueued: false,
  busyCount: 0,
  seeking: false,
  tableTimer: null,
  resizeTimer: null,
  lastFocus: null,
  initFailed: false,
};

/* =========================================================================
   Small helpers
   ========================================================================= */
const $ = (id) => document.getElementById(id);

function esc(value) {
  return String(value === null || value === undefined ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function clamp(v, lo, hi) {
  return Math.min(hi, Math.max(lo, v));
}

function fx(v, digits) {
  return Number(v || 0).toFixed(digits);
}

function signed(v, digits) {
  const n = Number(v || 0);
  return `${n >= 0 ? "+" : "−"}${Math.abs(n).toFixed(digits)}`;
}

/** Scores may arrive as 0..1 fractions or as 0..100 percentages. */
function asPercent(v) {
  const n = Number(v || 0);
  return n <= 1.0001 ? n * 100 : n;
}

function winTag(winId) {
  return `W${String(Number(winId) + 1).padStart(2, "0")}`;
}

function formatClock(sec) {
  const s = Math.max(0, Number(sec) || 0);
  const m = Math.floor(s / 60);
  return `${String(m).padStart(2, "0")}:${(s - m * 60).toFixed(1).padStart(4, "0")}`;
}

function getWindows() {
  return (state.analysis && state.analysis.windows) || [];
}

function selectedWindow() {
  return getWindows()[state.selectedWindowId] || null;
}

/** The window that owns a moment: the latest-starting window that contains it. */
function windowAtTime(tSec) {
  const wins = getWindows();
  let hit = null;
  for (let i = 0; i < wins.length; i++) {
    if (tSec >= wins[i].start_sec && tSec < wins[i].end_sec) hit = wins[i];
  }
  return hit;
}

function qualityOf(win) {
  return win.reliability_flag || win.quality_gate || "RELIABLE";
}

function plrText(code) {
  if (!code) return "–";
  return I18N.tOr(`plr.${code}`, code);
}

/* =========================================================================
   Feedback: busy bar, toasts, button loading state
   ========================================================================= */
function beginBusy() {
  state.busyCount += 1;
  $("busyBar").classList.add("active");
}

function endBusy() {
  state.busyCount = Math.max(0, state.busyCount - 1);
  if (state.busyCount === 0) $("busyBar").classList.remove("active");
}

function toast(message, kind = "info", ms = 3600) {
  const stack = $("toastStack");
  const el = document.createElement("div");
  el.className = `toast toast-${kind}`;
  el.textContent = message;
  if (kind === "error") el.setAttribute("role", "alert");
  stack.appendChild(el);
  while (stack.children.length > 4) stack.removeChild(stack.firstChild);
  setTimeout(() => {
    el.classList.add("leaving");
    setTimeout(() => el.remove(), 280);
  }, kind === "error" ? Math.max(ms, 6000) : ms);
}

async function withLoading(buttons, fn) {
  const list = (Array.isArray(buttons) ? buttons : [buttons]).filter(Boolean);
  list.forEach((b) => {
    b.classList.add("is-loading");
    b.disabled = true;
  });
  try {
    return await fn();
  } finally {
    list.forEach((b) => {
      b.classList.remove("is-loading");
      b.disabled = false;
    });
  }
}

/** Turn a failed response into one readable sentence (FastAPI sends {"detail": ...}). */
async function readError(res) {
  let text = "";
  try {
    text = await res.text();
  } catch (err) {
    text = "";
  }
  try {
    const body = JSON.parse(text);
    if (typeof body.detail === "string") return body.detail;
    if (Array.isArray(body.detail)) {
      return body.detail.map((d) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join("; ");
    }
  } catch (err) {
    /* not JSON: fall through to the raw text */
  }
  return text ? text.slice(0, 240) : `HTTP ${res.status}`;
}

async function apiFetch(url, options = {}) {
  beginBusy();
  try {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    if (!res.ok) throw new Error(await readError(res));
    return await res.json();
  } finally {
    endBusy();
  }
}

/* =========================================================================
   Startup
   ========================================================================= */
async function initApp() {
  renderStaticChrome();
  bindUIEvents();
  startOverlayLoop();
  observeResizes();
  initScrollSpy();
  renderCompositionUI();
  renderBasket();

  try {
    state.conda = await apiFetch("/api/conda/envs");
    renderCondaSelector();
    const exData = await apiFetch("/api/audio/examples");
    renderExamplesSelector(exData);
    state.sessions = exData.loaded_sessions || [];
    renderTrackPills();

    await loadShowcaseConfig(exData.examples || []);
    renderShowcase();
    const link = readDeepLink();
    const linked = link.caseId ? findCase(link.caseId) : null;
    if (link.caseId && !(linked && linked.available)) toast(t("toast.caseMissing", { id: link.caseId }), "error", 7000);
    const resume = rememberedSession();
    const firstCase = state.showcase.cases.find((c) => c.available);
    const resumeCase = resume ? state.showcase.cases.find((c) => c.available && fileBase(c.file) === resume.file_name) : null;

    if (linked && linked.available) {
      // Deep link from a letter or e-mail: open that case at that moment.
      await openCase(linked.id, { t: link.t, mode: link.mode, play: true, reveal: true });
    } else if (resumeCase && !link.caseId) {
      // Same tab, page reloaded on a showcase case: cue it again.
      await openCase(resumeCase.id, { play: false });
    } else if (resume && !link.caseId) {
      // Same tab, page reloaded: continue with the recording that was open.
      state.activeAudioId = resume.audio_id;
      await triggerWindowReanalysis();
      renderTrackPills();
      await generateMelody(false, true);
    } else if (firstCase) {
      // Plain visit: the first case is cued and waits for a key press.
      await openCase(firstCase.id, { play: false });
    } else if (exData.active_audio_id && state.sessions.some((s) => s.audio_id === exData.active_audio_id)) {
      state.activeAudioId = exData.active_audio_id;
      await triggerWindowReanalysis();
      renderTrackPills();
      await generateMelody(false, true);
    } else if (exData.examples && exData.examples.length > 0) {
      await loadAudioByPath(exData.examples[0].relative_path, true);
    } else {
      setStageEmpty("v1.emptyNone");
    }
    await refreshBasketUI();
    preloadCaseSummaries();
  } catch (err) {
    state.initFailed = true;
    setStageEmpty("v1.emptyNone");
    toast(t("toast.initFail", { msg: err.message }), "error");
  }
}

function setStageEmpty(key) {
  const el = $("stageEmpty");
  if (!key) {
    el.classList.add("hidden");
    return;
  }
  el.setAttribute("data-i18n", key);
  el.textContent = t(key);
  el.classList.remove("hidden");
}

/* =========================================================================
   Static, language-dependent chrome (legends, guides, export tiles, glossary)
   ========================================================================= */
function renderStaticChrome() {
  // F1..F6 legend: each entry toggles its series in View 2
  $("balanceLegend").innerHTML = [1, 2, 3, 4, 5, 6]
    .map((b) => {
      const off = state.hiddenBalances.has(b);
      return `<button type="button" class="legend-dot${off ? " is-off" : ""}" data-balance="${b}" aria-pressed="${off ? "false" : "true"}">
        <span class="legend-swatch" style="background:${BALANCE_COLORS[b]};"></span>${esc(t(`bal.${b}`))}</button>`;
    })
    .join("");

  $("balanceGuide").innerHTML =
    [5, 4, 6, 3, 2, 1]
      .map(
        (b) => `<div class="balance-card" style="--bal-color:${BALANCE_COLORS[b]};">
          <h4>${esc(t(`bal.${b}`))}</h4>
          <p>${esc(t(`balDesc.${b}`))}</p>
          <p class="balance-set">${esc(t(`balSet.${b}`))}</p>
        </div>`
      )
      .join("") + `<p class="balance-guide-note">${esc(t("balGuide.note"))}</p>`;

  $("exportGroups").innerHTML = EXPORT_GROUPS.map(
    ([groupKey, types]) => `<div class="export-group">
      <div class="export-group-title">${esc(t(groupKey))}</div>
      ${types
        .map(
          (tp) => `<button class="export-tile" data-export="${tp}" type="button">
            <strong>${esc(t(`ex.${tp}`))}</strong><span>${esc(t(`ex.${tp}D`))}</span></button>`
        )
        .join("")}
    </div>`
  ).join("");

  $("glossaryGrid").innerHTML = GLOSSARY_IDS.map(
    (id) => `<article class="glossary-card"><h4>${esc(t(`gl.${id}.t`))}</h4><p>${esc(t(`gl.${id}.b`))}</p></article>`
  ).join("");

  updateToggleLabels();
  updateModeDescriptions();
  updateOverlapReadout();
  updateLoopUI();
}

function updateToggleLabels() {
  $("btnToggleView2Style").textContent = t(state.view2Streamgraph ? "v2.styleStream" : "v2.styleLine");
  const scaleBtn = $("btnToggleView2Scale");
  scaleBtn.textContent = t(state.view2AutoScale ? "v2.scaleAuto" : "v2.scaleFull");
  scaleBtn.disabled = state.view2Streamgraph;
  $("btnToggleCompassOrder").textContent = t(state.compassFifthsOrder ? "v4.orderFifths" : "v4.orderChromatic");
}

function updateModeDescriptions() {
  $("windowModeDesc").textContent = t(`wmDesc.${state.windowMode}`);
  $("variationModeDesc").textContent = t(`vmDesc.${state.variationMode}`);
}

function updateOverlapReadout() {
  const win = parseFloat($("sliderWinSec").value);
  const hop = parseFloat($("sliderHopSec").value);
  let text;
  if (hop < win - 1e-6) text = t("fx.overlap", { pct: Math.round((1 - hop / win) * 100) });
  else if (hop > win + 1e-6) text = t("fx.gap", { sec: (hop - win).toFixed(2) });
  else text = t("fx.noOverlap");
  $("valOverlap").textContent = text;
}

function setChipGroup(containerId, attr, value) {
  document.querySelectorAll(`#${containerId} .option-chip`).forEach((chip) => {
    const on = chip.getAttribute(attr) === value;
    chip.classList.toggle("selected", on);
    chip.setAttribute("role", "radio");
    chip.setAttribute("aria-checked", on ? "true" : "false");
  });
}

/* =========================================================================
   Runtime environment selector
   ========================================================================= */
function renderCondaSelector() {
  const data = state.conda;
  if (!data) return;
  const sel = $("condaSelect");
  sel.innerHTML = "";
  (data.environments || []).forEach((env) => {
    const opt = document.createElement("option");
    opt.value = env.python_exe;
    opt.textContent = `${env.name || env.env_name} · ${t(env.is_tethys_ready ? "env.ready" : "env.partial")}`;
    if (env.python_exe === data.selected_conda_exe || env.is_selected) opt.selected = true;
    sel.appendChild(opt);
  });
  const rt = data.active_runtime || {};
  $("envDot").className = `status-dot ${rt.is_tethys_ready ? "ok" : "warn"}`;
  const device = (rt.device_info && (rt.device_info.device_name || rt.device_info.device)) || "CPU";
  $("footerEnvInfo").textContent =
    `${t("env.footer", { name: rt.env_name || rt.name || "python", ver: rt.python_version || "?", device })}\n` +
    t("env.path", { path: rt.python_executable || rt.python_exe || "" });
  $("footerEnvInfo").style.whiteSpace = "pre-line";
}

async function switchCondaEnv(pythonExe) {
  try {
    const res = await apiFetch("/api/conda/switch", {
      method: "POST",
      body: JSON.stringify({ python_exe: pythonExe }),
    });
    const env = res.selected_environment || {};
    state.conda = await apiFetch("/api/conda/envs");
    renderCondaSelector();
    toast(t("toast.envSwitched", { name: env.name || env.env_name || "python" }), "success");
  } catch (err) {
    toast(t("toast.envFail", { msg: err.message }), "error");
    renderCondaSelector();
  }
}

/* =========================================================================
   Audio intake
   ========================================================================= */
function renderExamplesSelector(data) {
  const sel = $("exampleAudioSelect");
  sel.innerHTML = "";
  const examples = data.examples || [];
  if (!examples.length) {
    const opt = document.createElement("option");
    opt.value = "";
    opt.textContent = t("hero.sampleNone");
    sel.appendChild(opt);
  }
  examples.forEach((ex) => {
    const opt = document.createElement("option");
    opt.value = ex.relative_path;
    const size = ex.size_kb >= 1024 ? `${(ex.size_kb / 1024).toFixed(1)} MB` : `${Math.round(ex.size_kb)} KB`;
    opt.textContent = `${ex.file_name} (${size})`;
    sel.appendChild(opt);
  });
  $("btnLoadExample").disabled = !examples.length;
}

function renderTrackPills() {
  const box = $("loadedTracksList");
  box.innerHTML = "";
  if (!state.sessions.length) {
    box.innerHTML = `<span class="muted-caption">${esc(t("hero.loadedNone"))}</span>`;
    return;
  }
  state.sessions.forEach((s) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "option-chip" + (s.audio_id === state.activeAudioId ? " selected" : "");
    btn.textContent = t("hero.trackChip", { name: s.file_name, dur: fx(s.duration_sec, 1), n: s.n_windows });
    btn.onclick = () => switchTrack(s.audio_id);
    box.appendChild(btn);
  });
}

async function refreshSessions() {
  try {
    const exData = await apiFetch("/api/audio/examples");
    state.sessions = exData.loaded_sessions || [];
  } catch (err) {
    /* keep the previous list; the load itself already succeeded */
  }
  renderTrackPills();
  window.dispatchEvent(new CustomEvent("tethys:sessions"));
}

function resetPerTrackState() {
  state.selectedWindowId = 0;
  state.loopWindowId = null;
  state.hoverWindowId = null;
  state.filteredWindowIds = null;
  state.customIntervals = [];
  if (state.windowMode === "custom_intervals") setWindowMode("fixed_sliding", false);
  renderCustomIntervals();
  updateLoopUI();
}

function settingsDifferFromLoadDefaults() {
  return (
    state.windowMode !== "fixed_sliding" ||
    $("aggModeSelect").value !== ANALYSIS_DEFAULTS.aggModeSelect ||
    $("normModeSelect").value !== ANALYSIS_DEFAULTS.normModeSelect ||
    $("sliderTranspose").value !== "0"
  );
}

async function afterNewAudio(data, quiet) {
  pauseListening();
  if (isGenListenMode()) state.listenMode = "original";
  resetPerTrackState();
  rememberCaseSummary(data);
  applySessionPayload(data);
  // The load endpoint only knows the basic slicing settings; apply the rest.
  if (settingsDifferFromLoadDefaults()) await triggerWindowReanalysis();
  await refreshSessions();
  if (!quiet) toast(t("toast.loaded", { name: data.file_name, n: getWindows().length }), "success");
  await generateMelody(false, true);
}

async function loadAudioByPath(filePath, quiet = false) {
  if (!state.views) setStageEmpty("v1.empty");
  try {
    const data = await apiFetch("/api/audio/load", {
      method: "POST",
      body: JSON.stringify({
        file_path: filePath,
        window_mode: "fixed_sliding",
        window_sec: parseFloat($("sliderWinSec").value),
        hop_sec: parseFloat($("sliderHopSec").value),
        include_multi_tuning: $("chkMultiTuning").checked,
      }),
    });
    await afterNewAudio(data, quiet);
  } catch (err) {
    if (!state.views) setStageEmpty("v1.emptyNone");
    toast(t("toast.loadFail", { msg: err.message }), "error");
  }
}

async function uploadAudioFile(file) {
  if (!file) return;
  if (!AUDIO_EXT_RE.test(file.name)) {
    toast(t("toast.badType", { name: file.name }), "error");
    return;
  }
  toast(t("toast.uploading", { name: file.name }));
  const zone = $("dropZone");
  zone.classList.add("drag-over");
  beginBusy();
  try {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch("/api/audio/upload", { method: "POST", body: fd });
    if (!res.ok) throw new Error(await readError(res));
    await afterNewAudio(await res.json(), false);
  } catch (err) {
    toast(t("toast.loadFail", { msg: err.message }), "error");
  } finally {
    endBusy();
    zone.classList.remove("drag-over");
    $("audioUploadInput").value = "";
  }
}

async function switchTrack(audioId) {
  if (audioId === state.activeAudioId) return;
  pauseListening();
  if (isGenListenMode()) state.listenMode = "original";
  state.activeAudioId = audioId;
  resetPerTrackState();
  renderTrackPills();
  await triggerWindowReanalysis();
}

/* =========================================================================
   Window analysis
   ========================================================================= */
function setWindowMode(mode, reanalyze = true) {
  state.windowMode = mode;
  setChipGroup("windowModeChips", "data-window-mode", mode);
  document.querySelectorAll(".mode-params .field[data-modes]").forEach((el) => {
    el.hidden = !el.getAttribute("data-modes").split(" ").includes(mode);
  });
  updateModeDescriptions();
  renderCustomIntervals();
  if (!reanalyze) return;
  // Custom mode needs at least one interval; until then keep the current analysis.
  if (mode === "custom_intervals" && state.customIntervals.length === 0) return;
  triggerWindowReanalysis();
}

function renderCustomIntervals() {
  const box = $("customIntervalsBox");
  if (!state.customIntervals.length) {
    box.innerHTML = `<span class="muted-caption">${esc(t("fx.customEmpty"))}</span>`;
    $("btnClearIntervals").hidden = true;
    return;
  }
  $("btnClearIntervals").hidden = false;
  box.innerHTML = state.customIntervals
    .map(
      ([a, b], idx) => `<span class="chip-removable">${fx(a, 2)} – ${fx(b, 2)} s
        <button type="button" data-remove-interval="${idx}" title="${esc(t("fx.removeInterval"))}" aria-label="${esc(t("fx.removeInterval"))}">
          <svg aria-hidden="true"><use href="#i-close"/></svg></button></span>`
    )
    .join("");
}

function buildAnalysisRequest() {
  const minWin = parseFloat($("sliderMinWin").value);
  const maxWin = Math.max(parseFloat($("sliderMaxWin").value), minWin + 0.1);
  const useCustom = state.windowMode === "custom_intervals" && state.customIntervals.length > 0;
  return {
    audio_id: state.activeAudioId,
    window_mode: state.windowMode === "custom_intervals" && !useCustom ? "fixed_sliding" : state.windowMode,
    window_sec: parseFloat($("sliderWinSec").value),
    hop_sec: parseFloat($("sliderHopSec").value),
    bars_per_window: clamp(parseInt($("inputBarsPerWindow").value || "1", 10) || 1, 1, 16),
    beats_per_bar: clamp(parseInt($("inputBeatsPerBar").value || "4", 10) || 4, 1, 12),
    smoothing_sigma_frames: parseFloat($("sliderSigma").value),
    peak_prominence: parseFloat($("sliderProminence").value),
    min_window_sec: minWin,
    max_window_sec: maxWin,
    semitone_shift: parseInt($("sliderTranspose").value, 10),
    aggregation: $("aggModeSelect").value,
    norm: $("normModeSelect").value,
    include_multi_tuning: $("chkMultiTuning").checked,
    selected_window_id: state.selectedWindowId,
    custom_intervals: useCustom ? state.customIntervals : null,
  };
}

function scheduleReanalysis(delayMs = 40) {
  clearTimeout(state.sliderTimer);
  state.sliderTimer = setTimeout(triggerWindowReanalysis, delayMs);
}

/** One request at a time; changes made while it runs are folded into one follow-up. */
async function triggerWindowReanalysis() {
  if (!state.activeAudioId) return;
  if (state.analysisInFlight) {
    state.analysisQueued = true;
    return;
  }
  state.analysisInFlight = true;
  try {
    const data = await apiFetch("/api/analyze/windows", {
      method: "POST",
      body: JSON.stringify(buildAnalysisRequest()),
    });
    applySessionPayload(data);
  } catch (err) {
    toast(t("toast.analyzeFail", { msg: err.message }), "error");
  } finally {
    state.analysisInFlight = false;
    if (state.analysisQueued) {
      state.analysisQueued = false;
      triggerWindowReanalysis();
    }
  }
}

function applySessionPayload(data) {
  state.activeAudioId = data.audio_id;
  state.fileName = data.file_name || state.fileName;
  state.sampleRate = data.sr || state.sampleRate;
  state.latencyMs = data.compute_latency_ms;
  state.analysis = data.analysis;
  state.views = data.views;
  state.hoverWindowId = null;
  state.filteredWindowIds = null;

  const wins = getWindows();
  if (state.selectedWindowId >= wins.length) state.selectedWindowId = 0;
  if (state.loopWindowId !== null && state.loopWindowId >= wins.length) state.loopWindowId = null;

  $("latencyBadge").textContent = `${fx(data.compute_latency_ms, 0)} ms`;
  setStageEmpty(null);

  const player = $("htmlAudioPlayer");
  const expectedSrc = `/api/audio/stream/${data.audio_id}`;
  if (!player.src.endsWith(expectedSrc)) player.src = expectedSrc;
  const dur = (state.views && state.views.duration_sec) || data.duration_sec || 0;
  $("seekSlider").max = String(dur);
  $("clockDuration").textContent = formatClock(dur);

  renderTrackOverview();
  renderAnalysisSummary();
  renderPhaseLegend();
  renderFilterSummary();
  scheduleWindowTable();
  selectWindow(state.selectedWindowId);
  drawView1WaveformAndChroma();
  updateLoopUI();
  try {
    window.sessionStorage.setItem(LAST_AUDIO_KEY, state.fileName);
  } catch (err) {
    /* storage unavailable: a reload simply starts from the first case */
  }
  syncActiveCase();
  renderShowcase();
  // Other pages of the app (Composer) follow the active recording through this event.
  window.dispatchEvent(new CustomEvent("tethys:analysis"));
}

function renderAnalysisSummary() {
  const wins = getWindows();
  if (!wins.length) {
    $("analysisSummary").textContent = "";
    return;
  }
  const avg = wins.reduce((acc, w) => acc + (w.duration_sec || 0), 0) / wins.length;
  const reliable = wins.filter((w) => qualityOf(w) === "RELIABLE").length;
  $("analysisSummary").textContent = t("fx.summary", {
    n: wins.length,
    len: fx(avg, 2),
    rel: Math.round((reliable / wins.length) * 100),
    ms: fx(state.latencyMs, 0),
  });
}

function renderTrackOverview() {
  const box = $("trackOverview");
  const wins = getWindows();
  const gs = (state.analysis && state.analysis.global_summary) || {};
  if (!wins.length) {
    box.innerHTML = "";
    return;
  }
  const dur = (state.views && state.views.duration_sec) || 0;
  const avgLen = wins.reduce((acc, w) => acc + (w.duration_sec || 0), 0) / wins.length;
  const mean = gs.window_mean_forces_norm || {};
  let domB = 1;
  for (let b = 2; b <= 6; b++) {
    if (Number(mean[b] || mean[String(b)] || 0) > Number(mean[domB] || mean[String(domB)] || 0)) domB = b;
  }
  const meanDH = wins.reduce((acc, w) => acc + Number(w.H_delta_norm || 0), 0) / wins.length;
  const dhKey = meanDH > 0.02 ? "ov.dhCons" : meanDH < -0.02 ? "ov.dhTens" : "ov.dhEven";
  const reliable = wins.filter((w) => qualityOf(w) === "RELIABLE").length;
  const v2 = (state.views && state.views.view2_fourier_evolution) || {};
  const peakBox = (labelKey, winId) => {
    const w = wins[winId];
    if (!w) return "";
    return `<button type="button" class="stat-box" data-goto-win="${w.window_id}">
      <div class="stat-lbl">${esc(t(labelKey))}</div>
      <div class="stat-val">${esc(w.hmm_chord || "–")} <span style="font-size:14px;font-weight:400;">ΔH ${signed(w.H_delta_norm, 2)}</span></div>
      <div class="stat-sub">${esc(t("ov.jump", { w: winTag(w.window_id) }))}</div></button>`;
  };
  const stat = (label, value, sub) =>
    `<div class="stat-box"><div class="stat-lbl">${esc(label)}</div><div class="stat-val">${value}</div><div class="stat-sub">${esc(sub)}</div></div>`;

  box.innerHTML =
    stat(t("ov.duration"), esc(formatClock(dur)), t("ov.sr", { sr: state.sampleRate || "?" })) +
    stat(t("ov.windows"), String(wins.length), t("ov.avgLen", { len: fx(avgLen, 2) })) +
    stat(t("ov.key"), esc(I18N.music(gs.key_name || "–")), t("ov.keyConf", { pct: Math.round(asPercent(gs.key_confidence)) })) +
    stat(
      t("ov.dominant"),
      `<span class="legend-swatch" style="background:${BALANCE_COLORS[domB]};margin-right:6px;"></span>${esc(t(`balShort.${domB}`))}`,
      `F${domB} = ${fx(mean[domB] || mean[String(domB)], 3)}`
    ) +
    stat(t("ov.meanDH"), signed(meanDH, 3), t(dhKey)) +
    stat(t("ov.reliable"), `${Math.round((reliable / wins.length) * 100)}%`, `${reliable} / ${wins.length}`) +
    peakBox("ov.peakCons", v2.peak_consonance_window_id) +
    peakBox("ov.peakTens", v2.peak_tension_window_id);
}

function renderPhaseLegend() {
  const tracks = (state.views && state.views.view6_multi_audio_phase_space && state.views.view6_multi_audio_phase_space.tracks) || [];
  $("phaseLegend").innerHTML = tracks
    .map(
      (trk) => `<span class="legend-dot"><span class="legend-swatch" style="background:${esc(trk.color)};"></span>${esc(trk.file_name)}</span>`
    )
    .join("");
}

function renderTuningLegend() {
  const w = selectedWindow();
  const mt = (w && w.multi_tuning) || {};
  $("tuningLegend").innerHTML = Object.keys(TUNING_COLORS)
    .filter((tk) => mt[tk])
    .map(
      (tk) => `<span class="legend-dot"><span class="legend-swatch sw-dash" style="color:${TUNING_COLORS[tk]};"></span>${esc(t(`tun.${tk}`))}</span>`
    )
    .join("");
}

/* =========================================================================
   Selection, looping and the window inspector
   ========================================================================= */
function selectWindow(winId) {
  const wins = getWindows();
  if (!wins.length) return;
  state.selectedWindowId = clamp(winId, 0, wins.length - 1);
  const w = wins[state.selectedWindowId];
  if (state.views && state.views.view4_radar_and_compass) {
    // View 4 follows the selection without a round trip: reuse the window's own values.
    const td = w.theta_deg || {};
    const forces6d = forcesOf(w);
    const v4 = state.views.view4_radar_and_compass;
    state.views.selected_window_id = state.selectedWindowId;
    v4.selected_window_forces_6d = forces6d;
    v4.pc_weights_norm = w.pc_weights_norm || [];
    v4.multi_tuning = w.multi_tuning || {};
    v4.phasor_vectors = [1, 2, 3, 4, 5, 6].map((b) => ({
      balance_b: b,
      color: BALANCE_COLORS[b],
      magnitude_norm: forces6d[b - 1],
      theta_deg: td[b] !== undefined ? td[b] : td[String(b)] !== undefined ? td[String(b)] : w[`theta_${b}_deg`] || 0,
    }));
  }
  drawView2FourierEvolution();
  drawView3TonalityRibbon();
  drawView4RadarAndCompass();
  drawView5TonnetzLattice();
  drawView6PhaseSpace();
  renderTuningLegend();
  updateInspectorPanel();
  highlightTableRow();
  renderShowcaseReadout();
}

/** User-initiated jump: select, move the playhead, and carry an active loop along. */
function gotoWindow(winId, seek = true) {
  const wins = getWindows();
  if (!wins.length) return;
  const id = clamp(winId, 0, wins.length - 1);
  if (state.loopWindowId !== null) state.loopWindowId = id;
  selectWindow(id);
  updateLoopUI();
  if (seek) {
    $("htmlAudioPlayer").currentTime = wins[id].start_sec + 0.001;
    state.synth.lastPlayedWinId = -1;
  }
}

function setLoop(winId) {
  const wins = getWindows();
  if (winId === null || !wins[winId]) {
    if (state.loopWindowId !== null) toast(t("toast.loopOff"));
    state.loopWindowId = null;
    updateLoopUI();
    return;
  }
  state.loopWindowId = winId;
  selectWindow(winId);
  updateLoopUI();
  const player = $("htmlAudioPlayer");
  player.currentTime = wins[winId].start_sec + 0.001;
  state.synth.lastPlayedWinId = -1;
  player.play().catch(() => {});
  toast(t("toast.loopOn", { w: winTag(winId) }));
}

function toggleLoopOnSelection() {
  if (!getWindows().length) return;
  setLoop(state.loopWindowId === null ? state.selectedWindowId : null);
}

function updateLoopUI() {
  const on = state.loopWindowId !== null;
  $("btnLoopToggle").setAttribute("aria-pressed", on ? "true" : "false");
  const btn = $("btnLoopWindow");
  btn.textContent = t(on ? "in.loopOn" : "in.loop");
  btn.classList.toggle("is-on", on);
}

function updateStickySummary() {
  const el = $("stickyActiveSummary");
  const w = selectedWindow();
  if (!w) {
    el.textContent = t("tr.ready");
    return;
  }
  const comp = state.activeComposition;
  const parts = [state.fileName];
  if (comp && comp.verification) parts.push(t("tr.match", { fid: fx(comp.verification.melody_fidelity_pct, 1) }));
  el.innerHTML = `<strong>${winTag(w.window_id)}</strong> · ${esc(I18N.music(w.key_name))} · ${esc(w.hmm_chord)}
    <small>${esc(parts.filter(Boolean).join(" · "))}</small>`;
}

function updateInspectorPanel() {
  const wins = getWindows();
  const w = selectedWindow();
  if (!w) {
    $("inspectorHeader").textContent = t("in.none");
    $("inspectorSub").textContent = "";
    updateStickySummary();
    return;
  }
  const forces = forcesOf(w);
  const adv = w.advisor || {};
  const pcset = w.pcset_theory || {};
  const vl = w.voice_leading || {};
  const gs = (state.analysis && state.analysis.global_summary) || {};
  const meanMap = gs.window_mean_forces_norm || {};
  const mean = [1, 2, 3, 4, 5, 6].map((b) => Number(meanMap[b] || meanMap[String(b)] || 0));

  $("inspectorHeader").textContent = `${winTag(w.window_id)} · ${I18N.music(w.key_name)} · ${w.hmm_chord}`;
  $("inspectorSub").textContent = t("in.sub", {
    a: fx(w.start_sec, 2),
    b: fx(w.end_sec, 2),
    len: fx(w.duration_sec, 2),
    i: w.window_id + 1,
    n: wins.length,
  });

  // Mini keyboard: energy bars over one octave of keys
  const weights = w.pc_weights_norm || [];
  const wMax = Math.max(1e-6, ...weights);
  const chordSet = new Set((w.chord_pcs || []).map((pc) => pc % 12));
  const scaleSet = new Set((adv.recommended_pcs || []).map((pc) => pc % 12));
  $("miniKeyboard").innerHTML = PITCH_NAMES.map((name, pc) => {
    const h = Math.round(((weights[pc] || 0) / wMax) * 100);
    const cls = ["pc-col", chordSet.has(pc) ? "is-chord" : "", scaleSet.has(pc) ? "in-scale" : ""].join(" ");
    return `<button type="button" class="${cls}" data-pc="${pc}" title="${name} · ${fx(weights[pc], 2)}">
      <span class="pc-bar-wrap"><span class="pc-bar" style="height:${h}%;"></span></span>
      <span class="pc-key${BLACK_KEYS.has(pc) ? " black" : ""}">${name}</span></button>`;
  }).join("");

  // Key candidates
  const tops = (w.top_keys || []).slice(0, 3);
  $("keyCandidates").innerHTML = tops
    .map((k) => {
      const pct = asPercent(k.confidence);
      return `<div class="meter-row"><span class="meter-name" title="${esc(I18N.music(k.key_name))}">${esc(I18N.music(k.key_name))}</span>
        <span class="meter-track"><span class="meter-fill" style="width:${clamp(pct, 0, 100).toFixed(0)}%;"></span></span>
        <span class="meter-num">${pct.toFixed(0)}%</span></div>`;
    })
    .join("");

  // Balance meters with a tick at the track average
  const scaleMax = Math.max(0.2, ...forces, ...mean) * 1.05;
  $("balanceMeters").innerHTML = [5, 4, 6, 3, 2, 1]
    .map((b) => {
      const v = forces[b - 1];
      return `<div class="meter-row"><span class="meter-name" title="${esc(t(`bal.${b}`))}">${esc(t(`bal.${b}`))}</span>
        <span class="meter-track"><span class="meter-fill" style="width:${((v / scaleMax) * 100).toFixed(1)}%;background:${BALANCE_COLORS[b]};"></span>
          <span class="meter-mark" style="left:${((mean[b - 1] / scaleMax) * 100).toFixed(1)}%;" title="${esc(t("in.balMean"))} ${fx(mean[b - 1], 3)}"></span></span>
        <span class="meter-num">${fx(v, 3)}</span></div>`;
    })
    .join("");

  // Facts
  const flag = qualityOf(w);
  const thp = w.THP_score !== null && w.THP_score !== undefined ? fx(w.THP_score, 2) : t("kv.gated");
  const notesHtml = (adv.recommended_notes || []).map((n) => `<span class="note-chip">${esc(n)}</span>`).join("");
  const ext = adv.Suggested_Extensions;
  const extText = Array.isArray(ext) ? ext.join(", ") : ext || "";
  const rows = [
    [
      t("kv.quality"),
      `<span class="q-badge" style="--q-color:${QUALITY_COLORS[flag] || "#64748B"};">${esc(I18N.tOr(`q.${flag}`, flag))}</span> · ${esc(t("kv.thp", { thp, tmi: fx(w.TMI_score, 2) }))}`,
    ],
  ];
  if (w.rejection_reason && flag !== "RELIABLE") rows.push([t("kv.reason"), esc(w.rejection_reason)]);
  rows.push(
    [t("kv.chords"), `${esc(w.hmm_chord)} · ${esc(w.med_chord || w.hmm_chord)}`],
    [t("kv.move"), esc(plrText(w.plr_from_prev))],
    [t("kv.modes"), `${esc(I18N.music(w.church_mode))} · ${esc(I18N.music(w.pentatonic_mode))}`],
    [t("kv.scale"), `${esc(I18N.music(adv.recommended_scale_name || "–"))}<br>${notesHtml}`],
    [t("kv.family"), esc(I18N.tOr(`fam.${adv.recommended_family}`, adv.recommended_family || "–"))]
  );
  if (extText) rows.push([t("kv.ext"), esc(extText)]);
  rows.push(
    [t("kv.hd"), `${signed(w.H_delta_norm, 3)} · ${fx(w.fourier_balance_entropy, 3)}`],
    [
      t("kv.forte"),
      `${esc(pcset.forte_number || "–")} · [${esc((pcset.icv || []).join(""))}]${pcset.forte_description ? `<br><span style="font-weight:400;">${esc(pcset.forte_description)}</span>` : ""}`,
    ],
    [
      t("kv.vl"),
      esc(t("kv.vlVal", { st: vl.l1_semitone_distance || 0, common: (vl.common_tones_notes || []).join(" ") || t("kv.none") })),
    ]
  );
  $("inspectorMetrics").innerHTML = rows
    .map(([k, v]) => `<div class="kv-row"><span class="k">${esc(k)}</span><span class="v">${v}</span></div>`)
    .join("");

  // Orchestration idea (server text in English; localised templates otherwise)
  const advice = I18N.tOr(`adv.${adv.recommended_family}`, adv.orchestration_advice || "", {
    f1: fx(forces[0], 2),
    f2: fx(forces[1], 2),
    f3: fx(forces[2], 2),
    f4: fx(forces[3], 2),
    f5: fx(forces[4], 2),
    f6: fx(forces[5], 2),
    hd: signed(w.H_delta_norm, 2),
    scale: I18N.music(adv.recommended_scale_name || ""),
  });
  $("inspectorAdviceSlot").innerHTML = advice
    ? `<div class="advice-callout"><strong>${esc(t("in.advice"))}</strong><br>${esc(advice)}</div>`
    : "";

  updateStickySummary();
}

/* =========================================================================
   Hover tooltip for the timeline views
   ========================================================================= */
function tipRow(label, valueHtml) {
  return `<div class="ht-row"><span class="ht-muted">${esc(label)}</span><span>${valueHtml}</span></div>`;
}

function buildWindowTip(w, mode) {
  const forces = forcesOf(w);
  const flag = qualityOf(w);
  let html = `<b>${winTag(w.window_id)}</b> <span class="ht-muted">${esc(t("tipw.time", { a: fx(w.start_sec, 2), b: fx(w.end_sec, 2) }))}</span>`;
  html += tipRow(t("tipw.key"), esc(I18N.music(w.key_name)));
  html += tipRow(t("tipw.chord"), esc(w.hmm_chord));
  if (mode === "fourier") {
    [5, 4, 6, 3, 2, 1].forEach((b) => {
      html += tipRow(`F${b} ${t(`balShort.${b}`)}`, `<span style="color:${BALANCE_COLORS[b]};">${fx(forces[b - 1], 3)}</span>`);
    });
    html += tipRow("ΔH", signed(w.H_delta_norm, 3));
  } else if (mode === "ribbon") {
    html += tipRow(t("tipw.local"), esc(w.med_chord || w.hmm_chord));
    html += tipRow(t("tipw.mode"), esc(I18N.music(w.church_mode)));
    html += tipRow(t("tipw.notes"), esc((w.active_pc_notes || []).join(" ") || "–"));
    html += tipRow(t("tipw.move"), esc(plrText(w.plr_from_prev)));
  } else {
    html += tipRow("F5 / F4", `${fx(forces[4], 3)} / ${fx(forces[3], 3)}`);
    html += tipRow("ΔH", signed(w.H_delta_norm, 3));
  }
  html += tipRow(t("tipw.quality"), esc(I18N.tOr(`q.${flag}`, flag)));
  return html;
}

function showHoverTip(html, clientX, clientY) {
  const tip = $("hoverTip");
  tip.innerHTML = html;
  tip.classList.remove("hidden");
  const rect = tip.getBoundingClientRect();
  let x = clientX + 16;
  if (x + rect.width > window.innerWidth - 8) x = clientX - 16 - rect.width;
  let y = clientY + 18;
  if (y + rect.height > window.innerHeight - 76) y = clientY - 14 - rect.height;
  tip.style.left = `${Math.max(8, x)}px`;
  tip.style.top = `${Math.max(8, y)}px`;
}

function hideHoverTip() {
  $("hoverTip").classList.add("hidden");
}

function setHoverWindow(winId) {
  if (state.hoverWindowId === winId) return;
  state.hoverWindowId = winId;
  drawView2FourierEvolution();
  drawView3TonalityRibbon();
}

function timelineHit(canvas, e) {
  if (!state.views) return null;
  const rect = canvas.getBoundingClientRect();
  const x = e.clientX - rect.left;
  if (x < TIME_GUTTER - 2 || x > rect.width - TIME_PAD_R + 2) return null;
  const tSec = xToTime(x, state.views.duration_sec || 1, rect.width);
  return { tSec, win: windowAtTime(tSec) };
}

function bindTimelineCanvas(canvas, mode) {
  canvas.addEventListener("mousemove", (e) => {
    const hit = timelineHit(canvas, e);
    if (!hit || !hit.win) {
      hideHoverTip();
      setHoverWindow(null);
      return;
    }
    setHoverWindow(hit.win.window_id);
    showHoverTip(buildWindowTip(hit.win, mode), e.clientX, e.clientY);
  });
  canvas.addEventListener("mouseleave", () => {
    hideHoverTip();
    setHoverWindow(null);
  });
  canvas.addEventListener("click", (e) => {
    const hit = timelineHit(canvas, e);
    if (hit && hit.win) gotoWindow(hit.win.window_id);
  });
}

function bindWaveformOverlay() {
  const overlay = $("canvasWaveformOverlay");
  const player = $("htmlAudioPlayer");
  const localX = (e) => {
    const rect = overlay.getBoundingClientRect();
    return { x: e.clientX - rect.left, W: rect.width };
  };

  overlay.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || !state.views) return;
    overlay.setPointerCapture(e.pointerId);
    const { x } = localX(e);
    state.brushDrag = { x0: x, x1: x };
    hideHoverTip();
  });

  overlay.addEventListener("pointermove", (e) => {
    if (state.brushDrag) {
      state.brushDrag.x1 = localX(e).x;
      return;
    }
    const hit = timelineHit(overlay, e);
    if (!hit || !hit.win) {
      hideHoverTip();
      setHoverWindow(null);
      return;
    }
    setHoverWindow(hit.win.window_id);
    showHoverTip(buildWindowTip(hit.win, "wave"), e.clientX, e.clientY);
  });

  overlay.addEventListener("pointerleave", () => {
    if (state.brushDrag) return;
    hideHoverTip();
    setHoverWindow(null);
  });

  overlay.addEventListener("pointercancel", () => {
    state.brushDrag = null;
  });

  overlay.addEventListener("pointerup", async (e) => {
    const drag = state.brushDrag;
    state.brushDrag = null;
    if (!drag || !state.views) return;
    const { W } = localX(e);
    const dur = state.views.duration_sec || 1.0;
    if (Math.abs(drag.x1 - drag.x0) < 6) {
      const clickSec = xToTime(drag.x0, dur, W);
      player.currentTime = clickSec;
      state.synth.lastPlayedWinId = -1;
      const hit = windowAtTime(clickSec);
      if (hit) {
        if (state.loopWindowId !== null) state.loopWindowId = hit.window_id;
        selectWindow(hit.window_id);
        updateLoopUI();
      }
      return;
    }
    const sSec = xToTime(Math.min(drag.x0, drag.x1), dur, W);
    const eSec = xToTime(Math.max(drag.x0, drag.x1), dur, W);
    if (eSec - sSec < 0.2) return;
    state.customIntervals.push([parseFloat(sSec.toFixed(3)), parseFloat(eSec.toFixed(3))]);
    state.customIntervals.sort((p, q) => p[0] - q[0]);
    state.selectedWindowId = state.customIntervals.findIndex((iv) => iv[0] === parseFloat(sSec.toFixed(3)));
    state.loopWindowId = null;
    setWindowMode("custom_intervals", false);
    toast(t("toast.intervalAdded", { a: fx(sSec, 2), b: fx(eSec, 2) }), "success");
    await triggerWindowReanalysis();
  });

  overlay.addEventListener("dblclick", (e) => {
    const hit = timelineHit(overlay, e);
    if (!hit || !hit.win) return;
    setLoop(state.loopWindowId === hit.win.window_id ? null : hit.win.window_id);
  });
}

/* =========================================================================
   Melody lab
   ========================================================================= */
function setVariationMode(mode) {
  state.variationMode = mode;
  setChipGroup("variationModeChips", "data-var-mode", mode);
  document.querySelectorAll(".ctx-group[data-var-modes]").forEach((el) => {
    el.hidden = !el.getAttribute("data-var-modes").split(" ").includes(mode);
  });
  updateModeDescriptions();
}

function morphValues() {
  return {
    delta_f5: parseFloat($("sliderMorphF5").value || "0"),
    delta_f4: parseFloat($("sliderMorphF4").value || "0"),
    delta_f6: parseFloat($("sliderMorphF6").value || "0"),
    delta_f3: parseFloat($("sliderMorphF3").value || "0"),
  };
}

function buildComposeRequestBody(seedVal) {
  return {
    source: $("melodySourceSelect").value,
    audio_id: state.activeAudioId,
    variation_mode: state.variationMode,
    seed: Math.max(1, seedVal),
    contour: $("melodyContourSelect").value,
    rhythm_style: $("melodyRhythmSelect").value,
    bpm: parseFloat($("melodyBpmInput").value || "116"),
    transpose_semitones: parseInt($("sliderMelodyShift").value || "0", 10),
    invert_harmony: $("chkInvertHarmony").checked,
    voicing_mode: $("voicingModeSelect").value,
    lead_timbre: $("leadTimbreSelect").value,
    ...morphValues(),
  };
}

function canCompose(quiet) {
  const source = $("melodySourceSelect").value;
  if (source === "active_audio" && !state.activeAudioId) {
    if (!quiet) toast(t("toast.needAudio"), "error");
    return false;
  }
  if (source === "basket" && !(state.basket && state.basket.n_items > 0)) {
    if (!quiet) toast(t("toast.basketEmpty"), "error");
    return false;
  }
  return true;
}

function setMelodyStatus(status, errorText) {
  state.melodyStatus = status;
  state.melodyError = errorText || "";
  renderMelodyStatus();
}

function renderMelodyStatus() {
  const el = $("melodyRollStatus");
  const comp = state.activeComposition;
  if (state.melodyStatus === "generating") el.textContent = t("status.generating");
  else if (state.melodyStatus === "batch") el.textContent = t("status.generatingBatch");
  else if (state.melodyStatus === "failed") el.textContent = `${t("status.failed")} (${state.melodyError})`;
  else if (comp) {
    el.textContent = t("status.ready", {
      n: (comp.lead_melody || []).length,
      dur: fx(comp.total_duration_sec, 1),
      fid: fx((comp.verification || {}).melody_fidelity_pct, 1),
    });
  } else el.textContent = t("status.idle");
}

async function generateMelody(incrementSeed = true, quiet = false) {
  if (!canCompose(quiet)) return;
  const seedInput = $("melodySeedInput");
  let seedVal = parseInt(seedInput.value || "1", 10) || 1;
  if (incrementSeed && state.activeComposition) {
    seedVal = seedVal >= 9999 ? 1 : seedVal + 1;
    seedInput.value = String(seedVal);
  }
  setMelodyStatus("generating");
  await withLoading([$("btnGenerateMelody"), $("btnStickyNewVar")], async () => {
    try {
      const comp = await apiFetch("/api/compose/generate", {
        method: "POST",
        body: JSON.stringify(buildComposeRequestBody(seedVal)),
      });
      state.activeComposition = comp;
      if (!state.variationsBatch.some((v) => v.composition_id === comp.composition_id)) {
        state.variationsBatch = [comp, ...state.variationsBatch].slice(0, 3);
      }
      state.melodyStatus = "ready";
      applyCompositionToUI();
      if (!quiet) toast(t("toast.genDone", { fid: fx((comp.verification || {}).melody_fidelity_pct, 1) }), "success");
    } catch (err) {
      setMelodyStatus("failed", err.message);
      if (!quiet) toast(t("toast.genFail", { msg: err.message }), "error");
    }
  });
}

async function generateVariationBatch() {
  if (!canCompose(false)) return;
  const seedInput = $("melodySeedInput");
  const baseSeed = (parseInt(seedInput.value || "1", 10) || 1) + 1;
  seedInput.value = String(baseSeed);
  setMelodyStatus("batch");
  await withLoading($("btnGenerateBatch"), async () => {
    try {
      const res = await apiFetch("/api/compose/variations", {
        method: "POST",
        body: JSON.stringify({
          source: $("melodySourceSelect").value,
          audio_id: state.activeAudioId,
          n_variations: 3,
          base_seed: baseSeed,
          variation_mode: state.variationMode,
          bpm: parseFloat($("melodyBpmInput").value || "116"),
          ...morphValues(),
        }),
      });
      state.variationsBatch = res.variations || [];
      state.melodyStatus = "ready";
      if (state.variationsBatch.length > 0) {
        state.activeComposition = state.variationsBatch[0];
        applyCompositionToUI();
        toast(t("toast.batchDone", { n: state.variationsBatch.length }), "success");
      } else {
        renderMelodyStatus();
      }
    } catch (err) {
      setMelodyStatus("failed", err.message);
      toast(t("toast.genFail", { msg: err.message }), "error");
    }
  });
}

function genStreamUrl() {
  const comp = state.activeComposition;
  if (!comp) return "";
  const timbre = $("leadTimbreSelect").value || "concert_piano";
  return `/api/compose/audio/${comp.composition_id}?lead_timbre=${encodeURIComponent(timbre)}&mix_mode=${encodeURIComponent(state.mixMode)}&sr=22050`;
}

// Rendered takes are fetched whole and played from memory: the render endpoint
// does not serve byte ranges, and a browser can only seek such a stream once it
// holds all of it. Keyed by stream URL; the oldest entries are released.
const GEN_AUDIO_CACHE = new Map();
const GEN_AUDIO_CACHE_MAX = 6;

async function updateGeneratedAudioStream(autoPlay = false) {
  const url = genStreamUrl();
  if (!url) return false;
  const genPlayer = $("generatedAudioPlayer");
  genPlayer.dataset.stream = url;
  let objectUrl = GEN_AUDIO_CACHE.get(url);
  if (!objectUrl) {
    try {
      const res = await fetch(url);
      if (!res.ok) throw new Error(await readError(res));
      objectUrl = URL.createObjectURL(await res.blob());
    } catch (err) {
      return false;
    }
    GEN_AUDIO_CACHE.set(url, objectUrl);
    while (GEN_AUDIO_CACHE.size > GEN_AUDIO_CACHE_MAX) {
      const oldest = GEN_AUDIO_CACHE.keys().next().value;
      if (genPlayer.dataset.stream === oldest) break;
      URL.revokeObjectURL(GEN_AUDIO_CACHE.get(oldest));
      GEN_AUDIO_CACHE.delete(oldest);
    }
  }
  // A newer request may have replaced this one while it was downloading.
  if (genPlayer.dataset.stream !== url) return false;
  if (genPlayer.src !== objectUrl) genPlayer.src = objectUrl;
  if (autoPlay) genPlayer.play().catch(() => {});
  return true;
}

/** New composition: refresh every panel and point the player at its audio. */
function applyCompositionToUI() {
  // A new take replaces the audio; the A/B switch falls back to the original.
  if (isGenListenMode()) state.listenMode = "original";
  renderCompositionUI();
  updateGeneratedAudioStream(false);
  updateListenUI();
}

function leadInstrumentText(raw) {
  const s = String(raw || "");
  if (s.startsWith("Celesta")) return t("lead.wt");
  if (s.startsWith("Solo Woodwind")) return t("lead.oct");
  if (s.startsWith("Concert Grand Piano")) return t("lead.dia");
  return s;
}

/** Text and canvases only; safe to call on language change without restarting audio. */
function renderCompositionUI() {
  const comp = state.activeComposition;
  renderMelodyStatus();
  renderVariationShelf();
  drawMelodyPianoRoll();
  drawBalanceComparisonChart();
  updateStickySummary();

  const fidEl = $("metricMelodyFidelity");
  if (!comp) {
    fidEl.textContent = "--";
    fidEl.className = "metric-val accent";
    ["metricCosineSim", "metricPitchRange", "metricStepwise"].forEach((id) => ($(id).textContent = "--"));
    $("creativeGuideSummary").textContent = t("cg.empty");
    $("mixingRecipeBox").innerHTML = "";
    $("melodyNotesTableBody").innerHTML = `<tr><td class="cell-empty" colspan="7">${esc(t("nt.empty"))}</td></tr>`;
    $("blueprintTableBody").innerHTML = "";
    $("balanceCompareNote").textContent = t("cmp.noteEmpty");
    return;
  }

  const v = comp.verification || {};
  const g = comp.creative_guide || {};
  const p = comp.parameters || {};
  const fid = Number(v.melody_fidelity_pct || 0);
  fidEl.textContent = `${fid.toFixed(1)}%`;
  fidEl.className = `metric-val ${fid >= 90 ? "good" : fid >= 70 ? "accent" : "fair"}`;
  $("metricCosineSim").textContent = fx(v.melody_cosine_similarity, 3);
  $("metricPitchRange").textContent = g.pitch_range || "--";
  $("metricStepwise").textContent = `${fx(g.stepwise_motion_pct, 0)}%`;

  const modeKey = p.variation_mode || g.variation_mode;
  const contour = p.contour || g.contour;
  const rhythm = p.rhythm_style || g.rhythm_style;
  $("creativeGuideSummary").innerHTML = `<strong>${esc(
    t("cg.head", {
      mode: I18N.tOr(`vm.${modeKey}`, modeKey || ""),
      seed: p.seed !== undefined ? p.seed : g.seed,
      contour: I18N.tOr(`ct.${contour}`, contour || ""),
      rhythm: I18N.tOr(`rh.${rhythm}`, rhythm || ""),
    })
  )}</strong><br>${esc(
    t("cg.note", {
      fid: fid.toFixed(1),
      cos: fx(v.melody_cosine_similarity, 3),
      rmse: fx(v.mean_melody_rmse, 3),
      arr: fx(v.arrangement_fidelity_pct, 1),
    })
  )}<br><strong>${esc(t("cg.lead"))}</strong> ${esc(leadInstrumentText(g.recommended_lead_instrument))}`;

  const prog = (g.chord_progression || []).slice(0, 12).join(" · ");
  $("mixingRecipeBox").innerHTML = [
    ["mix.lead", t("mix.leadV")],
    ["mix.pad", t("mix.padV")],
    ["mix.bass", t("mix.bassV")],
    ["mix.duet", t("mix.duetV")],
    ["mix.prog", prog || "–"],
  ]
    .map(([k, val]) => `<div class="kv-row"><span class="k">${esc(t(k))}</span><span class="v">${esc(val)}</span></div>`)
    .join("");

  const allNotes = comp.lead_melody || [];
  let noteHtml = allNotes
    .slice(0, NOTE_TABLE_LIMIT)
    .map(
      (n, idx) => `<tr data-note="${idx}">
        <td>${idx + 1}</td>
        <td>${fx(n.start_sec, 2)}</td>
        <td><strong>${esc(n.pitch_name)}</strong></td>
        <td>${fx(n.duration_sec, 2)} s</td>
        <td>${esc(n.velocity)}</td>
        <td>${esc(I18N.tOr(`role.${n.role}`, n.role))}</td>
        <td>${esc(I18N.tOr(`phrase.${n.phrase}`, n.phrase))}</td>
      </tr>`
    )
    .join("");
  if (!allNotes.length) noteHtml = `<tr><td class="cell-empty" colspan="7">${esc(t("nt.empty"))}</td></tr>`;
  if (allNotes.length > NOTE_TABLE_LIMIT) {
    noteHtml += `<tr><td class="cell-empty" colspan="7">${esc(t("nt.more", { n: NOTE_TABLE_LIMIT, total: allNotes.length }))}</td></tr>`;
  }
  $("melodyNotesTableBody").innerHTML = noteHtml;

  $("blueprintTableBody").innerHTML = (comp.window_blueprint || [])
    .map(
      (wb) => `<tr>
        <td>${winTag(wb.window_id)}</td>
        <td>${esc(I18N.tOr(`phrase.${wb.phrase}`, wb.phrase))}</td>
        <td><strong>${esc(wb.chord)}</strong></td>
        <td class="cell-wrap">${esc(I18N.music(wb.recommended_scale))} <span style="color:#6e6e73;">${esc((wb.recommended_notes || []).join(" "))}</span></td>
        <td>${signed(wb.H_delta_target, 2)}</td>
      </tr>`
    )
    .join("");

  $("balanceCompareNote").textContent = t("cmp.note", { err: fx(v.mean_h_delta_error, 3) });
}

function renderVariationShelf() {
  const shelf = $("variationShelf");
  if (!state.variationsBatch.length) {
    shelf.innerHTML = `<p class="shelf-empty">${esc(t("ml.shelfEmpty"))}</p>`;
    return;
  }
  shelf.innerHTML = "";
  state.variationsBatch.forEach((comp, idx) => {
    const isSel = state.activeComposition && state.activeComposition.composition_id === comp.composition_id;
    const v = comp.verification || {};
    const p = comp.parameters || {};
    const card = document.createElement("button");
    card.type = "button";
    card.className = "variation-card" + (isSel ? " active" : "");
    card.innerHTML = `<div class="variation-card-head">
        <span>${esc(t("ml.take", { n: idx + 1 }))}</span><span>${fx(v.melody_fidelity_pct, 1)}%</span></div>
      <div class="variation-card-meta">${esc(
        t("ml.takeMeta", {
          seed: p.seed,
          contour: I18N.tOr(`ct.${p.contour}`, p.contour || ""),
          rhythm: I18N.tOr(`rh.${p.rhythm_style}`, p.rhythm_style || ""),
        })
      )}<br>${esc(t("ml.takeStats", { notes: (comp.lead_melody || []).length, cos: fx(v.melody_cosine_similarity, 3) }))}</div>`;
    card.onclick = () => {
      state.activeComposition = comp;
      renderCompositionUI();
      updateGeneratedAudioStream(true);
    };
    shelf.appendChild(card);
  });
}

function downloadComposition(fmt) {
  if (!state.activeComposition) {
    toast(t("toast.needComposition"), "error");
    return;
  }
  const timbre = encodeURIComponent($("leadTimbreSelect").value || "concert_piano");
  const a = document.createElement("a");
  a.href = `/api/compose/export/${state.activeComposition.composition_id}/${fmt}?lead_timbre=${timbre}`;
  a.download = "";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

/* =========================================================================
   Window browser, filter and basket
   ========================================================================= */
function scheduleWindowTable() {
  clearTimeout(state.tableTimer);
  state.tableTimer = setTimeout(renderWindowTable, 120);
}

function renderWindowTable() {
  const wins = getWindows();
  const body = $("windowTableBody");
  if (!wins.length) {
    body.innerHTML = `<tr><td class="cell-empty" colspan="9">${esc(t("wb.empty"))}</td></tr>`;
    return;
  }
  const addLabel = esc(t("wb.add"));
  // An active filter hides the windows that do not match.
  const shown = state.filteredWindowIds ? wins.filter((w) => state.filteredWindowIds.has(w.window_id)) : wins;
  if (!shown.length) {
    body.innerHTML = `<tr><td class="cell-empty" colspan="9">${esc(t("wb.noneMatched"))}</td></tr>`;
    return;
  }
  body.innerHTML = shown
    .slice(0, WINDOW_TABLE_LIMIT)
    .map((w) => {
      const forces = forcesOf(w);
      const flag = qualityOf(w);
      const cls = w.window_id === state.selectedWindowId ? "is-selected" : "";
      return `<tr data-win="${w.window_id}" class="${cls}">
        <td><strong>${winTag(w.window_id)}</strong></td>
        <td>${fx(w.start_sec, 1)}–${fx(w.end_sec, 1)} s</td>
        <td>${esc(I18N.music(w.key_name))}</td>
        <td><strong>${esc(w.hmm_chord)}</strong></td>
        <td>${fx(forces[4], 3)}</td>
        <td>${fx(forces[3], 3)}</td>
        <td style="color:${Number(w.H_delta_norm) >= 0 ? "#1d8a4e" : "#d70015"};">${signed(w.H_delta_norm, 3)}</td>
        <td><span class="q-badge" style="--q-color:${QUALITY_COLORS[flag] || "#64748B"};">${esc(I18N.tOr(`q.${flag}`, flag))}</span></td>
        <td><button type="button" class="row-add" data-add-win="${w.window_id}" title="${addLabel}" aria-label="${addLabel}">+</button></td>
      </tr>`;
    })
    .join("");
}

function highlightTableRow() {
  const body = $("windowTableBody");
  const prev = body.querySelector("tr.is-selected");
  if (prev) prev.classList.remove("is-selected");
  const row = body.querySelector(`tr[data-win="${state.selectedWindowId}"]`);
  if (!row) return;
  row.classList.add("is-selected");
  const container = body.closest(".table-scroll");
  const c = container.getBoundingClientRect();
  const r = row.getBoundingClientRect();
  if (r.top < c.top + 36) container.scrollTop -= c.top + 36 - r.top;
  else if (r.bottom > c.bottom) container.scrollTop += r.bottom - c.bottom;
}

function renderFilterSummary() {
  const n = getWindows().length;
  const el = $("filterResultSummary");
  if (!n) el.textContent = "";
  else if (!state.filteredWindowIds) el.textContent = t("wb.all", { n });
  else if (state.filteredWindowIds.size === 0) el.textContent = t("wb.noneMatched");
  else el.textContent = t("wb.matched", { m: state.filteredWindowIds.size, n });
}

async function applyWindowFilter() {
  if (!state.activeAudioId) {
    toast(t("toast.needAudio"), "error");
    return;
  }
  const minF5 = $("filterMinF5").value;
  const minF4 = $("filterMinF4").value;
  try {
    const res = await withLoading($("btnApplyFilter"), () =>
      apiFetch("/api/windows/filter", {
        method: "POST",
        body: JSON.stringify({
          audio_id: state.activeAudioId,
          min_f5_norm: minF5 ? parseFloat(minF5) : null,
          min_f4_norm: minF4 ? parseFloat(minF4) : null,
          target_tonic: $("filterTonic").value || null,
          reliable_only: $("filterReliableOnly").checked,
        }),
      })
    );
    state.filteredWindowIds = new Set(res.matched_window_ids || []);
    drawView1WaveformAndChroma();
    renderWindowTable();
    renderFilterSummary();
    if (res.matched_window_ids && res.matched_window_ids.length > 0) gotoWindow(res.matched_window_ids[0]);
  } catch (err) {
    toast(t("toast.filterFail", { msg: err.message }), "error");
  }
}

function resetWindowFilter() {
  state.filteredWindowIds = null;
  $("filterMinF5").value = "";
  $("filterMinF4").value = "";
  $("filterTonic").value = "";
  $("filterReliableOnly").checked = false;
  drawView1WaveformAndChroma();
  renderWindowTable();
  renderFilterSummary();
}

async function refreshBasketUI() {
  try {
    state.basket = await apiFetch("/api/basket");
  } catch (err) {
    toast(t("toast.basketFail", { msg: err.message }), "error");
  }
  renderBasket();
}

function renderBasket() {
  const data = state.basket || { n_items: 0, total_duration_sec: 0, mean_voice_leading_l1: 0, items: [] };
  const listEl = $("basketItemsList");
  const empty = !data.items || data.items.length === 0;
  $("basketSummaryText").textContent = empty
    ? ""
    : t("bs.summary", { n: data.n_items, dur: fx(data.total_duration_sec, 1), vl: fx(data.mean_voice_leading_l1, 1) });
  $("btnClearBasket").hidden = empty;
  if (empty) {
    listEl.innerHTML = `<div class="basket-empty">${esc(t("bs.empty"))}</div>`;
    return;
  }
  listEl.innerHTML = data.items
    .map((it) => {
      const shift = it.semitone_shift || 0;
      return `<div class="basket-item">
        <div class="basket-item-top">
          <span><span class="basket-seq">${it.sequence_index + 1}</span>${esc(I18N.music(it.key_name))} · <strong>${esc(it.hmm_chord)}</strong></span>
          <span style="font-weight:400;">${esc(plrText(it.plr_from_prev))}</span>
        </div>
        <div class="basket-item-meta">${esc(t("bs.itemMeta", { file: it.source_file_name, w: winTag(it.window_id) }))}</div>
        <div class="basket-item-controls">
          <span>${esc(t("bs.transpose", { st: shift > 0 ? `+${shift}` : shift }))}</span>
          <input type="range" min="-12" max="12" step="1" value="${shift}" data-item-id="${it.basket_item_id}" aria-label="${esc(t("bs.transpose", { st: shift }))}" />
          <button class="btn-link" data-remove-id="${it.basket_item_id}" type="button">${esc(t("bs.remove"))}</button>
        </div>
      </div>`;
    })
    .join("");
}

async function addWindowToBasket(winId) {
  if (!state.activeAudioId) {
    toast(t("toast.needAudio"), "error");
    return;
  }
  try {
    await apiFetch("/api/basket/add", {
      method: "POST",
      body: JSON.stringify({
        audio_id: state.activeAudioId,
        window_id: winId,
        semitone_shift: parseInt($("sliderTranspose").value, 10),
      }),
    });
    await refreshBasketUI();
    toast(t("toast.basketAdded", { w: winTag(winId) }), "success");
  } catch (err) {
    toast(t("toast.basketFail", { msg: err.message }), "error");
  }
}

async function basketAction(url, body, doneToastKey) {
  try {
    await apiFetch(url, { method: "POST", body: JSON.stringify(body) });
    await refreshBasketUI();
    if (doneToastKey) toast(t(doneToastKey));
  } catch (err) {
    toast(t("toast.basketFail", { msg: err.message }), "error");
  }
}

function playBasketSequence() {
  const items = (state.basket && state.basket.items) || [];
  if (!items.length) {
    toast(t("toast.basketEmpty"), "error");
    return;
  }
  items.forEach((it, idx) => {
    setTimeout(() => state.synth.playWindowChord(it, 1.1), idx * 1150);
  });
}

/* =========================================================================
   Analysis exports
   ========================================================================= */
async function runExport(expType, button) {
  const source = $("exportSourceSelect").value;
  if (source === "active_audio" && !state.activeAudioId) {
    toast(t("toast.needAudio"), "error");
    return;
  }
  if (source === "basket" && !(state.basket && state.basket.n_items > 0)) {
    toast(t("toast.basketEmpty"), "error");
    return;
  }
  toast(t("toast.exporting", { name: t(`ex.${expType}`) }));
  beginBusy();
  await withLoading(button, async () => {
    try {
      const res = await fetch(`/api/export/${expType}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          source,
          audio_id: state.activeAudioId,
          voicing_mode: $("voicingModeSelect").value,
          bpm: parseFloat($("exportBpmInput").value || "120"),
          theme_name: "manuscript_light",
          selected_window_id: state.selectedWindowId,
        }),
      });
      if (!res.ok) throw new Error(await readError(res));
      const blob = await res.blob();
      const disp = res.headers.get("Content-Disposition") || "";
      const match = disp.match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i);
      const filename = match ? decodeURIComponent(match[1]) : `tethys_export_${expType}`;
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 2000);
      toast(t("toast.exportDone", { file: filename }), "success");
    } catch (err) {
      toast(t("toast.exportFail", { msg: err.message }), "error");
    }
  });
  endBusy();
}

/* =========================================================================
   Modals, scroll-spy, resize handling
   ========================================================================= */
function openModal(id) {
  document.querySelectorAll(".modal").forEach((m) => m.classList.add("hidden"));
  state.lastFocus = document.activeElement;
  const modal = $(id);
  modal.classList.remove("hidden");
  const closeBtn = modal.querySelector("[data-close-modal]");
  if (closeBtn) closeBtn.focus();
}

function closeModals() {
  let wasOpen = false;
  document.querySelectorAll(".modal").forEach((m) => {
    if (!m.classList.contains("hidden")) wasOpen = true;
    m.classList.add("hidden");
  });
  if (wasOpen && state.lastFocus && state.lastFocus.focus) state.lastFocus.focus();
  return wasOpen;
}

function toggleModal(id) {
  if ($(id).classList.contains("hidden")) openModal(id);
  else closeModals();
}

function initScrollSpy() {
  const links = Array.from(document.querySelectorAll(".step-nav a[data-step]"));
  const setActive = (id) => {
    links.forEach((a) => {
      const on = a.getAttribute("data-step") === id;
      a.classList.toggle("active", on);
      if (on) a.setAttribute("aria-current", "step");
      else a.removeAttribute("aria-current");
    });
  };
  setActive("section-hero");
  if (!("IntersectionObserver" in window)) return;
  const observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) setActive(entry.target.id);
      });
    },
    { rootMargin: "-40% 0px -55% 0px" }
  );
  links.forEach((a) => {
    const section = $(a.getAttribute("data-step"));
    if (section) observer.observe(section);
  });
}

function redrawAllCanvases() {
  renderAllStaticViews();
  drawMelodyPianoRoll();
  drawBalanceComparisonChart();
}

function observeResizes() {
  const schedule = () => {
    clearTimeout(state.resizeTimer);
    state.resizeTimer = setTimeout(redrawAllCanvases, 90);
  };
  if ("ResizeObserver" in window) {
    const ro = new ResizeObserver(schedule);
    document.querySelectorAll("canvas").forEach((c) => ro.observe(c));
  } else {
    window.addEventListener("resize", schedule);
  }
}

/** Everything that was rendered from JS must be rendered again after a language switch. */
function rerenderForLanguage() {
  renderStaticChrome();
  renderCondaSelector();
  renderTrackPills();
  renderCustomIntervals();
  if (state.views) {
    renderTrackOverview();
    renderAnalysisSummary();
    renderTuningLegend();
    updateInspectorPanel();
    renderWindowTable();
  } else if (!$("exampleAudioSelect").options.length || $("exampleAudioSelect").value === "") {
    const first = $("exampleAudioSelect").options[0];
    if (first && first.value === "") first.textContent = t("hero.sampleNone");
  }
  renderFilterSummary();
  renderCompositionUI();
  renderBasket();
  updateStickySummary();
  renderShowcase();
  setAdvancedOpen(state.advancedOpen, null, true);
  syncDeepLinkUrl();
  redrawAllCanvases();
}

/* =========================================================================
   Animation loop: overlay, playhead, loop wrap, window follow, chord sync
   ========================================================================= */
function startOverlayLoop() {
  const player = $("htmlAudioPlayer");
  const genPlayer = $("generatedAudioPlayer");
  const seek = $("seekSlider");
  const clock = $("clockDisplay");
  let lastClock = "";
  let tick = 0;

  function frame() {
    // In the rebuilt / duet modes the generated audio is the audible source.
    const useGen = isGenListenMode();
    const src = useGen ? genPlayer : player;
    const curT = src.currentTime || 0;
    drawWaveformOverlay(curT);
    drawShowcaseMini(curT);
    if (++tick % 15 === 0) updateDeepLinkPreview();

    if (state.views && state.views.duration_sec > 0) {
      const wins = getWindows();
      if (!state.seeking) seek.value = String(curT);
      const clockText = formatClock(curT);
      if (clockText !== lastClock) {
        clock.textContent = clockText;
        lastClock = clockText;
      }

      if (!src.paused && state.loopWindowId !== null) {
        const lw = wins[state.loopWindowId];
        if (lw && (curT >= lw.end_sec || curT < lw.start_sec - 0.05)) {
          src.currentTime = lw.start_sec + 0.001;
          state.synth.lastPlayedWinId = -1;
        }
      }

      if (!src.paused) {
        const active = state.loopWindowId !== null ? wins[state.loopWindowId] : windowAtTime(curT);
        if (active && active.window_id !== state.synth.lastPlayedWinId) {
          state.synth.lastPlayedWinId = active.window_id;
          if (active.window_id !== state.selectedWindowId) selectWindow(active.window_id);
          if (!useGen && state.synth.syncEnabled) {
            state.synth.playWindowChord(active, Math.min(2.0, active.duration_sec));
          }
        }
      }
    }

    if (!genPlayer.paused && state.activeComposition) drawMelodyPianoRoll();
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}

/* =========================================================================
   Paper listening showcase: cases, three-key A/B verification, deep links
   ========================================================================= */
function isGenListenMode() {
  return state.listenMode === "rebuilt" || state.listenMode === "duet";
}

/** The element that is audible in the current listening mode. */
function listenPlayer() {
  return $(isGenListenMode() ? "generatedAudioPlayer" : "htmlAudioPlayer");
}

function playheadSec() {
  return listenPlayer().currentTime || 0;
}

function pauseListening() {
  $("htmlAudioPlayer").pause();
  $("generatedAudioPlayer").pause();
}

/** "0:14" style clock for notes, cards and toasts. */
function clockShort(sec) {
  const s = Math.max(0, Math.round(Number(sec) || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function fileBase(path) {
  return String(path || "").split(/[\\/]/).pop();
}

function caseKey(str) {
  return String(str || "").toLowerCase().replace(/[^a-z0-9]+/g, "");
}

/** Per-language text of a case field: {"en": "...", "zh": "..."} or a plain string. */
function caseText(val) {
  if (!val) return "";
  if (typeof val === "string") return val;
  return val[I18N.getLang()] || val.en || "";
}

function findCase(idOrFigure) {
  const key = caseKey(idOrFigure);
  if (!key) return null;
  const cases = state.showcase.cases;
  return cases.find((c) => caseKey(c.id) === key) || cases.find((c) => c.figure && caseKey(c.figure) === key) || null;
}

function activeCase() {
  return state.showcase.cases.find((c) => c.id === state.showcase.activeCaseId) || null;
}

/** Seconds from "14", "14.5", "14s" or "1:02.5"; null when absent or malformed. */
function parseTimeParam(raw) {
  if (raw === null || raw === undefined || String(raw).trim() === "") return null;
  const str = String(raw).trim().replace(/s$/i, "");
  let sec;
  if (/^\d+:\d{1,2}(\.\d+)?$/.test(str)) {
    const parts = str.split(":");
    sec = parseInt(parts[0], 10) * 60 + parseFloat(parts[1]);
  } else if (/^\d+(\.\d+)?$/.test(str)) {
    sec = parseFloat(str);
  } else {
    return null;
  }
  return Number.isFinite(sec) && sec >= 0 ? sec : null;
}

/** ?case=<id or figure>&t=<seconds>&mode=<original|overlay|rebuilt|duet> */
function readDeepLink() {
  let q;
  try {
    q = new URLSearchParams(window.location.search);
  } catch (err) {
    return { caseId: "", t: null, mode: null };
  }
  return {
    caseId: (q.get("case") || "").trim(),
    t: parseTimeParam(q.get("t")),
    mode: LISTEN_ALIASES[(q.get("mode") || "").trim().toLowerCase()] || null,
  };
}

function rememberedSession() {
  let name = "";
  try {
    name = window.sessionStorage.getItem(LAST_AUDIO_KEY) || "";
  } catch (err) {
    return null;
  }
  return name ? state.sessions.find((s) => s.file_name === name) || null : null;
}

/** Cases come from /static/showcase.json; without it the bundled samples are used. */
async function loadShowcaseConfig(examples) {
  let raw = [];
  try {
    const res = await fetch("/static/showcase.json", { cache: "no-store" });
    if (res.ok) {
      const cfg = await res.json();
      if (cfg && Array.isArray(cfg.cases)) raw = cfg.cases;
    }
  } catch (err) {
    /* missing or malformed config: fall back to the bundled samples */
  }
  if (!raw.length) {
    raw = examples.slice(0, 4).map((ex) => ({ id: ex.file_name.replace(/\.[^.]+$/, ""), file: ex.file_name, title: ex.file_name }));
  }
  const bundled = new Set(examples.map((ex) => ex.file_name));
  state.showcase.cases = raw
    .filter((c) => c && c.id && c.file)
    .map((c) => ({
      id: String(c.id),
      file: String(c.file),
      figure: String(c.figure || "").trim(),
      title: c.title || fileBase(c.file),
      caption: c.caption || "",
      note: c.note || "",
      t: Number.isFinite(c.t) ? Math.max(0, c.t) : null,
      mode: LISTEN_ALIASES[String(c.mode || "").toLowerCase()] || "original",
      // Bundled samples are known to exist; an absolute path is checked when opened.
      available: bundled.has(fileBase(c.file)) || /^([a-zA-Z]:[\\/]|\/)/.test(String(c.file)),
    }));
}

/**
 * Clip-level numbers shown on a case card, computed from an analysis payload.
 *
 * meanF5, meanF4, meanDH : arithmetic means over the clip's windows of the
 *     normalised Fourier magnitudes F5 and F4 and of delta H = F5 - F4, i.e.
 *     the per-window values plotted in View 2 (dimensionless, 0..1).
 * rise : the largest increase of F5 between two consecutive windows,
 *     max_i (F5[i] - F5[i-1]); its window is the default listening cue.
 * peak : the window with the highest F5, used when F5 never increases.
 * cueSec : playback start in seconds, 2 s before the cue window (lead-in).
 */
function summarizePayload(data) {
  const wins = (data && data.analysis && data.analysis.windows) || [];
  if (!wins.length) return null;
  const gs = data.analysis.global_summary || {};
  const f5 = wins.map((w) => forcesOf(w)[4]);
  const f4 = wins.map((w) => forcesOf(w)[3]);
  const mean = (arr) => arr.reduce((acc, v) => acc + v, 0) / arr.length;
  let riseIdx = -1;
  let rise = 0;
  let peakIdx = 0;
  for (let i = 0; i < f5.length; i++) {
    if (f5[i] > f5[peakIdx]) peakIdx = i;
    if (i > 0 && f5[i] - f5[i - 1] > rise) {
      rise = f5[i] - f5[i - 1];
      riseIdx = i;
    }
  }
  const cueWin = wins[riseIdx > 0 ? riseIdx : peakIdx];
  return {
    meanF5: mean(f5),
    meanF4: mean(f4),
    meanDH: mean(wins.map((w) => Number(w.H_delta_norm || 0))),
    keyName: gs.key_name || "",
    riseIdx,
    riseFrom: riseIdx > 0 ? f5[riseIdx - 1] : null,
    riseTo: riseIdx > 0 ? f5[riseIdx] : null,
    peakF5: f5[peakIdx],
    cueWinId: cueWin.window_id,
    cueStart: cueWin.start_sec,
    cueEnd: cueWin.end_sec,
    cueSec: Math.max(0, cueWin.start_sec - 2),
  };
}

function rememberCaseSummary(data) {
  const key = data && data.file_name;
  if (!key || state.showcase.summaries[key]) return;
  const sum = summarizePayload(data);
  if (sum) state.showcase.summaries[key] = sum;
}

function caseCue(c) {
  if (c.t !== null) return c.t;
  const sum = state.showcase.summaries[fileBase(c.file)];
  return sum ? sum.cueSec : 0;
}

function caseNote(c) {
  const own = caseText(c.note);
  if (own) return own;
  const sum = state.showcase.summaries[fileBase(c.file)];
  if (!sum) return "";
  if (sum.riseIdx > 0) {
    return t("sc.autoNote", { t0: clockShort(sum.cueStart), a: fx(sum.riseFrom, 2), b: fx(sum.riseTo, 2), w: winTag(sum.cueWinId) });
  }
  return t("sc.autoNotePeak", { t0: clockShort(sum.cueStart), b: fx(sum.peakF5, 2), w: winTag(sum.cueWinId) });
}

function caseBadge(c) {
  return c.figure || t("sc.caseN", { n: state.showcase.cases.indexOf(c) + 1 });
}

/** Keep the highlighted case in step with whatever audio is active. */
function syncActiveCase() {
  const sc = state.showcase;
  const cur = activeCase();
  if (cur && fileBase(cur.file) === state.fileName) return;
  const match = sc.cases.find((c) => fileBase(c.file) === state.fileName);
  sc.activeCaseId = match ? match.id : null;
}

function renderShowcaseCases() {
  const sc = state.showcase;
  const meanTip = esc(t("sc.meanTip"));
  const metric = (label, value, color) =>
    `<div class="case-metric" title="${meanTip}"><div class="case-metric-lbl">${color ? `<i style="background:${color};"></i>` : ""}${esc(label)}</div><div class="case-metric-val">${value}</div></div>`;
  $("showcaseCases").innerHTML = sc.cases
    .map((c) => {
      const sum = sc.summaries[fileBase(c.file)];
      const active = c.id === sc.activeCaseId;
      const ok = c.available && !c.failed;
      const metrics =
        metric("F5", sum ? fx(sum.meanF5, 3) : "–", BALANCE_COLORS[5]) +
        metric("F4", sum ? fx(sum.meanF4, 3) : "–", BALANCE_COLORS[4]) +
        metric("ΔH", sum ? signed(sum.meanDH, 3) : "–", "") +
        metric(t("sc.metricKey"), sum ? esc(I18N.music(sum.keyName || "–")) : "–", "");
      const note = !ok ? t("sc.unavailable") : sum || caseText(c.note) ? caseNote(c) : t("sc.loading");
      return `<button type="button" class="case-card${active ? " is-active" : ""}${ok ? "" : " is-unavailable"}" data-case="${esc(c.id)}" aria-pressed="${active ? "true" : "false"}"${ok ? "" : " disabled"}>
        <div class="case-top"><span class="case-badge">${esc(caseBadge(c))}</span>${active ? `<span class="case-state">${esc(t("sc.playing"))}</span>` : ""}</div>
        <div><div class="case-title">${esc(caseText(c.title))}</div><div class="case-caption">${esc(caseText(c.caption))}</div></div>
        <div class="case-metrics">${metrics}</div>
        <p class="case-note">${esc(note)}</p>
        <span class="case-cta"><svg aria-hidden="true"><use href="#i-play"/></svg>${esc(t("sc.listenFrom", { t: clockShort(caseCue(c)) }))}</span>
      </button>`;
    })
    .join("");
}

function renderShowcaseReadout() {
  const box = $("showcaseReadout");
  const w = selectedWindow();
  if (!w) {
    box.innerHTML = "";
    return;
  }
  const f = forcesOf(w);
  const cell = (label, value, color) =>
    `<div class="rd-cell"><div class="rd-lbl">${color ? `<i style="background:${color};"></i>` : ""}${esc(label)}</div><div class="rd-val">${value}</div></div>`;
  box.innerHTML =
    cell(t("sc.rdWindow"), winTag(w.window_id), "") +
    cell(t("sc.rdKey"), esc(I18N.music(w.key_name || "–")), "") +
    cell(t("sc.rdChord"), esc(w.hmm_chord || "–"), "") +
    cell("F5", fx(f[4], 3), BALANCE_COLORS[5]) +
    cell("F4", fx(f[3], 3), BALANCE_COLORS[4]) +
    cell("ΔH", signed(w.H_delta_norm, 3), "");
}

function renderShowcaseNow() {
  const c = activeCase();
  const sum = c ? state.showcase.summaries[fileBase(c.file)] : null;
  state.showcaseCue = null;
  if (!state.views) {
    $("showcaseNowTitle").textContent = "–";
    $("showcaseNowNote").textContent = t("sc.nowNone");
  } else if (c) {
    $("showcaseNowTitle").textContent = `${caseBadge(c)} · ${caseText(c.title)}`;
    $("showcaseNowNote").textContent = caseNote(c);
    if (c.t !== null) state.showcaseCue = { start: c.t, end: c.t + 3 };
    else if (sum) state.showcaseCue = { start: sum.cueStart, end: sum.cueEnd };
  } else {
    $("showcaseNowTitle").textContent = state.fileName;
    $("showcaseNowNote").textContent = t("sc.nowOwn");
  }
  renderShowcaseReadout();
}

function renderShowcase() {
  renderShowcaseCases();
  renderShowcaseNow();
  updateListenUI();
  updateDeepLinkPreview();
}

/** Card metrics for the cases that are not open yet (default slicing, in the background). */
async function preloadCaseSummaries() {
  const sc = state.showcase;
  let loadedAny = false;
  for (let i = 0; i < sc.cases.length; i++) {
    const c = sc.cases[i];
    if (!c.available || c.failed || sc.summaries[fileBase(c.file)]) continue;
    try {
      const res = await fetch("/api/audio/load", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          file_path: c.file,
          window_mode: "fixed_sliding",
          window_sec: parseFloat(ANALYSIS_DEFAULTS.sliderWinSec),
          hop_sec: parseFloat(ANALYSIS_DEFAULTS.sliderHopSec),
          include_multi_tuning: false,
        }),
      });
      if (!res.ok) throw new Error(await readError(res));
      rememberCaseSummary(await res.json());
      loadedAny = true;
    } catch (err) {
      c.failed = true;
    }
    renderShowcaseCases();
  }
  if (loadedAny) await refreshSessions();
  renderShowcaseNow();
}

function whenMediaReady(el, timeoutMs = 20000) {
  return new Promise((resolve) => {
    if (el.readyState >= 1) {
      resolve(true);
      return;
    }
    let timer = null;
    const done = (ok) => {
      el.removeEventListener("loadedmetadata", onOk);
      el.removeEventListener("error", onErr);
      clearTimeout(timer);
      resolve(ok);
    };
    const onOk = () => done(true);
    const onErr = () => done(false);
    el.addEventListener("loadedmetadata", onOk);
    el.addEventListener("error", onErr);
    timer = setTimeout(() => done(false), timeoutMs);
  });
}

/**
 * Seek a media element and confirm it landed. A stream served without byte
 * ranges can only be sought inside what has already been downloaded, so the
 * seek is repeated until it holds (or the wait runs out).
 */
async function seekMedia(el, target, timeoutMs = 15000) {
  const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const started = performance.now();
  for (;;) {
    el.currentTime = target;
    await pause(80);
    if (Math.abs((el.currentTime || 0) - target) < 0.25) return true;
    if (performance.now() - started > timeoutMs) return false;
    await pause(220);
  }
}

/** A composition made from the active recording (the A/B partner of the original). */
async function ensureCompositionForActive() {
  const fits = () => state.activeComposition && state.activeComposition.source_audio_id === state.activeAudioId;
  if (fits()) return true;
  if ($("melodySourceSelect").value !== "active_audio") $("melodySourceSelect").value = "active_audio";
  await generateMelody(false, true);
  return !!fits();
}

/** Browsers refuse to start audio before the first click; then the key is armed instead. */
async function startListening(el, mode, at) {
  try {
    await el.play();
    state.showcase.primed = null;
  } catch (err) {
    if (err && err.name === "NotAllowedError") {
      state.showcase.primed = mode;
      toast(t("toast.primed", { t: clockShort(at), mode: t(`sc.mode.${mode}`) }), undefined, 7000);
    }
  }
}

/**
 * Switch the audible source. The playback position is carried over, so
 * original / overlay / rebuilt / duet can be compared at the same moment.
 */
async function setListenMode(mode, opts = {}) {
  if (!LISTEN_MODES.includes(mode)) mode = "original";
  if (!state.activeAudioId) {
    toast(t("toast.needAudio"), "error");
    return;
  }
  const player = $("htmlAudioPlayer");
  const gen = $("generatedAudioPlayer");
  const token = ++state.listenToken;
  const at = Number.isFinite(opts.at) ? opts.at : playheadSec();
  const play = opts.play !== false;
  pauseListening();
  state.showcase.primed = null;

  if (mode === "rebuilt" || mode === "duet") {
    beginBusy();
    let ok = false;
    try {
      ok = await ensureCompositionForActive();
    } finally {
      endBusy();
    }
    if (token !== state.listenToken) return;
    if (!ok) {
      toast(t("toast.rebuildFail", { msg: state.melodyError || "-" }), "error");
      mode = "original";
    }
  }

  state.listenMode = mode;
  state.synth.syncEnabled = mode === "overlay";
  state.synth.lastPlayedWinId = -1;
  $("btnSyncSynth").setAttribute("aria-pressed", state.synth.syncEnabled ? "true" : "false");
  if (mode === "overlay" && opts.gesture !== false) state.synth._ensureCtx();
  updateListenUI();

  if (isGenListenMode()) {
    state.mixMode = LISTEN_MIX[mode];
    setChipGroup("mixModeChips", "data-mix-mode", state.mixMode);
    const wanted = genStreamUrl();
    const fetched = gen.dataset.stream === wanted && GEN_AUDIO_CACHE.has(wanted) ? true : await updateGeneratedAudioStream(false);
    if (token !== state.listenToken) return;
    const ready = fetched && (await whenMediaReady(gen));
    if (token !== state.listenToken) return;
    if (!ready) {
      toast(t("toast.rebuildFail", { msg: t("err.audioStream") }), "error");
      state.listenMode = "original";
      updateListenUI();
      return;
    }
    const cap = Number.isFinite(gen.duration) ? Math.max(0, gen.duration - 0.05) : at;
    const target = clamp(at, 0, cap);
    await seekMedia(gen, target, 4000);
    if (token !== state.listenToken) return;
    // Keep the silent source aligned, so the views and a switch back agree.
    if (Math.abs((player.currentTime || 0) - target) > 0.05) player.currentTime = target;
    if (play) await startListening(gen, mode, target);
  } else {
    await whenMediaReady(player);
    if (token !== state.listenToken) return;
    if (Math.abs((player.currentTime || 0) - at) > 0.02) player.currentTime = at;
    if (play) await startListening(player, mode, at);
  }
  if (token !== state.listenToken) return;
  updateListenUI();
  syncDeepLinkUrl();
}

/** A listening key: press again to pause, press another one to switch in place. */
function onListenKey(mode) {
  if (mode === state.listenMode && state.activeAudioId) {
    const src = listenPlayer();
    if (src.paused) {
      state.showcase.primed = null;
      if (mode === "overlay") state.synth._ensureCtx();
      src.play().catch(() => {});
    } else {
      src.pause();
    }
    return;
  }
  setListenMode(mode, { play: true });
}

function updateListenUI() {
  const playing = !listenPlayer().paused;
  document.querySelectorAll("#verifyPanel [data-listen]").forEach((btn) => {
    const mode = btn.getAttribute("data-listen");
    const on = mode === state.listenMode;
    const isAb = btn.hasAttribute("data-ab");
    btn.classList.toggle("is-active", on);
    btn.classList.toggle("is-primed", state.showcase.primed === mode && !playing && !(isAb && mode === "original"));
    btn.setAttribute("aria-pressed", on ? "true" : "false");
    const use = btn.querySelector(".key-icon use");
    if (use) use.setAttribute("href", on && playing ? "#i-pause" : "#i-play");
  });
  const comp = state.activeComposition;
  const fits = comp && comp.source_audio_id === state.activeAudioId && comp.verification;
  $("showcaseFidelity").textContent = fits ? t("sc.fidelity", { pct: fx(comp.verification.melody_fidelity_pct, 1) }) : "";
}

/** Move the playhead (both sources follow) and select the window there. */
function seekListening(sec) {
  const player = $("htmlAudioPlayer");
  player.currentTime = Math.max(0, sec);
  state.synth.lastPlayedWinId = -1;
  const hit = windowAtTime(sec);
  if (hit && hit.window_id !== state.selectedWindowId) {
    if (state.loopWindowId !== null) state.loopWindowId = hit.window_id;
    selectWindow(hit.window_id);
    updateLoopUI();
  }
}

/** Open a showcase case: load it if needed, cue it, and start the chosen mode. */
async function openCase(caseId, opts = {}) {
  const c = findCase(caseId);
  if (!c || !c.available || c.failed) return false;
  const sc = state.showcase;
  pauseListening();
  state.listenMode = "original";
  sc.activeCaseId = c.id;
  sc.primed = null;
  renderShowcaseCases();

  const target = fileBase(c.file);
  if (!(state.views && state.fileName === target)) {
    await loadAudioByPath(c.file, true);
    if (state.fileName !== target) {
      // The load failed (its own toast explains why): do not offer the case again.
      c.failed = true;
      syncActiveCase();
      renderShowcase();
      return false;
    }
  }
  sc.activeCaseId = c.id;
  const at = Number.isFinite(opts.t) ? opts.t : caseCue(c);
  const mode = opts.mode || c.mode || "original";
  await whenMediaReady($("htmlAudioPlayer"));
  seekListening(at);
  renderShowcase();
  if (opts.reveal) {
    const rect = $("showcase").getBoundingClientRect();
    window.scrollTo({ top: Math.max(0, rect.top + window.scrollY - 64), behavior: "auto" });
  }
  await setListenMode(mode, { at, play: opts.play !== false, gesture: !opts.reveal });
  if (opts.play === false) {
    // Cued and waiting: point at the key to press.
    sc.primed = state.listenMode;
    updateListenUI();
  }
  syncDeepLinkUrl();
  return true;
}

/** Link to the active case; with withTime it also carries the playhead and mode. */
function buildDeepLink(withTime) {
  const c = activeCase();
  const q = new URLSearchParams();
  if (c) q.set("case", c.id);
  if (c && withTime) q.set("t", (Math.round(playheadSec() * 10) / 10).toFixed(1));
  if (c && (withTime || state.listenMode !== "original")) q.set("mode", state.listenMode);
  if (I18N.getLang() === "zh") q.set("lang", "zh");
  if (document.body.dataset.view === "compose") q.set("view", "compose");
  const qs = q.toString();
  return window.location.origin + window.location.pathname + (qs ? `?${qs}` : "");
}

function updateDeepLinkPreview() {
  const el = $("deepLinkPreview");
  const has = !!activeCase();
  const text = has ? buildDeepLink(true) : "";
  if (el.textContent !== text) el.textContent = text;
  $("btnCopyDeepLink").disabled = !has;
}

/** Keep the address bar shareable (case and mode; the time is added on copy). */
function syncDeepLinkUrl() {
  updateDeepLinkPreview();
  try {
    window.history.replaceState(null, "", buildDeepLink(false) + window.location.hash);
  } catch (err) {
    /* history unavailable (sandboxed frame): the copy button still works */
  }
}

async function copyDeepLink() {
  if (!activeCase()) return;
  const url = buildDeepLink(true);
  try {
    await navigator.clipboard.writeText(url);
    toast(t("toast.linkCopied"), "success");
  } catch (err) {
    // Clipboard API refused (insecure origin or no permission): select the text instead.
    const el = $("deepLinkPreview");
    el.textContent = url;
    const range = document.createRange();
    range.selectNodeContents(el);
    const sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (err2) {
      ok = false;
    }
    if (ok) toast(t("toast.linkCopied"), "success");
    else toast(t("toast.linkManual", { url }), undefined, 9000);
  }
}

/** Fold or unfold the advanced workstation (melody lab, browser, basket, exports). */
function setAdvancedOpen(open, scrollToId, silent) {
  state.advancedOpen = !!open;
  $("advancedBody").hidden = !state.advancedOpen;
  const btn = $("btnToggleAdvanced");
  const label = btn.querySelector("span");
  const key = state.advancedOpen ? "adv2.close" : "adv2.open";
  btn.setAttribute("aria-expanded", state.advancedOpen ? "true" : "false");
  label.setAttribute("data-i18n", key);
  label.textContent = t(key);
  if (silent) return;
  try {
    window.localStorage.setItem(ADVANCED_KEY, state.advancedOpen ? "1" : "0");
  } catch (err) {
    /* storage unavailable: the choice lasts for this visit only */
  }
  if (!state.advancedOpen) return;
  // The canvases inside had no size while folded: draw them now.
  // Layout is already available after un-hiding, so no frame wait is needed
  // (a frame callback may never fire in a background tab).
  redrawAllCanvases();
  renderWindowTable();
  if (scrollToId && $(scrollToId)) $(scrollToId).scrollIntoView({ behavior: "smooth" });
}

/* =========================================================================
   Event wiring
   ========================================================================= */
function togglePlay() {
  const player = $("htmlAudioPlayer");
  if (!state.activeAudioId) {
    toast(t("toast.needAudio"), "error");
    return;
  }
  const src = listenPlayer();
  if (src.paused) {
    state.showcase.primed = null;
    if (state.listenMode === "overlay") state.synth._ensureCtx();
    src.play().catch(() => {});
  } else {
    src.pause();
  }
}

function toggleChordSync() {
  state.synth.syncEnabled = !state.synth.syncEnabled;
  state.synth.lastPlayedWinId = -1;
  $("btnSyncSynth").setAttribute("aria-pressed", state.synth.syncEnabled ? "true" : "false");
  // The transport toggle and listening key 2 are the same switch.
  if (!isGenListenMode()) state.listenMode = state.synth.syncEnabled ? "overlay" : "original";
  updateListenUI();
  syncDeepLinkUrl();
}

function resetAnalysisSettings() {
  Object.keys(ANALYSIS_DEFAULTS).forEach((id) => {
    $(id).value = ANALYSIS_DEFAULTS[id];
  });
  $("chkMultiTuning").checked = false;
  state.customIntervals = [];
  state.selectedWindowId = 0;
  state.loopWindowId = null;
  syncSliderReadouts();
  setWindowMode("fixed_sliding", false);
  toast(t("toast.resetDone"));
  triggerWindowReanalysis();
}

function syncSliderReadouts() {
  $("valWinSec").textContent = fx($("sliderWinSec").value, 2);
  $("valHopSec").textContent = fx($("sliderHopSec").value, 2);
  $("valMinWin").textContent = fx($("sliderMinWin").value, 2);
  $("valMaxWin").textContent = fx($("sliderMaxWin").value, 2);
  $("valSigma").textContent = fx($("sliderSigma").value, 1);
  $("valProminence").textContent = fx($("sliderProminence").value, 2);
  const tr = parseInt($("sliderTranspose").value, 10);
  $("valTranspose").textContent = tr > 0 ? `+${tr}` : String(tr);
  const ms = parseInt($("sliderMelodyShift").value, 10);
  $("valMelodyShift").textContent = ms > 0 ? `+${ms}` : String(ms);
  ["F5", "F4", "F6", "F3"].forEach((k) => {
    $(`valMorph${k}`).textContent = signed($(`sliderMorph${k}`).value, 2).replace("−", "-");
  });
  $("valAudioVol").textContent = $("sliderAudioVol").value;
  $("valSynthVol").textContent = $("sliderSynthVol").value;
  updateOverlapReadout();
}

function bindUIEvents() {
  const player = $("htmlAudioPlayer");
  const genPlayer = $("generatedAudioPlayer");

  // ----- Help bubbles: keep them inside the viewport -----
  const placeTip = (ev) => {
    const tip = ev.target && ev.target.closest ? ev.target.closest(".tip") : null;
    if (!tip) return;
    const r = tip.getBoundingClientRect();
    const half = 140;
    const mid = r.left + r.width / 2;
    if (mid + half > window.innerWidth - 8) tip.setAttribute("data-edge", "right");
    else if (mid - half < 8) tip.setAttribute("data-edge", "left");
    else tip.removeAttribute("data-edge");
    if (r.top < 150) tip.setAttribute("data-flip", "down");
    else tip.removeAttribute("data-flip");
  };
  document.addEventListener("mouseover", placeTip);
  document.addEventListener("focusin", placeTip);

  // ----- Listening showcase -----
  $("showcaseCases").addEventListener("click", (e) => {
    const card = e.target.closest("[data-case]");
    if (card && !card.disabled) openCase(card.getAttribute("data-case"), { play: true });
  });
  document.querySelectorAll("#verifyPanel [data-listen]").forEach((btn) => {
    btn.onclick = () => onListenKey(btn.getAttribute("data-listen"));
  });
  $("btnCopyDeepLink").onclick = copyDeepLink;
  $("canvasShowcaseMini").addEventListener("click", (e) => {
    if (!state.views) return;
    const rect = e.currentTarget.getBoundingClientRect();
    seekListening(xToTime(e.clientX - rect.left, state.views.duration_sec || 1, rect.width));
  });
  $("btnToggleAdvanced").onclick = () => setAdvancedOpen(!state.advancedOpen, "section-melody");
  const openForHash = () => {
    const id = (window.location.hash || "").slice(1);
    if (id === "section-melody" || id === "section-basket") setAdvancedOpen(true, id);
  };
  window.addEventListener("hashchange", openForHash);
  let advStored = false;
  try {
    advStored = window.localStorage.getItem(ADVANCED_KEY) === "1";
  } catch (err) {
    /* storage unavailable: the workstation simply starts folded */
  }
  setAdvancedOpen(advStored, null, true);
  openForHash();

  // ----- Language, help, modals -----
  document.querySelectorAll(".lang-switch [data-lang]").forEach((btn) => {
    btn.onclick = () => I18N.setLang(btn.getAttribute("data-lang"));
  });
  window.addEventListener("tethys:langchange", rerenderForLanguage);
  $("btnHelp").onclick = () => toggleModal("helpModal");
  $("btnFooterHelp").onclick = () => openModal("helpModal");
  $("btnOpenExport").onclick = () => toggleModal("exportModal");
  document.querySelectorAll(".modal").forEach((modal) => {
    modal.addEventListener("mousedown", (e) => {
      if (e.target === modal) closeModals();
    });
  });
  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.onclick = closeModals;
  });

  // ----- Audio intake -----
  const uploadInput = $("audioUploadInput");
  const dropZone = $("dropZone");
  dropZone.onclick = (e) => {
    if (e.target !== uploadInput) uploadInput.click();
  };
  dropZone.onkeydown = (e) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      uploadInput.click();
    }
  };
  uploadInput.onchange = (e) => uploadAudioFile(e.target.files[0]);

  let dragDepth = 0;
  const hasFiles = (e) => e.dataTransfer && Array.from(e.dataTransfer.types || []).includes("Files");
  window.addEventListener("dragenter", (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    dragDepth += 1;
    $("dropOverlay").classList.remove("hidden");
  });
  window.addEventListener("dragover", (e) => {
    if (hasFiles(e)) e.preventDefault();
  });
  window.addEventListener("dragleave", (e) => {
    if (!hasFiles(e)) return;
    dragDepth = Math.max(0, dragDepth - 1);
    if (dragDepth === 0) $("dropOverlay").classList.add("hidden");
  });
  window.addEventListener("drop", (e) => {
    if (!hasFiles(e)) return;
    e.preventDefault();
    dragDepth = 0;
    $("dropOverlay").classList.add("hidden");
    uploadAudioFile(e.dataTransfer.files[0]);
  });

  $("btnLoadExample").onclick = () => {
    const val = $("exampleAudioSelect").value;
    if (val) withLoading($("btnLoadExample"), () => loadAudioByPath(val));
  };
  const loadFromPath = () => {
    const val = $("localFilePathInput").value.trim().replace(/^"(.*)"$/, "$1");
    if (!val) {
      toast(t("toast.needPath"), "error");
      $("localFilePathInput").focus();
      return;
    }
    withLoading($("btnLoadPath"), () => loadAudioByPath(val));
  };
  $("btnLoadPath").onclick = loadFromPath;
  $("localFilePathInput").onkeydown = (e) => {
    if (e.key === "Enter") loadFromPath();
  };
  $("condaSelect").onchange = (e) => switchCondaEnv(e.target.value);
  $("trackOverview").addEventListener("click", (e) => {
    const box = e.target.closest("[data-goto-win]");
    if (box) gotoWindow(parseInt(box.getAttribute("data-goto-win"), 10));
  });

  // ----- Analysis controls -----
  document.querySelectorAll("#windowModeChips .option-chip").forEach((chip) => {
    chip.onclick = () => {
      if (chip.getAttribute("data-window-mode") !== state.windowMode) {
        state.selectedWindowId = 0;
        state.loopWindowId = null;
      }
      setWindowMode(chip.getAttribute("data-window-mode"));
    };
  });
  ["sliderWinSec", "sliderHopSec", "sliderMinWin", "sliderMaxWin", "sliderSigma", "sliderProminence", "sliderTranspose"].forEach((id) => {
    $(id).oninput = () => {
      syncSliderReadouts();
      scheduleReanalysis();
    };
  });
  ["inputBarsPerWindow", "inputBeatsPerBar", "aggModeSelect", "normModeSelect", "chkMultiTuning"].forEach((id) => {
    $(id).onchange = () => triggerWindowReanalysis();
  });
  $("btnResetAnalysis").onclick = resetAnalysisSettings;
  $("btnClearIntervals").onclick = () => {
    state.customIntervals = [];
    state.selectedWindowId = 0;
    state.loopWindowId = null;
    setWindowMode("fixed_sliding", false);
    toast(t("toast.intervalsCleared"));
    triggerWindowReanalysis();
  };
  $("customIntervalsBox").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-remove-interval]");
    if (!btn) return;
    state.customIntervals.splice(parseInt(btn.getAttribute("data-remove-interval"), 10), 1);
    state.selectedWindowId = 0;
    state.loopWindowId = null;
    if (state.customIntervals.length === 0) setWindowMode("fixed_sliding", false);
    else renderCustomIntervals();
    triggerWindowReanalysis();
  });

  // ----- View toggles -----
  $("balanceLegend").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-balance]");
    if (!btn) return;
    const b = parseInt(btn.getAttribute("data-balance"), 10);
    if (state.hiddenBalances.has(b)) state.hiddenBalances.delete(b);
    else if (state.hiddenBalances.size < 5) state.hiddenBalances.add(b);
    const off = state.hiddenBalances.has(b);
    btn.classList.toggle("is-off", off);
    btn.setAttribute("aria-pressed", off ? "false" : "true");
    drawView2FourierEvolution();
  });
  $("btnToggleView2Style").onclick = () => {
    state.view2Streamgraph = !state.view2Streamgraph;
    updateToggleLabels();
    drawView2FourierEvolution();
  };
  $("btnToggleView2Scale").onclick = () => {
    state.view2AutoScale = !state.view2AutoScale;
    updateToggleLabels();
    drawView2FourierEvolution();
  };
  $("btnToggleCompassOrder").onclick = () => {
    state.compassFifthsOrder = !state.compassFifthsOrder;
    updateToggleLabels();
    drawView4RadarAndCompass();
  };

  bindWaveformOverlay();
  bindTimelineCanvas($("canvasFourierBase"), "fourier");
  bindTimelineCanvas($("canvasRibbonBase"), "ribbon");

  // ----- Melody lab -----
  document.querySelectorAll("#variationModeChips .option-chip").forEach((chip) => {
    chip.onclick = () => setVariationMode(chip.getAttribute("data-var-mode"));
  });
  document.querySelectorAll("#mixModeChips .option-chip").forEach((chip) => {
    chip.onclick = () => {
      state.mixMode = chip.getAttribute("data-mix-mode");
      setChipGroup("mixModeChips", "data-mix-mode", state.mixMode);
      const wasPlaying = !genPlayer.paused;
      updateGeneratedAudioStream(wasPlaying);
    };
  });
  $("leadTimbreSelect").onchange = () => updateGeneratedAudioStream(!genPlayer.paused);
  ["sliderMelodyShift", "sliderMorphF5", "sliderMorphF4", "sliderMorphF6", "sliderMorphF3"].forEach((id) => {
    $(id).oninput = syncSliderReadouts;
  });
  $("btnResetMorph").onclick = () => {
    ["F5", "F4", "F6", "F3"].forEach((k) => ($(`sliderMorph${k}`).value = "0"));
    syncSliderReadouts();
  };
  $("btnRandomSeed").onclick = () => {
    $("melodySeedInput").value = String(1 + Math.floor(Math.random() * 9999));
  };
  $("btnGenerateMelody").onclick = () => generateMelody(true);
  $("btnStickyNewVar").onclick = () => generateMelody(true);
  $("btnGenerateBatch").onclick = generateVariationBatch;
  $("btnComposeFromBasket").onclick = () => {
    if (!(state.basket && state.basket.n_items > 0)) {
      toast(t("toast.basketEmpty"), "error");
      return;
    }
    $("melodySourceSelect").value = "basket";
    $("section-melody").scrollIntoView({ behavior: "smooth" });
    generateMelody(true);
  };

  const wavFormat = () =>
    ({ full_arrangement: "wav_full", melody_solo: "wav_melody", backing_only: "wav_backing", duet_with_source: "wav_duet" })[state.mixMode] || "wav_full";
  $("btnDownloadCompWav").onclick = () => downloadComposition(wavFormat());
  $("btnDownloadCompMidi").onclick = () => downloadComposition("midi");
  $("btnDownloadCompXml").onclick = () => downloadComposition("musicxml");
  $("btnDownloadCompJson").onclick = () => downloadComposition("json");
  $("btnModalCompWav").onclick = () => downloadComposition("wav_full");
  $("btnModalCompMidi").onclick = () => downloadComposition("midi");

  $("canvasMelodyRoll").addEventListener("click", (e) => {
    const comp = state.activeComposition;
    if (!comp) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    if (x < TIME_GUTTER - 2) return;
    genPlayer.currentTime = xToTime(x, Math.max(0.5, comp.total_duration_sec || 1), rect.width);
    genPlayer.play().catch(() => {});
  });
  genPlayer.addEventListener("pause", drawMelodyPianoRoll);
  genPlayer.addEventListener("seeked", drawMelodyPianoRoll);
  genPlayer.addEventListener("play", () => {
    if (!player.paused && state.mixMode === "duet_with_source") player.pause();
  });
  $("melodyNotesTableBody").addEventListener("click", (e) => {
    const row = e.target.closest("tr[data-note]");
    const comp = state.activeComposition;
    if (!row || !comp) return;
    const note = (comp.lead_melody || [])[parseInt(row.getAttribute("data-note"), 10)];
    if (note) state.synth.triggerNote(note.midi, Math.min(1.4, Math.max(0.3, note.duration_sec)), clamp((note.velocity || 90) / 127, 0.3, 1.0));
  });

  // ----- Transport -----
  $("btnPlayPause").onclick = togglePlay;
  $("btnPrevWin").onclick = () => gotoWindow(state.selectedWindowId - 1);
  $("btnNextWin").onclick = () => gotoWindow(state.selectedWindowId + 1);
  $("btnLoopToggle").onclick = toggleLoopOnSelection;
  $("btnLoopWindow").onclick = toggleLoopOnSelection;
  $("btnSyncSynth").onclick = toggleChordSync;
  const setPlayIcon = () => {
    $("playPauseIcon").setAttribute("href", listenPlayer().paused ? "#i-play" : "#i-pause");
    updateListenUI();
  };
  ["play", "playing", "pause", "ended", "emptied"].forEach((evt) => {
    player.addEventListener(evt, setPlayIcon);
    genPlayer.addEventListener(evt, setPlayIcon);
  });
  // Every seek goes through the source player; the generated audio follows it
  // while it is the audible source, so A/B switching keeps the same moment.
  player.addEventListener("seeking", () => {
    if (!isGenListenMode()) return;
    const cap = Number.isFinite(genPlayer.duration) ? Math.max(0, genPlayer.duration - 0.05) : player.currentTime;
    const want = Math.min(player.currentTime, cap);
    if (Math.abs((genPlayer.currentTime || 0) - want) > 0.05) genPlayer.currentTime = want;
  });
  // Starting the source directly (loop, double-click) returns to the original.
  player.addEventListener("play", () => {
    state.showcase.primed = null;
    if (!isGenListenMode()) return;
    genPlayer.pause();
    state.listenMode = "original";
    updateListenUI();
    syncDeepLinkUrl();
  });
  genPlayer.addEventListener("play", () => {
    state.showcase.primed = null;
  });
  player.addEventListener("error", () => {
    if (player.src && state.activeAudioId) toast(t("toast.loadFail", { msg: t("err.audioStream") }), "error");
  });
  const seek = $("seekSlider");
  seek.addEventListener("pointerdown", () => (state.seeking = true));
  seek.addEventListener("input", () => {
    state.seeking = true;
    player.currentTime = parseFloat(seek.value);
    state.synth.lastPlayedWinId = -1;
    const hit = windowAtTime(parseFloat(seek.value));
    if (hit && hit.window_id !== state.selectedWindowId) {
      if (state.loopWindowId !== null) state.loopWindowId = hit.window_id;
      selectWindow(hit.window_id);
    }
  });
  ["change", "pointerup", "blur"].forEach((evt) => seek.addEventListener(evt, () => (state.seeking = false)));

  // ----- Inspector & audition -----
  $("synthTimbreSelect").onchange = (e) => {
    state.synth.timbre = e.target.value;
  };
  $("btnAuditionChord").onclick = () => state.synth.playWindowChord(selectedWindow(), 1.6);
  $("btnAuditionScale").onclick = () => state.synth.playScaleArpeggio(selectedWindow());
  $("miniKeyboard").addEventListener("click", (e) => {
    const key = e.target.closest("[data-pc]");
    if (!key) return;
    const w = selectedWindow();
    state.synth.triggerNote(60 + parseInt(key.getAttribute("data-pc"), 10), 0.9, 0.8, w ? forcesOf(w)[3] : 0.3);
  });
  player.volume = parseFloat($("sliderAudioVol").value) / 100.0;
  $("sliderAudioVol").oninput = (e) => {
    player.volume = parseFloat(e.target.value) / 100.0;
    syncSliderReadouts();
  };
  state.synth.masterVolume = parseFloat($("sliderSynthVol").value) / 100.0;
  $("sliderSynthVol").oninput = (e) => {
    state.synth.masterVolume = parseFloat(e.target.value) / 100.0;
    syncSliderReadouts();
  };
  $("btnAddToBasket").onclick = () => addWindowToBasket(state.selectedWindowId);

  // ----- Window browser & basket -----
  $("btnApplyFilter").onclick = applyWindowFilter;
  $("btnResetFilter").onclick = resetWindowFilter;
  ["filterMinF5", "filterMinF4"].forEach((id) => {
    $(id).onkeydown = (e) => {
      if (e.key === "Enter") applyWindowFilter();
    };
  });
  $("windowTableBody").addEventListener("click", (e) => {
    const add = e.target.closest("[data-add-win]");
    if (add) {
      addWindowToBasket(parseInt(add.getAttribute("data-add-win"), 10));
      return;
    }
    const row = e.target.closest("tr[data-win]");
    if (row) gotoWindow(parseInt(row.getAttribute("data-win"), 10));
  });
  $("btnPlayBasket").onclick = playBasketSequence;
  $("btnClearBasket").onclick = () => basketAction("/api/basket/remove", { clear_all: true }, "toast.basketCleared");
  const basketList = $("basketItemsList");
  basketList.addEventListener("change", (e) => {
    const slider = e.target.closest("input[data-item-id]");
    if (!slider) return;
    basketAction("/api/basket/transpose", {
      basket_item_id: parseInt(slider.getAttribute("data-item-id"), 10),
      semitone_shift: parseInt(slider.value, 10),
    });
  });
  basketList.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-remove-id]");
    if (btn) basketAction("/api/basket/remove", { basket_item_id: parseInt(btn.getAttribute("data-remove-id"), 10) });
  });

  // ----- Exports (tiles are rendered dynamically, so delegate) -----
  document.addEventListener("click", (e) => {
    const tile = e.target.closest("[data-export]");
    if (tile && !tile.disabled) runExport(tile.getAttribute("data-export"), tile);
  });

  // ----- Keyboard shortcuts -----
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (closeModals()) e.preventDefault();
      return;
    }
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const active = document.activeElement;
    const tag = active ? active.tagName : "";
    if (["INPUT", "SELECT", "TEXTAREA", "AUDIO"].includes(tag)) return;
    const onControl = ["BUTTON", "A", "SUMMARY"].includes(tag) || (active && active.id === "dropZone");
    const key = e.key.toLowerCase();
    // The Composer page has its own player; only the help shortcut is shared.
    if (document.body.dataset.view === "compose" && e.key !== "?") return;

    if (e.code === "Space") {
      if (onControl) return;
      e.preventDefault();
      togglePlay();
    } else if (e.code === "ArrowLeft") {
      e.preventDefault();
      gotoWindow(state.selectedWindowId - 1);
    } else if (e.code === "ArrowRight") {
      e.preventDefault();
      gotoWindow(state.selectedWindowId + 1);
    } else if (e.key === "1" || e.key === "2" || e.key === "3") {
      e.preventDefault();
      if (e.key === "1") onListenKey("original");
      else if (e.key === "2") onListenKey("overlay");
      else onListenKey(state.listenMode === "rebuilt" ? "duet" : "rebuilt");
    } else if (e.key === "?") {
      e.preventDefault();
      toggleModal("helpModal");
    } else if (key === "g") {
      e.preventDefault();
      generateMelody(true);
    } else if (key === "s") {
      toggleChordSync();
    } else if (key === "l") {
      toggleLoopOnSelection();
    } else if (key === "c") {
      state.synth.playWindowChord(selectedWindow(), 1.6);
    } else if (key === "b") {
      addWindowToBasket(state.selectedWindowId);
    } else if (key === "e") {
      toggleModal("exportModal");
    }
  });

  // Initial control state
  setWindowMode(state.windowMode, false);
  setVariationMode(state.variationMode);
  setChipGroup("mixModeChips", "data-mix-mode", state.mixMode);
  syncSliderReadouts();
  renderFilterSummary();
  renderWindowTable();
}

window.addEventListener("DOMContentLoaded", initApp);
