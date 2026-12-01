const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const COLORS = ["#ff7a45", "#f5b942", "#3ccf8e", "#4fb3ff"];
const WORDS_PER_SECOND = { english: 2.5, palestinian_arabic: 2.2, msa: 2.2 };  // same rule as app/pipeline.py
const STORE_KEY = "storyboard-studio:last";
const nice = s => String(s).replace(/_/g, " ");
let board = null;
let controller = null;

function toast(msg) { const t = $("#toast"); t.textContent = msg; t.className = "toast show"; setTimeout(() => t.className = "toast", 2200); }

async function loadStatus() {
  try {
    const s = await (await fetch("/api/status")).json();
    const el = $("#status");
    el.textContent = s.live ? `Live · ${s.model} · effort ${s.effort}` : "Demo mode · no API key";
    el.classList.toggle("live", s.live);
    $("#go").disabled = !s.live;
    $("#go").title = s.live ? "" : "Set ANTHROPIC_API_KEY on the server to generate";
  } catch { $("#status").textContent = "Server unreachable"; }
}

// ---- pipeline progress -------------------------------------------------------
function setStage(stage, status) {
  const li = $(`#stages li[data-stage="${stage}"]`);
  if (li) { li.classList.remove("running", "done"); if (status) li.classList.add(status === "started" ? "running" : "done"); }
}
function resetStages() { document.querySelectorAll("#stages li").forEach(li => li.classList.remove("running", "done")); }
function stopRunningStages() { document.querySelectorAll("#stages li.running").forEach(li => li.classList.remove("running")); }

async function stream(url, options) {
  const res = await fetch(url, options);
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try { const j = await res.json(); if (typeof j.detail === "string") msg = j.detail; } catch {}
    throw new Error(msg);
  }
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n\n")) >= 0) {
      const chunk = buf.slice(0, i); buf = buf.slice(i + 2);
      const line = chunk.split("\n").find(l => l.startsWith("data: "));
      if (line) handle(JSON.parse(line.slice(6)));
    }
  }
}

function handle(ev) {
  if (ev.type === "stage") {
    setStage(ev.stage, ev.status);
    if (ev.stage === "concept" && ev.status === "done") renderConcept(ev.data);
  } else if (ev.type === "result") {
    board = ev.storyboard;
    renderBoard(board);
    renderCost(ev.usage, ev.cost);
    save();
  } else if (ev.type === "error") {
    stopRunningStages();
    showError(ev.message);
  }
}

function showError(msg) { const e = $("#error"); e.textContent = msg; e.hidden = false; }

// ---- rendering ---------------------------------------------------------------
function renderConcept(c) {
  $("#empty").hidden = true; $("#result").hidden = false;
  $("#concept").innerHTML = c.hooks.map((h, i) => `
    <article class="hook ${i === c.chosen_hook ? "chosen" : ""}">
      <span class="tag">${i === c.chosen_hook ? "Chosen hook" : "Hook " + (i + 1)}</span>
      <h4>${esc(h.title)}</h4>
      <q dir="auto">${esc(h.opening_line)}</q>
      <small>${esc(i === c.chosen_hook ? c.reason : h.why_it_works)}</small>
    </article>`).join("");
}

function voNeeds(s) {
  const words = s.voiceover.trim() ? s.voiceover.trim().split(/\s+/).length : 0;
  return words / (WORDS_PER_SECOND[board.brief.language] || 2.2);
}

function timingBadge(s) {
  const need = voNeeds(s);
  return need > s.duration_seconds + 0.3
    ? `<span class="badge warn" title="Voiceover needs about ${need.toFixed(1)}s">VO too long · ${need.toFixed(1)}s</span>`
    : "";
}

function renderBoard(b) {
  renderConcept(b.concept);
  $("#title").textContent = b.script.title;
  $("#meta").textContent = `${b.total_seconds.toFixed(1)}s · ${nice(b.brief.platform)} · ${nice(b.brief.language)} · ${b.shots.length} shots · ${b.model}`;
  $("#sample-note").textContent = b.note || "";
  $("#sample-note").hidden = !(b.sample && b.note);
  $("#timeline").innerHTML = b.shots.map((s, i) =>
    `<div style="flex:${s.duration_seconds};background:${COLORS[i % COLORS.length]}" data-shot="${s.number}"
       title="Shot ${s.number} · ${s.duration_seconds}s">${s.number}</div>`).join("");
  $("#shots").innerHTML = b.shots.map((s, i) => `
    <article class="shot" id="shot-${s.number}" style="border-top:3px solid ${COLORS[i % COLORS.length]}">
      <div class="frame">
        <span class="num">#${s.number}</span>
        <span class="time">${s.start_seconds.toFixed(1)}–${(s.start_seconds + s.duration_seconds).toFixed(1)}s</span>
        <span class="ost" dir="auto" contenteditable="plaintext-only" spellcheck="false"
              data-edit="on_screen_text" data-i="${i}" aria-label="On-screen text for shot ${s.number}">${esc(s.on_screen_text)}</span>
      </div>
      <div class="body">
        <div class="badges"><span class="badge">${nice(s.shot_type)}</span><span class="badge">${nice(s.camera_move)}</span>
          <span class="badge">${s.duration_seconds}s</span><span class="badge">→ ${esc(s.transition)}</span>
          <span class="timing" data-timing="${i}">${timingBadge(s)}</span></div>
        <div>${esc(s.visual)}</div>
        <div><div class="label">Voiceover</div>
          <div class="vo" dir="auto" contenteditable="plaintext-only" spellcheck="false"
               data-edit="voiceover" data-i="${i}" aria-label="Voiceover for shot ${s.number}">${esc(s.voiceover)}</div></div>
        <div class="sfx">🔊 ${s.sfx.map(esc).join(" · ") || "—"}</div>
        <div class="prompt"><div class="prompt-head"><span class="label">AI video prompt</span>
          <button class="btn sm" data-copy="${i}">Copy</button></div>${esc(s.ai_video_prompt)}</div>
      </div>
    </article>`).join("");
  $("#notes").innerHTML = b.review_notes.length
    ? `<h3>Review notes</h3><ul>${b.review_notes.map(n => `<li>${esc(n)}</li>`).join("")}</ul>` : "";
}

