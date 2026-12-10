/**
 * Tethys Harmony Studio - canvas renderers.
 *
 * Every view is drawn in CSS-pixel coordinates on a canvas whose backing store is
 * scaled by devicePixelRatio, so text and lines stay sharp at any width. The three
 * timeline views (1-3) and the piano roll share one left gutter and one time axis,
 * so a moment in time sits at the same x position in all of them.
 *
 * This file only draws. It reads the shared `state` object owned by studio.js and
 * the analysis payload returned by the server; it computes no musical quantities.
 */

const PITCH_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
const FIFTHS_ORDER = [0, 7, 2, 9, 4, 11, 6, 1, 8, 3, 10, 5];
const BLACK_KEYS = new Set([1, 3, 6, 8, 10]);
const BALANCE_COLORS = {
  1: "#00BBF9",
  2: "#FB5607",
  3: "#9B5DE5",
  4: "#FF4D6D",
  5: "#00F5D4",
  6: "#FFB703",
};
const QUALITY_COLORS = {
  RELIABLE: "#00F5D4",
  UNRELIABLE: "#FFB703",
  NOISE_DOMINATED: "#64748B",
};
const TUNING_COLORS = { just: "#9B5DE5", pythagorean: "#FF4D6D", "24tet": "#FFB703" };

const VIEW_FONT = '-apple-system, "SF Pro Text", "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif';
const TIME_GUTTER = 40;
const TIME_PAD_R = 10;
const AXIS_H = 18;

function viewFont(sizePx, weight) {
  return `${weight || 400} ${sizePx}px ${VIEW_FONT}`;
}

