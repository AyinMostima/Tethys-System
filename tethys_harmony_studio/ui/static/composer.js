/**
 * Tethys Harmony Studio - Composer Studio page.
 *
 * Second page of the same app (body[data-view="compose"]). It shares the loaded
 * recordings, the analysis and the audition synth with the listening page
 * (globals of studio.js / studio_views.js) and adds four steps:
 *   1. source range   -> POST /api/composer/range
 *   2. balance lab    -> POST /api/composer/probe   (forward and inverse)
 *   3. section plan   -> POST /api/composer/generate
 *   4. result, exports and the prompt for an AI composer (composer_prompt.js)
 *
 * No balance value is computed in this file: every F1..F6, phase, key and scale
 * comes from the analysis engine through the endpoints above. The client only
 * edits weights, draws them and assembles requests.
 */
(function () {
  "use strict";

  const PC_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
  const SECTION_COLORS = ["#2997ff", "#bf5af2", "#ff9f0a", "#30d158", "#ff375f", "#64d2ff", "#ffd60a", "#ac8e68"];
  const BAL_SCALE_MAX = 0.6; // right end of the balance rows (values rarely exceed 0.5)
  const MAX_TOTAL_SEC = 600; // same limit as engine/section_composer.py
  const STORE_KEY = "tethys.composer.plan.v1";
  const PRESETS = [
    ["diatonic", [0, 2, 4, 5, 7, 9, 11]],
    ["pentatonic", [0, 2, 4, 7, 9]],
    ["major", [0, 4, 7]],
    ["minor", [0, 3, 7]],
    ["octatonic", [0, 1, 3, 4, 6, 7, 9, 10]],
    ["dim7", [0, 3, 6, 9]],
    ["wholetone", [0, 2, 4, 6, 8, 10]],
    ["hexatonic", [0, 1, 4, 5, 8, 9]],
    ["aug", [0, 4, 8]],
    ["chromatic", [0, 1, 2, 3, 4, 5]],
    ["tritone", [0, 1, 2, 6, 7, 8]],
  ];
  const VAR_MODES = ["iso_balance_exact", "transposed_inverted", "homometric_z_variation", "balance_morph"];
  const CONTOURS = ["arch", "wave", "call_response", "ascending", "descending"];
  const RHYTHMS = ["lyrical", "syncopated", "arpeggiated", "ostinato"];
  const PHRASE_CHOICES = [2, 3, 4, 6, 8, 12];
  const EXPORTS = ["midi", "musicxml", "wav_full", "wav_melody", "json"];

  const C = {
    ready: false,
    srcAudioId: null,
    range: { a: 0, b: 0 },
    rangeSummary: null,
    rangeTimer: null,
    rangeToken: 0,
    rangeDrag: null,
    lab: {
      w: [1, 0, 1, 0, 1, 1, 0, 1, 0, 1, 0, 1],
      targets: null,
      focus: 5,
      probe: null,
      token: 0,
      timer: null,
      slotA: null,
      slotB: null,
      editId: null,
      dragPc: null,
      activeSlider: null,
    },
    plan: { sections: [], bpm: 100, seed: 1, timbre: "concert_piano", nextId: 1, chord: {} },
    result: null,
    resultSig: "",
    mix: "full_arrangement",
    audioCache: new Map(),
    audioToken: 0,
    rollCache: null,
    raf: 0,
    resizeTimer: null,
  };

  /* =======================================================================
     Small helpers
     ======================================================================= */
  const inCompose = () => document.body.dataset.view === "compose";
  const dictVal = (d, b) => (d ? Number(d[b] !== undefined ? d[b] : d[String(b)] || 0) : 0);
  const six = (d) => [1, 2, 3, 4, 5, 6].map((b) => dictVal(d, b));
  const roundTo = (v, step) => Math.round(v / step) * step;
  const sum = (arr) => arr.reduce((a, v) => a + v, 0);
  const secColor = (i) => SECTION_COLORS[i % SECTION_COLORS.length];

  function mmss(sec) {
    const s = Math.max(0, Number(sec) || 0);
    const m = Math.floor(s / 60);
    const r = Math.floor(s - m * 60);
    return `${m}:${String(r).padStart(2, "0")}`;
  }

  function l1(w) {
    const total = sum(w.map((v) => Math.max(0, v)));
    return total > 0 ? w.map((v) => Math.max(0, v) / total) : w.map(() => 1 / 12);
  }

  /** Scale so the largest weight is 1 (display scale of the clock spokes). */
  function toDisplayScale(w) {
    const mx = Math.max.apply(null, w);
    return mx > 0 ? w.map((v) => Math.max(0, v) / mx) : w.map(() => 0);
  }

  /** POST without the page-wide busy bar (used for live, debounced requests). */
  async function quietPost(url, body) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) throw new Error(await readError(res));
    return res.json();
  }

  function sessionOf(audioId) {
    return (state.sessions || []).find((s) => s.audio_id === audioId) || null;
  }

  function srcDuration() {
    return Number((state.views && state.views.duration_sec) || 0);
  }

  /* =======================================================================
     View switch (Listening <-> Composer)
     ======================================================================= */
  function setView(view, opts) {
    const next = view === "compose" ? "compose" : "listen";
    const changed = document.body.dataset.view !== next;
    document.body.dataset.view = next;
    document.querySelectorAll("[data-view-btn]").forEach((btn) => {
      const on = btn.getAttribute("data-view-btn") === next;
      btn.classList.toggle("active", on);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
    });
    if (next === "compose") {
      if (typeof pauseListening === "function") pauseListening();
      refreshSource();
      renderPlan();
      redrawAll();
    } else {
      pauseComposer();
      if (typeof redrawAllCanvases === "function") redrawAllCanvases();
    }
    if (changed && !(opts && opts.keepScroll)) window.scrollTo({ top: 0, behavior: "instant" });
    if (typeof syncDeepLinkUrl === "function" && !(opts && opts.silent)) syncDeepLinkUrl();
  }

  function pauseComposer() {
    const a = $("cmpAudio");
    if (a && !a.paused) a.pause();
    stopRangePlay();
  }

  /* =======================================================================
     Step 1: source recording and range
     ======================================================================= */
  function refreshSource() {
    renderTrackList();
    const dur = srcDuration();
    if (C.srcAudioId !== state.activeAudioId) {
      C.srcAudioId = state.activeAudioId;
      C.range = { a: 0, b: dur };
      C.rangeSummary = null;
      stopRangePlay();
      const a = $("cmpSrcAudio");
      a.removeAttribute("src");
      a.load();
    } else {
      C.range.b = Math.min(C.range.b || dur, dur);
      C.range.a = clamp(C.range.a, 0, Math.max(0, C.range.b - 0.2));
    }
    renderRangeLegend();
    syncRangeInputs();
    drawRange();
    scheduleRangeSummary(0);
  }

  function renderTrackList() {
    const box = $("cmpTrackList");
    if (!state.sessions || !state.sessions.length) {
      box.innerHTML = `<span class="muted-caption">${esc(t("cmp.srcNone"))}</span>`;
      return;
    }
    box.innerHTML = state.sessions
      .map(
        (s) =>
          `<button type="button" class="option-chip${s.audio_id === state.activeAudioId ? " selected" : ""}" data-track="${esc(s.audio_id)}">${esc(
            t("hero.trackChip", { name: s.file_name, dur: fx(s.duration_sec, 1), n: s.n_windows })
          )}</button>`
      )
      .join("");
  }

  function renderRangeLegend() {
    $("cmpRangeLegend").innerHTML = [1, 2, 3, 4, 5, 6]
      .map((b) => `<span><i style="background:${BALANCE_COLORS[b]}"></i>${esc(t(`bal.${b}`))}</span>`)
      .join("");
  }

  function syncRangeInputs() {
    const dur = srcDuration();
    $("cmpRangeStart").max = dur.toFixed(1);
    $("cmpRangeEnd").max = dur.toFixed(1);
    $("cmpRangeStart").value = C.range.a.toFixed(1);
    $("cmpRangeEnd").value = C.range.b.toFixed(1);
  }

  function setRange(a, b, opts) {
    const dur = srcDuration();
    let lo = clamp(Math.min(a, b), 0, dur);
    let hi = clamp(Math.max(a, b), 0, dur);
    if (hi - lo < 0.2) hi = Math.min(dur, lo + 0.2);
    C.range = { a: lo, b: hi };
    syncRangeInputs();
    drawRange();
    scheduleRangeSummary(opts && opts.live ? 140 : 0);
  }

  const RANGE_PAD = 10;
  function rangeX(tSec, W) {
    const dur = srcDuration() || 1;
    return RANGE_PAD + (tSec / dur) * (W - 2 * RANGE_PAD);
  }
  function rangeT(x, W) {
    const dur = srcDuration();
    return clamp(((x - RANGE_PAD) / Math.max(1, W - 2 * RANGE_PAD)) * dur, 0, dur);
  }

  function drawRange() {
    const canvas = $("cmpRangeCanvas");
    if (!canvas || canvas.offsetParent === null) return;
    const { ctx, W, H } = setupCanvas(canvas);
    ctx.fillStyle = "#000000";
    ctx.fillRect(0, 0, W, H);
    const wins = getWindows();
    const dur = srcDuration();
    if (!wins.length || !(dur > 0)) {
      drawEmptyMessage(ctx, W, H, t("cmp.srcNone"));
      return;
    }
    const top = 8;
    const bottom = H - 18;
    let vmax = 0.2;
    wins.forEach((w) => forcesOf(w).forEach((v) => (vmax = Math.max(vmax, v))));
    vmax = niceCeil(vmax, [0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0]);
    const y = (v) => bottom - (v / vmax) * (bottom - top);

    // Horizontal guides
    ctx.strokeStyle = "rgba(255,255,255,0.09)";
    ctx.fillStyle = "rgba(255,255,255,0.45)";
    ctx.font = viewFont(10);
    ctx.lineWidth = 1;
    [0.5, 1].forEach((f) => {
      const yy = Math.round(y(vmax * f)) + 0.5;
      ctx.beginPath();
      ctx.moveTo(RANGE_PAD, yy);
      ctx.lineTo(W - RANGE_PAD, yy);
      ctx.stroke();
      ctx.fillText((vmax * f).toFixed(2), RANGE_PAD + 2, yy + 11);
    });

    // Six balance curves; F4 and F5 are drawn on top and thicker
    [1, 2, 3, 6, 4, 5].forEach((b) => {
      const strong = b === 4 || b === 5;
      ctx.strokeStyle = strong ? BALANCE_COLORS[b] : withAlpha(BALANCE_COLORS[b], 0.55);
      ctx.lineWidth = strong ? 2 : 1;
      ctx.beginPath();
      wins.forEach((w, i) => {
        const xx = rangeX((w.start_sec + w.end_sec) / 2, W);
        const yy = y(forcesOf(w)[b - 1]);
        if (i === 0) ctx.moveTo(xx, yy);
        else ctx.lineTo(xx, yy);
      });
      ctx.stroke();
    });

    // Time ticks
    const step = niceCeil(dur / 8, [1, 2, 5, 10, 15, 30, 60, 120, 300]);
    ctx.fillStyle = "rgba(255,255,255,0.5)";
    ctx.textAlign = "center";
    for (let s = 0; s <= dur + 1e-6; s += step) {
      const xx = rangeX(s, W);
      ctx.fillRect(Math.round(xx), bottom, 1, 4);
      ctx.fillText(mmss(s), clamp(xx, 16, W - 16), H - 3);
    }
    ctx.textAlign = "left";

    // Selected range: dim the rest, draw the two handles
    const xa = rangeX(C.range.a, W);
    const xb = rangeX(C.range.b, W);
    ctx.fillStyle = "rgba(0,0,0,0.6)";
    ctx.fillRect(0, 0, xa, bottom);
    ctx.fillRect(xb, 0, W - xb, bottom);
    ctx.fillStyle = "rgba(41,151,255,0.10)";
    ctx.fillRect(xa, 0, xb - xa, bottom);
    ctx.fillStyle = "#2997ff";
    [xa, xb].forEach((xx) => {
      ctx.fillRect(Math.round(xx) - 1, 0, 2, bottom);
      ctx.fillRect(Math.round(xx) - 4, (bottom - 26) / 2, 8, 26);
    });

    // Playhead of the range audition
    const a = $("cmpSrcAudio");
    if (a && !a.paused) {
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(Math.round(rangeX(a.currentTime, W)), 0, 1, bottom);
    }
  }

  function bindRangeCanvas() {
    const canvas = $("cmpRangeCanvas");
    const pos = (e) => {
      const r = canvas.getBoundingClientRect();
      return { x: e.clientX - r.left, W: r.width };
    };
    canvas.addEventListener("pointerdown", (e) => {
      if (!(srcDuration() > 0)) return;
      const { x, W } = pos(e);
      const xa = rangeX(C.range.a, W);
      const xb = rangeX(C.range.b, W);
      let mode = "new";
      if (Math.abs(x - xa) <= 9) mode = "a";
      else if (Math.abs(x - xb) <= 9) mode = "b";
      C.rangeDrag = { mode, anchor: rangeT(x, W), moved: false };
      canvas.setPointerCapture(e.pointerId);
      e.preventDefault();
    });
    canvas.addEventListener("pointermove", (e) => {
      const { x, W } = pos(e);
      if (!C.rangeDrag) {
        const near = Math.abs(x - rangeX(C.range.a, W)) <= 9 || Math.abs(x - rangeX(C.range.b, W)) <= 9;
        canvas.style.cursor = near ? "ew-resize" : "crosshair";
        return;
      }
      const tt = rangeT(x, W);
      const d = C.rangeDrag;
      d.moved = d.moved || Math.abs(tt - d.anchor) > 0.05;
      if (d.mode === "a") setRange(tt, C.range.b, { live: true });
      else if (d.mode === "b") setRange(C.range.a, tt, { live: true });
      else if (d.moved) setRange(d.anchor, tt, { live: true });
    });
    const finish = (e) => {
      const d = C.rangeDrag;
      if (!d) return;
      C.rangeDrag = null;
      if (d.mode === "new" && !d.moved) {
        // A plain click selects the analysis window under the pointer.
        const win = windowAtTime(d.anchor);
        if (win) setRange(win.start_sec, win.end_sec);
      } else {
        scheduleRangeSummary(0);
      }
      if (e && e.pointerId !== undefined && canvas.hasPointerCapture(e.pointerId)) canvas.releasePointerCapture(e.pointerId);
    };
    canvas.addEventListener("pointerup", finish);
    canvas.addEventListener("pointercancel", finish);
    canvas.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      e.preventDefault();
      const step = e.key === "ArrowLeft" ? -1 : 1;
      if (e.shiftKey) setRange(C.range.a, C.range.b + step);
      else {
        const len = C.range.b - C.range.a;
        const a = clamp(C.range.a + step, 0, Math.max(0, srcDuration() - len));
        setRange(a, a + len);
      }
    });
  }

  function scheduleRangeSummary(delayMs) {
    clearTimeout(C.rangeTimer);
    C.rangeTimer = setTimeout(loadRangeSummary, delayMs || 0);
  }

  async function loadRangeSummary() {
    if (!state.activeAudioId || !(C.range.b > C.range.a)) {
      C.rangeSummary = null;
      renderRangeSummary();
      return;
    }
    const token = ++C.rangeToken;
    try {
      const data = await quietPost("/api/composer/range", {
        audio_id: state.activeAudioId,
        start_sec: C.range.a,
        end_sec: C.range.b,
      });
      if (token !== C.rangeToken) return;
      C.rangeSummary = data;
    } catch (err) {
      if (token !== C.rangeToken) return;
      C.rangeSummary = null;
    }
    renderRangeSummary();
  }

  function barsHtml(forces, compare) {
    return [1, 2, 3, 4, 5, 6]
      .map((b) => {
        const v = dictVal(forces, b);
        const pct = clamp((v / BAL_SCALE_MAX) * 100, 0, 100);
        const mark =
          compare !== undefined && compare !== null
            ? `<i class="cmp-bar-mark" style="left:${clamp((dictVal(compare, b) / BAL_SCALE_MAX) * 100, 0, 100)}%"></i>`
            : "";
        return `<div class="cmp-bar" style="--bal:${BALANCE_COLORS[b]}"><span class="cmp-bar-name">${esc(t(`bal.${b}`))}</span><span class="cmp-bar-track"><i class="cmp-bar-fill" style="width:${pct}%"></i>${mark}</span><span class="cmp-bar-val">${v.toFixed(3)}</span></div>`;
      })
      .join("");
  }

  function renderRangeSummary() {
    const s = C.rangeSummary;
    const has = !!s;
    ["cmpAddFollow", "cmpAddAverage", "cmpAddSplit", "cmpRangeToLab", "cmpRangePlay"].forEach((id) => ($(id).disabled = !has));
    if (!has) {
      $("cmpRangeBars").innerHTML = "";
      $("cmpRangeFacts").innerHTML = "";
      $("cmpRangeInfo").textContent = "";
      return;
    }
    $("cmpRangeInfo").textContent = t("cmp.rangeLen", { len: (C.range.b - C.range.a).toFixed(1), n: s.n_windows });
    $("cmpRangeBars").innerHTML = barsHtml(s.forces_norm);
    const top = (s.pc_weights_l1 || [])
      .map((v, pc) => ({ pc, v }))
      .sort((p, q) => q.v - p.v)
      .slice(0, 4)
      .filter((o) => o.v > 0.02)
      .map((o) => `${PC_NAMES[o.pc]} ${(o.v * 100).toFixed(0)}%`)
      .join(" · ");
    $("cmpRangeFacts").innerHTML = [
      [t("cmp.sumKey"), I18N.music(s.key_name || "–")],
      [t("cmp.sumChord"), s.chord || "–"],
      [t("cmp.sumDH"), signed(s.H_delta_norm, 3)],
      [t("cmp.sumTop"), top || "–"],
    ]
      .map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`)
      .join("");
  }

  /* ---- Range audition (original recording, own audio element) ---- */
  function stopRangePlay() {
    const a = $("cmpSrcAudio");
    if (a && !a.paused) a.pause();
    setRangePlayLabel(false);
  }

  function setRangePlayLabel(playing) {
    const btn = $("cmpRangePlay");
    if (!btn) return;
    btn.querySelector("use").setAttribute("href", playing ? "#i-pause" : "#i-play");
    btn.querySelector("span").textContent = t(playing ? "cmp.rangeStop" : "cmp.rangePlay");
  }

  async function toggleRangePlay() {
    const a = $("cmpSrcAudio");
    if (!a.paused) {
      stopRangePlay();
      drawRange();
      return;
    }
    if (!state.activeAudioId) return;
    $("cmpAudio").pause();
    const want = `/api/audio/stream/${encodeURIComponent(state.activeAudioId)}`;
    if (a.getAttribute("src") !== want) a.setAttribute("src", want);
    try {
      a.currentTime = C.range.a;
    } catch (err) {
      /* not seekable yet: the loadedmetadata handler below sets the time */
    }
    const startAt = C.range.a;
    a.addEventListener(
      "loadedmetadata",
      () => {
        if (Math.abs(a.currentTime - startAt) > 0.3) a.currentTime = startAt;
      },
      { once: true }
    );
    try {
      await a.play();
      setRangePlayLabel(true);
      startLoop();
    } catch (err) {
      toast(t("err.audioStream"), "error");
    }
  }

  /* =======================================================================
     Step 2: balance lab
     ======================================================================= */
  function renderLabStatic() {
    $("cmpBalRows").innerHTML = [1, 2, 3, 4, 5, 6]
      .map(
        (b) => `<div class="cmp-bal-row" data-b="${b}" style="--bal:${BALANCE_COLORS[b]}">
          <button type="button" class="cmp-bal-name" data-focus="${b}" title="${esc(t("cmp.balFocusTip"))}"><i></i><span>${esc(t(`bal.${b}`))}</span></button>
          <div class="cmp-bal-track">
            <i class="cmp-bal-fill"></i>
            <i class="cmp-bal-target" hidden></i>
            <input type="range" class="cmp-bal-slider" min="0" max="${BAL_SCALE_MAX}" step="0.005" value="0" aria-label="${esc(t("cmp.balSliderAria", { name: t(`bal.${b}`) }))}" />
          </div>
          <span class="cmp-bal-val">0.000</span>
          <span class="cmp-bal-phase"></span>
        </div>`
      )
      .join("");
    $("cmpPcKeys").innerHTML = PC_NAMES.map(
      (n, pc) => `<button type="button" class="cmp-pc-key${n.length > 1 ? " is-sharp" : ""}" data-pc="${pc}"><i></i><span>${n}</span></button>`
    ).join("");
    $("cmpPresets").innerHTML =
      PRESETS.map(([id]) => `<button type="button" class="option-chip" data-preset="${id}">${esc(t(`cmp.pre.${id}`))}</button>`).join("") +
      `<button type="button" class="option-chip" data-preset="range">${esc(t("cmp.pre.range"))}</button>`;
    $("cmpPhasorCanvas").setAttribute("aria-label", t("cmp.phasorAria"));
  }

  /** Any direct edit of the weights returns the lab to forward mode. */
  function setLabWeights(w, opts) {
    C.lab.w = toDisplayScale(w);
    C.lab.targets = null;
    drawClock();
    renderPcKeys();
    scheduleProbe(opts && opts.immediate ? 0 : 60);
    savePlan();
  }

  function scheduleProbe(delayMs) {
    clearTimeout(C.lab.timer);
    C.lab.timer = setTimeout(runProbe, delayMs);
  }

  async function runProbe() {
    const lab = C.lab;
    const token = ++lab.token;
    const body = { pc_weights: lab.w.map((v) => Number(v.toFixed(5))) };
    if (sum(lab.w) <= 0) body.pc_weights = lab.w.map(() => 1);
    if (lab.targets) body.target_forces_norm = lab.targets.map((v) => Number(v.toFixed(4)));
    try {
      const data = await quietPost("/api/composer/probe", body);
      if (token !== lab.token) return;
      lab.probe = data;
      if (lab.targets) {
        // Inverse mode: the solver's weights replace the edited ones.
        lab.w = toDisplayScale(data.pc_weights_l1);
        renderPcKeys();
      }
      renderLab();
      if ($("cmpAutoAudition").checked && lab.dragPc === null && lab.activeSlider === null) auditionLab("chord");
    } catch (err) {
      if (token !== lab.token) return;
      toast(t("cmp.toast.probeFail", { msg: err.message }), "error");
    }
  }

  function renderPcKeys() {
    document.querySelectorAll("#cmpPcKeys .cmp-pc-key").forEach((btn) => {
      const v = C.lab.w[Number(btn.getAttribute("data-pc"))];
      btn.classList.toggle("is-on", v > 0.02);
      btn.querySelector("i").style.height = `${Math.round(v * 100)}%`;
      btn.setAttribute("aria-pressed", v > 0.02 ? "true" : "false");
    });
  }

  function renderLab() {
    const lab = C.lab;
    const p = lab.probe;
    if (!p) return;
    const forces = six(p.forces_norm);
    document.querySelectorAll("#cmpBalRows .cmp-bal-row").forEach((row) => {
      const b = Number(row.getAttribute("data-b"));
      const v = forces[b - 1];
      row.classList.toggle("is-focus", b === lab.focus);
      row.querySelector(".cmp-bal-fill").style.width = `${clamp((v / BAL_SCALE_MAX) * 100, 0, 100)}%`;
      row.querySelector(".cmp-bal-val").textContent = v.toFixed(3);
      row.querySelector(".cmp-bal-phase").textContent = `${signed(dictVal(p.theta_deg, b), 0)}°`;
      const tgt = row.querySelector(".cmp-bal-target");
      const slider = row.querySelector(".cmp-bal-slider");
      if (lab.targets) {
        tgt.hidden = false;
        tgt.style.left = `${clamp((lab.targets[b - 1] / BAL_SCALE_MAX) * 100, 0, 100)}%`;
        if (lab.activeSlider !== b) slider.value = lab.targets[b - 1];
      } else {
        tgt.hidden = true;
        slider.value = v;
      }
    });

    const res = $("cmpResidual");
    if (!lab.targets) {
      res.className = "cmp-residual";
      res.textContent = t("cmp.residualNone");
    } else {
      const r = Number(p.target_rmse || 0);
      const kind = r < 0.01 ? "ok" : r < 0.04 ? "near" : "far";
      res.className = `cmp-residual is-${kind}`;
      res.textContent = t(kind === "ok" ? "cmp.residualOk" : kind === "near" ? "cmp.residualNear" : "cmp.residualFar", { r: r.toFixed(3) });
    }

    $("cmpReadout").innerHTML = [
      [t("cmp.rdKey"), `${I18N.music(p.key_name || "–")} (${Math.round(Number(p.key_confidence || 0) * 100)}%)`],
      [t("cmp.rdMode"), I18N.music(p.church_mode || "–")],
      [t("cmp.rdScale"), I18N.music(p.recommended_scale_name || "–")],
      [t("cmp.rdNotes"), (p.recommended_notes || []).join(" ")],
      [t("cmp.rdSet"), `{${(p.active_notes || []).join(" ")}}  [${(p.prime_form || []).join(",")}]`],
      [t("cmp.rdDom"), t(`bal.${p.dominant_balance_b || 1}`)],
      [t("cmp.rdDH"), signed(p.H_delta_norm, 3)],
      [t("cmp.rdEntropy"), fx(p.fourier_balance_entropy, 3)],
    ]
      .map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`)
      .join("");

    $("cmpPhasorHint").textContent = t("cmp.phasorHint", { name: t(`bal.${lab.focus}`), b: lab.focus });
    drawClock();
    drawPhasor();
    updateLabAddButton();
  }

  function clockGeom(W, H) {
    const R = Math.min(W, H) / 2 - 26;
    return { cx: W / 2, cy: H / 2, R, r0: R * 0.16 };
  }

  /** Clock angle: 0 at twelve o'clock, clockwise (same convention as theta_b in the engine). */
  function clockXY(g, angleRad, radius) {
    return { x: g.cx + radius * Math.sin(angleRad), y: g.cy - radius * Math.cos(angleRad) };
  }

  function drawClock() {
    const canvas = $("cmpClockCanvas");
    if (!canvas || canvas.offsetParent === null) return;
    const { ctx, W, H } = setupCanvas(canvas);
    ctx.clearRect(0, 0, W, H);
    const g = clockGeom(W, H);
    const w = C.lab.w;
    const active = new Set((C.lab.probe && C.lab.probe.active_pcs) || []);

    ctx.strokeStyle = "#e0e0e0";
    ctx.lineWidth = 1;
    [0.5, 1].forEach((f) => {
      ctx.beginPath();
      ctx.arc(g.cx, g.cy, g.r0 + (g.R - g.r0) * f, 0, Math.PI * 2);
      ctx.stroke();
    });

    // Weight polygon
    ctx.beginPath();
    w.forEach((v, pc) => {
      const pt = clockXY(g, (pc / 12) * Math.PI * 2, g.r0 + (g.R - g.r0) * v);
      if (pc === 0) ctx.moveTo(pt.x, pt.y);
      else ctx.lineTo(pt.x, pt.y);
    });
    ctx.closePath();
    ctx.fillStyle = "rgba(0,102,204,0.10)";
    ctx.fill();
    ctx.strokeStyle = "rgba(0,102,204,0.45)";
    ctx.stroke();

    w.forEach((v, pc) => {
      const ang = (pc / 12) * Math.PI * 2;
      const inner = clockXY(g, ang, g.r0);
      const outer = clockXY(g, ang, g.R);
      const tip = clockXY(g, ang, g.r0 + (g.R - g.r0) * v);
      ctx.strokeStyle = "#ececef";
      ctx.lineWidth = 6;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(inner.x, inner.y);
      ctx.lineTo(outer.x, outer.y);
      ctx.stroke();
      if (v > 0.005) {
        ctx.strokeStyle = "#0066cc";
        ctx.beginPath();
        ctx.moveTo(inner.x, inner.y);
        ctx.lineTo(tip.x, tip.y);
        ctx.stroke();
      }
      ctx.fillStyle = v > 0.005 ? "#0066cc" : "#c7c7cc";
      ctx.beginPath();
      ctx.arc(tip.x, tip.y, C.lab.dragPc === pc ? 8 : 6, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#ffffff";
      ctx.beginPath();
      ctx.arc(tip.x, tip.y, 2.5, 0, Math.PI * 2);
      ctx.fill();

      const lab = clockXY(g, ang, g.R + 15);
      ctx.font = viewFont(12, active.has(pc) ? 700 : 400);
      ctx.fillStyle = active.has(pc) ? "#1d1d1f" : "#6e6e73";
      ctx.textAlign = "center";
      ctx.fillText(PC_NAMES[pc], lab.x, lab.y + 4);
    });
    ctx.textAlign = "left";
    ctx.lineCap = "butt";
  }

  function drawPhasor() {
    const canvas = $("cmpPhasorCanvas");
    if (!canvas || canvas.offsetParent === null) return;
    const { ctx, W, H } = setupCanvas(canvas);
    ctx.clearRect(0, 0, W, H);
    const p = C.lab.probe;
    const b = C.lab.focus;
    const color = BALANCE_COLORS[b];
    const g = { cx: W / 2, cy: H / 2 + 6, R: Math.min(W, H) / 2 - 36 };

    ctx.strokeStyle = "#e0e0e0";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(g.cx, g.cy, g.R, 0, Math.PI * 2);
    ctx.stroke();
    ctx.setLineDash([3, 4]);
    [0.2, 0.4].forEach((f) => {
      ctx.beginPath();
      ctx.arc(g.cx, g.cy, (f / BAL_SCALE_MAX) * g.R, 0, Math.PI * 2);
      ctx.stroke();
    });
    ctx.setLineDash([]);

    // Pitch classes that share an angle on this division are drawn as one group.
    const groups = new Map();
    const share = l1(C.lab.w);
    for (let pc = 0; pc < 12; pc++) {
      const slot = (b * pc) % 12;
      if (!groups.has(slot)) groups.set(slot, { slot, pcs: [], weight: 0 });
      const grp = groups.get(slot);
      grp.pcs.push(pc);
      grp.weight += share[pc];
    }
    groups.forEach((grp) => {
      const ang = (grp.slot / 12) * Math.PI * 2;
      const pt = clockXY(g, ang, g.R);
      ctx.fillStyle = grp.weight > 0.002 ? withAlpha(color, 0.9) : "#d2d2d7";
      ctx.beginPath();
      ctx.arc(pt.x, pt.y, 3 + Math.sqrt(grp.weight) * 16, 0, Math.PI * 2);
      ctx.fill();
      const names = grp.pcs.filter((pc) => share[pc] > 0.002).map((pc) => PC_NAMES[pc]);
      if (names.length) {
        const lp = clockXY(g, ang, g.R + 13);
        ctx.font = viewFont(10, 600);
        ctx.fillStyle = "#1d1d1f";
        ctx.textAlign = Math.abs(Math.sin(ang)) < 0.2 ? "center" : Math.sin(ang) > 0 ? "left" : "right";
        ctx.fillText(names.join(" "), lp.x, lp.y + 3);
      }
    });
    ctx.textAlign = "left";

    if (p) {
      const mag = dictVal(p.forces_norm, b);
      const ang = (dictVal(p.theta_deg, b) * Math.PI) / 180;
      const tip = clockXY(g, ang, clamp(mag / BAL_SCALE_MAX, 0, 1) * g.R);
      ctx.strokeStyle = "#1d1d1f";
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.moveTo(g.cx, g.cy);
      ctx.lineTo(tip.x, tip.y);
      ctx.stroke();
      ctx.fillStyle = "#1d1d1f";
      ctx.beginPath();
      ctx.arc(tip.x, tip.y, 4, 0, Math.PI * 2);
      ctx.fill();
      ctx.font = viewFont(12, 700);
      ctx.fillText(`F${b} ${mag.toFixed(3)}`, 6, 14);
    }
    ctx.fillStyle = "#1d1d1f";
    ctx.beginPath();
    ctx.arc(g.cx, g.cy, 2.5, 0, Math.PI * 2);
    ctx.fill();
  }

  function bindClock() {
    const canvas = $("cmpClockCanvas");
    const hit = (e) => {
      const r = canvas.getBoundingClientRect();
      const g = clockGeom(r.width, r.height);
      const dx = e.clientX - r.left - g.cx;
      const dy = e.clientY - r.top - g.cy;
      const dist = Math.hypot(dx, dy);
      let ang = Math.atan2(dx, -dy);
      if (ang < 0) ang += Math.PI * 2;
      return { pc: Math.round((ang / (Math.PI * 2)) * 12) % 12, dist, g };
    };
    const apply = (e, pc) => {
      const h = hit(e);
      const w = C.lab.w.slice();
      w[pc] = clamp((h.dist - h.g.r0) / (h.g.R - h.g.r0), 0, 1);
      if (w[pc] < 0.04) w[pc] = 0;
      C.lab.w = w;
      C.lab.targets = null;
      drawClock();
      renderPcKeys();
      scheduleProbe(60);
    };
    canvas.addEventListener("pointerdown", (e) => {
      const h = hit(e);
      if (h.dist < 6 || h.dist > h.g.R + 30) return;
      C.lab.dragPc = h.pc;
      canvas.setPointerCapture(e.pointerId);
      apply(e, h.pc);
      e.preventDefault();
    });
    canvas.addEventListener("pointermove", (e) => {
      if (C.lab.dragPc === null) return;
      apply(e, C.lab.dragPc);
    });
    const finish = (e) => {
      if (C.lab.dragPc === null) return;
      const pc = C.lab.dragPc;
      C.lab.dragPc = null;
      if (canvas.hasPointerCapture(e.pointerId)) canvas.releasePointerCapture(e.pointerId);
      setLabWeights(C.lab.w, { immediate: true });
      if ($("cmpAutoAudition").checked && C.lab.w[pc] > 0) state.synth.triggerNote(60 + pc, 0.7, 0.4 + 0.4 * C.lab.w[pc], 0.3, 0);
    };
    canvas.addEventListener("pointerup", finish);
    canvas.addEventListener("pointercancel", finish);
    canvas.addEventListener("dblclick", (e) => {
      const h = hit(e);
      const w = C.lab.w.slice();
      w[h.pc] = 0;
      setLabWeights(sum(w) > 0 ? w : C.lab.w, { immediate: true });
    });
  }

  function labOp(op) {
    const w = C.lab.w;
    let out = w.slice();
    if (op === "up") out = w.map((_, pc) => w[(pc + 11) % 12]);
    else if (op === "down") out = w.map((_, pc) => w[(pc + 1) % 12]);
    else if (op === "fifth") out = w.map((_, pc) => w[(pc + 5) % 12]);
    else if (op === "invert") out = w.map((_, pc) => w[(12 - pc) % 12]);
    else if (op === "even") out = w.map(() => 1);
    setLabWeights(out, { immediate: true });
  }

  function applyPreset(id) {
    if (id === "range") {
      if (!C.rangeSummary) {
        toast(t("cmp.toast.needAudio"), "error");
        return;
      }
      setLabWeights(C.rangeSummary.pc_weights_l1, { immediate: true });
      return;
    }
    const preset = PRESETS.find(([pid]) => pid === id);
    if (!preset) return;
    setLabWeights(
      PC_NAMES.map((_, pc) => (preset[1].includes(pc) ? 1 : 0)),
      { immediate: true }
    );
  }

  function auditionLab(kind) {
    const p = C.lab.probe;
    let pcs = (p && p.active_pcs) || [];
    if (!pcs.length) pcs = C.lab.w.map((v, pc) => (v > 0.02 ? pc : -1)).filter((pc) => pc >= 0);
    const f4 = p ? dictVal(p.forces_norm, 4) : 0.3;
    pcs
      .slice()
      .sort((x, y) => x - y)
      .forEach((pc, i) => {
        const vel = 0.42 + 0.35 * C.lab.w[pc];
        if (kind === "arp") state.synth.triggerNote(60 + pc, 0.5, vel, f4, i * 0.24);
        else state.synth.triggerNote(60 + pc, 1.6, vel * 0.8, f4, i * 0.02);
      });
  }

  function storeSlot(slot) {
    C.lab[slot === "A" ? "slotA" : "slotB"] = l1(C.lab.w);
    $(slot === "A" ? "cmpStoreA" : "cmpStoreB").classList.add("selected");
    $("cmpBlend").disabled = !(C.lab.slotA && C.lab.slotB);
    toast(t("cmp.toast.stored", { slot }), "success", 1800);
  }

  function blendSlots() {
    const { slotA, slotB } = C.lab;
    if (!slotA || !slotB) return;
    const u = Number($("cmpBlend").value) / 100;
    setLabWeights(slotA.map((v, pc) => (1 - u) * v + u * slotB[pc]));
  }

  function updateLabAddButton() {
    const sec = C.plan.sections.find((s) => s.id === C.lab.editId);
    if (!sec) C.lab.editId = null;
    const span = $("cmpLabAddText");
    span.removeAttribute("data-i18n");
    span.textContent = sec ? t("cmp.labUpdate", { name: sec.name }) : t("cmp.labAdd");
    $("cmpLabAddNew").hidden = !sec;
  }

  function labSectionLabel() {
    const p = C.lab.probe;
    return ((p && p.active_notes) || []).join(" ");
  }

  function addLabSection(forceNew) {
    const weights = l1(C.lab.w).map((v) => Number(v.toFixed(5)));
    const existing = !forceNew && C.plan.sections.find((s) => s.id === C.lab.editId);
    if (existing) {
      existing.pc_weights = weights;
      existing.label = labSectionLabel();
      C.lab.editId = null;
      planChanged(true);
      toast(t("cmp.toast.updated", { name: existing.name }), "success");
      return;
    }
    C.lab.editId = null;
    const sec = pushSection({ kind: "manual", pc_weights: weights, label: labSectionLabel() });
    planChanged(true);
    toast(t("cmp.toast.added", { name: sec.name }), "success");
  }

  /* =======================================================================
     Step 3: section plan
     ======================================================================= */
  function nextName() {
    const used = new Set(C.plan.sections.map((s) => s.name));
    for (let i = 0; i < 26; i++) {
      const n = String.fromCharCode(65 + i);
      if (!used.has(n)) return n;
    }
    return `S${C.plan.sections.length + 1}`;
  }

  function pushSection(base) {
    const sec = Object.assign(
      {
        id: C.plan.nextId++,
        name: nextName(),
        kind: "manual",
        audio_id: null,
        file_name: "",
        start_sec: 0,
        end_sec: 0,
        pc_weights: null,
        label: "",
        duration_sec: 16,
        phrase_sec: 4,
        transition: "hold",
        variation_mode: "iso_balance_exact",
        contour: "arch",
        rhythm_style: "lyrical",
        transpose_semitones: 0,
        invert_harmony: false,
        register_low_midi: 60,
        register_high_midi: 81,
        density_scale: 1,
        delta_f3: 0,
        delta_f4: 0,
        delta_f5: 0,
        delta_f6: 0,
        open: false,
      },
      base || {}
    );
    C.plan.sections.push(sec);
    return sec;
  }

  function rangeSectionBase(kind, a, b) {
    return {
      kind,
      audio_id: state.activeAudioId,
      file_name: state.fileName || "",
      start_sec: Number(a.toFixed(2)),
      end_sec: Number(b.toFixed(2)),
      duration_sec: clamp(roundTo(b - a, 4), 8, 120),
    };
  }

  function haveRange() {
    if (!state.activeAudioId || !(srcDuration() > 0)) {
      toast(t("cmp.toast.needAudio"), "error");
      return false;
    }
    if (!(C.range.b - C.range.a >= 0.2)) {
      toast(t("cmp.toast.needRange"), "error");
      return false;
    }
    return true;
  }

  function addRangeSection(kind) {
    if (!haveRange()) return;
    const sec = pushSection(rangeSectionBase(kind, C.range.a, C.range.b));
    planChanged(true);
    toast(t("cmp.toast.added", { name: sec.name }), "success");
  }

  function addSplitSections(n, extra) {
    if (!haveRange()) return;
    const len = (C.range.b - C.range.a) / n;
    for (let i = 0; i < n; i++) {
      const a = C.range.a + i * len;
      pushSection(
        Object.assign(rangeSectionBase("average", a, a + len), { duration_sec: clamp(roundTo(len, 4), 8, 60) }, extra ? extra(i) : null)
      );
    }
    planChanged(true);
    toast(t("cmp.toast.addedN", { n }), "success");
  }

  function applyTemplate(id) {
    if (id === "whole") {
      if (!state.activeAudioId || !(srcDuration() > 0)) {
        toast(t("cmp.toast.needAudio"), "error");
        return;
      }
      setRange(0, srcDuration());
      addRangeSection("follow");
    } else if (id === "aba") {
      if (!haveRange()) return;
      const base = rangeSectionBase("average", C.range.a, C.range.b);
      base.duration_sec = 16;
      const first = pushSection(Object.assign({}, base, { transition: "glide" }));
      pushSection({ kind: "manual", pc_weights: l1(C.lab.w).map((v) => Number(v.toFixed(5))), label: labSectionLabel(), contour: "wave", transition: "glide" });
      pushSection(Object.assign({}, base, { name: `${first.name}′`, contour: "descending" }));
      planChanged(true);
      toast(t("cmp.toast.addedN", { n: 3 }), "success");
    } else if (id === "arc") {
      const contours = ["ascending", "arch", "wave", "descending"];
      addSplitSections(4, (i) => ({ contour: contours[i], transition: i < 3 ? "glide" : "hold" }));
    }
  }

  function phraseCount(sec) {
    return Math.max(1, Math.round(Number(sec.duration_sec) / Number(sec.phrase_sec)));
  }

  function planTotals() {
    return {
      sec: sum(C.plan.sections.map((s) => Number(s.duration_sec) || 0)),
      phrases: sum(C.plan.sections.map(phraseCount)),
    };
  }

  function planSignature() {
    return JSON.stringify([
      C.plan.bpm,
      C.plan.seed,
      ComposerChords.payload(),
      C.plan.sections.map((s) => {
        const o = Object.assign({}, s);
        delete o.open;
        delete o.label;
        return o;
      }),
    ]);
  }

  function sectionMissing(sec) {
    return sec.kind !== "manual" && !sessionOf(sec.audio_id);
  }

  function optionsHtml(list, prefix, value) {
    return list.map((v) => `<option value="${v}"${String(v) === String(value) ? " selected" : ""}>${esc(prefix ? t(prefix + v) : String(v))}</option>`).join("");
  }

  function sectionCardHtml(sec, i) {
    const last = i === C.plan.sections.length - 1;
    const missing = sectionMissing(sec);
    const src =
      sec.kind === "manual"
        ? t("cmp.secSrcManual", { notes: sec.label || "–" })
        : t("cmp.secSrcRange", { file: sec.file_name || "–", a: mmss(sec.start_sec), b: mmss(sec.end_sec) });
    const kind =
      sec.kind === "manual"
        ? `<span class="cmp-sec-kind">${esc(t("cmp.secKind.manual"))}</span>`
        : `<select class="cmp-sec-kindsel" data-f="kind" aria-label="${esc(t("cmp.tb.source"))}">${optionsHtml(["follow", "average"], "cmp.secKind.", sec.kind)}</select>`;
    const phraseChoices = PHRASE_CHOICES.includes(Number(sec.phrase_sec)) ? PHRASE_CHOICES : PHRASE_CHOICES.concat([Number(sec.phrase_sec)]).sort((x, y) => x - y);
    const delta = [3, 4, 5, 6]
      .map(
        (b) => `<div class="field cmp-delta" style="--bal:${BALANCE_COLORS[b]}">
            <label>${esc(t("cmp.secDelta", { name: `F${b}` }))} <output>${signed(sec[`delta_f${b}`], 2)}</output></label>
            <input type="range" data-f="delta_f${b}" min="-0.3" max="0.3" step="0.01" value="${sec[`delta_f${b}`]}" />
          </div>`
      )
      .join("");
    return `<article class="cmp-sec${missing ? " is-missing" : ""}" data-sec="${sec.id}" style="--sec:${secColor(i)}">
      <header class="cmp-sec-head">
        <span class="cmp-sec-badge">${i + 1}</span>
        <input type="text" class="cmp-sec-name" data-f="name" value="${esc(sec.name)}" maxlength="24" aria-label="${esc(t("cmp.secName"))}" />
        ${kind}
        <span class="cmp-sec-src" title="${esc(src)}">${esc(missing ? t("cmp.secMissing") : src)}</span>
        <span class="cmp-sec-tools">
          ${sec.kind === "manual" ? `<button type="button" class="btn-link" data-act="edit">${esc(t("cmp.secEdit"))}</button>` : ""}
          <button type="button" class="icon-btn icon-btn-light" data-act="up" title="${esc(t("cmp.secUp"))}" aria-label="${esc(t("cmp.secUp"))}"${i === 0 ? " disabled" : ""}>↑</button>
          <button type="button" class="icon-btn icon-btn-light" data-act="down" title="${esc(t("cmp.secDown"))}" aria-label="${esc(t("cmp.secDown"))}"${last ? " disabled" : ""}>↓</button>
          <button type="button" class="icon-btn icon-btn-light" data-act="dup" title="${esc(t("cmp.secDup"))}" aria-label="${esc(t("cmp.secDup"))}">⧉</button>
          <button type="button" class="icon-btn icon-btn-light" data-act="del" title="${esc(t("cmp.secDel"))}" aria-label="${esc(t("cmp.secDel"))}">✕</button>
        </span>
      </header>
      <div class="cmp-sec-grid">
        <div class="field"><label>${esc(t("cmp.secDur"))}</label><input type="number" data-f="duration_sec" min="2" max="600" step="1" value="${sec.duration_sec}" /></div>
        <div class="field"><label title="${esc(t("cmp.secPhraseTip"))}">${esc(t("cmp.secPhrase"))} <output data-o="phrases">${esc(t("cmp.secPhrases", { n: phraseCount(sec) }))}</output></label><select data-f="phrase_sec">${optionsHtml(phraseChoices, "", sec.phrase_sec)}</select></div>
        <div class="field"><label>${esc(t("cmp.secMode"))}</label><select data-f="variation_mode">${optionsHtml(VAR_MODES, "vm.", sec.variation_mode)}</select></div>
        <div class="field"><label>${esc(t("cmp.secContour"))}</label><select data-f="contour">${optionsHtml(CONTOURS, "ct.", sec.contour)}</select></div>
        <div class="field"><label>${esc(t("cmp.secRhythm"))}</label><select data-f="rhythm_style">${optionsHtml(RHYTHMS, "rh.", sec.rhythm_style)}</select></div>
        <div class="field"><label>${esc(t("cmp.secTransition"))}</label><select data-f="transition"${last ? " disabled" : ""}>${optionsHtml(["hold", "glide"], "cmp.tr.", sec.transition)}</select></div>
      </div>
      <details class="cmp-sec-more"${sec.open ? " open" : ""}>
        <summary>${esc(t("cmp.secMore"))}</summary>
        <div class="cmp-sec-grid">
          <div class="field"><label>${esc(t("cmp.secTranspose"))}</label><input type="number" data-f="transpose_semitones" min="-12" max="12" step="1" value="${sec.transpose_semitones}" /></div>
          <div class="field"><label>${esc(t("cmp.secDensity"))} <output>${fx(sec.density_scale, 1)}×</output></label><input type="range" data-f="density_scale" min="0.5" max="2" step="0.1" value="${sec.density_scale}" /></div>
          <div class="field"><label>${esc(t("cmp.secRegLow"))}</label><input type="number" data-f="register_low_midi" min="48" max="72" step="1" value="${sec.register_low_midi}" /></div>
          <div class="field"><label>${esc(t("cmp.secRegHigh"))}</label><input type="number" data-f="register_high_midi" min="60" max="92" step="1" value="${sec.register_high_midi}" /></div>
          <label class="cmp-check"><input type="checkbox" data-f="invert_harmony"${sec.invert_harmony ? " checked" : ""} /> <span>${esc(t("cmp.secInvert"))}</span></label>
        </div>
        <div class="cmp-sec-grid">${delta}</div>
        <p class="cmp-hint">${esc(t("cmp.secDeltaHint"))}</p>
      </details>
    </article>`;
  }

  function renderPlan() {
    const secs = C.plan.sections;
    $("cmpPlanEmpty").hidden = secs.length > 0;
    $("cmpSections").innerHTML = secs.map(sectionCardHtml).join("");
    $("cmpBpm").value = C.plan.bpm;
    $("cmpSeed").value = C.plan.seed;
    $("cmpTimbre").value = C.plan.timbre;
    renderPlanSummary();
    updateLabAddButton();
  }

  function renderPlanSummary() {
    const secs = C.plan.sections;
    const tot = planTotals();
    const el = $("cmpTotal");
    el.textContent = secs.length ? t("cmp.totalVal", { len: mmss(tot.sec), n: secs.length, p: tot.phrases }) : "–";
    el.classList.toggle("is-over", tot.sec > MAX_TOTAL_SEC);
    let cursor = 0;
    $("cmpTimeline").innerHTML = secs
      .map((s, i) => {
        const start = cursor;
        cursor += Number(s.duration_sec) || 0;
        return `<button type="button" role="listitem" class="cmp-tl-seg" data-sec="${s.id}" style="flex-grow:${Math.max(1, Number(s.duration_sec) || 1)};--sec:${secColor(i)}" title="${esc(`${s.name} · ${mmss(start)}–${mmss(cursor)}`)}"><b>${esc(s.name)}</b><span>${mmss(start)}</span></button>`;
      })
      .join("");
    $("cmpTimeline").hidden = !secs.length;
    $("cmpGenerate").disabled = !secs.length;
    $("cmpClear").hidden = !secs.length;
    $("cmpResStale").hidden = !(C.result && C.resultSig !== planSignature());
  }

  function planChanged(structural) {
    if (structural) renderPlan();
    else renderPlanSummary();
    savePlan();
  }

  function onSectionField(e) {
    const el = e.target;
    const field = el.getAttribute("data-f");
    const card = el.closest("[data-sec]");
    if (!field || !card) return;
    const sec = C.plan.sections.find((s) => s.id === Number(card.getAttribute("data-sec")));
    if (!sec) return;
    let value;
    if (el.type === "checkbox") value = el.checked;
    else if (el.type === "number" || el.type === "range" || field === "phrase_sec") {
      value = Number(el.value);
      if (!Number.isFinite(value)) return;
      if (el.min !== "" && e.type === "change") value = clamp(value, Number(el.min), Number(el.max));
      if (e.type === "change" && el.type === "number") el.value = value;
    } else value = el.value;
    sec[field] = value;
    if (field === "register_low_midi" && sec.register_high_midi < value + 7) sec.register_high_midi = Math.min(92, value + 12);
    const out = el.closest(".field") && el.closest(".field").querySelector("output:not([data-o])");
    if (out) out.textContent = field === "density_scale" ? `${fx(value, 1)}×` : signed(value, 2);
    const phrases = card.querySelector('[data-o="phrases"]');
    if (phrases) phrases.textContent = t("cmp.secPhrases", { n: phraseCount(sec) });
    planChanged(field === "kind" || (field === "register_low_midi" && e.type === "change"));
  }

  function onSectionAction(e) {
    const seg = e.target.closest(".cmp-sec-more > summary");
    if (seg) {
      const card = seg.closest("[data-sec]");
      const sec = C.plan.sections.find((s) => s.id === Number(card.getAttribute("data-sec")));
      if (sec) sec.open = !seg.parentElement.open;
      return;
    }
    const btn = e.target.closest("[data-act]");
    if (!btn) return;
    const card = btn.closest("[data-sec]");
    const secs = C.plan.sections;
    const i = secs.findIndex((s) => s.id === Number(card.getAttribute("data-sec")));
    if (i < 0) return;
    const act = btn.getAttribute("data-act");
    if (act === "del") secs.splice(i, 1);
    else if (act === "up" && i > 0) secs.splice(i - 1, 0, secs.splice(i, 1)[0]);
    else if (act === "down" && i < secs.length - 1) secs.splice(i + 1, 0, secs.splice(i, 1)[0]);
    else if (act === "dup") {
      const copy = Object.assign({}, secs[i], { id: C.plan.nextId++, name: `${secs[i].name}′` });
      secs.splice(i + 1, 0, copy);
    } else if (act === "edit") {
      C.lab.editId = secs[i].id;
      setLabWeights(secs[i].pc_weights || C.lab.w, { immediate: true });
      updateLabAddButton();
      $("cmp-lab").scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    planChanged(true);
  }

  function fitPlan() {
    const target = clamp(Number($("cmpFitSec").value) || 0, 4, MAX_TOTAL_SEC);
    const tot = planTotals().sec;
    if (!C.plan.sections.length || !(tot > 0)) {
      toast(t("cmp.toast.needPlan"), "error");
      return;
    }
    const k = target / tot;
    C.plan.sections.forEach((s) => {
      s.duration_sec = Math.max(2, Math.round(s.duration_sec * k));
    });
    // Put the rounding remainder on the longest section so the total is exact.
    const diff = Math.round(target - planTotals().sec);
    if (diff) {
      const longest = C.plan.sections.reduce((a, s) => (s.duration_sec > a.duration_sec ? s : a));
      longest.duration_sec = Math.max(2, longest.duration_sec + diff);
    }
    planChanged(true);
    toast(t("cmp.toast.fitDone", { len: mmss(planTotals().sec) }), "success");
  }

  function savePlan() {
    try {
      window.sessionStorage.setItem(STORE_KEY, JSON.stringify({ plan: C.plan, lab: C.lab.w }));
    } catch (err) {
      /* storage unavailable: the plan lives for this page view only */
    }
  }

  function loadPlan() {
    try {
      const saved = JSON.parse(window.sessionStorage.getItem(STORE_KEY) || "null");
      if (saved && saved.plan && Array.isArray(saved.plan.sections)) C.plan = Object.assign(C.plan, saved.plan);
      if (saved && Array.isArray(saved.lab) && saved.lab.length === 12) C.lab.w = saved.lab.map(Number);
    } catch (err) {
      /* unreadable entry: start with an empty plan */
    }
  }

  /* =======================================================================
     Step 4: generation, playback, piano roll, exports
     ======================================================================= */
  function sectionPayload(sec) {
    const out = {
      name: sec.name || "",
      kind: sec.kind,
      duration_sec: Number(sec.duration_sec),
      phrase_sec: Number(sec.phrase_sec),
      transition: sec.transition,
      variation_mode: sec.variation_mode,
      contour: sec.contour,
      rhythm_style: sec.rhythm_style,
      transpose_semitones: Math.round(sec.transpose_semitones),
      invert_harmony: !!sec.invert_harmony,
      register_low_midi: Math.round(sec.register_low_midi),
      register_high_midi: Math.round(sec.register_high_midi),
      density_scale: Number(sec.density_scale),
      delta_f3: Number(sec.delta_f3),
      delta_f4: Number(sec.delta_f4),
      delta_f5: Number(sec.delta_f5),
      delta_f6: Number(sec.delta_f6),
    };
    if (sec.kind === "manual") out.pc_weights = sec.pc_weights;
    else Object.assign(out, { audio_id: sec.audio_id, start_sec: sec.start_sec, end_sec: sec.end_sec });
    return out;
  }

  async function generatePiece() {
    const secs = C.plan.sections;
    if (!secs.length) {
      toast(t("cmp.toast.needPlan"), "error");
      return;
    }
    if (secs.some(sectionMissing)) {
      toast(t("cmp.secMissing"), "error");
      return;
    }
    if (planTotals().sec > MAX_TOTAL_SEC) {
      toast(t("cmp.toast.tooLong", { max: MAX_TOTAL_SEC }), "error");
      return;
    }
    pauseComposer();
    const btn = $("cmpGenerate");
    const label = btn.querySelector("span");
    label.textContent = t("cmp.generating");
    try {
      const data = await withLoading(btn, () =>
        apiFetch("/api/composer/generate", {
          method: "POST",
          body: JSON.stringify({
            sections: secs.map(sectionPayload),
            bpm: Number(C.plan.bpm),
            seed: Math.round(C.plan.seed),
            lead_timbre: C.plan.timbre,
            chord: ComposerChords.payload() || undefined,
          }),
        })
      );
      C.result = data;
      C.resultSig = planSignature();
      C.audioCache.forEach((url) => URL.revokeObjectURL(url));
      C.audioCache.clear();
      const a = $("cmpAudio");
      a.removeAttribute("src");
      a.load();
      renderResult();
      renderPrompt();
      toast(t("cmp.toast.genOk", { len: mmss(data.total_duration_sec), f: fx(data.verification.melody_fidelity_pct, 1) }), "success");
      $("cmp-result").scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (err) {
      toast(t("cmp.toast.genFail", { msg: err.message }), "error");
    } finally {
      label.textContent = t("cmp.generate");
    }
  }

  function renderResult() {
    const r = C.result;
    $("cmpResEmpty").hidden = !!r;
    $("cmpResBody").hidden = !r;
    ComposerChords.renderResult(r);
    if (!r) return;
    const v = r.verification || {};
    const g = r.creative_guide || {};
    $("cmpResStale").hidden = C.resultSig === planSignature();
    $("cmpResStats").innerHTML = [
      [t("cmp.st.fidelity"), `${fx(v.melody_fidelity_pct, 1)}%`, t("cmp.st.fidelityTip")],
      [t("cmp.st.arr"), `${fx(v.arrangement_fidelity_pct, 1)}%`, ""],
      [t("cmp.st.len"), mmss(r.total_duration_sec), ""],
      [t("cmp.st.notes"), String(g.n_melody_notes || (r.lead_melody || []).length), ""],
      [t("cmp.st.range"), g.pitch_range || "–", ""],
      [t("cmp.st.time"), `${Math.round(r.generation_latency_ms || 0)} ms`, ""],
    ]
      .map(([k, val, tip]) => `<div class="stat-box"${tip ? ` title="${esc(tip)}"` : ""}><div class="stat-lbl">${esc(k)}</div><div class="stat-val">${esc(val)}</div></div>`)
      .join("");

    $("cmpResTable").innerHTML = (r.sections || [])
      .map((s, i) => {
        const src =
          s.kind === "manual" ? t("cmp.secKind.manual") : `${t(`cmp.secKind.${s.kind}`)} · ${s.file_name || ""} ${mmss(s.source_start_sec)}–${mmss(s.source_end_sec)}`;
        const uniq = (list) => list.filter((x, k) => k === 0 || x !== list[k - 1]);
        return `<tr>
          <td><i class="cmp-dot" style="background:${secColor(i)}"></i>${esc(s.name)}</td>
          <td>${mmss(s.start_sec)}–${mmss(s.end_sec)}</td>
          <td>${esc(src)}</td>
          <td>${dictVal(s.target_forces_norm, 4).toFixed(3)} / ${dictVal(s.target_forces_norm, 5).toFixed(3)} / ${signed(s.H_delta_target, 3)}</td>
          <td>${dictVal(s.melody_forces_norm, 4).toFixed(3)} / ${dictVal(s.melody_forces_norm, 5).toFixed(3)}</td>
          <td>${fx(s.melody_fidelity_pct, 1)}%</td>
          <td>${esc(uniq((s.keys || []).map((k) => I18N.music(k))).join(" → "))}</td>
          <td class="cmp-chords">${esc(uniq(s.chords || []).join(" – "))}</td>
        </tr>`;
      })
      .join("");

    const timbre = encodeURIComponent(C.plan.timbre);
    $("cmpExports").innerHTML = EXPORTS.map(
      (fmt) =>
        `<a class="option-chip" href="/api/compose/export/${encodeURIComponent(r.composition_id)}/${fmt}?lead_timbre=${timbre}" download>${esc(t(`cmp.ex.${fmt}`))}</a>`
    ).join("");

    C.rollCache = null;
    $("cmpSeek").value = 0;
    updateClock();
    drawRoll();
  }

  async function loadMix(mix) {
    const r = C.result;
    if (!r || !r.audio_urls || !r.audio_urls[mix]) return false;
    const url = `${r.audio_urls[mix]}&lead_timbre=${encodeURIComponent(C.plan.timbre)}`;
    const a = $("cmpAudio");
    if (a.getAttribute("data-url") === url && a.getAttribute("src")) return true;
    const token = ++C.audioToken;
    let objectUrl = C.audioCache.get(url);
    if (!objectUrl) {
      beginBusy();
      try {
        // The synthesis endpoint sends no byte ranges: play from a Blob so seeking works.
        const res = await fetch(url);
        if (!res.ok) throw new Error(await readError(res));
        objectUrl = URL.createObjectURL(await res.blob());
        C.audioCache.set(url, objectUrl);
      } finally {
        endBusy();
      }
    }
    if (token !== C.audioToken) return false;
    const at = a.currentTime || 0;
    a.setAttribute("data-url", url);
    a.src = objectUrl;
    await new Promise((resolve) => {
      a.addEventListener("loadedmetadata", resolve, { once: true });
      a.addEventListener("error", resolve, { once: true });
    });
    try {
      a.currentTime = Math.min(at, Math.max(0, (a.duration || at) - 0.05));
    } catch (err) {
      /* keep the start of the file */
    }
    return true;
  }

  async function togglePlayResult() {
    const a = $("cmpAudio");
    if (!C.result) return;
    if (!a.paused) {
      a.pause();
      return;
    }
    stopRangePlay();
    try {
      if (!(await withLoading($("cmpPlay"), () => loadMix(C.mix)))) return;
      if (a.duration && a.currentTime >= a.duration - 0.05) a.currentTime = 0;
      await a.play();
    } catch (err) {
      toast(t("cmp.toast.genFail", { msg: err.message }), "error");
    }
  }

  async function setMix(mix) {
    C.mix = mix;
    document.querySelectorAll("[data-cmp-mix]").forEach((btn) => {
      const on = btn.getAttribute("data-cmp-mix") === mix;
      btn.classList.toggle("is-active", on);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
    });
    const a = $("cmpAudio");
    const wasPlaying = !a.paused;
    if (!a.getAttribute("src") && !wasPlaying) return;
    try {
      if ((await loadMix(mix)) && wasPlaying) await a.play();
    } catch (err) {
      toast(t("cmp.toast.genFail", { msg: err.message }), "error");
    }
  }

  function resultTime() {
    return $("cmpAudio").currentTime || 0;
  }

  function seekResult(sec) {
    const a = $("cmpAudio");
    const dur = (C.result && C.result.total_duration_sec) || 0;
    const tt = clamp(sec, 0, dur);
    const apply = () => {
      try {
        a.currentTime = tt;
      } catch (err) {
        /* not loaded yet */
      }
      updateClock();
      drawRoll();
    };
    if (!a.getAttribute("src")) loadMix(C.mix).then(apply, () => {});
    else apply();
  }

  function updateClock() {
    const dur = (C.result && C.result.total_duration_sec) || 0;
    const now = resultTime();
    $("cmpClock").textContent = `${mmss(now)} / ${mmss(dur)}`;
    if (document.activeElement !== $("cmpSeek")) $("cmpSeek").value = dur > 0 ? Math.round((now / dur) * 1000) : 0;
    const playing = !$("cmpAudio").paused;
    $("cmpPlayIcon").setAttribute("href", playing ? "#i-pause" : "#i-play");
    $("cmpPlay").setAttribute("aria-label", t(playing ? "cmp.pause" : "cmp.play"));
  }

  function rollLayout(W, H) {
    const padL = 34;
    const padR = 10;
    const bandH = 20;
    const stripH = 58;
    const axisH = 16;
    return { padL, padR, bandH, stripH, axisH, notesTop: bandH + 6, notesBottom: H - axisH - stripH - 10, stripTop: H - axisH - stripH, plotW: W - padL - padR };
  }

  function paintRoll(ctx, W, H) {
    const r = C.result;
    const L = rollLayout(W, H);
    const dur = r.total_duration_sec || 1;
    const x = (sec) => L.padL + (sec / dur) * L.plotW;
    ctx.fillStyle = "#000000";
    ctx.fillRect(0, 0, W, H);

    // Section bands
    (r.sections || []).forEach((s, i) => {
      const x0 = x(s.start_sec);
      const x1 = x(s.end_sec);
      ctx.fillStyle = withAlpha(secColor(i), 0.1);
      ctx.fillRect(x0, L.bandH, x1 - x0, H - L.axisH - L.bandH);
      ctx.fillStyle = secColor(i);
      ctx.fillRect(x0, 0, Math.max(1, x1 - x0 - 1), L.bandH - 4);
      ctx.fillStyle = "#000000";
      ctx.font = viewFont(11, 700);
      ctx.save();
      ctx.beginPath();
      ctx.rect(x0, 0, x1 - x0, L.bandH);
      ctx.clip();
      ctx.fillText(s.name, x0 + 5, 12);
      ctx.restore();
    });

    // Notes: chord tones faint, lead melody solid
    const lead = r.lead_melody || [];
    const chordNotes = [];
    (r.chord_events || []).forEach((ch) => (ch.midi_notes || []).forEach((m) => chordNotes.push({ midi: m, start: ch.start_sec, end: ch.end_sec, sec: ch.section_index })));
    const midis = lead.map((n) => n.midi).concat(chordNotes.map((n) => n.midi));
    const lo = Math.min.apply(null, midis.length ? midis : [55]) - 1;
    const hi = Math.max.apply(null, midis.length ? midis : [79]) + 1;
    const rowH = (L.notesBottom - L.notesTop) / Math.max(1, hi - lo + 1);
    const y = (midi) => L.notesBottom - (midi - lo + 1) * rowH;
    ctx.font = viewFont(10);
    ctx.fillStyle = "rgba(255,255,255,0.4)";
    for (let m = Math.ceil(lo / 12) * 12; m <= hi; m += 12) {
      ctx.fillRect(L.padL, Math.round(y(m) + rowH), L.plotW, 1);
      ctx.fillText(`C${m / 12 - 1}`, 6, y(m) + rowH + 3);
    }
    chordNotes.forEach((n) => {
      ctx.fillStyle = "rgba(255,255,255,0.16)";
      ctx.fillRect(x(n.start), y(n.midi), Math.max(1, x(n.end) - x(n.start) - 1), Math.max(1.5, rowH - 1));
    });
    lead.forEach((n) => {
      ctx.fillStyle = secColor(n.section_index || 0);
      ctx.fillRect(x(n.start_sec), y(n.midi), Math.max(1.5, x(n.end_sec) - x(n.start_sec) - 0.5), Math.max(2, rowH - 0.5));
    });

    // Lower strip: target (line) and achieved (bars) F5 and F4 for every phrase
    const rows = (r.verification && r.verification.per_window) || [];
    let vmax = 0.2;
    rows.forEach((pw) => [4, 5].forEach((b) => (vmax = Math.max(vmax, dictVal(pw.target_forces_norm, b), dictVal(pw.melody_forces_norm, b)))));
    const sy = (v) => L.stripTop + L.stripH - (v / vmax) * (L.stripH - 4);
    ctx.fillStyle = "rgba(255,255,255,0.06)";
    ctx.fillRect(L.padL, L.stripTop, L.plotW, L.stripH);
    rows.forEach((pw) => {
      const x0 = x(pw.start_sec);
      const half = Math.max(1, (x(pw.end_sec) - x0 - 2) / 2);
      [5, 4].forEach((b, k) => {
        const bx = x0 + 1 + k * half;
        ctx.fillStyle = withAlpha(BALANCE_COLORS[b], 0.55);
        const top = sy(dictVal(pw.melody_forces_norm, b));
        ctx.fillRect(bx, top, Math.max(1, half - 1), L.stripTop + L.stripH - top);
        ctx.fillStyle = BALANCE_COLORS[b];
        ctx.fillRect(bx - 1, Math.round(sy(dictVal(pw.target_forces_norm, b))) - 1, half + 1, 2);
      });
    });
    ctx.fillStyle = BALANCE_COLORS[5];
    ctx.font = viewFont(10, 600);
    ctx.fillText("F5", 6, L.stripTop + 12);
    ctx.fillStyle = BALANCE_COLORS[4];
    ctx.fillText("F4", 6, L.stripTop + 26);

    // Time axis
    const step = niceCeil(dur / 10, [1, 2, 5, 10, 15, 30, 60, 120]);
    ctx.fillStyle = "rgba(255,255,255,0.5)";
    ctx.font = viewFont(10);
    ctx.textAlign = "center";
    for (let s = 0; s <= dur + 1e-6; s += step) ctx.fillText(mmss(s), clamp(x(s), L.padL + 8, W - 14), H - 3);
    ctx.textAlign = "left";
  }

  function drawRoll() {
    const canvas = $("cmpRollCanvas");
    if (!canvas || !C.result || canvas.offsetParent === null) return;
    const { ctx, W, H } = setupCanvas(canvas);
    if (!C.rollCache || C.rollCache.width !== canvas.width || C.rollCache.height !== canvas.height) {
      const off = document.createElement("canvas");
      off.width = canvas.width;
      off.height = canvas.height;
      const octx = off.getContext("2d");
      octx.setTransform(canvas.width / W, 0, 0, canvas.height / H, 0, 0);
      paintRoll(octx, W, H);
      C.rollCache = off;
    }
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.drawImage(C.rollCache, 0, 0);
    ctx.restore();
    const L = rollLayout(W, H);
    const dur = C.result.total_duration_sec || 1;
    const cx = L.padL + (resultTime() / dur) * L.plotW;
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(Math.round(cx), 0, 1.5, H - L.axisH);
  }

  /** One animation loop for both players of this page. */
  function startLoop() {
    if (C.raf) return;
    const tick = () => {
      C.raf = 0;
      const res = $("cmpAudio");
      const src = $("cmpSrcAudio");
      if (!res.paused) {
        updateClock();
        drawRoll();
      }
      if (!src.paused) {
        if (src.currentTime >= C.range.b) {
          stopRangePlay();
        }
        drawRange();
      }
      if (!res.paused || !src.paused) C.raf = requestAnimationFrame(tick);
    };
    C.raf = requestAnimationFrame(tick);
  }

  /* =======================================================================
     Prompt builder
     ======================================================================= */
  function promptOptions() {
    const include = {};
    document.querySelectorAll("#cmpPrInclude [data-pr-inc]").forEach((el) => (include[el.getAttribute("data-pr-inc")] = el.checked));
    return { purpose: $("cmpPrPurpose").value, detail: $("cmpPrDetail").value, lang: $("cmpPrLang").value, include, timbre: C.plan.timbre };
  }

  function renderPrompt() {
    const opts = promptOptions();
    const audio = opts.purpose === "audio";
    $("cmpPrAudioNote").hidden = !audio;
    document.querySelectorAll("#cmpPrInclude [data-pr-inc]").forEach((el) => {
      const key = el.getAttribute("data-pr-inc");
      el.disabled = audio && key !== "principle" && key !== "chords";
    });
    const text = C.result ? window.buildComposerPrompt(C.result, opts) : "";
    $("cmpPrText").value = text;
    $("cmpPrCount").textContent = text ? t("cmp.pr.count", { n: text.length }) : "";
    $("cmpPrCopy").disabled = !text;
    $("cmpPrDownload").disabled = !text;
  }

  async function copyPrompt() {
    const el = $("cmpPrText");
    if (!el.value) return;
    try {
      await navigator.clipboard.writeText(el.value);
      toast(t("cmp.toast.copied"), "success");
    } catch (err) {
      el.focus();
      el.select();
      toast(t("cmp.toast.copyManual"), "info", 5000);
    }
  }

  function downloadPrompt() {
    const text = $("cmpPrText").value;
    if (!text) return;
    const url = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `fourier_balance_prompt_${(C.result && C.result.composition_id) || "piece"}.txt`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  }

  /* =======================================================================
     Wiring
     ======================================================================= */
  function redrawAll() {
    if (!inCompose()) return;
    drawRange();
    drawClock();
    drawPhasor();
    C.rollCache = null;
    drawRoll();
  }

  function rerenderForLang() {
    renderLabStatic();
    renderPcKeys();
    renderLab();
    renderTrackList();
    renderRangeLegend();
    renderRangeSummary();
    setRangePlayLabel(!$("cmpSrcAudio").paused);
    renderPlan();
    ComposerChords.render();
    renderResult();
    renderPrompt();
    redrawAll();
  }

  function bind() {
    document.addEventListener("click", (e) => {
      const viewBtn = e.target.closest("[data-view-btn]");
      if (viewBtn) {
        setView(viewBtn.getAttribute("data-view-btn"));
        return;
      }
      const go = e.target.closest("[data-goto-view]");
      if (go) {
        e.preventDefault();
        setView(go.getAttribute("data-goto-view"));
      }
    });

    // Step 1
    bindRangeCanvas();
    $("cmpTrackList").addEventListener("click", (e) => {
      const chip = e.target.closest("[data-track]");
      if (chip) switchTrack(chip.getAttribute("data-track"));
    });
    const onRangeInput = () => setRange(Number($("cmpRangeStart").value) || 0, Number($("cmpRangeEnd").value) || 0);
    $("cmpRangeStart").addEventListener("change", onRangeInput);
    $("cmpRangeEnd").addEventListener("change", onRangeInput);
    $("cmpRangeAll").onclick = () => setRange(0, srcDuration());
    $("cmpRangeWindow").onclick = () => {
      const win = selectedWindow();
      if (win) setRange(win.start_sec, win.end_sec);
    };
    $("cmpRangeNear").onclick = () => {
      const at = typeof playheadSec === "function" ? playheadSec() : 0;
      const a = clamp(at - 5, 0, Math.max(0, srcDuration() - 10));
      setRange(a, a + 10);
    };
    $("cmpRangePlay").onclick = toggleRangePlay;
    $("cmpSrcAudio").addEventListener("pause", () => {
      setRangePlayLabel(false);
      drawRange();
    });
    $("cmpSrcAudio").addEventListener("timeupdate", () => {
      // Fallback for throttled animation frames (background tab).
      if (!$("cmpSrcAudio").paused && $("cmpSrcAudio").currentTime >= C.range.b) stopRangePlay();
    });
    $("cmpAddFollow").onclick = () => addRangeSection("follow");
    $("cmpAddAverage").onclick = () => addRangeSection("average");
    $("cmpAddSplit").onclick = () => addSplitSections(Number($("cmpSplitN").value) || 4);
    $("cmpRangeToLab").onclick = () => {
      applyPreset("range");
      $("cmp-lab").scrollIntoView({ behavior: "smooth", block: "start" });
    };

    // Step 2
    bindClock();
    $("cmpPcKeys").addEventListener("click", (e) => {
      const key = e.target.closest("[data-pc]");
      if (!key) return;
      const pc = Number(key.getAttribute("data-pc"));
      const w = C.lab.w.slice();
      w[pc] = w[pc] > 0.02 ? 0 : 1;
      if (sum(w) <= 0) return;
      setLabWeights(w, { immediate: true });
      if (w[pc] > 0) state.synth.triggerNote(60 + pc, 0.6, 0.6, 0.3, 0);
    });
    $("cmpPcKeys").addEventListener("keydown", (e) => {
      const key = e.target.closest("[data-pc]");
      if (!key || (e.key !== "ArrowUp" && e.key !== "ArrowDown")) return;
      e.preventDefault();
      const pc = Number(key.getAttribute("data-pc"));
      const w = C.lab.w.slice();
      w[pc] = clamp(w[pc] + (e.key === "ArrowUp" ? 0.1 : -0.1), 0, 1);
      if (sum(w) > 0) setLabWeights(w);
    });
    document.querySelector(".cmp-transform").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-lab-op]");
      if (btn) labOp(btn.getAttribute("data-lab-op"));
    });
    $("cmpPresets").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-preset]");
      if (btn) applyPreset(btn.getAttribute("data-preset"));
    });
    $("cmpBalRows").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-focus]");
      if (!btn) return;
      C.lab.focus = Number(btn.getAttribute("data-focus"));
      renderLab();
    });
    $("cmpBalRows").addEventListener("input", (e) => {
      const slider = e.target.closest(".cmp-bal-slider");
      if (!slider || !C.lab.probe) return;
      const b = Number(slider.closest("[data-b]").getAttribute("data-b"));
      if (!C.lab.targets) C.lab.targets = six(C.lab.probe.forces_norm);
      C.lab.targets[b - 1] = Number(slider.value);
      C.lab.activeSlider = b;
      C.lab.focus = b;
      const mark = slider.parentElement.querySelector(".cmp-bal-target");
      mark.hidden = false;
      mark.style.left = `${(Number(slider.value) / BAL_SCALE_MAX) * 100}%`;
      scheduleProbe(90);
    });
    $("cmpBalRows").addEventListener("change", (e) => {
      if (!e.target.closest(".cmp-bal-slider")) return;
      C.lab.activeSlider = null;
      scheduleProbe(0);
      savePlan();
    });
    $("cmpStoreA").onclick = () => storeSlot("A");
    $("cmpStoreB").onclick = () => storeSlot("B");
    $("cmpBlend").addEventListener("input", blendSlots);
    $("cmpPlayChord").onclick = () => auditionLab("chord");
    $("cmpPlayArp").onclick = () => auditionLab("arp");
    $("cmpLabAdd").onclick = () => addLabSection(false);
    $("cmpLabAddNew").onclick = () => addLabSection(true);

    // Step 3
    $("cmpSections").addEventListener("input", onSectionField);
    $("cmpSections").addEventListener("change", onSectionField);
    $("cmpSections").addEventListener("click", onSectionAction);
    $("cmpTimeline").addEventListener("click", (e) => {
      const seg = e.target.closest("[data-sec]");
      const card = seg && document.querySelector(`.cmp-sec[data-sec="${seg.getAttribute("data-sec")}"]`);
      if (card) card.scrollIntoView({ behavior: "smooth", block: "center" });
    });
    $("cmpPlanEmpty").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-template]");
      if (btn) applyTemplate(btn.getAttribute("data-template"));
    });
    $("cmpBpm").addEventListener("change", () => {
      C.plan.bpm = clamp(Number($("cmpBpm").value) || 100, 40, 220);
      $("cmpBpm").value = C.plan.bpm;
      planChanged(false);
    });
    $("cmpSeed").addEventListener("change", () => {
      C.plan.seed = clamp(Math.round(Number($("cmpSeed").value) || 0), 0, 999999);
      $("cmpSeed").value = C.plan.seed;
      planChanged(false);
    });
    $("cmpSeedDice").onclick = () => {
      C.plan.seed = Math.floor(Math.random() * 99999) + 1;
      $("cmpSeed").value = C.plan.seed;
      planChanged(false);
    };
    $("cmpTimbre").addEventListener("change", () => {
      C.plan.timbre = $("cmpTimbre").value;
      savePlan();
      if (C.result) {
        // Timbre is applied at synthesis time: refresh links and reload the audio on next play.
        const a = $("cmpAudio");
        const wasPlaying = !a.paused;
        renderResult();
        renderPrompt();
        if (a.getAttribute("src")) loadMix(C.mix).then((ok) => ok && wasPlaying && a.play(), () => {});
      }
    });
    $("cmpFitBtn").onclick = fitPlan;
    $("cmpClear").onclick = () => {
      C.plan.sections = [];
      C.lab.editId = null;
      planChanged(true);
    };
    $("cmpGenerate").onclick = generatePiece;

    // Step 4
    $("cmpPlay").onclick = togglePlayResult;
    const audio = $("cmpAudio");
    audio.addEventListener("play", () => {
      updateClock();
      startLoop();
    });
    ["pause", "ended", "timeupdate", "seeked"].forEach((ev) =>
      audio.addEventListener(ev, () => {
        updateClock();
        drawRoll();
      })
    );
    $("cmpSeek").addEventListener("input", () => {
      const dur = (C.result && C.result.total_duration_sec) || 0;
      seekResult((Number($("cmpSeek").value) / 1000) * dur);
    });
    document.querySelector(".cmp-mix").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-cmp-mix]");
      if (btn) setMix(btn.getAttribute("data-cmp-mix"));
    });
    $("cmpRollCanvas").addEventListener("click", (e) => {
      if (!C.result) return;
      const r = e.currentTarget.getBoundingClientRect();
      const L = rollLayout(r.width, r.height);
      seekResult(((e.clientX - r.left - L.padL) / L.plotW) * C.result.total_duration_sec);
    });

    // Prompt
    ["cmpPrPurpose", "cmpPrDetail", "cmpPrLang"].forEach((id) => $(id).addEventListener("change", renderPrompt));
    $("cmpPrInclude").addEventListener("change", renderPrompt);
    $("cmpPrCopy").onclick = copyPrompt;
    $("cmpPrDownload").onclick = downloadPrompt;

    // Page-level events
    window.addEventListener("tethys:analysis", () => {
      if (inCompose()) refreshSource();
      else renderTrackList();
      if (C.plan.sections.length) renderPlan();
    });
    window.addEventListener("tethys:sessions", () => {
      renderTrackList();
      if (C.plan.sections.length) renderPlan();
    });
    window.addEventListener("tethys:langchange", rerenderForLang);
    window.addEventListener("resize", () => {
      clearTimeout(C.resizeTimer);
      C.resizeTimer = setTimeout(redrawAll, 120);
    });
    window.addEventListener("keydown", (e) => {
      if (!inCompose() || e.code !== "Space" || e.ctrlKey || e.metaKey || e.altKey) return;
      const tag = document.activeElement ? document.activeElement.tagName : "";
      if (["INPUT", "SELECT", "TEXTAREA", "BUTTON", "A", "SUMMARY", "CANVAS"].includes(tag)) return;
      if (!C.result) return;
      e.preventDefault();
      togglePlayResult();
    });
  }

  function init() {
    // The "add as new" button only exists while a plan section is being edited in the lab.
    const addNew = document.createElement("button");
    addNew.type = "button";
    addNew.id = "cmpLabAddNew";
    addNew.className = "btn-secondary-pill-compact";
    addNew.hidden = true;
    addNew.setAttribute("data-i18n", "cmp.labAdd");
    addNew.textContent = t("cmp.labAdd");
    $("cmpLabAdd").after(addNew);

    loadPlan();
    if (!C.plan.chord || typeof C.plan.chord !== "object") C.plan.chord = {};
    // Optional chord transition model of the plan (composer_chords.js).
    ComposerChords.init({ settings: C.plan.chord, onChange: () => planChanged(false), seek: seekResult, secColor });
    $("cmpPrLang").value = I18N.getLang();
    renderLabStatic();
    renderPcKeys();
    bind();
    renderPlan();
    renderResult();
    renderPrompt();
    C.ready = true;

    let wanted = "listen";
    try {
      const q = new URLSearchParams(window.location.search);
      if (q.get("view") === "compose" || /^#cmp-/.test(window.location.hash)) wanted = "compose";
    } catch (err) {
      /* malformed query string: stay on the listening page */
    }
    if (wanted === "compose") {
      setView("compose", { keepScroll: true, silent: true });
      const target = window.location.hash && document.querySelector(window.location.hash);
      if (target) target.scrollIntoView({ block: "start" });
    }
    scheduleProbe(0);
  }

  window.ComposerStudio = { setView, getView: () => document.body.dataset.view || "listen" };
  init();
})();