function renderCost(usage, cost) {
  const el = $("#cost");
  if (!usage) { el.hidden = true; return; }
  const k = n => n >= 1000 ? (n / 1000).toFixed(1) + "k" : String(n);
  const parts = [
    `<span><b>${k(usage.input + usage.cache_read + usage.cache_write)}</b> input tokens</span>`,
    `<span><b>${k(usage.output)}</b> output tokens</span>`,
    `<span><b>${k(usage.cache_read)}</b> read from cache</span>`,
  ];
  if (cost) parts.push(`<span>≈ <b>$${cost.usd.toFixed(3)}</b> · caching saved ≈ $${cost.saved_usd.toFixed(3)}</span>`);
  el.innerHTML = parts.join("");
  el.hidden = false;
}

// ---- editing, saving, exports --------------------------------------------------
function save() { try { if (board) localStorage.setItem(STORE_KEY, JSON.stringify(board)); } catch {} }

document.addEventListener("input", e => {
  const el = e.target.closest("[data-edit]");
  if (!el || !board) return;
  const i = +el.dataset.i;
  board.shots[i][el.dataset.edit] = el.textContent.trim();
  if (el.dataset.edit === "voiceover") $(`[data-timing="${i}"]`).innerHTML = timingBadge(board.shots[i]);
  save();
});

function download(name, text, type) {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  a.click(); URL.revokeObjectURL(url);
}

async function exportFile(kind) {
  if (!board) return;
  if (kind === "print") return window.print();
  if (kind === "json") return download("storyboard.json", JSON.stringify(board, null, 2), "application/json");
  const res = await fetch(`/api/export/${kind}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(board) });
  if (!res.ok) return toast("Export failed");
  download(kind === "srt" ? "captions.srt" : "shot-prompts.md", await res.text(), "text/plain");
}

// ---- running ----------------------------------------------------------------------
async function start(url, options = {}) {
  $("#error").hidden = true; resetStages(); board = null;
  $("#result").hidden = true; $("#empty").hidden = false; $("#cost").hidden = true;
  const buttons = [$("#go"), $("#demo")]; const wasDisabled = buttons.map(b => b.disabled);
  buttons.forEach(b => b.disabled = true);
  controller = new AbortController();
  $("#cancel").hidden = false;
  try {
    await stream(url, { ...options, signal: controller.signal });
  } catch (e) {
    stopRunningStages();
    if (e.name === "AbortError") toast("Cancelled"); else showError(e.message);
  } finally {
    controller = null; $("#cancel").hidden = true;
    buttons.forEach((b, i) => b.disabled = wasDisabled[i]);
  }
}

$("#brief-form").addEventListener("submit", e => {
  e.preventDefault();
  const f = new FormData(e.target);
  const brief = {
    idea: f.get("idea").trim(), duration_seconds: Number(f.get("duration_seconds")),
    platform: f.get("platform"), language: f.get("language"),
    audience: f.get("audience").trim(), tone: f.get("tone").trim(), allow_music: f.get("allow_music") === "on",
  };
  start("/api/generate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(brief) });
});
$("#demo").addEventListener("click", () => start("/api/demo"));
$("#cancel").addEventListener("click", () => controller?.abort());

document.addEventListener("click", e => {
  const exp = e.target.closest("[data-export]"); if (exp) exportFile(exp.dataset.export);
  const copy = e.target.closest("[data-copy]");
  if (copy && board) navigator.clipboard.writeText(board.shots[+copy.dataset.copy].ai_video_prompt).then(() => toast("Prompt copied"));
  const seg = e.target.closest("[data-shot]");
  if (seg) document.getElementById("shot-" + seg.dataset.shot)?.scrollIntoView({ behavior: "smooth" });
});

(function restore() {
  try {
    const saved = JSON.parse(localStorage.getItem(STORE_KEY) || "null");
    if (saved?.shots) { board = saved; renderBoard(board); }
  } catch {}
})();
loadStatus();