/** Size the backing store to the element's CSS box times devicePixelRatio. */
function setupCanvas(canvas) {
  const rect = canvas.getBoundingClientRect();
  const W = Math.max(60, Math.round(rect.width));
  const H = Math.max(40, Math.round(rect.height));
  const dpr = Math.min(2.5, window.devicePixelRatio || 1);
  const bw = Math.round(W * dpr);
  const bh = Math.round(H * dpr);
  if (canvas.width !== bw || canvas.height !== bh) {
    canvas.width = bw;
    canvas.height = bh;
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.textBaseline = "alphabetic";
  ctx.textAlign = "left";
  return { ctx, W, H };
}

function timeToX(tSec, dur, W) {
  return TIME_GUTTER + (tSec / Math.max(0.01, dur)) * (W - TIME_GUTTER - TIME_PAD_R);
}

function xToTime(x, dur, W) {
  const frac = (x - TIME_GUTTER) / Math.max(1, W - TIME_GUTTER - TIME_PAD_R);
  return Math.min(1, Math.max(0, frac)) * dur;
}

/**
 * Non-overlapping display cell of a window. When windows overlap (hop < length)
 * each window owns the span from its start to the next window's start.
 */
function windowCell(list, idx) {
  const w = list[idx];
  const next = list[idx + 1];
  let end = w.end_sec;
  if (next && next.start_sec > w.start_sec && next.start_sec < end) end = next.start_sec;
  return [w.start_sec, end];
}

function niceCeil(value, steps) {
  for (let i = 0; i < steps.length; i++) {
    if (value <= steps[i]) return steps[i];
  }
  return steps[steps.length - 1];
}

/** Round tick values from 0 to maxVal (maxVal comes from niceCeil). */
function axisTicks(maxVal) {
  const steps = [0.25, 0.2, 0.1, 0.05, 0.02, 0.01];
  let step = 0.01;
  for (let i = 0; i < steps.length; i++) {
    const n = maxVal / steps[i];
    if (n >= 3 - 1e-9 && Math.abs(n - Math.round(n)) < 1e-6) {
      step = steps[i];
      break;
    }
  }
  const out = [];
  for (let v = 0; v <= maxVal + 1e-9; v += step) out.push(Number(v.toFixed(4)));
  return out;
}

function formatAxisTime(sec, dur) {
  if (dur < 90) return `${Number(sec.toFixed(1))}s`;
  const m = Math.floor(sec / 60);
  const s = Math.round(sec - m * 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

function drawTimeAxis(ctx, dur, W, yTop, color) {
  const steps = [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600];
  const plotW = W - TIME_GUTTER - TIME_PAD_R;
  const target = Math.max(3, Math.floor(plotW / 90));
  let step = steps[steps.length - 1];
  for (let i = 0; i < steps.length; i++) {
    if (dur / steps[i] <= target) {
      step = steps[i];
      break;
    }
  }
  ctx.font = viewFont(10);
  ctx.fillStyle = color || "rgba(255,255,255,0.55)";
  ctx.strokeStyle = color || "rgba(255,255,255,0.3)";
  ctx.lineWidth = 1;
  ctx.textAlign = "center";
  for (let tSec = 0; tSec <= dur + 1e-6; tSec += step) {
    const x = timeToX(tSec, dur, W);
    ctx.beginPath();
    ctx.moveTo(x, yTop);
    ctx.lineTo(x, yTop + 4);
    ctx.stroke();
    const label = formatAxisTime(tSec, dur);
    const half = ctx.measureText(label).width / 2;
    ctx.fillText(label, Math.min(W - half - 1, Math.max(TIME_GUTTER + half - 6, x)), yTop + 15);
  }
  ctx.textAlign = "left";
}

/** Text that fits maxW, shortened with an ellipsis; empty string if nothing fits. */
function fitText(ctx, text, maxW) {
  if (!text || maxW < 8) return "";
  if (ctx.measureText(text).width <= maxW) return text;
  let out = String(text);
  while (out.length > 1 && ctx.measureText(out + "…").width > maxW) {
    out = out.slice(0, -1);
  }
  return out.length > 1 || ctx.measureText(out + "…").width <= maxW ? out + "…" : "";
}

function shortKeyName(name) {
  return String(name || "").replace(" Major", "").replace(" Minor", "m");
}

function withAlpha(hex, alpha) {
  const h = String(hex || "#2997ff").replace("#", "");
  if (h.length !== 6) return hex;
  const r = parseInt(h.slice(0, 2), 16);
  const g = parseInt(h.slice(2, 4), 16);
  const b = parseInt(h.slice(4, 6), 16);
  return `rgba(${r},${g},${b},${alpha})`;
}

function drawEmptyMessage(ctx, W, H, text, color) {
  ctx.font = viewFont(13);
  ctx.fillStyle = color || "rgba(255,255,255,0.5)";
  ctx.textAlign = "center";
  ctx.fillText(text, W / 2, H / 2 + 4);
  ctx.textAlign = "left";
}

function forcesOf(win) {
  const fn = (win && win.forces_norm) || {};
  return [1, 2, 3, 4, 5, 6].map((b) => Number(fn[b] !== undefined ? fn[b] : fn[String(b)] || 0));
}

/* =========================================================================
   View 1: waveform + chroma (static layer)
   ========================================================================= */
function view1Layout(H) {
  const top = 6;
  const bottom = H - AXIS_H;
  const waveH = Math.round((bottom - top) * 0.46);
  return { stripH: 4, waveTop: top, waveH, chromaTop: top + waveH + 6, chromaH: bottom - (top + waveH + 6), axisTop: bottom };
}

function drawView1WaveformAndChroma() {
  const canvas = document.getElementById("canvasWaveformBase");
  if (!canvas) return;
  const { ctx, W, H } = setupCanvas(canvas);
  ctx.fillStyle = "#000000";
  ctx.fillRect(0, 0, W, H);
  if (!state.views) return;

  const v1 = state.views.view1_waveform_chroma || {};
  const dur = Math.max(0.01, state.views.duration_sec || 1.0);
  const L = view1Layout(H);
  const wins = v1.windows || [];

  // Key-coloured window cells with a quality strip on top
  wins.forEach((w, idx) => {
    const [cs, ce] = windowCell(wins, idx);
    const x0 = timeToX(cs, dur, W);
    const x1 = timeToX(ce, dur, W);
    const matched = !state.filteredWindowIds || state.filteredWindowIds.has(w.window_id);
    ctx.fillStyle = matched ? withAlpha(w.key_color, 0.13) : "rgba(60,60,64,0.35)";
    ctx.fillRect(x0, L.waveTop, Math.max(1, x1 - x0 - 0.5), L.waveH);
    ctx.fillStyle = matched ? w.quality_color || "#00F5D4" : "#3f3f46";
    ctx.fillRect(x0, 0, Math.max(1, x1 - x0 - 0.5), L.stripH);
  });

  // Waveform min/max envelope and RMS line
  const l0 = v1.waveform_l0 || {};
  const times = l0.times || [];
  const mins = l0.min || [];
  const maxs = l0.max || [];
  const rmss = l0.rms || [];
  const midY = L.waveTop + L.waveH * 0.5;
  let peak = 0.05;
  for (let i = 0; i < times.length; i++) peak = Math.max(peak, Math.abs(maxs[i] || 0), Math.abs(mins[i] || 0));
  const ampScale = (L.waveH * 0.46) / peak;

  if (times.length > 0) {
    const colW = Math.max(1, (W - TIME_GUTTER - TIME_PAD_R) / times.length);
    ctx.fillStyle = "rgba(41, 151, 255, 0.5)";
    for (let i = 0; i < times.length; i++) {
      const x = timeToX(times[i], dur, W);
      const yTop = midY - maxs[i] * ampScale;
      const yBot = midY - mins[i] * ampScale;
      ctx.fillRect(x, yTop, colW + 0.4, Math.max(1, yBot - yTop));
    }
    ctx.strokeStyle = "rgba(255,255,255,0.9)";
    ctx.lineWidth = 1.1;
    ctx.beginPath();
    for (let i = 0; i < times.length; i++) {
      const x = timeToX(times[i], dur, W);
      const y = midY - (rmss[i] || 0) * ampScale;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }

  // Chroma heat map (rows: B at the top down to C)
  const cMat = v1.chroma_matrix || [];
  const cTimes = v1.chroma_times || [];
  if (cMat.length === 12 && cTimes.length > 0) {
    const nCols = cTimes.length;
    const plotW = W - TIME_GUTTER - TIME_PAD_R;
    const colW = plotW / nCols;
    const rowH = L.chromaH / 12.0;
    for (let pc = 0; pc < 12; pc++) {
      const row = cMat[pc] || [];
      const y = L.chromaTop + (11 - pc) * rowH;
      for (let c = 0; c < nCols; c++) {
        const val = row[c] || 0;
        if (val < 0.03) continue;
        ctx.fillStyle = `rgba(41, 151, 255, ${Math.min(1, val).toFixed(2)})`;
        ctx.fillRect(TIME_GUTTER + c * colW, y, colW + 0.5, rowH + 0.3);
      }
    }
    ctx.strokeStyle = "rgba(255,255,255,0.06)";
    ctx.lineWidth = 1;
    for (let pc = 1; pc < 12; pc++) {
      const y = Math.round(L.chromaTop + pc * rowH) + 0.5;
      ctx.beginPath();
      ctx.moveTo(TIME_GUTTER, y);
      ctx.lineTo(W - TIME_PAD_R, y);
      ctx.stroke();
    }
    ctx.font = viewFont(9);
    ctx.fillStyle = "rgba(255,255,255,0.55)";
    ctx.textAlign = "right";
    for (let pc = 0; pc < 12; pc++) {
      if (BLACK_KEYS.has(pc) && rowH < 12) continue;
      ctx.fillText(PITCH_NAMES[pc], TIME_GUTTER - 6, L.chromaTop + (11 - pc) * rowH + rowH * 0.5 + 3);
    }
    ctx.textAlign = "left";
  }

  // Gutter captions and time axis
  ctx.save();
  ctx.font = viewFont(10, 600);
  ctx.fillStyle = "rgba(255,255,255,0.5)";
  ctx.translate(11, L.waveTop + L.waveH * 0.5);
  ctx.rotate(-Math.PI / 2);
  ctx.textAlign = "center";
  ctx.fillText(t("v1.wave"), 0, 0);
  ctx.restore();
  ctx.save();
  ctx.font = viewFont(10, 600);
  ctx.fillStyle = "rgba(255,255,255,0.5)";
  ctx.translate(11, L.chromaTop + L.chromaH * 0.5);
  ctx.rotate(-Math.PI / 2);
  ctx.textAlign = "center";
  ctx.fillText(t("v1.chroma"), 0, 0);
  ctx.restore();

  drawTimeAxis(ctx, dur, W, L.axisTop);
}

/* View 1 overlay: selection, hover, loop range, brush and playhead (redrawn every frame). */
function drawWaveformOverlay(playheadSec) {
  const canvas = document.getElementById("canvasWaveformOverlay");
  if (!canvas) return;
  const { ctx, W, H } = setupCanvas(canvas);
  ctx.clearRect(0, 0, W, H);
  if (!state.views || !(state.views.duration_sec > 0)) return;

  const dur = state.views.duration_sec;
  const wins = (state.analysis && state.analysis.windows) || [];
  const bodyH = H - AXIS_H;

  if (state.loopWindowId !== null && wins[state.loopWindowId]) {
    const lw = wins[state.loopWindowId];
    const lx0 = timeToX(lw.start_sec, dur, W);
    const lx1 = timeToX(lw.end_sec, dur, W);
    ctx.fillStyle = "rgba(255, 183, 3, 0.14)";
    ctx.fillRect(lx0, 0, lx1 - lx0, bodyH);
    ctx.strokeStyle = "#FFB703";
    ctx.lineWidth = 1.5;
    ctx.setLineDash([5, 4]);
    ctx.strokeRect(lx0 + 0.5, 1, Math.max(2, lx1 - lx0 - 1), bodyH - 2);
    ctx.setLineDash([]);
  }

  if (state.hoverWindowId !== null && state.hoverWindowId !== state.selectedWindowId && wins[state.hoverWindowId]) {
    const hw = wins[state.hoverWindowId];
    const hx0 = timeToX(hw.start_sec, dur, W);
    const hx1 = timeToX(hw.end_sec, dur, W);
    ctx.fillStyle = "rgba(255,255,255,0.08)";
    ctx.fillRect(hx0, 0, hx1 - hx0, bodyH);
  }

  const sel = wins[state.selectedWindowId];
  if (sel) {
    const sx0 = timeToX(sel.start_sec, dur, W);
    const sx1 = timeToX(sel.end_sec, dur, W);
    ctx.fillStyle = "rgba(41, 151, 255, 0.10)";
    ctx.fillRect(sx0, 0, sx1 - sx0, bodyH);
    ctx.strokeStyle = "#2997ff";
    ctx.lineWidth = 2;
    ctx.strokeRect(sx0 + 1, 1, Math.max(2, sx1 - sx0 - 2), bodyH - 2);
    ctx.font = viewFont(10, 600);
    const tag = sel.label || `W${String(sel.window_id + 1).padStart(2, "0")}`;
    const tw = ctx.measureText(tag).width + 10;
    const tx = Math.min(W - tw - 2, sx0 + 1);
    ctx.fillStyle = "#2997ff";
    ctx.fillRect(tx, 5, tw, 16);
    ctx.fillStyle = "#000000";
    ctx.fillText(tag, tx + 5, 17);
  }

  if (state.brushDrag) {
    const bx0 = Math.max(TIME_GUTTER, Math.min(state.brushDrag.x0, state.brushDrag.x1));
    const bx1 = Math.min(W - TIME_PAD_R, Math.max(state.brushDrag.x0, state.brushDrag.x1));
    if (bx1 - bx0 >= 6) {
      ctx.fillStyle = "rgba(41, 151, 255, 0.26)";
      ctx.fillRect(bx0, 0, bx1 - bx0, bodyH);
      ctx.strokeStyle = "#2997ff";
      ctx.lineWidth = 1;
      ctx.strokeRect(bx0 + 0.5, 0.5, bx1 - bx0 - 1, bodyH - 1);
      ctx.font = viewFont(11, 600);
      ctx.fillStyle = "#ffffff";
      const label = `${xToTime(bx0, dur, W).toFixed(2)} – ${xToTime(bx1, dur, W).toFixed(2)} s`;
      ctx.fillText(label, Math.min(W - ctx.measureText(label).width - 4, bx0 + 6), bodyH - 8);
    }
  }

  const px = timeToX(Math.min(dur, Math.max(0, playheadSec || 0)), dur, W);
  ctx.strokeStyle = "#ffffff";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(px, 0);
  ctx.lineTo(px, bodyH);
  ctx.stroke();
  ctx.fillStyle = "#ffffff";
  ctx.beginPath();
  ctx.moveTo(px - 5, 0);
  ctx.lineTo(px + 5, 0);
  ctx.lineTo(px, 7);
  ctx.closePath();
  ctx.fill();
}

/* =========================================================================
   View 2: F1..F6 over time + delta-H arc
   ========================================================================= */
function drawView2FourierEvolution() {
  const canvas = document.getElementById("canvasFourierBase");
  if (!canvas) return;
  const { ctx, W, H } = setupCanvas(canvas);
  ctx.fillStyle = "#000000";
  ctx.fillRect(0, 0, W, H);
  if (!state.views) return;

  const v2 = state.views.view2_fourier_evolution || {};
  const dur = Math.max(0.01, state.views.duration_sec || 1.0);
  const centers = v2.window_centers_sec || [];
  if (centers.length === 0) return;
  const wins = (state.analysis && state.analysis.windows) || [];
  const hidden = state.hiddenBalances;
  const series = (b) => (v2.forces_norm && v2.forces_norm[`F${b}`]) || [];
  const iqrOf = (b) => (v2.forces_iqr && v2.forces_iqr[`F${b}_iqr`]) || [];

  const axisTop = H - AXIS_H;
  const arcH = Math.max(34, Math.round((axisTop - 8) * 0.24));
  const arcTop = axisTop - arcH;
  const arcMid = arcTop + arcH * 0.5;
  const plotTop = 10;
  const plotBot = arcTop - 12;
  const plotH = plotBot - plotTop;
  const xL = TIME_GUTTER;
  const xR = W - TIME_PAD_R;

  // Selected / hovered window bands behind the curves
  const band = (winId, fill) => {
    const w = wins[winId];
    if (!w) return;
    const x0 = timeToX(w.start_sec, dur, W);
    const x1 = timeToX(w.end_sec, dur, W);
    ctx.fillStyle = fill;
    ctx.fillRect(x0, plotTop - 4, Math.max(2, x1 - x0), axisTop - plotTop + 4);
  };
  if (state.hoverWindowId !== null && state.hoverWindowId !== state.selectedWindowId) band(state.hoverWindowId, "rgba(255,255,255,0.07)");
  band(state.selectedWindowId, "rgba(41,151,255,0.16)");

  const stacked = state.view2Streamgraph && centers.length >= 2;
  const visible = [1, 2, 3, 6, 4, 5].filter((b) => !hidden.has(b));

  // Vertical scale
  let yMax = 1.0;
  if (!stacked && state.view2AutoScale) {
    let peak = 0.05;
    visible.forEach((b) => {
      const arr = series(b);
      const iq = b === 5 || b === 4 ? iqrOf(b) : [];
      for (let i = 0; i < arr.length; i++) peak = Math.max(peak, (arr[i] || 0) + 0.5 * (iq[i] || 0));
    });
    yMax = niceCeil(peak * 1.08, [0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0]);
  }
  const yOf = (v) => plotBot - (Math.min(yMax, Math.max(0, v)) / yMax) * plotH;

  ctx.font = viewFont(10);
  ctx.lineWidth = 1;
  (stacked ? [0, 0.25, 0.5, 0.75, 1.0] : axisTicks(yMax)).forEach((val) => {
    const y = Math.round(yOf(val)) + 0.5;
    ctx.strokeStyle = val === 0 ? "rgba(255,255,255,0.28)" : "rgba(255,255,255,0.09)";
    ctx.beginPath();
    ctx.moveTo(xL, y);
    ctx.lineTo(xR, y);
    ctx.stroke();
    ctx.fillStyle = "rgba(255,255,255,0.55)";
    ctx.textAlign = "right";
    ctx.fillText(stacked ? `${Math.round(val * 100)}%` : String(val), xL - 6, y + 3);
  });
  ctx.textAlign = "left";

  if (stacked) {
    const totals = centers.map((_, idx) => Math.max(1e-6, visible.reduce((acc, b) => acc + (series(b)[idx] || 0), 0)));
    const cumPrev = centers.map(() => 0);
    visible.forEach((b) => {
      const arr = series(b);
      const cumNext = centers.map((_, idx) => cumPrev[idx] + (arr[idx] || 0) / totals[idx]);
      ctx.fillStyle = withAlpha(BALANCE_COLORS[b], 0.72);
      ctx.beginPath();
      centers.forEach((cSec, idx) => {
        const x = timeToX(cSec, dur, W);
        const y = plotBot - cumNext[idx] * plotH;
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      for (let idx = centers.length - 1; idx >= 0; idx--) {
        ctx.lineTo(timeToX(centers[idx], dur, W), plotBot - cumPrev[idx] * plotH);
      }
      ctx.closePath();
      ctx.fill();
      for (let idx = 0; idx < centers.length; idx++) cumPrev[idx] = cumNext[idx];
    });
  } else {
    // Inter-quartile bands of the two headline series
    [5, 4].forEach((b) => {
      if (hidden.has(b)) return;
      const arr = series(b);
      const iq = iqrOf(b);
      if (arr.length < 2 || !iq.some((v) => v > 0.001)) return;
      ctx.fillStyle = withAlpha(BALANCE_COLORS[b], 0.14);
      ctx.beginPath();
      arr.forEach((val, idx) => {
        const x = timeToX(centers[idx], dur, W);
        const y = yOf(val + 0.5 * (iq[idx] || 0));
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      for (let idx = arr.length - 1; idx >= 0; idx--) {
        ctx.lineTo(timeToX(centers[idx], dur, W), yOf(arr[idx] - 0.5 * (iq[idx] || 0)));
      }
      ctx.closePath();
      ctx.fill();
    });

    visible.forEach((b) => {
      const arr = series(b);
      if (!arr.length) return;
      const major = b === 5 || b === 4;
      ctx.strokeStyle = BALANCE_COLORS[b];
      ctx.lineWidth = major ? 2.4 : 1.4;
      ctx.lineJoin = "round";
      ctx.beginPath();
      arr.forEach((val, idx) => {
        const x = timeToX(centers[idx], dur, W);
        const y = yOf(val);
        if (idx === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      });
      ctx.stroke();
      if (arr.length <= 80) {
        ctx.fillStyle = BALANCE_COLORS[b];
        arr.forEach((val, idx) => {
          ctx.beginPath();
          ctx.arc(timeToX(centers[idx], dur, W), yOf(val), major ? 2.4 : 1.6, 0, Math.PI * 2);
          ctx.fill();
        });
      }
    });

    // Dot markers for the selected window
    const selIdx = state.selectedWindowId;
    if (centers[selIdx] !== undefined) {
      visible.forEach((b) => {
        const val = series(b)[selIdx];
        if (val === undefined) return;
        ctx.fillStyle = BALANCE_COLORS[b];
        ctx.strokeStyle = "#000000";
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        ctx.arc(timeToX(centers[selIdx], dur, W), yOf(val), 4.2, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      });
    }
  }

  // Delta-H arc: bars above the mid line mean consonance leads
  const hdArr = v2.h_delta_norm || [];
  let hdPeak = 0.05;
  hdArr.forEach((hd) => {
    hdPeak = Math.max(hdPeak, Math.abs(hd || 0));
  });
  hdPeak = niceCeil(hdPeak, [0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.6, 1.0]);
  ctx.strokeStyle = "rgba(255,255,255,0.22)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(xL, Math.round(arcMid) + 0.5);
  ctx.lineTo(xR, Math.round(arcMid) + 0.5);
  ctx.stroke();
  const barW = Math.max(2, Math.min(26, ((xR - xL) / Math.max(1, hdArr.length)) * 0.72));
  hdArr.forEach((hd, idx) => {
    const x = timeToX(centers[idx], dur, W);
    const barH = (Math.min(hdPeak, Math.abs(hd || 0)) / hdPeak) * (arcH * 0.46);
    ctx.fillStyle = hd >= 0 ? "#00F5D4" : "#FF4D6D";
    ctx.fillRect(x - barW * 0.5, hd >= 0 ? arcMid - barH : arcMid, barW, Math.max(1, barH));
  });
  ctx.font = viewFont(10, 600);
  ctx.fillStyle = "rgba(255,255,255,0.6)";
  ctx.textAlign = "right";
  ctx.fillText("ΔH", xL - 6, arcMid + 3);
  ctx.font = viewFont(9);
  ctx.fillStyle = "rgba(255,255,255,0.4)";
  ctx.fillText(`+${hdPeak}`, xL - 6, arcTop + 8);
  ctx.fillText(`−${hdPeak}`, xL - 6, arcTop + arcH - 1);
  ctx.textAlign = "left";

  // Peak consonance / tension markers
  const marker = (winId, color, labelKey, above) => {
    if (winId === null || winId === undefined || centers[winId] === undefined) return;
    const x = timeToX(centers[winId], dur, W);
    const y = above ? arcTop - 2 : arcTop + arcH + 1;
    ctx.fillStyle = color;
    ctx.beginPath();
    if (above) {
      ctx.moveTo(x - 5, y - 7);
      ctx.lineTo(x + 5, y - 7);
      ctx.lineTo(x, y);
    } else {
      ctx.moveTo(x - 5, y + 7);
      ctx.lineTo(x + 5, y + 7);
      ctx.lineTo(x, y);
    }
    ctx.closePath();
    ctx.fill();
    if (above) {
      ctx.font = viewFont(10, 600);
      const label = t(labelKey);
      const tw = ctx.measureText(label).width;
      const lx = x + 8 + tw > xR ? x - 8 - tw : x + 8;
      ctx.fillText(label, lx, y - 1);
    }
  };
  marker(v2.peak_consonance_window_id, "#00F5D4", "v2.peakCons", true);
  if (v2.peak_tension_window_id !== v2.peak_consonance_window_id) {
    marker(v2.peak_tension_window_id, "#FF4D6D", "v2.peakTens", true);
  }

  drawTimeAxis(ctx, dur, W, axisTop);
}

/* =========================================================================
   View 3: key ribbon, chord tracks and active pitch roll
   ========================================================================= */
function view3Layout(H) {
  return { keyTop: 6, keyH: 24, hmmTop: 34, hmmH: 22, medTop: 60, medH: 18, rollTop: 84, rollH: H - AXIS_H - 84 - 4, axisTop: H - AXIS_H };
}

function drawView3TonalityRibbon() {
  const canvas = document.getElementById("canvasRibbonBase");
  if (!canvas) return;
  const { ctx, W, H } = setupCanvas(canvas);
  ctx.fillStyle = "#000000";
  ctx.fillRect(0, 0, W, H);
  if (!state.views) return;

  const ribbons = (state.views.view3_tonality_and_chords && state.views.view3_tonality_and_chords.ribbons) || [];
  const dur = Math.max(0.01, state.views.duration_sec || 1.0);
  if (!ribbons.length) return;
  const L = view3Layout(H);
  const pcH = L.rollH / 12.0;

  // Pitch roll background rows
  for (let pc = 0; pc < 12; pc++) {
    ctx.fillStyle = BLACK_KEYS.has(pc) ? "rgba(255,255,255,0.025)" : "rgba(255,255,255,0.06)";
    ctx.fillRect(TIME_GUTTER, L.rollTop + (11 - pc) * pcH, W - TIME_GUTTER - TIME_PAD_R, Math.max(1, pcH - 1));
  }

  // Cells
  ribbons.forEach((r, idx) => {
    const [cs, ce] = windowCell(ribbons, idx);
    const x0 = timeToX(cs, dur, W);
    const rw = Math.max(1.5, timeToX(ce, dur, W) - x0 - 1);
    const isSel = r.window_id === state.selectedWindowId;
    const isHover = r.window_id === state.hoverWindowId;

    ctx.fillStyle = withAlpha(r.key_color, isSel ? 1.0 : isHover ? 0.8 : 0.62);
    ctx.fillRect(x0, L.keyTop, rw, L.keyH);
    ctx.fillStyle = isSel ? "#2997ff" : isHover ? "#3a3a3e" : "#2a2a2d";
    ctx.fillRect(x0, L.hmmTop, rw, L.hmmH);
    ctx.fillStyle = isSel ? "rgba(41,151,255,0.32)" : isHover ? "#242427" : "#18181a";
    ctx.fillRect(x0, L.medTop, rw, L.medH);

    const active = new Set(r.active_pcs || []);
    for (let pc = 0; pc < 12; pc++) {
      if (!active.has(pc)) continue;
      ctx.fillStyle = withAlpha(r.key_color, isSel ? 1.0 : 0.82);
      ctx.fillRect(x0, L.rollTop + (11 - pc) * pcH, rw, Math.max(2, pcH - 1));
    }
  });

  // Labels: one per run of equal values, so narrow cells stay readable
  const runLabels = (valueOf, textOf, top, height, font, color) => {
    ctx.font = font;
    ctx.fillStyle = color;
    let runStart = 0;
    for (let i = 1; i <= ribbons.length; i++) {
      if (i < ribbons.length && valueOf(ribbons[i]) === valueOf(ribbons[runStart])) continue;
      const x0 = timeToX(windowCell(ribbons, runStart)[0], dur, W);
      const x1 = timeToX(windowCell(ribbons, i - 1)[1], dur, W);
      const full = textOf(ribbons[runStart], false);
      let label = ctx.measureText(full).width <= x1 - x0 - 8 ? full : fitText(ctx, textOf(ribbons[runStart], true), x1 - x0 - 6);
      if (label) ctx.fillText(label, x0 + 4, top + height * 0.5 + 4);
      runStart = i;
    }
  };
  runLabels(
    (r) => r.key_name,
    (r, short) => (short ? shortKeyName(r.key_name) : I18N.music(r.key_name)),
    L.keyTop,
    L.keyH,
    viewFont(11, 600),
    "#000000"
  );
  runLabels((r) => r.hmm_chord, (r) => r.hmm_chord, L.hmmTop, L.hmmH, viewFont(11, 600), "#ffffff");
  runLabels((r) => r.median_chord || r.hmm_chord, (r) => r.median_chord || r.hmm_chord, L.medTop, L.medH, viewFont(10), "#cccccc");

  // Gutter labels
  ctx.font = viewFont(10, 600);
  ctx.fillStyle = "rgba(255,255,255,0.6)";
  ctx.textAlign = "right";
  ctx.fillText(fitText(ctx, t("v3.rowKey"), TIME_GUTTER - 8), TIME_GUTTER - 6, L.keyTop + L.keyH * 0.5 + 4);
  ctx.fillText(fitText(ctx, t("v3.rowHmm"), TIME_GUTTER - 8), TIME_GUTTER - 6, L.hmmTop + L.hmmH * 0.5 + 4);
  ctx.fillText(fitText(ctx, t("v3.rowMed"), TIME_GUTTER - 8), TIME_GUTTER - 6, L.medTop + L.medH * 0.5 + 4);
  ctx.font = viewFont(9);
  ctx.fillStyle = "rgba(255,255,255,0.5)";
  for (let pc = 0; pc < 12; pc++) {
    if (BLACK_KEYS.has(pc) && pcH < 11) continue;
    ctx.fillText(PITCH_NAMES[pc], TIME_GUTTER - 6, L.rollTop + (11 - pc) * pcH + pcH * 0.5 + 3);
  }
  ctx.textAlign = "left";

  drawTimeAxis(ctx, dur, W, L.axisTop);
}

/* =========================================================================
   View 4: balance radar + phasor compass
   ========================================================================= */
function drawView4RadarAndCompass() {
  const cRadar = document.getElementById("canvasRadar");
  const cComp = document.getElementById("canvasCompass");
  if (!cRadar || !cComp) return;
  const radar = setupCanvas(cRadar);
  const comp = setupCanvas(cComp);
  [radar, comp].forEach((c) => {
    c.ctx.fillStyle = "#000000";
    c.ctx.fillRect(0, 0, c.W, c.H);
  });
  if (!state.views || !state.views.view4_radar_and_compass) return;
  const v4 = state.views.view4_radar_and_compass;

  // ----- Radar -----
  {
    const { ctx, W, H } = radar;
    const cx = W * 0.5;
    const cy = H * 0.5 - 4;
    const rad = Math.max(20, Math.min(W, H) * 0.5 - 30);
    const sel = v4.selected_window_forces_6d || [];
    const mean = v4.global_mean_forces_6d || [];
    const tunings = [];
    const mt = v4.multi_tuning || {};
    Object.keys(TUNING_COLORS).forEach((tk) => {
      if (mt[tk] && mt[tk].forces_norm_6d) {
        const f6d = mt[tk].forces_norm_6d;
        tunings.push([tk, [1, 2, 3, 4, 5, 6].map((b) => Number(f6d[b] !== undefined ? f6d[b] : f6d[String(b)] || 0))]);
      }
    });
    let peak = 0.05;
    [sel, mean, ...tunings.map((x) => x[1])].forEach((arr) => arr.forEach((v) => (peak = Math.max(peak, v || 0))));
    const rMax = niceCeil(peak * 1.05, [0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.75, 1.0]);
    const angle = (i) => (i * Math.PI) / 3.0 - Math.PI * 0.5;

    ctx.lineWidth = 1;
    [0.25, 0.5, 0.75, 1.0].forEach((ring) => {
      ctx.strokeStyle = ring === 1.0 ? "rgba(255,255,255,0.3)" : "rgba(255,255,255,0.12)";
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const x = cx + Math.cos(angle(i)) * rad * ring;
        const y = cy + Math.sin(angle(i)) * rad * ring;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.closePath();
      ctx.stroke();
    });
    ctx.strokeStyle = "rgba(255,255,255,0.1)";
    for (let i = 0; i < 6; i++) {
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(cx + Math.cos(angle(i)) * rad, cy + Math.sin(angle(i)) * rad);
      ctx.stroke();
    }

    const poly = (vals, stroke, fill, width, dash) => {
      ctx.beginPath();
      for (let i = 0; i < 6; i++) {
        const v = Math.min(rMax, Math.max(0, vals[i] || 0)) / rMax;
        const x = cx + Math.cos(angle(i)) * rad * v;
        const y = cy + Math.sin(angle(i)) * rad * v;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
      }
      ctx.closePath();
      if (fill) {
        ctx.fillStyle = fill;
        ctx.fill();
      }
      ctx.setLineDash(dash || []);
      ctx.strokeStyle = stroke;
      ctx.lineWidth = width;
      ctx.stroke();
      ctx.setLineDash([]);
    };
    poly(mean, "#cccccc", null, 1.5);
    tunings.forEach(([tk, vals]) => poly(vals, TUNING_COLORS[tk], null, 1.3, [3, 3]));
    poly(sel, "#2997ff", "rgba(41,151,255,0.28)", 2.2);
    for (let i = 0; i < 6; i++) {
      const v = Math.min(rMax, Math.max(0, sel[i] || 0)) / rMax;
      ctx.fillStyle = BALANCE_COLORS[i + 1];
      ctx.beginPath();
      ctx.arc(cx + Math.cos(angle(i)) * rad * v, cy + Math.sin(angle(i)) * rad * v, 3.2, 0, Math.PI * 2);
      ctx.fill();
    }

    ctx.font = viewFont(11, 600);
    ctx.textAlign = "center";
    for (let i = 0; i < 6; i++) {
      ctx.fillStyle = BALANCE_COLORS[i + 1];
      ctx.fillText(`F${i + 1}`, cx + Math.cos(angle(i)) * (rad + 14), cy + Math.sin(angle(i)) * (rad + 14) + 4);
    }
    ctx.font = viewFont(10);
    ctx.fillStyle = "rgba(255,255,255,0.5)";
    ctx.fillText(t("v4.ring", { v: rMax }), cx, H - 5);
    ctx.textAlign = "left";
  }

  // ----- Compass -----
  {
    const { ctx, W, H } = comp;
    const cx = W * 0.5;
    const cy = H * 0.5 - 4;
    const rad = Math.max(20, Math.min(W, H) * 0.5 - 30);
    ctx.strokeStyle = "rgba(255,255,255,0.3)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.arc(cx, cy, rad, 0, Math.PI * 2);
    ctx.stroke();
    ctx.strokeStyle = "rgba(255,255,255,0.1)";
    ctx.beginPath();
    ctx.arc(cx, cy, rad * 0.5, 0, Math.PI * 2);
    ctx.stroke();

    const order = state.compassFifthsOrder ? FIFTHS_ORDER : [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11];
    const weights = v4.pc_weights_norm || [];
    let wMax = 1e-6;
    weights.forEach((w) => (wMax = Math.max(wMax, w || 0)));
    order.forEach((pc, idx) => {
      const a = (idx * Math.PI * 2) / 12.0 - Math.PI * 0.5;
      const w = Math.min(1, Math.max(0, (weights[pc] || 0) / wMax));
      ctx.fillStyle = withAlpha("#2997ff", 0.35 + 0.65 * w);
      ctx.beginPath();
      ctx.arc(cx + Math.cos(a) * rad, cy + Math.sin(a) * rad, 2.2 + w * 6.0, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = w > 0.55 ? "#ffffff" : "rgba(255,255,255,0.6)";
      ctx.font = viewFont(10, w > 0.55 ? 600 : 400);
      ctx.textAlign = "center";
      ctx.fillText(PITCH_NAMES[pc], cx + Math.cos(a) * (rad + 15), cy + Math.sin(a) * (rad + 15) + 4);
    });

    let magMax = 0.05;
    (v4.phasor_vectors || []).forEach((vec) => {
      if ([3, 4, 5, 6].includes(vec.balance_b)) magMax = Math.max(magMax, vec.magnitude_norm || 0);
    });
    (v4.phasor_vectors || []).forEach((vec) => {
      if (![3, 4, 5, 6].includes(vec.balance_b)) return;
      const ang = ((vec.theta_deg || 0) * Math.PI) / 180.0 - Math.PI * 0.5;
      const len = (Math.min(magMax, vec.magnitude_norm || 0) / magMax) * rad * 0.86;
      const tx = cx + Math.cos(ang) * len;
      const ty = cy + Math.sin(ang) * len;
      const color = BALANCE_COLORS[vec.balance_b] || vec.color;
      ctx.strokeStyle = color;
      ctx.lineWidth = vec.balance_b === 5 || vec.balance_b === 4 ? 2.4 : 1.5;
      ctx.beginPath();
      ctx.moveTo(cx, cy);
      ctx.lineTo(tx, ty);
      ctx.stroke();
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(tx, ty, 3.4, 0, Math.PI * 2);
      ctx.fill();
      ctx.font = viewFont(10, 600);
      ctx.textAlign = "center";
      ctx.fillText(`F${vec.balance_b}`, cx + Math.cos(ang) * (len + 11), cy + Math.sin(ang) * (len + 11) + 3);
    });
    ctx.fillStyle = "#ffffff";
    ctx.beginPath();
    ctx.arc(cx, cy, 2, 0, Math.PI * 2);
    ctx.fill();
    ctx.textAlign = "left";
  }
}

/* =========================================================================
   View 5: Tonnetz centroid trajectory
   ========================================================================= */
function drawView5TonnetzLattice() {
  const canvas = document.getElementById("canvasTonnetz");
  if (!canvas) return;
  const { ctx, W, H } = setupCanvas(canvas);
  ctx.fillStyle = "#000000";
  ctx.fillRect(0, 0, W, H);
  if (!state.views) return;

  const v5 = state.views.view5_tonnetz_lattice || {};
  const traj = v5.trajectory || [];
  const latSum = v5.lattice_summary || {};
  const nodes = latSum.nodes || [];
  const hull = latSum.convex_hull || [];
  if (!traj.length && !nodes.length) return;

  // Zoom to the trajectory (a soundscape's centroid often moves only a little),
  // and keep the whole lattice visible in a corner mini-map for orientation.
  const src = traj.length ? traj : nodes;
  const minX = Math.min(...src.map((p) => p.x));
  const maxX = Math.max(...src.map((p) => p.x));
  const minY = Math.min(...src.map((p) => p.y));
  const maxY = Math.max(...src.map((p) => p.y));
  const spanX = Math.max(0.1, (maxX - minX) * 1.3);
  const spanY = Math.max(0.1, (maxY - minY) * 1.3);
  const midX = (minX + maxX) / 2;
  const midY = (minY + maxY) / 2;
  const pad = 22;
  const scale = Math.min((W - 2 * pad) / spanX, (H - 2 * pad) / spanY);
  const mapX = (x) => W / 2 + (x - midX) * scale;
  const mapY = (y) => H / 2 - (y - midY) * scale;

  ctx.font = viewFont(10);
  nodes.forEach((n) => {
    const nx = mapX(n.x);
    const ny = mapY(n.y);
    if (nx < 4 || nx > W - 4 || ny < 4 || ny > H - 4) return;
    ctx.fillStyle = "rgba(255,255,255,0.3)";
    ctx.beginPath();
    ctx.arc(nx, ny, 2.6, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "rgba(255,255,255,0.55)";
    ctx.fillText(n.note, nx + 5, ny - 4);
  });

  if (hull.length >= 3) {
    ctx.fillStyle = "rgba(41, 151, 255, 0.12)";
    ctx.strokeStyle = "rgba(41, 151, 255, 0.6)";
    ctx.lineWidth = 1.0;
    ctx.setLineDash([3, 3]);
    ctx.beginPath();
    hull.forEach((pt, i) => {
      if (i === 0) ctx.moveTo(mapX(pt[0]), mapY(pt[1]));
      else ctx.lineTo(mapX(pt[0]), mapY(pt[1]));
    });
    ctx.closePath();
    ctx.fill();
    ctx.stroke();
    ctx.setLineDash([]);
  }

  // Trail fades from the start colour (teal) to the end colour (rose)
  for (let i = 1; i < traj.length; i++) {
    const a = i / Math.max(1, traj.length - 1);
    const r = Math.round(0 + a * 255);
    const g = Math.round(245 - a * 168);
    const b = Math.round(212 - a * 103);
    ctx.strokeStyle = `rgba(${r},${g},${b},0.85)`;
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    ctx.moveTo(mapX(traj[i - 1].x), mapY(traj[i - 1].y));
    ctx.lineTo(mapX(traj[i].x), mapY(traj[i].y));
    ctx.stroke();
  }

  let selPoint = null;
  traj.forEach((p, idx) => {
    const px = mapX(p.x);
    const py = mapY(p.y);
    if (p.window_id === state.selectedWindowId) {
      selPoint = { px, py, p };
      return;
    }
    const isStart = idx === 0;
    const isEnd = idx === traj.length - 1 && traj.length > 1;
    ctx.fillStyle = isStart ? "#00F5D4" : isEnd ? "#ff4d6d" : "rgba(220,220,225,0.85)";
    ctx.beginPath();
    ctx.arc(px, py, isStart || isEnd ? 4.2 : 2.4, 0, Math.PI * 2);
    ctx.fill();
  });
  if (selPoint) {
    const { px, py, p } = selPoint;
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(px, py, 9, 0, Math.PI * 2);
    ctx.stroke();
    ctx.fillStyle = "#2997ff";
    ctx.beginPath();
    ctx.arc(px, py, 5, 0, Math.PI * 2);
    ctx.fill();
    ctx.font = viewFont(11, 600);
    const label = `W${String(p.window_id + 1).padStart(2, "0")} · ${p.chord}`;
    const tw = ctx.measureText(label).width;
    const lx = px + 13 + tw > W - 4 ? px - 13 - tw : px + 13;
    const ly = py - 8 < 14 ? py + 18 : py - 8;
    ctx.fillStyle = "rgba(0,0,0,0.7)";
    ctx.fillRect(lx - 3, ly - 11, tw + 6, 15);
    ctx.fillStyle = "#ffffff";
    ctx.fillText(label, lx, ly);
  }

  // Mini-map: the full lattice with a frame around the zoomed region
  if (nodes.length >= 3) {
    const mw = Math.min(118, W * 0.34);
    const mh = Math.min(76, H * 0.34);
    const mx0 = W - mw - 6;
    const my0 = H - mh - 6;
    const nMinX = Math.min(...nodes.map((n) => n.x), minX);
    const nMaxX = Math.max(...nodes.map((n) => n.x), maxX);
    const nMinY = Math.min(...nodes.map((n) => n.y), minY);
    const nMaxY = Math.max(...nodes.map((n) => n.y), maxY);
    const ms = Math.min((mw - 16) / Math.max(0.1, nMaxX - nMinX), (mh - 16) / Math.max(0.1, nMaxY - nMinY));
    const mmX = (x) => mx0 + mw / 2 + (x - (nMinX + nMaxX) / 2) * ms;
    const mmY = (y) => my0 + mh / 2 - (y - (nMinY + nMaxY) / 2) * ms;
    ctx.fillStyle = "rgba(20,20,22,0.92)";
    ctx.strokeStyle = "rgba(255,255,255,0.18)";
    ctx.lineWidth = 1;
    ctx.fillRect(mx0, my0, mw, mh);
    ctx.strokeRect(mx0 + 0.5, my0 + 0.5, mw - 1, mh - 1);
    ctx.font = viewFont(8);
    nodes.forEach((n) => {
      ctx.fillStyle = "rgba(255,255,255,0.45)";
      ctx.beginPath();
      ctx.arc(mmX(n.x), mmY(n.y), 1.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillText(n.note, mmX(n.x) + 3, mmY(n.y) - 2);
    });
    const vx0 = Math.max(mx0 + 1, mmX(midX - W / 2 / scale));
    const vx1 = Math.min(mx0 + mw - 1, mmX(midX + W / 2 / scale));
    const vy0 = Math.max(my0 + 1, mmY(midY + H / 2 / scale));
    const vy1 = Math.min(my0 + mh - 1, mmY(midY - H / 2 / scale));
    ctx.strokeStyle = "#2997ff";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(vx0 - 2, vy0 - 2, Math.max(4, vx1 - vx0 + 4), Math.max(4, vy1 - vy0 + 4));
  }
}

/* =========================================================================
   View 6: F5 vs F4 phase space for all loaded tracks
   ========================================================================= */
function drawView6PhaseSpace() {
  const canvas = document.getElementById("canvasPhaseSpace");
  if (!canvas) return;
  const { ctx, W, H } = setupCanvas(canvas);
  ctx.fillStyle = "#000000";
  ctx.fillRect(0, 0, W, H);
  if (!state.views) return;

  const tracks = (state.views.view6_multi_audio_phase_space && state.views.view6_multi_audio_phase_space.tracks) || [];
  let peak = 0.1;
  tracks.forEach((trk) => {
    (trk.f5_points || []).forEach((v) => (peak = Math.max(peak, v || 0)));
    (trk.f4_points || []).forEach((v) => (peak = Math.max(peak, v || 0)));
    const el = trk.ellipse || {};
    (el.points_x || []).forEach((v) => (peak = Math.max(peak, v || 0)));
    (el.points_y || []).forEach((v) => (peak = Math.max(peak, v || 0)));
  });
  const vMax = niceCeil(peak * 1.05, [0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0]);

  const padL = 34;
  const padR = 12;
  const padT = 12;
  const padB = 30;
  const mapX = (v) => padL + (Math.min(vMax, Math.max(0, v)) / vMax) * (W - padL - padR);
  const mapY = (v) => H - padB - (Math.min(vMax, Math.max(0, v)) / vMax) * (H - padT - padB);

  ctx.font = viewFont(10);
  ctx.lineWidth = 1;
  axisTicks(vMax).forEach((val) => {
    const gx = Math.round(mapX(val)) + 0.5;
    const gy = Math.round(mapY(val)) + 0.5;
    ctx.strokeStyle = val === 0 ? "rgba(255,255,255,0.3)" : "rgba(255,255,255,0.08)";
    ctx.beginPath();
    ctx.moveTo(gx, mapY(0));
    ctx.lineTo(gx, mapY(vMax));
    ctx.moveTo(mapX(0), gy);
    ctx.lineTo(mapX(vMax), gy);
    ctx.stroke();
    ctx.fillStyle = "rgba(255,255,255,0.5)";
    ctx.textAlign = "center";
    ctx.fillText(String(val), gx, H - padB + 13);
    if (val > 0) {
      ctx.textAlign = "right";
      ctx.fillText(String(val), padL - 5, gy + 3);
    }
  });
  ctx.textAlign = "left";

  // Diagonal where consonance equals tension
  ctx.strokeStyle = "rgba(255,255,255,0.3)";
  ctx.setLineDash([4, 4]);
  ctx.beginPath();
  ctx.moveTo(mapX(0), mapY(0));
  ctx.lineTo(mapX(vMax), mapY(vMax));
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.fillStyle = "rgba(255,255,255,0.5)";
  ctx.textAlign = "right";
  ctx.fillText(t("v6.diag"), mapX(vMax) - 4, mapY(vMax) + 12);
  ctx.textAlign = "left";

  let selPoint = null;
  tracks.forEach((trk) => {
    const f5s = trk.f5_points || [];
    const f4s = trk.f4_points || [];
    const el = trk.ellipse || {};
    const isActive = trk.audio_id === state.activeAudioId;
    if (el.points_x && el.points_x.length) {
      ctx.strokeStyle = withAlpha(trk.color, isActive ? 0.95 : 0.5);
      ctx.fillStyle = withAlpha(trk.color, 0.07);
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      el.points_x.forEach((ex, i) => {
        if (i === 0) ctx.moveTo(mapX(ex), mapY(el.points_y[i]));
        else ctx.lineTo(mapX(ex), mapY(el.points_y[i]));
      });
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
    }
    f5s.forEach((f5, idx) => {
      const px = mapX(f5);
      const py = mapY(f4s[idx]);
      if (isActive && (trk.window_ids || [])[idx] === state.selectedWindowId) {
        selPoint = { px, py };
        return;
      }
      ctx.fillStyle = withAlpha(trk.color, isActive ? 0.9 : 0.45);
      ctx.beginPath();
      ctx.arc(px, py, 2.8, 0, Math.PI * 2);
      ctx.fill();
    });
  });
  if (selPoint) {
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.arc(selPoint.px, selPoint.py, 8, 0, Math.PI * 2);
    ctx.stroke();
    ctx.fillStyle = "#2997ff";
    ctx.beginPath();
    ctx.arc(selPoint.px, selPoint.py, 4.6, 0, Math.PI * 2);
    ctx.fill();
  }

  ctx.font = viewFont(10, 600);
  ctx.fillStyle = "rgba(255,255,255,0.7)";
  ctx.textAlign = "right";
  ctx.fillText(t("v6.x"), W - padR, H - 5);
  ctx.textAlign = "left";
  ctx.fillText(t("v6.y"), padL + 6, padT + 9);
}

/* =========================================================================
   Melody piano roll (lead + pad + bass) with a live playhead
   ========================================================================= */
function drawMelodyPianoRoll() {
  const canvas = document.getElementById("canvasMelodyRoll");
  if (!canvas) return;
  const { ctx, W, H } = setupCanvas(canvas);
  ctx.fillStyle = "#000000";
  ctx.fillRect(0, 0, W, H);

  const comp = state.activeComposition;
  if (!comp) {
    drawEmptyMessage(ctx, W, H, t("pr.empty"));
    return;
  }

  const dur = Math.max(0.5, comp.total_duration_sec || 1.0);
  const mel = comp.lead_melody || [];
  const chords = comp.chord_events || [];
  const bass = comp.bass_line || [];

  let lo = 127;
  let hi = 0;
  mel.forEach((n) => {
    lo = Math.min(lo, n.midi);
    hi = Math.max(hi, n.midi);
  });
  chords.forEach((ch) => (ch.midi_notes || []).forEach((m) => {
    lo = Math.min(lo, m);
    hi = Math.max(hi, m);
  }));
  bass.forEach((n) => {
    lo = Math.min(lo, n.midi);
    hi = Math.max(hi, n.midi);
  });
  if (lo > hi) {
    lo = 48;
    hi = 84;
  }
  lo -= 3;
  hi += 3;
  if (hi - lo < 24) {
    const mid = (hi + lo) / 2;
    lo = Math.floor(mid - 12);
    hi = Math.ceil(mid + 12);
  }

  const top = 20;
  const bottom = H - AXIS_H - 4;
  const rowH = (bottom - top) / (hi - lo);
  const mapY = (m) => bottom - (m - lo) * rowH;
  const noteH = Math.max(3, Math.min(9, rowH * 0.9));

  // Octave lines with C labels
  ctx.font = viewFont(10);
  ctx.lineWidth = 1;
  for (let m = Math.ceil(lo / 12) * 12; m <= hi; m += 12) {
    const y = Math.round(mapY(m)) + 0.5;
    ctx.strokeStyle = "rgba(255,255,255,0.12)";
    ctx.beginPath();
    ctx.moveTo(TIME_GUTTER, y);
    ctx.lineTo(W - TIME_PAD_R, y);
    ctx.stroke();
    ctx.fillStyle = "rgba(255,255,255,0.55)";
    ctx.textAlign = "right";
    ctx.fillText(`C${m / 12 - 1}`, TIME_GUTTER - 6, y + 3);
  }
  ctx.textAlign = "left";

  // Window separators and chord names
  const bp = comp.window_blueprint || [];
  ctx.font = viewFont(10, 600);
  bp.forEach((wb, idx) => {
    const x0 = timeToX(wb.start_sec, dur, W);
    const x1 = idx + 1 < bp.length ? timeToX(bp[idx + 1].start_sec, dur, W) : W - TIME_PAD_R;
    ctx.strokeStyle = "rgba(255,255,255,0.13)";
    ctx.beginPath();
    ctx.moveTo(Math.round(x0) + 0.5, top - 6);
    ctx.lineTo(Math.round(x0) + 0.5, bottom);
    ctx.stroke();
    ctx.fillStyle = "rgba(220,220,225,0.85)";
    const label = fitText(ctx, wb.chord, x1 - x0 - 6);
    if (label) ctx.fillText(label, x0 + 4, 13);
  });

  // Harmony pad
  ctx.fillStyle = "rgba(41, 151, 255, 0.3)";
  chords.forEach((ch) => {
    const x0 = timeToX(ch.start_sec, dur, W);
    const x1 = timeToX(ch.end_sec, dur, W);
    (ch.midi_notes || []).forEach((mn) => {
      ctx.fillRect(x0 + 1, mapY(mn) - noteH * 0.3, Math.max(2, x1 - x0 - 2), noteH * 0.6);
    });
  });

  // Bass
  ctx.fillStyle = "rgba(161, 161, 166, 0.85)";
  bass.forEach((bn) => {
    const x0 = timeToX(bn.start_sec, dur, W);
    const x1 = timeToX(bn.end_sec, dur, W);
    ctx.fillRect(x0 + 1, mapY(bn.midi) - noteH * 0.4, Math.max(2, x1 - x0 - 2), noteH * 0.8);
  });

  // Lead contour and notes
  if (mel.length >= 2) {
    ctx.strokeStyle = "rgba(41, 151, 255, 0.4)";
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    mel.forEach((n, idx) => {
      const cx = timeToX(n.start_sec + n.duration_sec * 0.5, dur, W);
      if (idx === 0) ctx.moveTo(cx, mapY(n.midi));
      else ctx.lineTo(cx, mapY(n.midi));
    });
    ctx.stroke();
  }
  mel.forEach((n) => {
    const x0 = timeToX(n.start_sec, dur, W);
    const x1 = timeToX(n.end_sec, dur, W);
    ctx.fillStyle = n.role === "chord_tone" ? "#2997ff" : "#00F5D4";
    ctx.fillRect(x0 + 0.5, mapY(n.midi) - noteH * 0.5, Math.max(3, x1 - x0 - 1.5), noteH);
  });

  // Playhead of the generated audio
  const genPlayer = document.getElementById("generatedAudioPlayer");
  if (genPlayer && genPlayer.currentTime > 0 && genPlayer.currentTime <= dur + 0.5) {
    const px = timeToX(Math.min(dur, genPlayer.currentTime), dur, W);
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(px, top - 8);
    ctx.lineTo(px, bottom);
    ctx.stroke();
  }

  drawTimeAxis(ctx, dur, W, H - AXIS_H);
}

/* =========================================================================
   Source vs. generated F1..F6 comparison (light card)
   ========================================================================= */
function drawBalanceComparisonChart() {
  const canvas = document.getElementById("canvasBalanceCompare");
  if (!canvas) return;
  const { ctx, W, H } = setupCanvas(canvas);
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, W, H);

  const comp = state.activeComposition;
  if (!comp || !comp.verification) {
    drawEmptyMessage(ctx, W, H, "F1 – F6", "#b0b0b5");
    return;
  }
  const ver = comp.verification;
  const groups = [
    [ver.global_target_forces_6d || [], "#1d1d1f"],
    [ver.global_melody_forces_6d || [], "#0066cc"],
    [ver.global_arrangement_forces_6d || [], "#8ec5ff"],
  ].filter((g) => g[0].length === 6);

  let peak = 0.05;
  groups.forEach((g) => g[0].forEach((v) => (peak = Math.max(peak, v || 0))));
  const yMax = niceCeil(peak * 1.1, [0.1, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0]);

  const padL = 34;
  const padR = 8;
  const padT = 10;
  const padB = 24;
  const chartH = H - padT - padB;
  const groupW = (W - padL - padR) / 6.0;
  const barW = Math.min(18, (groupW * 0.78) / Math.max(1, groups.length));

  ctx.font = viewFont(10);
  ctx.lineWidth = 1;
  axisTicks(yMax).forEach((val) => {
    const y = Math.round(padT + chartH * (1 - val / yMax)) + 0.5;
    ctx.strokeStyle = val === 0 ? "#c7c7cc" : "#ececef";
    ctx.beginPath();
    ctx.moveTo(padL, y);
    ctx.lineTo(W - padR, y);
    ctx.stroke();
    ctx.fillStyle = "#6e6e73";
    ctx.textAlign = "right";
    ctx.fillText(String(val), padL - 5, y + 3);
  });

  for (let i = 0; i < 6; i++) {
    const total = barW * groups.length + 2 * (groups.length - 1);
    const gx = padL + i * groupW + (groupW - total) / 2;
    groups.forEach(([vals, color], k) => {
      const h = (Math.min(yMax, Math.max(0, vals[i] || 0)) / yMax) * chartH;
      ctx.fillStyle = color;
      ctx.fillRect(gx + k * (barW + 2), padT + chartH - h, barW, Math.max(1, h));
    });
    const lx = padL + i * groupW + groupW / 2;
    ctx.fillStyle = BALANCE_COLORS[i + 1];
    ctx.beginPath();
    ctx.arc(lx - 11, H - 10, 3.5, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = "#1d1d1f";
    ctx.font = viewFont(11, 600);
    ctx.textAlign = "left";
    ctx.fillText(`F${i + 1}`, lx - 5, H - 6);
  }
  ctx.textAlign = "left";
}

/* =========================================================================
   Showcase mini chart (first screen): F1..F6 over time with the listening
   cue and the playback cursor. Redrawn every animation frame.
   ========================================================================= */
function drawShowcaseMini(playheadSec) {
  const canvas = document.getElementById("canvasShowcaseMini");
  if (!canvas || canvas.offsetParent === null) return;
  const { ctx, W, H } = setupCanvas(canvas);
  ctx.fillStyle = "#000000";
  ctx.fillRect(0, 0, W, H);
  const wins = (state.analysis && state.analysis.windows) || [];
  const dur = (state.views && state.views.duration_sec) || 0;
  if (!wins.length || !(dur > 0)) {
    drawEmptyMessage(ctx, W, H, typeof t === "function" ? t("v1.empty") : "");
    return;
  }

  const top = 10;
  const bottom = H - AXIS_H - 3;
  const xL = TIME_GUTTER;
  const xR = W - TIME_PAD_R;
  let maxV = 0;
  const series = wins.map((w) => {
    const f = forcesOf(w);
    f.forEach((v) => {
      if (v > maxV) maxV = v;
    });
    return f;
  });
  const yMax = niceCeil(maxV * 1.06, [0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0]);
  const yOf = (v) => bottom - (Math.min(v, yMax) / yMax) * (bottom - top);
  const xOf = (w) => timeToX((w.start_sec + w.end_sec) / 2, dur, W);

  // Grid and value labels
  ctx.font = viewFont(10);
  ctx.lineWidth = 1;
  axisTicks(yMax).forEach((val) => {
    const y = Math.round(yOf(val)) + 0.5;
    ctx.strokeStyle = val === 0 ? "rgba(255,255,255,0.28)" : "rgba(255,255,255,0.08)";
    ctx.beginPath();
    ctx.moveTo(xL, y);
    ctx.lineTo(xR, y);
    ctx.stroke();
    ctx.fillStyle = "rgba(255,255,255,0.5)";
    ctx.textAlign = "right";
    ctx.fillText(String(val), xL - 6, y + 3);
  });
  ctx.textAlign = "left";

  // Listening cue of the active case (gold band)
  const cue = state.showcaseCue;
  if (cue && cue.end > cue.start) {
    const cx0 = timeToX(cue.start, dur, W);
    const cx1 = timeToX(Math.min(cue.end, dur), dur, W);
    ctx.fillStyle = "rgba(255,183,3,0.16)";
    ctx.fillRect(cx0, top - 4, Math.max(2, cx1 - cx0), bottom - top + 4);
    ctx.fillStyle = "#FFB703";
    ctx.fillRect(cx0, top - 4, Math.max(2, cx1 - cx0), 2);
  }

  // Selected window (follows playback)
  const sel = wins[state.selectedWindowId];
  if (sel) {
    const cell = windowCell(wins, state.selectedWindowId);
    const sx0 = timeToX(cell[0], dur, W);
    const sx1 = timeToX(cell[1], dur, W);
    ctx.fillStyle = "rgba(41,151,255,0.16)";
    ctx.fillRect(sx0, top - 4, Math.max(2, sx1 - sx0), bottom - top + 4);
  }

  // Curves: context balances first, F4 and F5 on top
  const drawLine = (b, width, alpha) => {
    ctx.strokeStyle = withAlpha(BALANCE_COLORS[b], alpha);
    ctx.lineWidth = width;
    ctx.lineJoin = "round";
    ctx.beginPath();
    wins.forEach((w, i) => {
      const x = xOf(w);
      const y = yOf(series[i][b - 1]);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
  };
  [1, 2, 3, 6].forEach((b) => drawLine(b, 1, 0.42));
  drawLine(4, 2.2, 1);
  drawLine(5, 2.2, 1);

  drawTimeAxis(ctx, dur, W, H - AXIS_H);

  // Playback cursor with the current F5 / F4 values
  const px = Math.round(timeToX(Math.min(Math.max(playheadSec, 0), dur), dur, W)) + 0.5;
  ctx.strokeStyle = "#ffffff";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(px, top - 6);
  ctx.lineTo(px, bottom);
  ctx.stroke();
  if (sel) {
    const f = series[state.selectedWindowId];
    [5, 4].forEach((b) => {
      ctx.fillStyle = BALANCE_COLORS[b];
      ctx.strokeStyle = "#000000";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.arc(px, yOf(f[b - 1]), 4, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    });
  }
}

function renderAllStaticViews() {
  drawView1WaveformAndChroma();
  drawView2FourierEvolution();
  drawView3TonalityRibbon();
  drawView4RadarAndCompass();
  drawView5TonnetzLattice();
  drawView6PhaseSpace();
}
