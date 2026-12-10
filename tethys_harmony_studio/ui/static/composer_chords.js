/**
 * Tethys Harmony Studio - Composer Studio: optional chord transition model.
 *
 * Panel of the section plan (step 3) and the progression strip of the result
 * (step 4). The model itself lives in engine/chord_markov.py:
 *   GET    /api/composer/chord_models          learned tables and default settings
 *   POST   /api/composer/chord_model/table     transition table for the current settings
 *   POST   /api/composer/chord_model/learn     learn from MIDI files / import a JSON table
 *   GET    /api/composer/chord_model/{id}/export
 *   DELETE /api/composer/chord_model/{id}
 *
 * No probability is computed here: the table shown is the one the server will use.
 * composer.js owns the plan; it hands over the settings object and reads it back
 * through ComposerChords.payload() when a piece is generated.
 */
(function () {
  "use strict";

  const PC_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
  const DEFAULTS = { model: "off", weight: 1, decode: "sample", hold_prob: 0.2, dominant_share: 0.8, substitute_share: 0.3 };
  // Rows of the table view: held chord, the two classes of Meeus (2000), then the tritone.
  const INTERVAL_ORDER = [0, 5, 8, 9, 1, 2, 7, 3, 4, 10, 11, 6];
  const SEGMENT_BEATS = [1, 2, 4, 8];
  const CLASSES = ["dominant", "subdominant", "hold", "tritone"];

  const S = {
    cfg: Object.assign({}, DEFAULTS),
    onChange: () => {},
    seek: () => {},
    secColor: () => "#888",
    learned: [],
    rows: null,
    token: 0,
    timer: null,
    lastResult: null,
  };

  const t = (key, vars) => window.I18N.t(key, vars);
  const pct = (v) => `${Math.round(Number(v) * 100)}%`;
  const isOn = () => S.cfg.model !== "off";
  const learnedOf = (id) => S.learned.find((m) => m.id === id);

  function modelName(id) {
    if (id === "functional") return t("cmp.ch.m.functional");
    const m = learnedOf(id);
    return m ? m.name : t("cmp.ch.off");
  }

  function clockOf(sec) {
    const s = Math.max(0, Math.floor(Number(sec) || 0));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  }

  /* ---- Panel ---- */
  function renderModelSelect() {
    const opts = [
      ["off", t("cmp.ch.m.off")],
      ["functional", t("cmp.ch.m.functional")],
    ].concat(S.learned.map((m) => [m.id, t("cmp.ch.m.learned", { name: m.name })]));
    $("cmpChModel").innerHTML = opts
      .map(([v, label]) => `<option value="${esc(v)}"${v === S.cfg.model ? " selected" : ""}>${esc(label)}</option>`)
      .join("");
  }

  function renderLearnedList() {
    $("cmpChModels").innerHTML = S.learned
      .map(
        (m) => `<li>
          <strong>${esc(m.name)}</strong>
          <span>${esc(t("cmp.ch.learnedMeta", { n: m.n_transitions || 0, f: m.n_files || 0 }))}</span>
          <a href="/api/composer/chord_model/${encodeURIComponent(m.id)}/export" download>${esc(t("cmp.ch.export"))}</a>
          <button type="button" data-ch-remove="${esc(m.id)}">${esc(t("cmp.ch.remove"))}</button>
        </li>`
      )
      .join("");
  }

  function renderControls() {
    const c = S.cfg;
    const on = isOn();
    document.querySelectorAll("#cmpHarmony [data-ch-on]").forEach((el) => (el.hidden = !on));
    document.querySelectorAll("#cmpHarmony [data-ch-rule]").forEach((el) => (el.hidden = c.model !== "functional"));
    $("cmpChTable").hidden = !on;
    $("cmpChBestNote").hidden = !(on && c.decode === "best");
    $("cmpChDecode").value = c.decode;
    $("cmpChWeight").value = c.weight;
    $("cmpChHold").value = c.hold_prob;
    $("cmpChDom").value = c.dominant_share;
    $("cmpChSub").value = c.substitute_share;
    $("cmpChWeightOut").textContent = Number(c.weight).toFixed(1);
    $("cmpChHoldOut").textContent = pct(c.hold_prob);
    $("cmpChDomOut").textContent = pct(c.dominant_share);
    $("cmpChSubOut").textContent = pct(c.substitute_share);
    const state = $("cmpChState");
    state.textContent = on ? modelName(c.model) : t("cmp.ch.off");
    state.classList.toggle("is-on", on);
  }

  function renderBars() {
    const box = $("cmpChBars");
    if (!S.rows || !isOn()) {
      box.innerHTML = "";
      return;
    }
    const from = $("cmpChFrom").value === "minor" ? "minor" : "major";
    const cell = (k, q) => S.rows.find((r) => r.from_quality === from && r.interval === k && r.to_quality === q);
    const totals = INTERVAL_ORDER.map((k) => (cell(k, "major").prob || 0) + (cell(k, "minor").prob || 0));
    const top = Math.max(0.0001, ...totals);
    const suffix = from === "minor" ? "m" : "";
    box.innerHTML = INTERVAL_ORDER.map((k, i) => {
      const maj = cell(k, "major");
      const min = cell(k, "minor");
      // The class of a row is that of the motion that keeps the chord quality.
      const cls = (from === "minor" ? min : maj).motion_class;
      const tip = `${PC_NAMES[k]} ${(maj.prob * 100).toFixed(1)}% · ${PC_NAMES[k]}m ${(min.prob * 100).toFixed(1)}%`;
      return `<div class="cmp-chbar cmp-ch-${esc(cls)}" title="${esc(tip)}">
        <span class="cmp-chbar-name">${esc(t(`cmp.ch.iv.${k}`))}<small>C${suffix} → ${PC_NAMES[k]}</small></span>
        <span class="cmp-chbar-track"><i style="width:${((maj.prob / top) * 100).toFixed(1)}%"></i><i style="width:${((min.prob / top) * 100).toFixed(1)}%"></i></span>
        <span class="cmp-chbar-val">${(totals[i] * 100).toFixed(1)}%</span>
      </div>`;
    }).join("");
  }

  async function loadTable() {
    if (!isOn()) {
      S.rows = null;
      renderBars();
      return;
    }
    const token = ++S.token;
    try {
      const data = await apiFetch("/api/composer/chord_model/table", { method: "POST", body: JSON.stringify(payload()) });
      if (token !== S.token) return;
      S.rows = data.rows;
      renderBars();
    } catch (err) {
      if (token !== S.token) return;
      S.rows = null;
      renderBars();
    }
  }

  function scheduleTable() {
    window.clearTimeout(S.timer);
    S.timer = window.setTimeout(loadTable, 120);
  }

  function changed() {
    renderControls();
    scheduleTable();
    S.onChange();
  }

  async function refreshModels() {
    try {
      const data = await apiFetch("/api/composer/chord_models");
      S.learned = data.learned || [];
    } catch (err) {
      S.learned = [];
    }
    if (S.cfg.model !== "off" && S.cfg.model !== "functional" && !learnedOf(S.cfg.model)) {
      // A learned table lives in the memory of the server and is gone after a restart.
      S.cfg.model = "off";
      toast(t("cmp.ch.toast.gone"), "info");
      S.onChange();
    }
    render();
  }

  async function learnFromFiles(fileList) {
    const files = Array.from(fileList || []);
    if (!files.length) return;
    const form = new FormData();
    files.forEach((f) => form.append("files", f, f.name));
    form.append("segment_beats", $("cmpChSeg").value);
    form.append("name", files.length === 1 ? files[0].name.replace(/\.[^.]+$/, "") : "");
    try {
      const data = await withLoading($("cmpChLearn"), async () => {
        // Multipart upload: the browser sets the content type, so apiFetch is not used.
        const res = await fetch("/api/composer/chord_model/learn", { method: "POST", body: form });
        if (!res.ok) throw new Error(await readError(res));
        return res.json();
      });
      S.learned = data.learned || [];
      const added = (data.added || [])[data.added.length - 1];
      if (added) {
        S.cfg.model = added.id;
        toast(t("cmp.ch.toast.learned", { name: added.name, n: added.n_transitions || 0, f: added.n_files || 0 }), "success");
        const skipped = (added.failed_files || []).length;
        if (skipped) toast(t("cmp.ch.toast.skipped", { n: skipped }), "info");
      }
      render();
      S.onChange();
    } catch (err) {
      toast(t("cmp.ch.toast.fail", { msg: err.message }), "error");
    }
  }

  async function removeModel(id) {
    try {
      const data = await apiFetch(`/api/composer/chord_model/${encodeURIComponent(id)}`, { method: "DELETE" });
      S.learned = data.learned || [];
    } catch (err) {
      return;
    }
    if (S.cfg.model === id) {
      S.cfg.model = "off";
      S.onChange();
    }
    render();
  }

  function render() {
    const seg = $("cmpChSeg");
    const segValue = seg.value || "2";
    seg.innerHTML = SEGMENT_BEATS.map(
      (n) => `<option value="${n}"${String(n) === segValue ? " selected" : ""}>${esc(n === 1 ? t("cmp.ch.seg1") : t("cmp.ch.segN", { n }))}</option>`
    ).join("");
    renderModelSelect();
    renderLearnedList();
    renderControls();
    scheduleTable();
    if (S.lastResult) renderResult(S.lastResult);
  }

  /* ---- Result strip ---- */
  function renderResult(result) {
    S.lastResult = result;
    const box = $("cmpChordPlan");
    const cp = result && result.chord_plan;
    box.hidden = !cp;
    if (!cp) {
      box.innerHTML = "";
      return;
    }
    const m = cp.model || {};
    const name = m.kind === "learned" ? m.name : t("cmp.ch.m.functional");
    const rows = result.window_blueprint || [];
    const chips = rows
      .map((wb, i) => {
        const cls = wb.chord_motion_class || "first";
        const secStart = i > 0 && rows[i - 1].section_index !== wb.section_index;
        const tip = t("cmp.ch.res.chipTip", {
          chord: wb.chord,
          cls: t(`cmp.ch.cls.${cls}`),
          fit: Number(wb.chord_fit || 0).toFixed(2),
          time: clockOf(wb.start_sec),
        });
        return `<button type="button" class="cmp-chchip cmp-ch-${esc(cls)}${secStart ? " is-sec-start" : ""}" data-ch-t="${Number(wb.start_sec)}" title="${esc(tip)}" style="box-shadow: inset 0 2px 0 ${esc(S.secColor(wb.section_index))}">${esc(wb.chord)}</button>`;
      })
      .join("");
    const mc = cp.motion_counts || {};
    const base = cp.baseline || {};
    const bc = base.motion_counts || {};
    const countsOf = (c) => t("cmp.ch.res.counts", { d: c.dominant || 0, s: c.subdominant || 0, h: c.hold || 0, o: (c.tritone || 0) + (c.parallel || 0) });
    const fid = result.verification ? Number(result.verification.melody_fidelity_pct || 0).toFixed(1) : "–";
    box.innerHTML = `
      <div class="cmp-chplan-head">
        <strong>${esc(t("cmp.ch.res.title"))}</strong>
        <span>${esc(t("cmp.ch.res.model", { name, w: Number(cp.weight).toFixed(1), decode: t(`cmp.ch.d.${cp.decode}`) }))}</span>
      </div>
      <div class="cmp-chplan-chips">${chips}</div>
      <div class="cmp-chplan-legend">${CLASSES.map((c) => `<span class="cmp-ch-${c}"><i></i>${esc(t(`cmp.ch.cls.${c}`))}</span>`).join("")}</div>
      <p>${esc(countsOf(mc))} · ${esc(t("cmp.ch.res.base", { counts: countsOf(bc) }))}</p>
      <p>${esc(t("cmp.ch.res.fid", { f: fid, b: Number(base.melody_fidelity_pct || 0).toFixed(1) }))}</p>`;
  }

  /* ---- Wiring ---- */
  function payload() {
    if (!isOn()) return null;
    const c = S.cfg;
    return {
      model: c.model,
      weight: Number(c.weight),
      decode: c.decode,
      hold_prob: Number(c.hold_prob),
      dominant_share: Number(c.dominant_share),
      substitute_share: Number(c.substitute_share),
    };
  }

  function bind() {
    $("cmpChModel").addEventListener("change", () => {
      S.cfg.model = $("cmpChModel").value;
      changed();
    });
    $("cmpChDecode").addEventListener("change", () => {
      S.cfg.decode = $("cmpChDecode").value === "best" ? "best" : "sample";
      changed();
    });
    [
      ["cmpChWeight", "weight"],
      ["cmpChHold", "hold_prob"],
      ["cmpChDom", "dominant_share"],
      ["cmpChSub", "substitute_share"],
    ].forEach(([id, key]) => {
      $(id).addEventListener("input", () => {
        S.cfg[key] = Number($(id).value);
        changed();
      });
    });
    $("cmpChFrom").addEventListener("change", renderBars);
    $("cmpChLearn").addEventListener("click", () => $("cmpChFiles").click());
    $("cmpChFiles").addEventListener("change", (e) => {
      learnFromFiles(e.target.files);
      e.target.value = "";
    });
    $("cmpChModels").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-ch-remove]");
      if (btn) removeModel(btn.dataset.chRemove);
    });
    $("cmpChordPlan").addEventListener("click", (e) => {
      const chip = e.target.closest("[data-ch-t]");
      if (chip) S.seek(Number(chip.dataset.chT));
    });
  }

  /**
   * @param {object} opts { settings, onChange, seek, secColor }
   *   settings: object kept by the caller (part of the saved plan); missing keys get defaults.
   */
  function init(opts) {
    S.cfg = Object.assign(opts.settings, Object.assign({}, DEFAULTS, opts.settings));
    S.onChange = opts.onChange || S.onChange;
    S.seek = opts.seek || S.seek;
    S.secColor = opts.secColor || S.secColor;
    bind();
    if (isOn()) $("cmpHarmony").open = true;
    render();
    refreshModels();
  }

  window.ComposerChords = { init, render, renderResult, payload };
})();
