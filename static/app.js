/* 赛博赛半仙 · 太虚代码黄历 MCP 外挂 v2.0 前端主逻辑 */
(() => {
  "use strict";

  const STORAGE_API = "cyber_code_almanac_api_v1";
  const STORAGE_ARCHIVE = "cyber_code_almanac_archive_v1";
  const STORAGE_MERIT = "cyber_code_almanac_merit_v1";

  const state = {
    mode: "offline",
    soundOn: true,
    masterId: "xuanwei",
    focus: "通用编码",
    status: null,
    almanac: null,
    hexagram: null,
    answer: null,
    fengshui: null,
    auspicious: null,
    talisman: null,
    cpuHistory: [],
    manualLines: [],
    quickCfgKey: "antigravity",
    merit: Number(localStorage.getItem(STORAGE_MERIT) || "0"),
    audioCtx: null,
    pollPaused: false,
    quipIndex: 0,
    hexCatalog: null,
    exorcism: null,
    deployCheck: null,
    mcpViewMode: "pretty",
    lastMcpResp: null,
    mcpHistory: [],
    comboCount: 0,
    lastKnockMs: 0,
    chantTimer: null,
  };

  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => Array.from(document.querySelectorAll(sel));

  function escHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  let toastTimer = null;
  function showToast(msg, ms = 2400) {
    const el = $("#toast");
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, ms);
  }

  async function apiFetch(url, options = {}) {
    const resp = await fetch(url, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    const data = await resp.json().catch(() => ({ ok: false, error: `HTTP ${resp.status}` }));
    if (!resp.ok || data.ok === false) {
      throw new Error(data.error || `请求失败（HTTP ${resp.status}）`);
    }
    return data;
  }

  function loadApiConfig() {
    try {
      return JSON.parse(localStorage.getItem(STORAGE_API) || "null") || {
        provider: "openai",
        base_url: "https://api.deepseek.com/v1",
        model: "deepseek-chat",
        api_key: "",
      };
    } catch {
      return { provider: "openai", base_url: "", model: "", api_key: "" };
    }
  }

  function saveArchiveItem(type, title, summary) {
    let list = [];
    try { list = JSON.parse(localStorage.getItem(STORAGE_ARCHIVE) || "[]"); } catch { list = []; }
    list.unshift({
      time: new Date().toLocaleString("zh-CN"),
      type,
      title,
      summary: String(summary || "").slice(0, 240),
    });
    localStorage.setItem(STORAGE_ARCHIVE, JSON.stringify(list.slice(0, 40)));
  }

  // -------------------------------------------------------------------------
  // Web Audio 合成古风/电子音效
  // -------------------------------------------------------------------------
  function ensureAudio() {
    if (!state.soundOn) return null;
    if (!state.audioCtx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (AC) state.audioCtx = new AC();
    }
    if (state.audioCtx && state.audioCtx.state === "suspended") {
      state.audioCtx.resume().catch(() => {});
    }
    return state.audioCtx;
  }

  function playTone(kind) {
    const ctx = ensureAudio();
    if (!ctx) return;
    const now = ctx.currentTime;
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain);
    gain.connect(ctx.destination);

    if (kind === "woodfish") {
      osc.type = "triangle";
      osc.frequency.setValueAtTime(520, now);
      osc.frequency.exponentialRampToValueAtTime(210, now + 0.11);
      gain.gain.setValueAtTime(0.24, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.15);
      osc.start(now); osc.stop(now + 0.16);
    } else if (kind === "coin") {
      osc.type = "sine";
      osc.frequency.setValueAtTime(1680, now);
      osc.frequency.exponentialRampToValueAtTime(1120, now + 0.18);
      gain.gain.setValueAtTime(0.11, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.22);
      osc.start(now); osc.stop(now + 0.24);
    } else if (kind === "chime") {
      osc.type = "sine";
      osc.frequency.setValueAtTime(660, now);
      osc.frequency.exponentialRampToValueAtTime(880, now + 0.25);
      gain.gain.setValueAtTime(0.12, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.48);
      osc.start(now); osc.stop(now + 0.5);
    } else if (kind === "seal") {
      osc.type = "sawtooth";
      osc.frequency.setValueAtTime(180, now);
      osc.frequency.exponentialRampToValueAtTime(95, now + 0.16);
      gain.gain.setValueAtTime(0.09, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.2);
      osc.start(now); osc.stop(now + 0.22);
    }
  }

  // -------------------------------------------------------------------------
  // 4 位坐堂赛博半仙动态内联 SVG 立绘
  // -------------------------------------------------------------------------
  function masterSvg(id) {
    if (id === "jiuwei") {
      return `<svg viewBox="0 0 90 90">
        <circle cx="45" cy="45" r="38" fill="none" stroke="#06B6D4" stroke-opacity="0.35" stroke-dasharray="5 3"/>
        <path d="M22 36 L14 14 L34 26 Z" fill="#0E7490" stroke="#67E8F9" stroke-width="1.5"/>
        <path d="M68 36 L76 14 L56 26 Z" fill="#0E7490" stroke="#67E8F9" stroke-width="1.5"/>
        <circle cx="45" cy="46" r="22" fill="#164E63" stroke="#67E8F9" stroke-width="2"/>
        <path d="M31 44 Q37 39 42 44 M48 44 Q53 39 59 44" fill="none" stroke="#F8FAFC" stroke-width="2.4" stroke-linecap="round"/>
        <path d="M39 55 Q45 59 51 55" fill="none" stroke="#FDE68A" stroke-width="2" stroke-linecap="round"/>
        <rect x="33" y="21" width="24" height="5" rx="2.5" fill="#F59E0B"/>
        <circle cx="45" cy="70" r="5" fill="#EF4444" stroke="#FDE68A" stroke-width="1.4"/>
      </svg>`;
    }
    if (id === "chanxin") {
      return `<svg viewBox="0 0 90 90">
        <circle cx="45" cy="45" r="37" fill="none" stroke="#22C55E" stroke-opacity="0.38" stroke-width="2"/>
        <circle cx="45" cy="45" r="30" fill="none" stroke="#86EFAC" stroke-opacity="0.25" stroke-dasharray="3 4"/>
        <circle cx="45" cy="46" r="22" fill="#14532D" stroke="#86EFAC" stroke-width="2"/>
        <path d="M33 44 Q38 47 42 44 M48 44 Q52 47 57 44" fill="none" stroke="#DCFCE7" stroke-width="2.3" stroke-linecap="round"/>
        <circle cx="45" cy="34" r="2.2" fill="#FDE68A"/>
        <path d="M38 55 H52" stroke="#86EFAC" stroke-width="2" stroke-linecap="round"/>
        <path d="M22 72 Q45 60 68 72" fill="none" stroke="#22C55E" stroke-width="3" stroke-linecap="round"/>
      </svg>`;
    }
    if (id === "xuanmao") {
      return `<svg viewBox="0 0 90 90">
        <circle cx="45" cy="45" r="38" fill="none" stroke="#A855F7" stroke-opacity="0.4" stroke-dasharray="4 4"/>
        <path d="M23 40 L20 15 L39 28 Z" fill="#1E1B4B" stroke="#C084FC" stroke-width="1.8"/>
        <path d="M67 40 L70 15 L51 28 Z" fill="#1E1B4B" stroke="#C084FC" stroke-width="1.8"/>
        <ellipse cx="45" cy="48" rx="24" ry="20" fill="#1E1B4B" stroke="#C084FC" stroke-width="2"/>
        <ellipse cx="36" cy="45" rx="4.5" ry="5.5" fill="#FDE68A"/>
        <ellipse cx="54" cy="45" rx="4.5" ry="5.5" fill="#FDE68A"/>
        <rect x="35" y="42" width="2" height="6" rx="1" fill="#090D16"/>
        <rect x="53" y="42" width="2" height="6" rx="1" fill="#090D16"/>
        <path d="M41 55 Q45 58 49 55" fill="none" stroke="#E9D5FF" stroke-width="2" stroke-linecap="round"/>
        <path d="M18 50 L28 51 M18 56 L28 54 M62 51 L72 50 M62 54 L72 56" stroke="#C084FC" stroke-width="1.4" stroke-linecap="round"/>
      </svg>`;
    }
    return `<svg viewBox="0 0 90 90">
      <circle cx="45" cy="45" r="38" fill="none" stroke="#F59E0B" stroke-opacity="0.42" stroke-dasharray="6 3"/>
      <path d="M24 31 L45 14 L66 31 Z" fill="#78350F" stroke="#FDE68A" stroke-width="1.8"/>
      <rect x="42" y="11" width="6" height="9" rx="2" fill="#F59E0B"/>
      <circle cx="45" cy="46" r="20" fill="#1E293B" stroke="#FDE68A" stroke-width="2"/>
      <path d="M32 43 Q37 40 42 43 M48 43 Q53 40 58 43" fill="none" stroke="#FDE68A" stroke-width="2.2" stroke-linecap="round"/>
      <circle cx="37" cy="46" r="2" fill="#F8FAFC"/>
      <circle cx="53" cy="46" r="2" fill="#F8FAFC"/>
      <path d="M34 59 Q45 78 56 59" fill="none" stroke="#E2E8F0" stroke-width="3.2" stroke-linecap="round"/>
      <path d="M40 59 Q45 72 50 59" fill="none" stroke="#94A3B8" stroke-width="2" stroke-linecap="round"/>
    </svg>`;
  }

  function renderMasters() {
    const masters = (state.status && state.status.masters) || [];
    const tabsEl = $("#master-tabs");
    tabsEl.innerHTML = masters.map((m) =>
      `<button class="master-tab ${m.id === state.masterId ? "active" : ""}" data-master="${escHtml(m.id)}">${escHtml(m.name)}</button>`
    ).join("");
    const active = masters.find((m) => m.id === state.masterId) || masters[0];
    if (active) {
      $("#master-portrait").innerHTML = masterSvg(active.id);
      $("#master-name").textContent = active.title;
      $("#master-bubble").textContent = active.greeting;
    }
    tabsEl.querySelectorAll(".master-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.masterId = btn.dataset.master;
        playTone("chime");
        renderMasters();
      });
    });
  }

  // -------------------------------------------------------------------------
  // 真实硬件天象仪 + 五行雷达 SVG
  // -------------------------------------------------------------------------
  function renderTelemetry(tel, gz) {
    if (!tel) return;
    $("#tel-source-pill").textContent = tel.telemetry_source || "stdlib";
    $("#tel-cpu").textContent = `${tel.cpu_percent.toFixed(1)}%`;
    $("#tel-ram").textContent = `${tel.memory_percent.toFixed(1)}%`;
    $("#tel-disk").textContent = `${tel.disk_percent.toFixed(1)}%`;
    $("#bar-cpu").style.width = `${Math.min(100, tel.cpu_percent)}%`;
    $("#bar-ram").style.width = `${Math.min(100, tel.memory_percent)}%`;
    $("#bar-disk").style.width = `${Math.min(100, tel.disk_percent)}%`;
    $("#tel-meta").textContent = `进程 ${tel.process_count} · 开机 ${tel.uptime_hours}h · RAM ${tel.memory_used_gb}/${tel.memory_total_gb}G`;

    state.cpuHistory.push(tel.cpu_percent);
    if (state.cpuHistory.length > 28) state.cpuHistory.shift();
    const pts = state.cpuHistory;
    const svg = $("#cpu-sparkline");
    if (pts.length > 1) {
      const step = 260 / Math.max(1, pts.length - 1);
      const d = pts.map((v, i) => `${(i * step).toFixed(1)},${(40 - (v / 100) * 34).toFixed(1)}`).join(" ");
      svg.innerHTML = `
        <polyline points="0,40 ${d} 260,40" fill="rgba(245,158,11,0.16)" stroke="none"/>
        <polyline points="${d}" fill="none" stroke="#F59E0B" stroke-width="2" stroke-linejoin="round"/>
      `;
    } else {
      svg.innerHTML = `<line x1="0" y1="22" x2="260" y2="22" stroke="rgba(245,158,11,0.45)" stroke-dasharray="4 4"/>`;
    }

    if (gz) {
      const stTxt = gz.solar_term ? ` · ${gz.solar_term.current}` : "";
      $("#hdr-ganzhi").textContent = `${gz.full_bazi} · ${gz.shichen_name}（${gz.shichen_alias}）${stTxt}`;
      renderWuXingRadar(gz.silicon_wuxing);
    }

    const portrait = $("#master-portrait");
    if (portrait) portrait.classList.toggle("hot", Number(tel.cpu_percent) >= 75);

    const topEl = $("#tel-top-procs");
    if (topEl) {
      const procs = tel.top_processes || [];
      topEl.innerHTML = procs.length
        ? procs.map((p) => `<span class="proc-chip" title="实时内存占用">${escHtml(p.name)} ${p.memory_mb}M</span>`).join("")
        : "";
    }
  }

  function renderWuXingRadar(wx) {
    if (!wx) return;
    const keys = ["金", "木", "水", "火", "土"];
    const colors = { "金": "#FDE68A", "木": "#86EFAC", "水": "#67E8F9", "火": "#FCA5A5", "土": "#F59E0B" };
    const cx = 110, cy = 92, R = 62;
    const ang = (i) => (-Math.PI / 2) + (i * 2 * Math.PI / 5);
    const pt = (i, r) => [cx + Math.cos(ang(i)) * r, cy + Math.sin(ang(i)) * r];

    let grid = "";
    [0.33, 0.66, 1.0].forEach((f) => {
      const poly = keys.map((_, i) => pt(i, R * f).map((n) => n.toFixed(1)).join(",")).join(" ");
      grid += `<polygon points="${poly}" fill="none" stroke="rgba(148,163,184,0.22)" stroke-width="1"/>`;
    });
    const axes = keys.map((_, i) => {
      const [x, y] = pt(i, R);
      return `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="rgba(148,163,184,0.2)"/>`;
    }).join("");
    const dataPts = keys.map((k, i) => pt(i, R * ((wx.scores[k] || 30) / 100)).map((n) => n.toFixed(1)).join(",")).join(" ");
    const labels = keys.map((k, i) => {
      const [lx, ly] = pt(i, R + 22);
      return `<text x="${lx.toFixed(1)}" y="${(ly + 4).toFixed(1)}" text-anchor="middle" fill="${colors[k]}" font-size="11.5" font-weight="700">${k} ${wx.scores[k]}</text>`;
    }).join("");

    $("#wuxing-radar").innerHTML = `
      ${grid}${axes}
      <polygon points="${dataPts}" fill="rgba(245,158,11,0.25)" stroke="#F59E0B" stroke-width="2"/>
      ${labels}
    `;
    $("#wuxing-summary").innerHTML = `最旺 <strong>${escHtml(wx.dominant)}</strong> · 偏弱 <strong>${escHtml(wx.lacking)}</strong>：${escHtml(wx.advice)}`;
  }

  // -------------------------------------------------------------------------
  // 电子木鱼
  // -------------------------------------------------------------------------
  function updateMeritUI() {
    $("#merit-count").textContent = String(state.merit);
    let rank = "见习码农";
    if (state.merit >= 100) rank = "零Bug真君";
    else if (state.merit >= 50) rank = "太虚架构师";
    else if (state.merit >= 20) rank = "筑基极客";
    else if (state.merit >= 6) rank = "练气除虫师";
    $("#merit-rank").textContent = rank;
  }

  function knockFish() {
    const nowMs = Date.now();
    state.comboCount = (nowMs - state.lastKnockMs <= 1600) ? state.comboCount + 1 : 1;
    state.lastKnockMs = nowMs;
    const comboEl = $("#merit-combo");
    if (comboEl) {
      comboEl.hidden = state.comboCount < 2;
      comboEl.textContent = `连击 x${state.comboCount}`;
    }

    state.merit += 1;
    localStorage.setItem(STORAGE_MERIT, String(state.merit));
    updateMeritUI();
    playTone("woodfish");
    const btn = $("#btn-knock-fish");
    btn.classList.remove("knock");
    void btn.offsetWidth;
    btn.classList.add("knock");

    const texts = ["功德 +1", "Bug -1", "显存 +1%", "编译必过", "怨气消散"];
    const span = document.createElement("span");
    span.className = "float-pop";
    span.textContent = state.comboCount >= 3 ? `${texts[state.merit % texts.length]} x${state.comboCount}` : texts[state.merit % texts.length];
    $("#fish-float-layer").appendChild(span);
    setTimeout(() => span.remove(), 950);
  }

  // -------------------------------------------------------------------------
  // Tab 1: 今日黄历
  // -------------------------------------------------------------------------
  async function loadAlmanac(focusOverride) {
    if (focusOverride) state.focus = focusOverride;
    try {
      const data = await apiFetch("/api/almanac", {
        method: "POST",
        body: JSON.stringify({ focus: state.focus, master_id: state.masterId }),
      });
      state.almanac = data;
      renderTelemetry(data.telemetry, data.ganzhi);

      $("#alm-badge").textContent = data.fortune_badge;
      $("#alm-score").textContent = `${data.fortune_score}分`;
      $("#alm-level").textContent = data.fortune_level;
      $("#alm-sky-title").textContent = data.telemetry.sky_phenomenon.title;
      $("#alm-sky-summary").textContent = data.telemetry.sky_phenomenon.summary;
      $("#alm-sky-tags").innerHTML = (data.telemetry.sky_phenomenon.tags || [])
        .concat(data.ganzhi && data.ganzhi.solar_term ? [data.ganzhi.solar_term.summary] : [])
        .map((t) => `<span class="sky-mini">${escHtml(t)}</span>`).join("");

      const renderItems = (items) => items.map((it) => `
        <li>
          <div class="yiji-item-head"><span>${escHtml(it.title)}</span><span class="yiji-src">${escHtml(it.source)}</span></div>
          <div class="yiji-item-reason">${escHtml(it.reason)}</div>
        </li>
      `).join("");
      $("#alm-yi-list").innerHTML = renderItems(data.yi_list);
      $("#alm-ji-list").innerHTML = renderItems(data.ji_list);

      const cells = [
        ["今日值神", data.guardian_spirit],
        ["幸运技术", data.lucky_stack],
        ["吉利端口", `:${data.auspicious_port}`],
        ["续命饮品", data.lucky_drink],
        ["快捷键", data.lucky_shortcut],
        ["吉位方位", data.seat_direction],
      ];
      $("#alm-lucky-grid").innerHTML = cells.map(([k, v]) => `<div class="lucky-cell" title="点击复制「${escHtml(v)}」" data-copy="${escHtml(v)}"><span>${escHtml(k)}</span><strong>${escHtml(v)}</strong></div>`).join("");
      $$("#alm-lucky-grid .lucky-cell").forEach((cell) => {
        cell.addEventListener("click", () => copyText(cell.dataset.copy, `已复制：${cell.dataset.copy}`));
      });
      $("#alm-verse").textContent = `“${data.daily_verse}”`;

      $$(".focus-chip").forEach((b) => b.classList.toggle("active", b.dataset.focus === state.focus));
    } catch (err) {
      showToast(`黄历推演失败：${err.message}`, 3500);
    }
  }

  // -------------------------------------------------------------------------
  // Tab 2: 六爻摇卦（支持手摇 6 爻 + 一键成卦）
  // -------------------------------------------------------------------------
  function animateCoins(vals) {
    const labels = ["乾", "坤", "元"];
    $$("#coins-row .coin").forEach((coin, i) => {
      coin.classList.remove("toss-anim");
      void coin.offsetWidth;
      coin.classList.add("toss-anim");
      const isBack = vals[i] === 3;
      coin.classList.toggle("tail", isBack);
      coin.innerHTML = `<span>${isBack ? "背" : labels[i]}</span>`;
    });
  }

  async function tossOneLine() {
    if (state.manualLines.length >= 6) state.manualLines = [];
    const coins = [0, 1, 2].map(() => (Math.random() < 0.5 ? 2 : 3));
    const sum = coins.reduce((a, b) => a + b, 0);
    state.manualLines.push(sum);
    animateCoins(coins);
    playTone("coin");
    const posNames = ["初爻", "二爻", "三爻", "四爻", "五爻", "上爻"];
    const lblMap = { 6: "老阴(动×)", 7: "少阳", 8: "少阴", 9: "老阳(动○)" };
    $("#toss-step").textContent = `${state.manualLines.length}/6`;
    $("#coin-status").textContent = `已摇出第 ${state.manualLines.length} 爻【${posNames[state.manualLines.length - 1]}】：${lblMap[sum]}（三币之和 ${sum}）`;
    renderPartialLines();
    if (state.manualLines.length === 6) {
      await runDivine(state.manualLines.slice());
    }
  }

  function renderPartialLines() {
    const posNames = ["初爻", "二爻", "三爻", "四爻", "五爻", "上爻"];
    const rows = [];
    for (let i = 5; i >= 0; i--) {
      const v = state.manualLines[i];
      if (!v) {
        rows.push(`<div class="hex-line-row"><span class="hex-pos">${posNames[i]}</span><div class="hex-bar-wrap"><span style="color:#475569;font-size:11px;">待摇…</span></div><span class="hex-mv-mark"></span></div>`);
      } else {
        const isYang = v === 7 || v === 9;
        const isMv = v === 6 || v === 9;
        const bars = isYang ? `<div class="hex-bar"></div>` : `<div class="hex-bar yin"></div><div class="hex-bar yin"></div>`;
        rows.push(`<div class="hex-line-row"><span class="hex-pos">${posNames[i]}</span><div class="hex-bar-wrap ${isMv ? "moving" : ""}">${bars}</div><span class="hex-mv-mark">${v === 9 ? "○" : v === 6 ? "×" : ""}</span></div>`);
      }
    }
    $("#hex-lines-visual").innerHTML = rows.join("");
  }

  async function runDivine(manualLines = null) {
    const question = $("#hex-question").value.trim() || "今日编码与上线是否顺遂？";
    if (!manualLines) {
      animateCoins([2, 3, 2].map(() => (Math.random() < 0.5 ? 2 : 3)));
      playTone("coin");
    }
    try {
      const data = await apiFetch("/api/divine", {
        method: "POST",
        body: JSON.stringify({ question, manual_lines: manualLines, master_id: state.masterId }),
      });
      state.hexagram = data;
      state.manualLines = data.lines.map((l) => l.value);
      $("#toss-step").textContent = "6/6";
      $("#coin-status").textContent = `成卦完毕：本卦【${data.primary.name}】${data.transformed ? ` → 变卦【${data.transformed.name}】` : "（静卦）"}`;
      renderPartialLines();

      const p = data.primary;
      const t = data.transformed;
      $("#hex-detail-card").innerHTML = `
        <div class="hex-title-line">
          <span class="hex-unicode">${escHtml(p.unicode_hexagram)}</span>
          <span class="hex-name">第${p.number}卦 · ${escHtml(p.name)}</span>
          <span class="hex-grade-pill">${escHtml(p.grade)}</span>
        </div>
        <p class="hex-p"><strong>传统要义：</strong>${escHtml(p.classic_judgment)}</p>
        <p class="hex-p"><strong>赛博卦辞：</strong>${escHtml(p.cyber_interpretation)}</p>
        <p class="hex-p"><strong>行动指南：</strong>${escHtml(p.action_guide)}</p>
        ${t ? `<p class="hex-p" style="color:#67E8F9"><strong>变卦 → 第${t.number}卦「${escHtml(t.name)}」：</strong>${escHtml(t.cyber_interpretation)}</p>` : ""}
        <p class="hex-p" style="color:#FDE68A"><strong>总断：</strong>${escHtml(data.synthesis)}</p>
      `;
      $("#btn-interpret-hex").disabled = false;
      $("#btn-copy-hex").disabled = false;
      $("#master-bubble").textContent = `已起出「${p.name}」（${p.grade}），动爻：${data.moving_positions.join("、") || "无"}。`;
      saveArchiveItem("六爻摇卦", `第${p.number}卦 ${p.name}（${p.grade}）`, `问：${question} | ${p.cyber_interpretation}`);
    } catch (err) {
      showToast(`摇卦失败：${err.message}`, 3200);
    }
  }

  // -------------------------------------------------------------------------
  // Tab 3: 答案之书
  // -------------------------------------------------------------------------
  async function drawAnswerBook() {
    try {
      const data = await apiFetch("/api/answer_book", {
        method: "POST",
        body: JSON.stringify({
          question: $("#ans-question").value.trim(),
          category: $("#ans-chapter").value,
          master_id: state.masterId,
        }),
      });
      state.answer = data;
      const e = data.entry;
      const card = $("#grimoire-card");
      card.classList.remove("reveal");
      void card.offsetWidth;
      card.classList.add("reveal");
      playTone("chime");

      $("#ans-page-no").textContent = `${e.page_no} · 共 ${data.total_entries} 签`;
      $("#ans-chapter-tag").textContent = e.chapter;
      $("#ans-quote").textContent = `「${e.answer_cn}」`;
      $("#ans-en").textContent = e.answer_en;
      $("#ans-sub").textContent = `半仙批注：${e.subtext}`;
      $("#ans-res-bar").style.width = `${data.resonance_percent}%`;
      $("#ans-res-pct").textContent = `${data.resonance_percent}%`;
      $("#btn-interpret-answer").disabled = false;
      saveArchiveItem("答案之书", `${e.page_no} ${e.chapter}`, `${e.answer_cn}（所惑：${data.question}）`);
    } catch (err) {
      showToast(`翻书失败：${err.message}`, 3200);
    }
  }

  // -------------------------------------------------------------------------
  // Tab 3 (v3.0): 报错驱邪诊断
  // -------------------------------------------------------------------------
  async function runExorcism() {
    const errMsg = $("#exo-input").value.trim();
    if (!errMsg) {
      showToast("请先粘贴报错信息或点击上方样本", 2800);
      return;
    }
    try {
      const data = await apiFetch("/api/exorcise", {
        method: "POST",
        body: JSON.stringify({ error_message: errMsg, master_id: state.masterId }),
      });
      state.exorcism = data;
      const sevCls = data.severity.includes("高") ? "high" : data.severity.includes("轻") ? "low" : "mid";
      $("#exo-result").innerHTML = `
        <div class="exo-head">
          <div class="exo-demon">${escHtml(data.demon_name)}</div>
          <span class="sev-pill ${sevCls}">${escHtml(data.severity)}</span>
        </div>
        <div style="font-size:11.5px;color:var(--text-muted)">分类：${escHtml(data.category)} · 语言：<code>${escHtml(data.language_detected)}</code> · 命中指纹：<code>${escHtml(data.matched_pattern)}</code></div>
        <div style="font-size:12.5px;color:var(--text-main)"><strong>病根直指：</strong>${escHtml(data.root_cause_hint)}</div>
        <div style="font-size:11.5px;color:#67E8F9"><strong>硬件关联：</strong>${escHtml(data.hardware_correlation)}</div>
        <ol class="fs-list">${data.debug_steps.map((s) => `<li>${escHtml(s)}</li>`).join("")}</ol>
        <div class="verse-box" style="font-size:13px;padding:6px 10px;">镇心咒：“${escHtml(data.calming_mantra)}”</div>
      `;
      $("#btn-interpret-exorcism").disabled = false;
      $("#btn-copy-exorcism").disabled = false;
      playTone("seal");
      saveArchiveItem("报错驱邪", `${data.demon_name}（${data.severity}）`, data.root_cause_hint);
    } catch (err) {
      showToast(`驱邪诊断失败：${err.message}`, 3200);
    }
  }

  // -------------------------------------------------------------------------
  // Tab 5 (v3.0): 一键发版红绿灯体检
  // -------------------------------------------------------------------------
  async function runDeployCheck() {
    const svc = $("#dep-service").value.trim() || "当前项目";
    const repoPath = $("#fs-path").value.trim() || ".";
    try {
      const data = await apiFetch("/api/deploy_check", {
        method: "POST",
        body: JSON.stringify({ service_name: svc, repo_path: repoPath, master_id: state.masterId }),
      });
      state.deployCheck = data;
      const cls = data.verdict_code === "GO" ? "go" : data.verdict_code === "HOLD" ? "hold" : "caution";
      const hx = data.hexagram_summary;
      $("#dep-result").innerHTML = `
        <div class="deploy-banner">
          <div class="traffic-light ${cls}">${data.readiness_score}</div>
          <div>
            <div><strong style="color:var(--gold-bright)">${escHtml(data.verdict_label)}</strong></div>
            <div style="font-size:11px;color:var(--text-muted)">最佳窗口：${escHtml(data.best_window.shichen)}（${escHtml(data.best_window.range)}） · 辅卦：第${hx.number}卦「${escHtml(hx.name)}」（${escHtml(hx.grade)}）</div>
          </div>
        </div>
        ${data.blockers.length ? `<ul class="fs-list" style="color:#FCA5A5">${data.blockers.map((b) => `<li>⛔ 阻塞：${escHtml(b)}</li>`).join("")}</ul>` : ""}
        ${data.warnings.length ? `<ul class="fs-list" style="color:#FDE68A">${data.warnings.map((w) => `<li>⚠️ 提醒：${escHtml(w)}</li>`).join("")}</ul>` : ""}
        <ul class="fs-list" style="color:#86EFAC">${data.passed_checks.map((p) => `<li>✅ 通过：${escHtml(p)}</li>`).join("")}</ul>
      `;
      $("#btn-copy-deploy").disabled = false;
      playTone("chime");
    } catch (err) {
      $("#dep-result").innerHTML = `<div style="color:#FCA5A5">体检失败：${escHtml(err.message)}</div>`;
    }
  }

  // -------------------------------------------------------------------------
  // Tab 5: Git 风水 & 十二时辰择吉 / 测名
  // -------------------------------------------------------------------------
  async function scanFengShui() {
    const repoPath = $("#fs-path").value.trim() || ".";
    try {
      const data = await apiFetch("/api/git_fengshui", {
        method: "POST",
        body: JSON.stringify({ repo_path: repoPath, master_id: state.masterId }),
      });
      state.fengshui = data;
      const cls = data.fengshui_score >= 72 ? "" : data.fengshui_score >= 48 ? "warn" : "bad";
      const infoHtml = data.is_git_repo
        ? `分支 <code>${escHtml(data.branch)}</code> · 修改 ${data.working_tree.modified} · 未跟踪 ${data.working_tree.untracked} · 深夜提交 ${data.commit_stats.late_night_ratio}%`
        : `非 Git 目录（真实顶层扫描）· 文件 ${data.dir_stats.files} · 子目录 ${data.dir_stats.dirs}`;
      $("#fs-result").innerHTML = `
        <div class="fs-score-row">
          <div class="fs-dial ${cls}">${data.fengshui_score}</div>
          <div>
            <div><strong style="color:var(--gold-bright)">${escHtml(data.aura_title)}</strong> · 怨气值 ${data.resentment_level}/100</div>
            <div style="font-size:11px;color:var(--text-muted)">${infoHtml}</div>
          </div>
        </div>
        <ul class="fs-list">${data.findings.map((f) => `<li>${escHtml(f)}</li>`).join("")}</ul>
        <ul class="fs-list" style="color:#86EFAC">${data.advice.map((a) => `<li>建议：${escHtml(a)}</li>`).join("")}</ul>
      `;
    } catch (err) {
      $("#fs-result").innerHTML = `<div style="color:#FCA5A5">堪舆失败：${escHtml(err.message)}</div>`;
    }
  }

  async function calcAuspicious() {
    const action = $("#aus-action").value || "上线发版";
    const identifier = $("#aus-identifier").value.trim();
    try {
      const data = await apiFetch("/api/auspicious", {
        method: "POST",
        body: JSON.stringify({ action, identifier }),
      });
      state.auspicious = data;
      $("#aus-timeline").innerHTML = data.timeline.map((it) => {
        const cls = it.level === "吉" ? "good" : it.level === "凶" ? "bad" : "";
        return `<div class="tl-cell ${cls} ${it.is_current ? "now" : ""}" title="${escHtml(it.range)}">
          <div>${escHtml(it.shichen)}</div>
          <div class="tl-score">${it.score}</div>
          <div style="font-size:10px;color:var(--text-muted)">${escHtml(it.level)}</div>
        </div>`;
      }).join("");
      if (data.naming) {
        const n = data.naming;
        $("#aus-naming").innerHTML = `
          <div><strong style="color:var(--gold-bright)">「${escHtml(n.identifier)}」· ${escHtml(n.grade)}（${n.score}分）</strong> · 风格 <code>${escHtml(n.style)}</code> · 五格数理 <code>${n.ascii_numerology}</code></div>
          <div style="margin-top:3px">${n.issues.map((i) => escHtml(i)).join("；")}</div>
          <div style="margin-top:3px;color:#67E8F9">推荐命名（点击复制）：${n.suggestions.map((s) => `<code class="copy-code" data-copy="${escHtml(s)}">${escHtml(s)}</code>`).join(" / ")}</div>
        `;
        $$("#aus-naming .copy-code").forEach((el) => {
          el.addEventListener("click", () => copyText(el.dataset.copy, `已复制命名：${el.dataset.copy}`));
        });
      } else {
        $("#aus-naming").innerHTML = "";
      }
    } catch (err) {
      showToast(`择吉失败：${err.message}`, 3200);
    }
  }

  // -------------------------------------------------------------------------
  // Tab 5: 镇宅电子灵符
  // -------------------------------------------------------------------------
  function renderTalismanSvg(data) {
    const palettes = {
      cinnabar: { bg1: "#7F1D1D", bg2: "#450A0A", ink: "#FDE68A", accent: "#EF4444" },
      gold: { bg1: "#78350F", bg2: "#3B1806", ink: "#FEF08A", accent: "#F59E0B" },
      cyan: { bg1: "#164E63", bg2: "#082F49", ink: "#CFFAFE", accent: "#06B6D4" },
    };
    const p = palettes[data.palette] || palettes.cinnabar;
    const chars = data.title.split("");
    const step = Math.min(25, Math.floor(164 / Math.max(1, chars.length)));
    const startY = 114;
    const verticalTitle = chars.map((ch, i) =>
      `<text x="112" y="${startY + i * step}" text-anchor="middle" fill="${p.ink}" font-family="STKaiti,KaiTi,serif" font-size="22" font-weight="800">${escHtml(ch)}</text>`
    ).join("");
    return `<svg viewBox="0 0 224 356" width="224" height="356" style="border-radius:14px;box-shadow:0 12px 30px rgba(0,0,0,0.55)">
      <defs>
        <linearGradient id="talBg" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="${p.bg1}"/>
          <stop offset="100%" stop-color="${p.bg2}"/>
        </linearGradient>
      </defs>
      <rect width="224" height="356" rx="14" fill="url(#talBg)" stroke="${p.ink}" stroke-width="3"/>
      <rect x="11" y="11" width="202" height="334" rx="8" fill="none" stroke="${p.ink}" stroke-width="1.2" stroke-dasharray="5 3"/>
      <text x="112" y="42" text-anchor="middle" fill="${p.ink}" font-family="STKaiti,KaiTi,serif" font-size="14" letter-spacing="4">太虚赛博敕令</text>
      <path d="M56 56 H168 M72 64 L112 80 L152 64" fill="none" stroke="${p.ink}" stroke-width="2" stroke-linecap="round"/>
      <circle cx="112" cy="70" r="14" fill="none" stroke="${p.ink}" stroke-width="1.5"/>
      <text x="112" y="75" text-anchor="middle" fill="${p.ink}" font-family="STKaiti,KaiTi,serif" font-size="13">☯</text>
      ${verticalTitle}
      <text x="38" y="150" fill="${p.ink}" opacity="0.55" font-family="monospace" font-size="11" writing-mode="tb">01001101·10110010</text>
      <text x="186" y="150" fill="${p.ink}" opacity="0.55" font-family="monospace" font-size="11" writing-mode="tb">ZERO·BUG·GUARDIAN</text>
      <rect x="64" y="294" width="96" height="24" rx="4" fill="rgba(239,68,68,0.28)" stroke="${p.ink}" stroke-width="1.3"/>
      <text x="112" y="311" text-anchor="middle" fill="${p.ink}" font-family="STKaiti,KaiTi,serif" font-size="11.5">${escHtml(data.seal.slice(0, 6))}</text>
      <text x="112" y="335" text-anchor="middle" fill="${p.ink}" opacity="0.82" font-family="monospace" font-size="9.5">${escHtml(data.keeper)} · ${escHtml(data.serial)}</text>
    </svg>`;
  }

  async function drawTalisman(silent = false) {
    try {
      const data = await apiFetch("/api/talisman", {
        method: "POST",
        body: JSON.stringify({
          wish: $("#tal-wish").value || "镇压Bug",
          keeper: $("#tal-keeper").value.trim() || "赛博道友",
          comment_style: $("#tal-style").value || "python",
        }),
      });
      state.talisman = data;
      $("#talisman-svg-wrap").innerHTML = renderTalismanSvg(data);
      $("#talisman-ascii").textContent = data.ascii_comment;
      if (!silent) playTone("seal");
    } catch (err) {
      showToast(`请符失败：${err.message}`, 3200);
    }
  }

  // -------------------------------------------------------------------------
  // 三模深度批命/解卦
  // -------------------------------------------------------------------------
  async function runInterpret(topicType, outputSel, contextData, question) {
    const out = $(outputSel);
    out.hidden = false;
    out.innerHTML = `<div class="interpret-head"><span>正在恭请半仙推演（模式：${escHtml(state.mode)}）…</span></div>`;
    try {
      const res = await apiFetch("/api/interpret", {
        method: "POST",
        body: JSON.stringify({
          mode: state.mode,
          master_id: state.masterId,
          topic_type: topicType,
          question,
          context_data: contextData,
          api_config: state.mode === "api" ? loadApiConfig() : undefined,
        }),
      });
      out.innerHTML = `
        <div class="interpret-head">
          <span>${escHtml(res.master_name)}</span>
          <span class="truth-badge ${res.is_real_ai ? "real" : "offline"}">${escHtml(res.label)}</span>
        </div>
        <div>${escHtml(res.text)}</div>
      `;
      playTone("chime");
    } catch (err) {
      out.innerHTML = `<div class="interpret-head" style="color:#FCA5A5"><span>推演未能完成（绝不冒充真 AI）</span></div><div style="color:#FCA5A5">${escHtml(err.message)}</div>`;
    }
  }

  // -------------------------------------------------------------------------
  // 右栏 MCP 实时演练沙盒
  // -------------------------------------------------------------------------
  const DEFAULT_TOOL_ARGS = {
    cyber_almanac_today: { focus: "通用编码" },
    cyber_divine_hexagram: { question: "今晚推完代码上传 GitHub 顺不顺？" },
    cyber_book_of_answers: { question: "要不要休息十分钟？", category: "all" },
    cyber_git_fengshui: { repo_path: "." },
    cyber_auspicious_moment: { action: "上线发版", identifier: "tmpDataFinal2" },
    cyber_talisman_draw: { wish: "镇压Bug", keeper: "赛博道友", comment_style: "python" },
    cyber_bug_exorcism: { error_message: "torch.OutOfMemoryError: CUDA out of memory" },
    cyber_deploy_check: { service_name: "DemoSvc", repo_path: "." },
  };

  function populateMcpLab() {
    const sel = $("#mcp-method-select");
    const tools = (state.status && state.status.mcp_tools) || [];
    const prompts = (state.status && state.status.mcp_prompts) || [];
    const options = [
      { value: "tools/list", label: `tools/list（列出全部 ${tools.length} 个工具）` },
      { value: "resources/list", label: "resources/list（列出 4 个资源）" },
      { value: "prompts/list", label: `prompts/list（列出 ${prompts.length} 个提示模板）` },
      { value: "resources/read|almanac://telemetry/live", label: "resources/read → 实时硬件天象" },
      { value: "resources/read|almanac://system/diagnostics", label: "resources/read → 服务诊断信息" },
      ...tools.map((t) => ({ value: `tool|${t.name}`, label: `tools/call → ${t.name}` })),
      ...prompts.map((p) => ({ value: `prompt|${p.name}`, label: `prompts/get → ${p.name}` })),
    ];
    sel.innerHTML = options.map((o) => `<option value="${escHtml(o.value)}">${escHtml(o.label)}</option>`).join("");
    sel.addEventListener("change", syncLabArgsTemplate);
    syncLabArgsTemplate();
  }

  function syncLabArgsTemplate() {
    const v = $("#mcp-method-select").value;
    if (v.startsWith("tool|")) {
      const name = v.slice(5);
      const args = { ...(DEFAULT_TOOL_ARGS[name] || {}) };
      if ((name === "cyber_git_fengshui" || name === "cyber_deploy_check") && state.status && state.status.default_repo_path) {
        args.repo_path = state.status.default_repo_path;
      }
      $("#mcp-args-input").value = JSON.stringify(args, null, 2);
    } else if (v.startsWith("resources/read|")) {
      $("#mcp-args-input").value = JSON.stringify({ uri: v.split("|")[1] }, null, 2);
    } else if (v.startsWith("prompt|")) {
      const pname = v.slice(7);
      const sample = pname === "pre-deploy-ritual"
        ? { service_name: "DemoSvc" }
        : pname === "bug-stacktrace-exorcism"
        ? { error_message: "KeyError: 'user_id'" }
        : pname === "rubber-duck-exorcism"
        ? { symptom: "重启就好，一上线又崩" }
        : { focus: "通用编码" };
      $("#mcp-args-input").value = JSON.stringify(sample, null, 2);
    } else {
      $("#mcp-args-input").value = "{}";
    }
  }

  function renderMcpResp() {
    const resp = state.lastMcpResp;
    if (!resp) return;
    if (state.mcpViewMode === "pretty" && resp.result) {
      if (Array.isArray(resp.result.content) && resp.result.content[0] && resp.result.content[0].text) {
        $("#mcp-resp-out").textContent = resp.result.content[0].text;
        return;
      }
      if (Array.isArray(resp.result.contents) && resp.result.contents[0] && resp.result.contents[0].text) {
        $("#mcp-resp-out").textContent = resp.result.contents[0].text;
        return;
      }
      if (Array.isArray(resp.result.messages) && resp.result.messages[0] && resp.result.messages[0].content) {
        $("#mcp-resp-out").textContent = resp.result.messages[0].content.text;
        return;
      }
    }
    $("#mcp-resp-out").textContent = JSON.stringify(resp, null, 2);
  }

  async function runMcpLab() {
    const v = $("#mcp-method-select").value;
    let parsedArgs = {};
    try {
      parsedArgs = JSON.parse($("#mcp-args-input").value || "{}");
    } catch (err) {
      showToast(`JSON 参数格式错误：${err.message}`, 3200);
      return;
    }
    let method = v;
    let params = parsedArgs;
    if (v.startsWith("tool|")) {
      method = "tools/call";
      params = { name: v.slice(5), arguments: parsedArgs };
    } else if (v.startsWith("resources/read|")) {
      method = "resources/read";
      params = parsedArgs.uri ? parsedArgs : { uri: v.split("|")[1] };
    } else if (v.startsWith("prompt|")) {
      method = "prompts/get";
      params = { name: v.slice(7), arguments: parsedArgs };
    }

    try {
      const res = await apiFetch("/api/mcp_playground", {
        method: "POST",
        body: JSON.stringify({ method, params }),
      });
      $("#mcp-elapsed").textContent = `${res.elapsed_ms} ms`;
      $("#mcp-req-out").textContent = JSON.stringify(res.request_rpc, null, 2);
      state.lastMcpResp = res.response_rpc;
      renderMcpResp();

      const label = v.includes("|") ? v.split("|")[1] : v;
      state.mcpHistory = [{ label, ms: res.elapsed_ms, req: res.request_rpc, resp: res.response_rpc }, ...state.mcpHistory.filter((h) => h.label !== label)].slice(0, 5);
      const hr = $("#mcp-history-row");
      if (hr) {
        hr.innerHTML = state.mcpHistory.map((h, i) => `<button class="hist-pill" data-idx="${i}">${escHtml(h.label)} (${h.ms}ms)</button>`).join("");
        hr.querySelectorAll(".hist-pill").forEach((b) => {
          b.addEventListener("click", () => {
            const item = state.mcpHistory[Number(b.dataset.idx)];
            $("#mcp-req-out").textContent = JSON.stringify(item.req, null, 2);
            state.lastMcpResp = item.resp;
            $("#mcp-elapsed").textContent = `${item.ms} ms`;
            renderMcpResp();
          });
        });
      }
      playTone("chime");
    } catch (err) {
      showToast(`MCP 调用失败：${err.message}`, 3200);
    }
  }

  function renderQuickCfg() {
    const cfgs = (state.status && state.status.client_configs) || {};
    $("#quick-cfg-code").textContent = cfgs[state.quickCfgKey] || "{}";
    $$("#quick-cfg-tabs .cfg-tab").forEach((b) => b.classList.toggle("active", b.dataset.cfg === state.quickCfgKey));
  }

  // -------------------------------------------------------------------------
  // Canvas 1080x1440 高清镇宅海报生成
  // -------------------------------------------------------------------------
  function drawPoster() {
    const canvas = $("#poster-canvas");
    const ctx = canvas.getContext("2d");
    const W = 1080, H = 1440;
    const alm = state.almanac;
    const hex = state.hexagram;
    const theme = ($("#poster-theme") && $("#poster-theme").value) || "obsidian";
    const isRed = theme === "cinnabar";
    const isJade = theme === "jade";

    const grad = ctx.createLinearGradient(0, 0, 0, H);
    if (isRed) {
      grad.addColorStop(0, "#2B0808");
      grad.addColorStop(0.5, "#3F0D0D");
      grad.addColorStop(1, "#180404");
    } else if (isJade) {
      grad.addColorStop(0, "#052229");
      grad.addColorStop(0.5, "#0B323A");
      grad.addColorStop(1, "#04161A");
    } else {
      grad.addColorStop(0, "#0A1020");
      grad.addColorStop(0.5, "#111A2E");
      grad.addColorStop(1, "#070B14");
    }
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, W, H);

    // 双金框
    ctx.strokeStyle = isJade ? "#2DD4BF" : isRed ? "#FBBF24" : "#F59E0B";
    ctx.lineWidth = 6;
    ctx.strokeRect(38, 38, W - 76, H - 76);
    ctx.strokeStyle = isJade ? "rgba(153,246,228,0.45)" : "rgba(253,230,138,0.45)";
    ctx.lineWidth = 2;
    ctx.strokeRect(56, 56, W - 112, H - 112);

    ctx.fillStyle = isJade ? "#CCFBF1" : "#FDE68A";
    ctx.textAlign = "center";
    ctx.font = "bold 52px STKaiti, KaiTi, serif";
    ctx.fillText("赛博赛半仙 · 太虚代码黄历", W / 2, 148);

    const stLabel = alm && alm.ganzhi && alm.ganzhi.solar_term ? ` · ${alm.ganzhi.solar_term.current}` : "";
    const gzText = alm ? `${alm.date} · ${alm.ganzhi.full_bazi}${stLabel}` : new Date().toLocaleDateString("zh-CN");
    ctx.fillStyle = isJade ? "#5EEAD4" : isRed ? "#FED7AA" : "#67E8F9";
    ctx.font = "28px monospace";
    ctx.fillText(gzText, W / 2, 206);

    if (alm) {
      // 吉凶印
      ctx.fillStyle = "rgba(245,158,11,0.16)";
      ctx.strokeStyle = "#F59E0B";
      ctx.lineWidth = 4;
      ctx.beginPath();
      ctx.roundRect(W / 2 - 125, 250, 250, 140, 20);
      ctx.fill(); ctx.stroke();

      ctx.fillStyle = "#FDE68A";
      ctx.font = "bold 66px STKaiti, KaiTi, serif";
      ctx.fillText(alm.fortune_badge, W / 2, 330);
      ctx.font = "26px monospace";
      ctx.fillStyle = "#F59E0B";
      ctx.fillText(`运势 ${alm.fortune_score} / 100`, W / 2, 372);

      // 宜忌
      ctx.textAlign = "left";
      ctx.fillStyle = "#86EFAC";
      ctx.font = "bold 34px sans-serif";
      ctx.fillText("宜 · TODAY DO", 104, 468);
      ctx.fillStyle = "#F8FAFC";
      ctx.font = "28px sans-serif";
      alm.yi_list.slice(0, 4).forEach((it, i) => {
        ctx.fillText(`• ${it.title}`, 104, 520 + i * 50);
      });

      ctx.fillStyle = "#FCA5A5";
      ctx.font = "bold 34px sans-serif";
      ctx.fillText("忌 · AVOID", 576, 468);
      ctx.fillStyle = "#F8FAFC";
      ctx.font = "28px sans-serif";
      alm.ji_list.slice(0, 4).forEach((it, i) => {
        ctx.fillText(`• ${it.title}`, 576, 520 + i * 50);
      });

      // 天象数据栏 + 迷你硅基五行雷达
      ctx.fillStyle = isRed ? "rgba(69,10,10,0.72)" : "rgba(15,23,42,0.88)";
      ctx.strokeStyle = isRed ? "rgba(251,191,36,0.5)" : "rgba(6,182,212,0.5)";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.roundRect(92, 742, W - 184, 174, 16);
      ctx.fill(); ctx.stroke();

      const t = alm.telemetry;
      ctx.textAlign = "left";
      ctx.fillStyle = isRed ? "#FDE68A" : "#67E8F9";
      ctx.font = "bold 28px sans-serif";
      ctx.fillText(`天象：${t.sky_phenomenon.title}`, 128, 804);
      ctx.fillStyle = "#CBD5E1";
      ctx.font = "25px monospace";
      ctx.fillText(`CPU ${t.cpu_percent}% | RAM ${t.memory_percent}% | DISK ${t.disk_percent}%`, 128, 858);

      const wx = alm.ganzhi && alm.ganzhi.silicon_wuxing;
      if (wx) {
        const rcx = 875, rcy = 829, rr = 52;
        const wKeys = ["金", "木", "水", "火", "土"];
        const wPt = (i, r) => {
          const a = (-Math.PI / 2) + (i * 2 * Math.PI / 5);
          return [rcx + Math.cos(a) * r, rcy + Math.sin(a) * r];
        };
        ctx.strokeStyle = "rgba(148,163,184,0.35)";
        ctx.lineWidth = 1.5;
        ctx.beginPath();
        wKeys.forEach((_, i) => {
          const [px, py] = wPt(i, rr);
          if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        });
        ctx.closePath(); ctx.stroke();

        ctx.fillStyle = "rgba(245,158,11,0.32)";
        ctx.strokeStyle = "#FDE68A";
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        wKeys.forEach((k, i) => {
          const [px, py] = wPt(i, rr * ((wx.scores[k] || 30) / 100));
          if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
        });
        ctx.closePath(); ctx.fill(); ctx.stroke();

        ctx.textAlign = "center";
        ctx.fillStyle = "#FDE68A";
        ctx.font = "bold 17px sans-serif";
        wKeys.forEach((k, i) => {
          const [lx, ly] = wPt(i, rr + 19);
          ctx.fillText(k, lx, ly + 6);
        });
      }

      // 诗句
      ctx.textAlign = "center";
      ctx.fillStyle = "#FDE68A";
      ctx.font = "italic 34px STKaiti, KaiTi, serif";
      ctx.fillText(`“${alm.daily_verse}”`, W / 2, 984);
    }

    if (hex) {
      ctx.fillStyle = "rgba(245,158,11,0.12)";
      ctx.strokeStyle = "rgba(245,158,11,0.55)";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.roundRect(92, 1030, W - 184, 210, 16);
      ctx.fill(); ctx.stroke();

      // 用 Canvas 矢量绘制六爻卦象，避免默认字体缺字方框
      const barX = 136;
      const barW = 92;
      const topY = 1076;
      const gapY = 21;
      for (let i = 5; i >= 0; i--) {
        const line = (hex.lines || []).find((l) => l.index === i);
        const y = topY + (5 - i) * gapY;
        const isYang = line ? line.is_yang : true;
        const isMoving = line ? line.is_moving : false;
        if (isYang) {
          ctx.fillStyle = "#FDE68A";
          ctx.fillRect(barX, y, barW, 10);
        } else {
          ctx.fillStyle = "#67E8F9";
          ctx.fillRect(barX, y, 39, 10);
          ctx.fillRect(barX + 53, y, 39, 10);
        }
        if (isMoving) {
          ctx.fillStyle = "#EF4444";
          ctx.beginPath();
          ctx.arc(barX + barW + 14, y + 5, 5, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      ctx.textAlign = "left";
      ctx.fillStyle = "#FDE68A";
      ctx.font = "bold 36px STKaiti, KaiTi, serif";
      ctx.fillText(`第${hex.primary.number}卦 · ${hex.primary.name}（${hex.primary.grade}）`, 272, 1102);
      ctx.fillStyle = "#E2E8F0";
      ctx.font = "24px sans-serif";
      const text = hex.primary.cyber_interpretation;
      ctx.fillText(text.slice(0, 26), 272, 1152);
      if (text.length > 26) ctx.fillText(text.slice(26, 54), 272, 1190);
    } else {
      ctx.fillStyle = "rgba(239,68,68,0.14)";
      ctx.strokeStyle = "#EF4444";
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.roundRect(300, 1068, 480, 128, 16);
      ctx.fill(); ctx.stroke();
      ctx.textAlign = "center";
      ctx.fillStyle = "#FDE68A";
      ctx.font = "bold 44px STKaiti, KaiTi, serif";
      ctx.fillText("急急如律令 · BUG 退散", W / 2, 1146);
    }

    const sig = ($("#poster-signature") && $("#poster-signature").value.trim()) || "";
    ctx.textAlign = "center";
    ctx.fillStyle = isJade ? "#99F6E4" : "#94A3B8";
    ctx.font = "22px monospace";
    const footerTxt = sig
      ? `奉符署名：${sig}  |  Cyber Code Almanac MCP v3.0`
      : "Powered by Cyber Code Almanac MCP v3.0 · Zero-Dep Local Server";
    ctx.fillText(footerTxt, W / 2, 1344);
  }

  function copyText(txt, msg = "已复制到剪贴板") {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(txt).then(() => showToast(msg)).catch(() => fallbackCopy(txt, msg));
    } else {
      fallbackCopy(txt, msg);
    }
  }
  function fallbackCopy(txt, msg) {
    const ta = document.createElement("textarea");
    ta.value = txt;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
    showToast(msg);
  }

  function updateModeUI() {
    $$(".mode-btn").forEach((b) => b.classList.toggle("active", b.dataset.mode === state.mode));
    const badge = $("#mode-truth-badge");
    if (state.mode === "offline") {
      badge.className = "truth-badge offline";
      badge.textContent = "本地天机（非真 AI）";
    } else if (state.mode === "bridge") {
      badge.className = "truth-badge real";
      badge.textContent = "Edge 免Key（真 AI）";
    } else {
      badge.className = "truth-badge real";
      badge.textContent = "API 极速（真 AI）";
    }
  }

  // -------------------------------------------------------------------------
  // 初始化事件与首次加载
  // -------------------------------------------------------------------------
  function bindEvents() {
    $$(".mode-btn").forEach((b) => b.addEventListener("click", () => {
      state.mode = b.dataset.mode;
      updateModeUI();
      showToast(`已切换解读模式：${b.textContent.trim()}`);
    }));

    $("#btn-sound").addEventListener("click", () => {
      state.soundOn = !state.soundOn;
      $("#btn-sound").classList.toggle("muted", !state.soundOn);
      $("#btn-sound").setAttribute("aria-pressed", String(state.soundOn));
      showToast(state.soundOn ? "音效已开启" : "音效已静音");
    });

    $("#btn-refresh-tel").addEventListener("click", () => loadAlmanac());
    $("#btn-toggle-poll").addEventListener("click", () => {
      state.pollPaused = !state.pollPaused;
      const btn = $("#btn-toggle-poll");
      btn.textContent = state.pollPaused ? "已暂停" : "自动";
      btn.classList.toggle("active-pill", !state.pollPaused);
      btn.setAttribute("aria-pressed", String(!state.pollPaused));
      showToast(state.pollPaused ? "已暂停 10 秒自动天象采集" : "已恢复 10 秒自动天象采集");
    });
    $("#btn-reroll-quip").addEventListener("click", () => {
      const masters = (state.status && state.status.masters) || [];
      const active = masters.find((m) => m.id === state.masterId) || masters[0];
      if (!active || !active.quips || !active.quips.length) return;
      state.quipIndex = (state.quipIndex + 1) % active.quips.length;
      $("#master-bubble").textContent = active.quips[state.quipIndex];
      playTone("chime");
    });
    $("#btn-knock-fish").addEventListener("click", knockFish);
    $("#btn-knock-fish").addEventListener("keydown", (e) => {
      if (e.code === "Space" || e.code === "Enter") { e.preventDefault(); knockFish(); }
    });
    $("#btn-auto-chant").addEventListener("click", () => {
      const btn = $("#btn-auto-chant");
      if (state.chantTimer) {
        clearInterval(state.chantTimer);
        state.chantTimer = null;
        btn.textContent = "自动念经";
        btn.classList.remove("active-pill");
        btn.setAttribute("aria-pressed", "false");
        showToast("已停止自动念经");
      } else {
        knockFish();
        state.chantTimer = setInterval(knockFish, 1000);
        btn.textContent = "停止念经";
        btn.classList.add("active-pill");
        btn.setAttribute("aria-pressed", "true");
        showToast("已开启自动念经（每秒 +1 功德）");
      }
    });

    // 输入框回车直达
    $("#hex-question").addEventListener("keydown", (e) => { if (e.key === "Enter") runDivine(null); });
    $("#ans-question").addEventListener("keydown", (e) => { if (e.key === "Enter") drawAnswerBook(); });
    $("#fs-path").addEventListener("keydown", (e) => { if (e.key === "Enter") scanFengShui(); });
    $("#aus-identifier").addEventListener("keydown", (e) => { if (e.key === "Enter") calcAuspicious(); });
    $("#tal-keeper").addEventListener("keydown", (e) => { if (e.key === "Enter") drawTalisman(false); });

    // 全局 Escape 关闭任意弹窗
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        $$(".modal-backdrop").forEach((bd) => { bd.hidden = true; });
      }
    });

    $$(".altar-tab").forEach((tab) => tab.addEventListener("click", () => {
      const target = tab.dataset.tab;
      $$(".altar-tab").forEach((t) => {
        const active = t.dataset.tab === target;
        t.classList.toggle("active", active);
        t.setAttribute("aria-selected", String(active));
      });
      $$(".tab-pane").forEach((p) => p.classList.toggle("active", p.id === `pane-${target}`));
    }));

    $("#btn-interpret-almanac").addEventListener("click", () => {
      if (state.almanac) runInterpret("almanac", "#interpret-output-almanac", state.almanac, `今日黄历（${state.focus}）`);
    });
    $("#btn-toss-one").addEventListener("click", tossOneLine);
    $("#btn-divine-all").addEventListener("click", () => runDivine(null));
    $("#btn-reset-coins").addEventListener("click", () => {
      state.manualLines = [];
      $("#toss-step").textContent = "0/6";
      $("#coin-status").textContent = "已重置，可逐爻手摇或一键六爻成卦。";
      renderPartialLines();
    });
    $("#btn-interpret-hex").addEventListener("click", () => {
      if (state.hexagram) runInterpret("hexagram", "#interpret-output-hexagram", state.hexagram, state.hexagram.question);
    });
    $("#btn-copy-hex").addEventListener("click", () => {
      if (state.hexagram) copyText(state.hexagram.markdown, "已复制卦辞 Markdown");
    });

    $("#btn-draw-answer").addEventListener("click", drawAnswerBook);
    $("#btn-interpret-answer").addEventListener("click", () => {
      if (state.answer) runInterpret("answer_book", "#interpret-output-answer", state.answer, state.answer.question);
    });
    $("#btn-run-exorcism").addEventListener("click", runExorcism);
    $("#btn-interpret-exorcism").addEventListener("click", () => {
      if (state.exorcism) runInterpret("bug_exorcism", "#interpret-output-exorcism", state.exorcism, state.exorcism.error_preview);
    });
    $("#btn-copy-exorcism").addEventListener("click", () => {
      if (state.exorcism) copyText(state.exorcism.markdown, "已复制驱邪诊断 Markdown");
    });
    $("#btn-run-deploy").addEventListener("click", runDeployCheck);
    $("#btn-copy-deploy").addEventListener("click", () => {
      if (state.deployCheck) copyText(state.deployCheck.markdown, "已复制发版体检报告");
    });
    $("#btn-scan-fs").addEventListener("click", scanFengShui);
    $("#btn-calc-aus").addEventListener("click", calcAuspicious);
    $("#btn-draw-talisman").addEventListener("click", () => drawTalisman(false));
    $("#btn-copy-talisman").addEventListener("click", () => {
      if (state.talisman) copyText(state.talisman.ascii_comment, "已复制镇宅灵符注释，快贴到代码里！");
    });

    $("#btn-run-mcp").addEventListener("click", runMcpLab);
    $("#btn-copy-mcp-resp").addEventListener("click", () => copyText($("#mcp-resp-out").textContent, "已复制 MCP 响应"));
    $$("#mcp-view-tabs .cfg-tab").forEach((b) => b.addEventListener("click", () => {
      state.mcpViewMode = b.dataset.view;
      $$("#mcp-view-tabs .cfg-tab").forEach((x) => x.classList.toggle("active", x.dataset.view === state.mcpViewMode));
      renderMcpResp();
    }));

    $$("#quick-cfg-tabs .cfg-tab").forEach((b) => b.addEventListener("click", () => {
      state.quickCfgKey = b.dataset.cfg;
      renderQuickCfg();
    }));
    $("#btn-copy-cfg-quick").addEventListener("click", () => copyText($("#quick-cfg-code").textContent, "已复制 MCP 配置 JSON"));

    // 弹窗开关
    const openModal = (id) => { $(`#${id}`).hidden = false; };
    const closeModal = (id) => { $(`#${id}`).hidden = true; };
    $$("[data-close]").forEach((b) => b.addEventListener("click", () => closeModal(b.dataset.close)));
    $$(".modal-backdrop").forEach((bd) => bd.addEventListener("click", (e) => {
      if (e.target === bd) bd.hidden = true;
    }));

    $("#btn-open-api").addEventListener("click", () => {
      const cfg = loadApiConfig();
      $("#api-provider").value = cfg.provider || "openai";
      $("#api-base-url").value = cfg.base_url || "";
      $("#api-model").value = cfg.model || "";
      $("#api-key").value = cfg.api_key || "";
      openModal("modal-api");
    });
    $$("[data-preset]").forEach((b) => b.addEventListener("click", () => {
      const p = b.dataset.preset;
      if (p === "deepseek") {
        $("#api-provider").value = "openai";
        $("#api-base-url").value = "https://api.deepseek.com/v1";
        $("#api-model").value = "deepseek-chat";
      } else if (p === "siliconflow") {
        $("#api-provider").value = "openai";
        $("#api-base-url").value = "https://api.siliconflow.cn/v1";
        $("#api-model").value = "Qwen/Qwen2.5-7B-Instruct";
      } else if (p === "gemini") {
        $("#api-provider").value = "gemini";
        $("#api-base-url").value = "";
        $("#api-model").value = "gemini-2.5-flash";
      }
    }));
    $("#btn-save-api").addEventListener("click", () => {
      localStorage.setItem(STORAGE_API, JSON.stringify({
        provider: $("#api-provider").value,
        base_url: $("#api-base-url").value.trim(),
        model: $("#api-model").value.trim(),
        api_key: $("#api-key").value.trim(),
      }));
      closeModal("modal-api");
      showToast("API 设置已仅保存到本机浏览器");
    });
    $("#btn-clear-api").addEventListener("click", () => {
      localStorage.removeItem(STORAGE_API);
      $("#api-key").value = "";
      showToast("已清空本地 API 密钥");
    });

    $("#btn-open-mcp-guide").addEventListener("click", () => openModal("modal-mcp-guide"));
    $("#btn-open-archive").addEventListener("click", () => {
      let list = [];
      try { list = JSON.parse(localStorage.getItem(STORAGE_ARCHIVE) || "[]"); } catch { list = []; }
      $("#archive-list").innerHTML = list.length
        ? list.map((it) => `<div class="archive-item"><div class="archive-meta">${escHtml(it.time)} · ${escHtml(it.type)}</div><strong>${escHtml(it.title)}</strong><div>${escHtml(it.summary)}</div></div>`).join("")
        : `<div class="empty-hint">暂无卦档记录，先去摇一卦或翻开答案之书吧。</div>`;
      openModal("modal-archive");
    });
    $("#btn-export-archive").addEventListener("click", () => {
      const raw = localStorage.getItem(STORAGE_ARCHIVE) || "[]";
      const blob = new Blob([raw], { type: "application/json;charset=utf-8" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "cyber-almanac-archive.json";
      a.click();
    });
    $("#btn-clear-archive").addEventListener("click", () => {
      localStorage.removeItem(STORAGE_ARCHIVE);
      $("#archive-list").innerHTML = `<div class="empty-hint">已清空记录。</div>`;
    });

    $("#btn-open-poster").addEventListener("click", () => { drawPoster(); openModal("modal-poster"); });
    $("#poster-theme").addEventListener("change", drawPoster);
    $("#poster-signature").addEventListener("input", drawPoster);
    $("#btn-regen-poster").addEventListener("click", drawPoster);

    // 64 卦全索引宝典（直接通过真实 MCP resources/read 拉取）
    const renderHexCatalog = () => {
      const list = state.hexCatalog || [];
      const kw = ($("#hex-catalog-search").value || "").trim().toLowerCase();
      const gr = $("#hex-catalog-grade").value || "all";
      const filtered = list.filter((h) => {
        if (gr !== "all" && h.grade !== gr) return false;
        if (!kw) return true;
        return (`${h.number} ${h.name} ${h.grade} ${h.classic_judgment} ${h.cyber_interpretation} ${h.action_guide}`).toLowerCase().includes(kw);
      });
      $("#hex-catalog-list").innerHTML = filtered.length
        ? filtered.map((h) => `
          <div class="archive-item">
            <div class="archive-meta">第 ${h.number} 卦 · ${escHtml(h.upper)}${escHtml(h.lower)} · ${escHtml(h.grade)}</div>
            <strong>${escHtml(h.name)}</strong> — <span style="color:var(--text-muted)">${escHtml(h.classic_judgment)}</span>
            <div>${escHtml(h.cyber_interpretation)}</div>
            <div style="color:#86EFAC;font-size:11.5px;margin-top:2px;">行动：${escHtml(h.action_guide)}</div>
          </div>
        `).join("")
        : `<div class="empty-hint">未找到匹配的卦象。</div>`;
    };
    $("#btn-open-hex-catalog").addEventListener("click", async () => {
      openModal("modal-hex-catalog");
      if (!state.hexCatalog) {
        $("#hex-catalog-list").innerHTML = `<div class="empty-hint">正在通过 MCP resources/read 加载 64 卦全索引…</div>`;
        try {
          const res = await apiFetch("/api/mcp_playground", {
            method: "POST",
            body: JSON.stringify({ method: "resources/read", params: { uri: "almanac://hexagrams/index" } }),
          });
          const text = res.response_rpc.result.contents[0].text;
          state.hexCatalog = JSON.parse(text);
        } catch (err) {
          $("#hex-catalog-list").innerHTML = `<div class="empty-hint" style="color:#FCA5A5">加载失败：${escHtml(err.message)}</div>`;
          return;
        }
      }
      renderHexCatalog();
    });
    $("#hex-catalog-search").addEventListener("input", renderHexCatalog);
    $("#hex-catalog-grade").addEventListener("change", renderHexCatalog);
    $("#btn-download-poster").addEventListener("click", () => {
      const a = document.createElement("a");
      a.href = $("#poster-canvas").toDataURL("image/png");
      a.download = `赛博代码黄历-${(state.almanac && state.almanac.date) || "today"}.png`;
      a.click();
      showToast("已下载 1080×1440 PNG 海报");
    });
    $("#btn-copy-report").addEventListener("click", () => {
      const a = state.almanac;
      const lines = [
        `【赛博赛半仙 · 代码黄历战报】`,
        a ? `日期：${a.date}（${a.ganzhi.full_bazi} · ${a.ganzhi.shichen_name}）` : "",
        a ? `天象：${a.telemetry.sky_phenomenon.title}（CPU ${a.telemetry.cpu_percent}% / RAM ${a.telemetry.memory_percent}%）` : "",
        a ? `运势：${a.fortune_level}（${a.fortune_score}分）` : "",
        a ? `宜：${a.yi_list.map((x) => x.title).join("、")}` : "",
        a ? `忌：${a.ji_list.map((x) => x.title).join("、")}` : "",
        state.hexagram ? `卦象：第${state.hexagram.primary.number}卦 ${state.hexagram.primary.name}（${state.hexagram.primary.grade}）` : "",
      ].filter(Boolean).join("\n");
      copyText(lines, "已复制文字战报");
    });
  }

  async function init() {
    bindEvents();
    updateMeritUI();
    updateModeUI();
    renderPartialLines();

    try {
      const st = await apiFetch("/api/status");
      state.status = st;
      renderMasters();
      renderTelemetry(st.telemetry, st.ganzhi);

      const badge = $("#hdr-mcp-badge");
      if (st.mcp_mount && st.mcp_mount.installed) {
        badge.className = "mcp-badge on";
        badge.textContent = "MCP 已挂载";
      } else {
        badge.className = "mcp-badge off";
        badge.textContent = "MCP 未挂载";
      }

      $("#focus-chips").innerHTML = (st.focus_options || []).map((f) =>
        `<button class="focus-chip ${f === state.focus ? "active" : ""}" data-focus="${escHtml(f)}">${escHtml(f)}</button>`
      ).join("");
      $$(".focus-chip").forEach((b) => b.addEventListener("click", () => loadAlmanac(b.dataset.focus)));

      $("#hex-presets").innerHTML = (st.preset_questions || []).map((q) =>
        `<button class="preset-chip">${escHtml(q)}</button>`
      ).join("");
      $$("#hex-presets .preset-chip").forEach((b) => b.addEventListener("click", () => {
        $("#hex-question").value = b.textContent;
      }));

      $("#bug-presets").innerHTML = (st.bug_presets || []).map((bp) =>
        `<button class="preset-chip" data-err="${escHtml(bp.error)}">${escHtml(bp.label)}</button>`
      ).join("");
      $$("#bug-presets .preset-chip").forEach((b) => b.addEventListener("click", () => {
        $("#exo-input").value = b.dataset.err;
        runExorcism();
      }));

      $("#ans-chapter").innerHTML = `<option value="all">全部 128 签</option>` +
        (st.answer_chapters || []).map((c) => `<option value="${escHtml(c)}">${escHtml(c)}</option>`).join("");
      $("#aus-action").innerHTML = (st.action_options || []).map((a) => `<option value="${escHtml(a)}">${escHtml(a)}</option>`).join("");
      $("#tal-wish").innerHTML = (st.talisman_wishes || []).map((w) => `<option value="${escHtml(w)}">${escHtml(w)}</option>`).join("");
      $("#fs-path").value = st.default_repo_path || ".";

      // 接入指南弹窗内容
      $("#mcp-guide-status").textContent = st.mcp_mount && st.mcp_mount.installed
        ? `当前状态：已挂载至 ${st.mcp_mount.config_path}（保留其它服务：${(st.mcp_mount.other_servers || []).join("、") || "无"}）`
        : `当前状态：尚未写入 Antigravity 配置，可运行 install_mcp.py --install 一键挂载`;
      $("#guide-tools-list").innerHTML = (st.mcp_tools || []).map((t) => `<li><code>${escHtml(t.name)}</code> — ${escHtml(t.description.slice(0, 34))}…</li>`).join("");
      $("#guide-res-list").innerHTML = [
        ...(st.mcp_resources || []).map((r) => `<li><code>${escHtml(r.uri)}</code> — ${escHtml(r.name)}</li>`),
        ...(st.mcp_prompts || []).map((p) => `<li><code>prompt:${escHtml(p.name)}</code> — ${escHtml(p.description.slice(0, 26))}…</li>`),
      ].join("");

      populateMcpLab();
      renderQuickCfg();

      await Promise.all([
        loadAlmanac(),
        scanFengShui(),
        calcAuspicious(),
        drawTalisman(true),
        runMcpLab(),
      ]);

      // 每 10 秒轻刷新一次硬件天象，保持硅基天象仪实时跳动（支持暂停）
      setInterval(async () => {
        if (state.pollPaused) return;
        try {
          const snap = await apiFetch("/api/status");
          renderTelemetry(snap.telemetry, snap.ganzhi);
        } catch { /* ignore background poll hiccup */ }
      }, 10000);
    } catch (err) {
      showToast(`初始化失败：${err.message}`, 4000);
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
