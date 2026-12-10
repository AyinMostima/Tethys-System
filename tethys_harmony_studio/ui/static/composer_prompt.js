/**
 * Composer Studio - prompt builder.
 *
 * Turns a generated composition (the JSON returned by /api/composer/generate)
 * into a text prompt for another composer: a language model that writes notes,
 * a text-to-music model, or a person. Pure text assembly: every number comes
 * from the composition object; nothing is computed here except unit formatting.
 *
 * The principle paragraph restates the definitions used by the analysis engine
 * (tethys_system/constants/fourier_balances.py and engine/fourier_tracker.py):
 *   F_b(w) = | sum_{p=0..11} w_p * exp(2*pi*i*b*p/12) |,  b = 1..6
 *   w is scaled to unit Euclidean length; F_b is divided by M_b,
 *   M = [3.86, 4.00, 4.24, 4.00, 3.86, 6.00]  (maximum of each prototype set)
 * References: Quinn (2006) General equal-tempered harmony; Amiot (2016) Music
 * Through Fourier Space.
 */
(function () {
  "use strict";

  const PC = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];

  const TXT = {
    en: {
      balName: {
        1: "F1 chromatic",
        2: "F2 minor-second / tritone",
        3: "F3 augmented",
        4: "F4 diminished-octatonic",
        5: "F5 diatonic",
        6: "F6 whole-tone",
      },
      balMeans: {
        1: "weight packed into neighbouring semitones (chromatic clusters); prototype {C C# D D# E F}",
        2: "minor-second and tritone tension patterns; prototype {C C# D F# G G#}",
        3: "augmented-triad symmetry, hexatonic colour; prototype {C C# E F G# A}",
        4: "diminished and octatonic collections, the dissonant end; prototype {C C# D# E F# G A A#}",
        5: "diatonic, fifth-related collections, the consonant end; prototype {C D E F G A}",
        6: "whole-tone collections; prototype {C D E F# G# A#}",
      },
      contour: {
        arch: "arch: rise to a peak about two thirds through each phrase, then fall",
        wave: "wave: rise and fall around the middle of the register",
        ascending: "ascending through each phrase",
        descending: "descending through each phrase",
        call_response: "call and response: a rising phrase answered by a falling one",
      },
      rhythm: {
        lyrical: "lyrical, mostly quarter and eighth values, four to five notes per bar",
        syncopated: "syncopated, off-beat entries",
        arpeggiated: "arpeggiated, even running notes",
        ostinato: "ostinato, a short repeated rhythmic cell",
      },
      method: {
        iso_balance_exact: "keep the source balance as it is",
        transposed_inverted: "transposed or inverted pitch content with the same six magnitudes",
        homometric_z_variation: "different pitch classes that give the same six magnitudes",
        balance_morph: "source balance shifted by fixed amounts",
        sectional: "sectional",
      },
      kind: { follow: "follows a recording, phrase by phrase", average: "mean of a recording range", manual: "hand-built pitch-class distribution" },
      timbre: {
        concert_piano: "concert grand piano",
        solo_flute: "solo flute",
        warm_synth_lead: "warm analog synth lead",
        celesta_harp: "celesta and harp",
      },
      roleSymbolic:
        "You are a composer. Write an instrumental piece of {len} at {bpm} BPM in {n} section(s). Use your own musical judgement for rhythm, phrasing and texture, but control the pitch-class content of every section so that its Fourier balance matches the targets below.",
      roleBrief:
        "Composition brief. An instrumental piece of {len} at {bpm} BPM in {n} section(s). The pitch-class content of every section should match the Fourier balance targets below; rhythm, phrasing and texture are yours to decide.",
      roleAudio:
        "Instrumental piece, about {len}, {bpm} BPM, {n} section(s), led by {timbre} over a soft harmonic pad and a simple bass. No vocals.",
      hPrinciple: "FOURIER BALANCE IN BRIEF",
      principle: [
        "Place the twelve pitch classes on a circle and give each a weight w_p: how much of the music it occupies (duration times loudness).",
        "For b = 1..6 the balance is F_b = | sum over p of w_p * exp(2*pi*i*b*p/12) |. It measures how unevenly the weight sits on the b-th division of the octave.",
        "Values here are normalised: w is scaled to unit Euclidean length and each F_b is divided by the maximum of its prototype set, M = [3.86, 4.00, 4.24, 4.00, 3.86, 6.00]. In practice the values lie between 0 and about 0.5.",
      ],
      principleShort:
        "Fourier balance: weight the twelve pitch classes by how much they sound, then F_b = | sum_p w_p * exp(2*pi*i*b*p/12) | for b = 1..6 (normalised, about 0 to 0.5). F5 high means diatonic and consonant, F4 high means octatonic and dissonant, dH = F5 - F4.",
      principleTail: [
        "dH = F5 - F4. Positive values lean to the diatonic, consonant end; negative values lean to the octatonic, dissonant end.",
        "Transposition and inversion change the phases only. All six magnitudes stay the same, so a section may be moved to another key without changing its balance.",
        "The balance depends strictly on pitch-class duration proportions: any two melodies sharing the same duration share per pitch class produce identical magnitudes regardless of note order.",
      ],
      hOverview: "PIECE OVERVIEW",
      ovLen: "Length: {len} ({sec} s), tempo {bpm} BPM",
      ovSections: "Sections: {list}",
      ovLead: "Lead instrument: {timbre}; accompaniment: sustained chords and a bass on root and fifth",
      ovFid: "The reference realisation below reaches {f}% melody fidelity to the targets",
      hSection: "SECTION {i}: {name}  [{a} - {b}, {n} phrase(s) of {d} s]",
      sSource: "Source: {kind}{detail}",
      sSourceFile: " ({file}, {a} - {b})",
      sMethod: "Method: {m}",
      sTarget: "Target balance: {vals}",
      sDH: "dH = {dh} ({lean})",
      leanPos: "leans diatonic / consonant",
      leanNeg: "leans octatonic / dissonant",
      leanZero: "balanced between the two ends",
      sStrong: "Strongest balance: {name}",
      sKeys: "Key estimate(s): {keys}",
      sChords: "Chords, one per phrase: {chords}",
      hChordModel: "## Chord progression model",
      cmFunctional:
        "The chords were chosen by a first-order Markov model over the 24 major and minor triads, one chord per phrase. Chord changes prefer dominant root motions (root down a fifth, down a third or up a second: {d}% of changes) to subdominant ones (root up a fifth, up a third or down a second); inside each class {s}% of the changes are the third and second substitutes, the rest are fifths. A phrase keeps the chord before it with probability {h}%.",
      cmLearned:
        "The chords were chosen by a first-order Markov model over the 24 major and minor triads, one chord per phrase. Its transition table was counted from {f} MIDI file(s) ({n} chord transitions, pooled over the twelve transpositions). A phrase keeps the chord before it with probability {h}%.",
      cmFit: "Every chord was also required to fit the pitch-class content of its phrase target, so the progression and the Fourier balance agree.",
      cmCounts: "Root motions in this piece: {d} dominant, {s} subdominant, {h} held, {o} other.",
      cmUse: "Keep this progression, or extend it with the same kinds of root motion. Where a chord and the balance target of a phrase disagree, the balance target comes first.",
      sScale: "Suggested scale: {scale}",
      sScaleNotes: "Scale notes: {notes}",
      sShares: "Pitch-class shares of the reference melody (duration-weighted): {shares}",
      sMelody: "Melody: {contour}; rhythm {rhythm}; register {range}; about {nps} notes per second",
      sGlide: "Transition: move gradually towards the balance of the next section during this section",
      sHold: "Transition: keep this balance to the end, then change at the section boundary",
      sPhraseHead: "Per phrase (time | chord | key | F1 F2 F3 F4 F5 F6):",
      sRef: "Reference melody, one valid realisation (pitch:duration in seconds){cut}:",
      sRefCut: ", first {k} of {n} notes",
      hUse: "HOW TO USE THE TARGETS",
      use: [
        "Work section by section. Choose the pitch classes and their duration shares first, then write rhythm and contour.",
        "Give the longest and most frequent notes to the pitch classes with the largest shares; use the others as passing or colour tones.",
        "Keep the sign of dH in every section. To raise F5, concentrate on notes a fifth apart (a diatonic or pentatonic subset); to raise F4, spread weight over a diminished-seventh chord or an octatonic set; to raise F6, favour one whole-tone set; to raise F3, favour an augmented triad or hexatonic set.",
        "You may transpose a whole section while keeping all six magnitudes fixed, provided the duration ratios among pitch classes remain unchanged.",
        "The reference melody shows one valid realization. Any new melody preserving these pitch-class duration shares satisfies the same balance.",
      ],
      hCheck: "SELF-CHECK BEFORE YOU ANSWER",
      check: [
        "For each section build a 12-bin histogram h_p = sum of (duration * velocity/100) of all melody notes with pitch class p.",
        "Scale h to unit Euclidean length, compute F_b = | sum_p h_p * exp(2*pi*i*b*p/12) | / M_b for b = 1..6 with M = [3.86, 4.00, 4.24, 4.00, 3.86, 6.00].",
        "Compare with the target by root-mean-square error over the six values. The reference realisation reaches {r}; aim for the same or lower, and revise the note durations if yours is larger.",
      ],
      hOutput: "OUTPUT",
      output: [
        "Return the melody section by section as a list of notes (pitch name with octave, start in seconds, duration in seconds), followed by the chord of every phrase.",
        "After the notes, report the six values you computed for each section next to the targets.",
      ],
      hTimeline: "TIMELINE",
      audioLine: "[{a} - {b}] {name}: {key}; {scale}; {lean}; melody {contour}; {rhythm}.",
      audioStyle: "Harmony changes every {d} seconds. Keep one clear melodic line; chords: {chords}.",
      audioGlide: " The colour drifts gradually towards the next section.",
      unitSec: "s",
    },
    zh: {
      balName: {
        1: "F1 半音",
        2: "F2 小二度／三全音",
        3: "F3 增三",
        4: "F4 减七／八声",
        5: "F5 自然音",
        6: "F6 全音",
      },
      balMeans: {
        1: "权重挤在相邻半音上（半音音簇）；原型 {C C# D D# E F}",
        2: "小二度与三全音的紧张型态；原型 {C C# D F# G G#}",
        3: "增三和弦对称、六声音阶色彩；原型 {C C# E F G# A}",
        4: "减七和弦与八声音阶，属不协和一端；原型 {C C# D# E F# G A A#}",
        5: "自然音阶、五度相生的集合，属协和一端；原型 {C D E F G A}",
        6: "全音音阶集合；原型 {C D E F# G# A#}",
      },
      contour: {
        arch: "拱形：每句约在三分之二处到达高点后回落",
        wave: "波浪形：围绕音域中部起伏",
        ascending: "每句逐步上行",
        descending: "每句逐步下行",
        call_response: "问答式：上行的问句接下行的答句",
      },
      rhythm: {
        lyrical: "抒情连贯，以四分、八分音符为主，每小节四到五个音",
        syncopated: "切分，多在弱拍进入",
        arpeggiated: "分解琶音，均匀流动",
        ostinato: "固定音型，重复一个短小的节奏细胞",
      },
      method: {
        iso_balance_exact: "保持素材的平衡不变",
        transposed_inverted: "移调或倒影后的音高内容，六个幅值不变",
        homometric_z_variation: "换用另一组音级，但六个幅值相同",
        balance_morph: "在素材平衡上加固定偏移",
        sectional: "分段",
      },
      kind: { follow: "逐句跟随一段录音", average: "取一段录音的平均", manual: "手工设定的音级分布" },
      timbre: {
        concert_piano: "三角钢琴",
        solo_flute: "独奏长笛",
        warm_synth_lead: "温暖的模拟合成主音",
        celesta_harp: "钢片琴与竖琴",
      },
      roleSymbolic:
        "你是一位作曲者。请写一首器乐曲，时长 {len}，速度 {bpm} BPM，共 {n} 个段落。节奏、句法和织体由你自行判断，但每个段落的音级内容必须受控，使其傅里叶平衡与下面给出的目标一致。",
      roleBrief:
        "创作说明。一首器乐曲，时长 {len}，速度 {bpm} BPM，共 {n} 个段落。每个段落的音级内容应与下面的傅里叶平衡目标一致；节奏、句法和织体由作曲者决定。",
      roleAudio:
        "器乐曲，约 {len}，{bpm} BPM，共 {n} 个段落，由{timbre}主奏，配以柔和的和声铺底与简单的低音。不要人声。",
      hPrinciple: "傅里叶平衡原理",
      principle: [
        "把十二个音级排在一个圆周上，给每个音级一个权重 w_p，表示它在音乐中所占的分量（时值乘以力度）。",
        "对 b = 1..6，平衡 F_b = | 对 p 求和 w_p * exp(2*pi*i*b*p/12) |，衡量权重在八度的第 b 种等分上分布得多不均匀。",
        "这里的数值已归一化：先把 w 缩放为欧氏长度 1，再把每个 F_b 除以其原型集合的最大值，M = [3.86, 4.00, 4.24, 4.00, 3.86, 6.00]。实际数值大约在 0 到 0.5 之间。",
      ],
      principleShort:
        "傅里叶平衡：按发声分量给十二个音级加权，F_b = | 对 p 求和 w_p * exp(2*pi*i*b*p/12) |，b = 1..6（已归一化，约 0 到 0.5）。F5 高表示自然音、协和，F4 高表示八声、不协和，dH = F5 - F4。",
      principleTail: [
        "dH = F5 - F4。正值偏向自然音、协和一端，负值偏向八声、不协和一端。",
        "移调和倒影只改变相位，六个幅值都不变，所以整段可以移到别的调而不改变平衡。",
        "傅里叶平衡完全由各音级的时值占比决定，与音符先后次序无关；两条旋律只要各音级占比相同，平衡模长即一致。",
      ],
      hOverview: "全曲概览",
      ovLen: "时长：{len}（{sec} 秒），速度 {bpm} BPM",
      ovSections: "段落：{list}",
      ovLead: "主奏乐器：{timbre}；伴奏：长音和弦，加根音与五音交替的低音",
      ovFid: "下面给出的参考实现，旋律与目标的吻合度为 {f}%",
      hSection: "段落 {i}：{name}  [{a} - {b}，{n} 个乐句，每句 {d} 秒]",
      sSource: "来源：{kind}{detail}",
      sSourceFile: "（{file}，{a} - {b}）",
      sMethod: "生成方式：{m}",
      sTarget: "目标平衡：{vals}",
      sDH: "dH = {dh}（{lean}）",
      leanPos: "偏自然音、协和",
      leanNeg: "偏八声、不协和",
      leanZero: "两端大致均衡",
      sStrong: "最强平衡：{name}",
      sKeys: "调性估计：{keys}",
      sChords: "和弦（每句一个）：{chords}",
      hChordModel: "## 和弦进行模型",
      cmFunctional:
        "和弦由 24 个大小三和弦上的一阶马尔可夫模型选出，每个乐句一个和弦。和弦变换优先采用属功能根音进行（根音下行五度、下行三度或上行二度，占变换的 {d}%），其余为下属功能进行（根音上行五度、上行三度或下行二度）；每一类中 {s}% 为三度、二度替代进行，其余为五度进行。乐句沿用前一和弦的概率为 {h}%。",
      cmLearned:
        "和弦由 24 个大小三和弦上的一阶马尔可夫模型选出，每个乐句一个和弦。转移表由 {f} 个 MIDI 文件统计得到（{n} 次和弦转移，按十二个移调合并计数）。乐句沿用前一和弦的概率为 {h}%。",
      cmFit: "每个和弦同时须与所在乐句目标的音级内容相符，因此和弦进行与傅里叶平衡相互一致。",
      cmCounts: "本曲的根音进行：属功能 {d} 次，下属功能 {s} 次，保持 {h} 次，其他 {o} 次。",
      cmUse: "请保留这一和弦进行，或用同类根音进行续写。和弦与乐句的平衡目标冲突时，以平衡目标为准。",
      sScale: "建议音阶：{scale}",
      sScaleNotes: "音阶音：{notes}",
      sShares: "参考旋律各音级的占比（按时值加权）：{shares}",
      sMelody: "旋律：{contour}；节奏{rhythm}；音域 {range}；每秒约 {nps} 个音",
      sGlide: "过渡：在本段之内逐步滑向下一段的平衡",
      sHold: "过渡：本段平衡保持到结束，在段落交界处切换",
      sPhraseHead: "逐句（时间 | 和弦 | 调性 | F1 F2 F3 F4 F5 F6）：",
      sRef: "参考旋律，这只是一种可行的实现（音高:时值，单位秒）{cut}：",
      sRefCut: "，共 {n} 个音，列出前 {k} 个",
      hUse: "如何使用这些目标",
      use: [
        "逐段处理。先确定用哪些音级以及各自的时值占比，再写节奏和轮廓。",
        "把最长、最常出现的音给占比最大的音级，其余音级用作经过音或色彩音。",
        "每段都要保持 dH 的正负号。要提高 F5，就把分量集中在相差五度的音上（自然音阶或五声音阶的子集）；要提高 F4，就把分量摊在一个减七和弦或一组八声音阶上；要提高 F6，就偏重某一组全音音阶；要提高 F3，就偏重一个增三和弦或一组六声音阶。",
        "整段移调保持六阶平衡模长不变，写作时维持各音级之间的时值比例即可。",
        "参考旋律展示一种可行解，保持相同音级占比的新旋律同样满足目标约束。",
      ],
      hCheck: "作答前自检",
      check: [
        "对每个段落建立 12 格直方图：h_p = 音级为 p 的所有旋律音的（时值 × 力度/100）之和。",
        "把 h 缩放为欧氏长度 1，计算 F_b = | 对 p 求和 h_p * exp(2*pi*i*b*p/12) | / M_b，b = 1..6，M = [3.86, 4.00, 4.24, 4.00, 3.86, 6.00]。",
        "用六个数值的均方根误差与目标比较。参考实现的误差为 {r}；争取不高于它，超过时调整音符时值后重算。",
      ],
      hOutput: "输出要求",
      output: [
        "按段落给出旋律的音符列表（带八度的音名、起始秒、时值秒），再给出每个乐句的和弦。",
        "音符之后，列出你为每个段落算出的六个数值，并与目标并排对照。",
      ],
      hTimeline: "时间线",
      audioLine: "[{a} - {b}] {name}：{key}；{scale}；{lean}；旋律{contour}；{rhythm}。",
      audioStyle: "和声每 {d} 秒变换一次。保持一条清晰的旋律线；和弦：{chords}。",
      audioGlide: " 色彩逐渐滑向下一段。",
      unitSec: "秒",
    },
  };

  function fill(str, vars) {
    return String(str).replace(/\{(\w+)\}/g, (m, k) => (vars && vars[k] !== undefined ? String(vars[k]) : m));
  }

  function clock(sec) {
    const s = Math.max(0, Number(sec) || 0);
    const m = Math.floor(s / 60);
    return `${m}:${String(Math.floor(s - m * 60)).padStart(2, "0")}`;
  }

  function fval(dict, b) {
    if (!dict) return 0;
    const v = dict[b] !== undefined ? dict[b] : dict[String(b)];
    return Number(v || 0);
  }

  function sixValues(dict) {
    return [1, 2, 3, 4, 5, 6].map((b) => `F${b} ${fval(dict, b).toFixed(2)}`).join(", ");
  }

  function uniqueRuns(list) {
    const out = [];
    (list || []).forEach((v) => {
      if (out[out.length - 1] !== v) out.push(v);
    });
    return out;
  }

  function musicName(str, lang) {
    if (lang !== "zh" || !window.I18N) return String(str || "");
    // Reuse the interface's vocabulary map only when the interface itself is Chinese.
    return window.I18N.getLang() === "zh" ? window.I18N.music(str) : String(str || "");
  }

  /**
   * @param {object} comp composition returned by /api/composer/generate
   * @param {object} opts { purpose, detail, lang, include: {principle, targets, weights, melody, chords, check}, timbre }
   * @returns {string} prompt text
   */
  function buildComposerPrompt(comp, opts) {
    if (!comp || !Array.isArray(comp.sections)) return "";
    const lang = opts && opts.lang === "zh" ? "zh" : "en";
    const L = TXT[lang];
    const purpose = (opts && opts.purpose) || "symbolic";
    const detail = (opts && opts.detail) || "standard";
    const inc = Object.assign({ principle: true, targets: true, weights: true, melody: true, chords: true, check: true }, (opts && opts.include) || {});
    const timbre = L.timbre[(opts && opts.timbre) || comp.default_lead_timbre] || L.timbre.concert_piano;
    const bpm = Math.round(Number((comp.parameters && comp.parameters.bpm) || 100));
    const total = Number(comp.total_duration_sec || 0);
    const head = { len: clock(total), bpm, n: comp.sections.length, timbre };
    const lines = [];
    const sep = lang === "zh" ? "、" : ", ";

    const leanOf = (dh) => (dh > 0.01 ? L.leanPos : dh < -0.01 ? L.leanNeg : L.leanZero);
    const strongest = (dict) => [1, 2, 3, 4, 5, 6].reduce((best, b) => (fval(dict, b) > fval(dict, best) ? b : best), 1);
    const rowsOf = (i) => (comp.window_blueprint || []).filter((wb) => wb.section_index === i);
    const notesOf = (i) => (comp.lead_melody || []).filter((n) => n.section_index === i);
    const scaleOf = (rows) => {
      const tally = {};
      rows.forEach((wb) => {
        const key = wb.recommended_scale || "";
        if (key) tally[key] = (tally[key] || 0) + 1;
      });
      const best = Object.keys(tally).sort((a, b) => tally[b] - tally[a])[0] || "";
      const row = rows.find((wb) => wb.recommended_scale === best);
      return { name: best, notes: (row && row.recommended_notes) || [] };
    };

    /* ---- Text-to-music version: words only ---- */
    if (purpose === "audio") {
      lines.push(fill(L.roleAudio, head));
      lines.push("");
      lines.push(L.hTimeline);
      comp.sections.forEach((sec, i) => {
        const rows = rowsOf(i);
        const scale = scaleOf(rows);
        const p = sec.parameters || {};
        let line = fill(L.audioLine, {
          a: clock(sec.start_sec),
          b: clock(sec.end_sec),
          name: sec.name,
          key: uniqueRuns((sec.keys || []).map((k) => musicName(k, lang))).slice(0, 3).join(" → "),
          scale: musicName(scale.name, lang) || L.balName[strongest(sec.target_forces_norm)],
          lean: leanOf(Number(sec.H_delta_target || 0)),
          contour: (L.contour[p.contour] || "").split(/[:：]/)[0],
          rhythm: (L.rhythm[p.rhythm_style] || "").split(/[,，]/)[0],
        });
        if (sec.transition === "glide" && i + 1 < comp.sections.length) line += L.audioGlide;
        lines.push(line);
        if (inc.chords && detail !== "concise") {
          lines.push(
            "  " +
              fill(L.audioStyle, {
                d: (Number(sec.duration_sec) / Math.max(1, sec.n_phrases)).toFixed(1),
                chords: uniqueRuns(sec.chords).join(" - "),
              })
          );
        }
      });
      if (inc.principle && detail === "full") {
        lines.push("");
        lines.push(L.principleShort);
      }
      return lines.join("\n");
    }

    /* ---- Note-writing model or human brief ---- */
    lines.push(fill(purpose === "brief" ? L.roleBrief : L.roleSymbolic, head));

    if (inc.principle) {
      lines.push("");
      lines.push(L.hPrinciple);
      if (detail === "concise") {
        lines.push(L.principleShort);
      } else {
        L.principle.forEach((s) => lines.push(`- ${s}`));
        [1, 2, 3, 4, 5, 6].forEach((b) => lines.push(`  ${L.balName[b]}: ${L.balMeans[b]}`));
        L.principleTail.forEach((s) => lines.push(`- ${s}`));
      }
    }

    lines.push("");
    lines.push(L.hOverview);
    lines.push(`- ${fill(L.ovLen, { len: clock(total), sec: total.toFixed(1), bpm })}`);
    lines.push(
      `- ${fill(L.ovSections, {
        list: comp.sections.map((s) => `${s.name} (${clock(s.start_sec)} - ${clock(s.end_sec)})`).join(sep),
      })}`
    );
    lines.push(`- ${fill(L.ovLead, { timbre })}`);
    if (inc.melody && comp.verification) {
      lines.push(`- ${fill(L.ovFid, { f: Number(comp.verification.melody_fidelity_pct || 0).toFixed(1) })}`);
    }

    const cp = comp.chord_plan;
    if (inc.chords && cp && cp.model) {
      const m = cp.model;
      const pct = (v) => Math.round(Number(v || 0) * 100);
      const mc = cp.motion_counts || {};
      lines.push("");
      lines.push(L.hChordModel);
      lines.push(
        `- ${
          m.kind === "learned"
            ? fill(L.cmLearned, { f: m.n_files || 0, n: m.n_transitions || 0, h: pct(m.hold_prob) })
            : fill(L.cmFunctional, { d: pct(m.dominant_share), s: pct(m.substitute_share), h: pct(m.hold_prob) })
        }`
      );
      lines.push(`- ${L.cmFit}`);
      if (detail !== "concise") {
        lines.push(
          `- ${fill(L.cmCounts, { d: mc.dominant || 0, s: mc.subdominant || 0, h: mc.hold || 0, o: (mc.tritone || 0) + (mc.parallel || 0) })}`
        );
      }
      lines.push(`- ${L.cmUse}`);
    }

    comp.sections.forEach((sec, i) => {
      const rows = rowsOf(i);
      const notes = notesOf(i);
      const p = sec.parameters || {};
      const dPhrase = Number(sec.duration_sec) / Math.max(1, sec.n_phrases);
      lines.push("");
      lines.push(
        fill(L.hSection, {
          i: i + 1,
          name: sec.name,
          a: clock(sec.start_sec),
          b: clock(sec.end_sec),
          n: sec.n_phrases,
          d: dPhrase.toFixed(1),
        })
      );
      if (detail !== "concise") {
        const src =
          sec.kind !== "manual" && sec.file_name
            ? fill(L.sSourceFile, { file: sec.file_name, a: clock(sec.source_start_sec), b: clock(sec.source_end_sec) })
            : "";
        lines.push(`- ${fill(L.sSource, { kind: L.kind[sec.kind] || sec.kind, detail: src })}`);
        if (p.variation_mode && p.variation_mode !== "iso_balance_exact") {
          lines.push(`- ${fill(L.sMethod, { m: L.method[p.variation_mode] || p.variation_mode })}`);
        }
      }
      if (inc.targets) {
        lines.push(`- ${fill(L.sTarget, { vals: sixValues(sec.target_forces_norm) })}`);
        const dh = Number(sec.H_delta_target || 0);
        lines.push(`- ${fill(L.sDH, { dh: (dh >= 0 ? "+" : "") + dh.toFixed(3), lean: leanOf(dh) })}`);
        if (detail !== "concise") {
          lines.push(`- ${fill(L.sStrong, { name: L.balName[strongest(sec.target_forces_norm)] })}`);
        }
      }
      if (inc.chords) {
        lines.push(`- ${fill(L.sKeys, { keys: uniqueRuns((sec.keys || []).map((k) => musicName(k, lang))).join(" → ") })}`);
        lines.push(`- ${fill(L.sChords, { chords: (sec.chords || []).join(" | ") })}`);
        const scale = scaleOf(rows);
        if (scale.name) {
          lines.push(`- ${fill(L.sScale, { scale: musicName(scale.name, lang) })}`);
          if (detail !== "concise" && scale.notes.length) {
            lines.push(`- ${fill(L.sScaleNotes, { notes: scale.notes.join(" ") })}`);
          }
        }
      }
      if (inc.weights && Array.isArray(sec.melody_pc_weights_l1)) {
        const shares = sec.melody_pc_weights_l1
          .map((v, pc) => ({ pc, v: Number(v) }))
          .filter((o) => o.v >= 0.01)
          .sort((a, b) => b.v - a.v)
          .slice(0, detail === "concise" ? 5 : 12)
          .map((o) => `${PC[o.pc]} ${(o.v * 100).toFixed(0)}%`)
          .join(sep);
        if (shares) lines.push(`- ${fill(L.sShares, { shares })}`);
      }
      if (detail !== "concise") {
        lines.push(
          `- ${fill(L.sMelody, {
            contour: L.contour[p.contour] || p.contour,
            rhythm: L.rhythm[p.rhythm_style] || p.rhythm_style,
            range: sec.pitch_range || "",
            nps: (Number(sec.n_melody_notes || 0) / Math.max(0.1, Number(sec.duration_sec))).toFixed(1),
          })}`
        );
        if (i + 1 < comp.sections.length) lines.push(`- ${sec.transition === "glide" ? L.sGlide : L.sHold}`);
      }
      if (detail === "full" && inc.targets && rows.length) {
        lines.push(`- ${L.sPhraseHead}`);
        rows.forEach((wb) => {
          const six = [1, 2, 3, 4, 5, 6].map((b) => fval(wb.target_forces_norm, b).toFixed(2)).join(" ");
          lines.push(`    ${clock(wb.start_sec)}-${clock(wb.end_sec)} | ${wb.chord} | ${musicName(wb.key_name, lang)} | ${six}`);
        });
      }
      if (inc.melody && notes.length) {
        const cap = detail === "full" ? notes.length : detail === "standard" ? 24 : 8;
        const shown = notes.slice(0, cap);
        const cut = shown.length < notes.length ? fill(L.sRefCut, { k: shown.length, n: notes.length }) : "";
        lines.push(`- ${fill(L.sRef, { cut })}`);
        lines.push(`    ${shown.map((n) => `${n.pitch_name}:${Number(n.duration_sec).toFixed(2)}`).join(" ")}`);
      }
    });

    if (inc.targets && detail !== "concise") {
      lines.push("");
      lines.push(L.hUse);
      L.use.forEach((s, k) => lines.push(`${k + 1}. ${s}`));
    }
    if (inc.check) {
      lines.push("");
      lines.push(L.hCheck);
      const refRmse = Number((comp.verification && comp.verification.mean_melody_rmse) || 0).toFixed(3);
      L.check.forEach((s, k) => lines.push(`${k + 1}. ${fill(s, { r: refRmse })}`));
    }
    if (purpose === "symbolic") {
      lines.push("");
      lines.push(L.hOutput);
      L.output.forEach((s) => lines.push(`- ${s}`));
    }
    return lines.join("\n");
  }

  window.buildComposerPrompt = buildComposerPrompt;
})();
