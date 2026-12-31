const COLORS = ["red", "gold", "blue", "green"];

const $ = (id) => document.getElementById(id);
const state = { q: "", sort: "new", writeColor: "red", fresh: null };
const blessed = new Set(load("blessed"));
let wishes = [];

function load(key) {
  try { return JSON.parse(localStorage.getItem(key) || "[]"); } catch (e) { return []; }
}
function save(key, val) {
  try { localStorage.setItem(key, JSON.stringify(val)); } catch (e) {}
}

async function api(path, method = "GET", body) {
  const res = await fetch(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  pushSql(method, path, res.headers.get("X-SQL-Log"));
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || "문제가 생겼어요");
  return data;
}

/* ---------- 실행된 SQL 패널 ---------- */
const sqlGroups = []; // 최신 요청이 앞
const SQL_KEEP = 30;
const KEYWORDS = ["SELECT", "FROM", "WHERE", "ORDER BY", "GROUP BY", "LIMIT", "INSERT INTO", "VALUES", "UPDATE", "SET", "DELETE FROM", "RETURNING"];
const KW_RE = /\b(SELECT|FROM|WHERE|AND|OR|ORDER BY|GROUP BY|LIMIT|INSERT INTO|VALUES|UPDATE|SET|DELETE FROM|RETURNING|AS|COUNT|SUM|COALESCE|GREATEST|DESC|ASC|ILIKE|LIKE|IN|NOT|NULL|FILTER|ON)\b/gi;

// 가장 바깥 단계의 주요 키워드 앞에서 줄을 바꾼다 (괄호 안 서브쿼리는 그대로 둔다)
function formatSql(sql) {
  let depth = 0, out = "", i = 0, inStr = false;
  while (i < sql.length) {
    const ch = sql[i];
    if (ch === "'") inStr = !inStr;
    if (!inStr) {
      if (ch === "(") depth++;
      else if (ch === ")") depth--;
      else if (depth === 0 && (i === 0 || sql[i - 1] === " ")) {
        const kw = KEYWORDS.find((k) => sql.startsWith(k + " ", i) || sql.startsWith(k, i) && i + k.length === sql.length);
        if (kw && i > 0) { out = out.trimEnd() + "\n"; }
        if (kw && ["SELECT", "FROM", "WHERE", "ORDER BY", "LIMIT", "INSERT INTO", "VALUES", "UPDATE", "SET", "DELETE FROM", "RETURNING", "GROUP BY"].includes(kw)) {
          out += kw; i += kw.length; continue;
        }
      }
    }
    out += ch; i++;
  }
  return out.replace(/\n(?=\S)/g, "\n");
}

function highlightSql(code, text) {
  code.replaceChildren();
  // 문자열 · 숫자 · 키워드를 구분해 색을 입힌다 (textContent 로만 넣어 XSS 안전)
  const re = /('(?:[^']|'')*')|(\b\d+(?:\.\d+)?\b)|(\b(?:SELECT|FROM|WHERE|AND|OR|ORDER BY|GROUP BY|LIMIT|INSERT INTO|VALUES|UPDATE|SET|DELETE FROM|RETURNING|AS|COUNT|SUM|COALESCE|GREATEST|DESC|ASC|ILIKE|LIKE|IN|NOT|NULL|FILTER|ON)\b)/gi;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) code.append(document.createTextNode(text.slice(last, m.index)));
    const span = document.createElement("span");
    span.className = m[1] ? "s-str" : m[2] ? "s-num" : "s-kw";
    span.textContent = m[0];
    code.append(span);
    last = re.lastIndex;
  }
  if (last < text.length) code.append(document.createTextNode(text.slice(last)));
}

function pushSql(method, path, header) {
  if (!header) return;
  let queries;
  try { queries = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(header), (c) => c.charCodeAt(0)))); } catch (e) { return; }
  if (!Array.isArray(queries) || !queries.length) return;
  sqlGroups.unshift({ method, path: path.split("?")[0], q: path.includes("?") ? "?" + path.split("?")[1] : "", at: new Date(), queries });
  sqlGroups.length = Math.min(sqlGroups.length, SQL_KEEP);
  renderSqlPanel(true);
}

function renderSqlPanel(flash) {
  const list = document.getElementById("sqlList");
  if (!list) return;
  list.replaceChildren(...sqlGroups.map((g, gi) => {
    const box = el("section", `sql-group${flash && gi === 0 ? " new" : ""}`);
    const head = el("div", "sql-req");
    head.append(el("b", `m ${g.method}`, g.method), el("span", "p", g.path), el("time", "", g.at.toLocaleTimeString("ko-KR", { hour12: false })));
    box.append(head);
    g.queries.forEach((qr) => {
      const item = el("div", "sql-item");
      const top = el("div", "sql-top");
      const copy = el("button", "sql-copy", "복사");
      copy.type = "button";
      copy.onclick = async () => {
        try { await navigator.clipboard.writeText(formatSql(qr.sql)); copy.textContent = "복사됨"; setTimeout(() => (copy.textContent = "복사"), 1200); }
        catch (e) { copy.textContent = "실패"; }
      };
      top.append(el("span", "sql-label", qr.label), copy);
      const pre = el("pre", "sql-code");
      const code = document.createElement("code");
      highlightSql(code, formatSql(qr.sql));
      pre.append(code);
      item.append(top, pre, el("div", "sql-meta", `${qr.rows}행 ${/^(SELECT)/i.test(qr.sql) ? "가져옴" : "처리됨"}, ${qr.ms}ms`));
      box.append(item);
    });
    return box;
  }));
  const n = sqlGroups.reduce((a, g) => a + g.queries.length, 0);
  document.getElementById("sqlCount").textContent = n;
}

function setSqlFold(folded) {
  document.body.classList.toggle("sql-folded", folded);
  document.getElementById("sqlOpen").hidden = !folded;
  document.getElementById("sqlFold").setAttribute("aria-expanded", String(!folded));
  try { localStorage.setItem("sqlFolded", folded ? "1" : "0"); } catch (e) {}
}
document.getElementById("sqlFold").onclick = () => setSqlFold(true);
document.getElementById("sqlOpen").onclick = () => setSqlFold(false);
document.getElementById("sqlClear").onclick = () => { sqlGroups.length = 0; renderSqlPanel(); };
(function initSqlFold() {
  let v = null;
  try { v = localStorage.getItem("sqlFolded"); } catch (e) {}
  // 좁은 화면(폰)에서는 처음에 접어 둔다
  setSqlFold(v === null ? matchMedia("(max-width: 1100px)").matches : v === "1");
})();

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toast.t);
  toast.t = setTimeout(() => t.classList.remove("show"), 2200);
}

function ago(s) {
  const diff = (Date.now() - new Date(s.replace(" ", "T"))) / 1000;
  if (diff < 60) return "방금";
  if (diff < 3600) return `${Math.floor(diff / 60)}분 전`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}시간 전`;
  return `${Math.floor(diff / 86400)}일 전`;
}

/* ---------- 하늘 · 카운트다운 ---------- */
(function stars() {
  const box = $("stars");
  for (let i = 0; i < 70; i++) {
    const s = document.createElement("i");
    s.style.left = `${Math.random() * 100}%`;
    s.style.top = `${Math.random() * 55}%`;
    s.style.animationDelay = `${Math.random() * 3}s`;
    s.style.animationDuration = `${2 + Math.random() * 3}s`;
    const size = Math.random() < 0.15 ? 3 : 2;
    s.style.width = s.style.height = `${size}px`;
    box.append(s);
  }
})();

const NEW_YEAR = new Date(2027, 0, 1, 0, 0, 0);
function tickCountdown() {
  const now = new Date();
  const c = $("countdown");
  if (now < NEW_YEAR) {
    const t = Math.floor((NEW_YEAR - now) / 1000);
    const h = String(Math.floor(t / 3600)).padStart(2, "0");
    const m = String(Math.floor((t % 3600) / 60)).padStart(2, "0");
    const s = String(t % 60).padStart(2, "0");
    c.textContent = `🌅 2027년까지 ${h}:${m}:${s}`;
  } else {
    const day = Math.floor((now - NEW_YEAR) / 86400000) + 1;
    c.textContent = day === 1 ? "🎉 2027년 새해 첫날!" : `🌅 2027년 ${day}일째`;
  }
}
tickCountdown();
setInterval(tickCountdown, 1000);

/* ---------- 필터 · 통계 ---------- */
function chip(label, on, onclick) {
  const b = el("button", `chip${on ? " on" : ""}`, label);
  b.type = "button";
  b.onclick = onclick;
  return b;
}

function renderWritePickers() {
  $("wColors").replaceChildren(
    ...COLORS.map((c) => {
      const b = el("button", `swatch ${c}${state.writeColor === c ? " on" : ""}`);
      b.type = "button";
      b.setAttribute("aria-label", `${c} 쪽지`);
      b.onclick = () => { state.writeColor = c; renderWritePickers(); };
      return b;
    })
  );
}

async function loadStats() {
  const s = await api("/api/stats");
  $("statDeokdam").textContent = s.deokdam;
  $("statWish").textContent = s.wish;
  $("statBless").textContent = s.blessings;
}

/* ---------- 카드 ---------- */
const reveal = new IntersectionObserver((es) => es.forEach((e) => {
  if (e.isIntersecting) { e.target.classList.add("in"); reveal.unobserve(e.target); }
}), { threshold: 0.1 });

function blessPill(w, onChange) {
  const b = el("button", `pill${blessed.has(w.id) ? " on" : ""}`, `🧧 ${w.blessings}`);
  b.type = "button";
  b.onclick = async (e) => {
    e.stopPropagation();
    const undo = blessed.has(w.id);
    try {
      const r = await api(`/api/wishes/${w.id}/bless`, "POST", { undo });
      undo ? blessed.delete(w.id) : blessed.add(w.id);
      save("blessed", [...blessed]);
      w.blessings = r.blessings;
      b.textContent = `🧧 ${r.blessings}`;
      b.classList.toggle("on", !undo);
      b.classList.remove("pop"); void b.offsetWidth; b.classList.add("pop");
      if (!undo) { const rc = b.getBoundingClientRect(); confetti(rc.left + 10, rc.top, 16, "🧧"); }
      loadStats();
      if (onChange) onChange(r.blessings);
    } catch (err) { toast(err.message); }
  };
  return b;
}

function renderCard(w, i) {
  const card = el("article", `card ${w.color}`);
  card.style.setProperty("--tilt", `${((w.id * 37) % 7 - 3) * 0.5}deg`);
  card.style.transitionDelay = `${(i % 3) * 80}ms`;
  card.append(el("span", "kind", "🌅 소원"));
  card.append(el("p", "msg", w.message));

  const meta = el("div", "meta");
  const who = el("div", "who");
  who.append(el("b", "", w.nickname), el("small", "", `${w.affil ? w.affil + " · " : ""}${ago(w.created_at)}`));
  const acts = el("div", "acts");
  acts.append(blessPill(w), el("span", "pill", `💬 ${w.replies}`));
  meta.append(who, acts);
  card.append(meta);
  card.onclick = () => openDetail(w.id);
  return card;
}

/* ---------- 소원나무 ---------- */
// 넓은 화면은 가로로 넓은 나무, 좁은 화면(모바일)은 세로로 긴 나무
const TREES = {
  wide:   { W: 1000, H: 900,  CX: 500, CY: 300, RX: 440, RY: 270, cap: 24, tw: "9.2cqw", fs: "1.08cqw", len: 1.4 },
  narrow: { W: 1000, H: 1300, CX: 500, CY: 520, RX: 440, RY: 440, cap: 8,  tw: "24cqw",  fs: "3.1cqw",  len: 3.4 },
};
let treeKey = "";

function seeded(seed) { let s = seed; return () => ((s = (s * 16807) % 2147483647) / 2147483647); }

function buildTreeSvg(c) {
  const { W, H, CX, CY, RX, RY } = c;
  const rnd = seeded(20270101);
  const out = [];
  out.push(`<defs>
    <radialGradient id="glow" cx="50%" cy="45%" r="55%"><stop offset="0" stop-color="#ffd36a" stop-opacity=".30"/><stop offset="1" stop-color="#ffd36a" stop-opacity="0"/></radialGradient>
    <linearGradient id="bark" x1="0" x2="1"><stop offset="0" stop-color="#3a2216"/><stop offset=".5" stop-color="#6b4228"/><stop offset="1" stop-color="#3a2216"/></linearGradient>
    <radialGradient id="leaf1" cx="40%" cy="35%"><stop offset="0" stop-color="#3f9a6d"/><stop offset="1" stop-color="#1b5a49"/></radialGradient>
    <radialGradient id="leaf2" cx="40%" cy="35%"><stop offset="0" stop-color="#2f8660"/><stop offset="1" stop-color="#144637"/></radialGradient>
    <radialGradient id="ground" cx="50%" cy="30%"><stop offset="0" stop-color="#4a2a3e"/><stop offset="1" stop-color="#1c0f2e"/></radialGradient>
  </defs>`);
  out.push(`<ellipse cx="${CX}" cy="${CY}" rx="${RX * 1.25}" ry="${RY * 1.4}" fill="url(#glow)"/>`);
  out.push(`<ellipse cx="${CX}" cy="${H - 22}" rx="${W * 0.46}" ry="46" fill="url(#ground)"/>`);
  // 줄기
  const top = CY + RY * 0.7;
  out.push(`<path d="M${CX - 64},${H - 30} C${CX - 52},${H - 190} ${CX - 34},${top + 160} ${CX - 24},${top}
    L${CX + 24},${top} C${CX + 34},${top + 160} ${CX + 52},${H - 190} ${CX + 64},${H - 30} Z" fill="url(#bark)"/>`);
  // 가지
  const br = (x1, y1, cx, cy, x2, y2, w) =>
    out.push(`<path d="M${x1},${y1} Q${cx},${cy} ${x2},${y2}" stroke="url(#bark)" stroke-width="${w}" stroke-linecap="round" fill="none"/>`);
  br(CX, top + 10, CX - RX * 0.25, CY + RY * 0.35, CX - RX * 0.62, CY + RY * 0.05, 22);
  br(CX, top + 10, CX + RX * 0.25, CY + RY * 0.35, CX + RX * 0.62, CY + RY * 0.0, 22);
  br(CX, top + 10, CX + 8, CY + RY * 0.1, CX - 10, CY - RY * 0.45, 18);
  // 잎 뭉치
  const blobs = [];
  for (let i = 0; i < 26; i++) {
    const a = rnd() * Math.PI * 2, r = Math.sqrt(rnd()) * 0.92;
    blobs.push({ x: CX + Math.cos(a) * RX * r, y: CY + Math.sin(a) * RY * r, r: (RX * 0.2) + rnd() * RX * 0.12, f: i % 2 ? "leaf1" : "leaf2" });
  }
  blobs.sort((a, b) => a.y - b.y).forEach((b) => out.push(`<circle cx="${b.x.toFixed(1)}" cy="${b.y.toFixed(1)}" r="${b.r.toFixed(1)}" fill="url(#${b.f})"/>`));
  // 꽃잎·불빛
  const dots = ["#ffd36a", "#ffb7c5", "#fff3c0", "#ff8aa5"];
  for (let i = 0; i < 60; i++) {
    const a = rnd() * Math.PI * 2, r = Math.sqrt(rnd()) * 1.02;
    out.push(`<circle class="spark" style="animation-delay:${(rnd() * 4).toFixed(2)}s" cx="${(CX + Math.cos(a) * RX * r).toFixed(1)}" cy="${(CY + Math.sin(a) * RY * r).toFixed(1)}" r="${(2.2 + rnd() * 3).toFixed(1)}" fill="${dots[i % 4]}"/>`);
  }
  return out.join("");
}

// k번째 쪽지의 걸리는 자리(황금각 나선 + 섞기) — 같은 순서면 항상 같은 자리
function anchorOf(k, c) {
  const n = c.cap;
  const mul = [7, 11, 13, 17, 19, 23].find((m) => n % m !== 0);
  const i = (k * mul) % n;
  const r = Math.sqrt((i + 0.5) / n) * 0.9, th = i * 2.39996;
  return {
    x: ((c.CX + Math.cos(th) * c.RX * r) / c.W) * 100,
    y: ((c.CY - c.RY * 0.18 + Math.sin(th) * c.RY * r * 0.92) / c.H) * 100,
  };
}

function snip(s, n) { return s.length > n ? s.slice(0, n - 1) + "…" : s; }

function renderTag(w, k, c) {
  const a = anchorOf(k, c);
  const t = el("button", `tag ${w.color}${state.fresh === w.id ? " fresh" : ""}`);
  t.type = "button";
  t.setAttribute("role", "listitem");
  t.setAttribute("aria-label", `${w.nickname}의 소원: ${w.message}`);
  t.style.left = `${a.x}%`;
  t.style.top = `calc(${a.y}% + var(--len))`;
  t.style.setProperty("--len", `${(c.len * (0.8 + ((w.id * 7) % 5) * 0.22)).toFixed(2)}cqw`);
  t.style.setProperty("--dur", `${3.6 + ((w.id * 13) % 9) * 0.35}s`);
  t.style.setProperty("--amp", `${2 + ((w.id * 5) % 4) * 0.6}deg`);
  t.style.animationDelay = `${Math.min(k, 30) * 45}ms, ${-((w.id * 17) % 40) / 10}s`;
  t.append(el("span", "band"), el("span", "t-msg", snip(w.message, 46)), el("span", "t-by", w.nickname));
  if (w.blessings) t.append(el("span", "t-bless", `🧧 ${w.blessings}`));
  t.onclick = () => openDetail(w.id);
  return t;
}

function renderTree() {
  const tree = $("tree");
  const c = tree.clientWidth && tree.clientWidth < 620 ? TREES.narrow : TREES.wide;
  const key = c === TREES.narrow ? "narrow" : "wide";
  if (key !== treeKey) {
    treeKey = key;
    $("treeSvg").setAttribute("viewBox", `0 0 ${c.W} ${c.H}`);
    $("treeSvg").innerHTML = buildTreeSvg(c);
    tree.style.setProperty("--ar", `${c.W} / ${c.H}`);
    tree.style.setProperty("--tw", c.tw);
    tree.style.setProperty("--fs", c.fs);
  }
  // 나무에는 cap개까지만 — 정렬 기준 상위 cap개를, 오래된 순서로 걸어 새 소원이 생겨도 자리가 안 바뀌게
  const shown = wishes.slice(0, c.cap).sort((a, b) => a.id - b.id);
  $("tags").replaceChildren(...shown.map((w, k) => renderTag(w, k, c)));
  $("treeEmpty").hidden = wishes.length > 0;
  const more = wishes.length - shown.length;
  $("treeNote").textContent = more > 0
    ? `나무에는 ${shown.length}개가 걸려 있어요. 나머지 ${more}개는 검색하거나 목록으로 볼 수 있어요.`
    : "";
}

async function loadWishes() {
  const qs = new URLSearchParams({ q: state.q, sort: state.sort });
  wishes = await api(`/api/wishes?${qs}`);
  renderTree();
  const grid = $("grid");
  if (!wishes.length) grid.replaceChildren(el("div", "empty", "아직 걸린 소원이 없어요. 첫 소원의 주인공이 되어보세요 🌅"));
  else grid.replaceChildren(...wishes.map(renderCard));
  grid.querySelectorAll(".card").forEach((c) => reveal.observe(c));
  loadStats();
}

$("toggleList").onclick = () => {
  const open = $("grid").hidden;
  $("grid").hidden = !open;
  $("toggleList").setAttribute("aria-expanded", String(open));
  $("toggleList").textContent = open ? "🌳 나무로 돌아가기" : "📜 소원 목록으로 보기";
  $("tree").hidden = open;
  $("treeNote").hidden = open;
};

let resizeT;
addEventListener("resize", () => { clearTimeout(resizeT); resizeT = setTimeout(() => { if (wishes.length) renderTree(); }, 150); });

/* ---------- 상세 ---------- */
async function openDetail(id) {
  const w = wishes.find((x) => x.id === id);
  if (!w) return;
  const box = $("detail");

  const head = el("div", "d-head");
  head.append(el("span", "kind-label", "🌅 새해 소원"));
  const close = el("button", "x", "✕");
  close.onclick = () => $("detailDlg").close();
  head.append(close);

  const parts = [head];
  parts.push(el("div", "d-msg", w.message));
  parts.push(el("div", "d-meta", `${w.nickname}${w.affil ? " · " + w.affil : ""} · ${ago(w.created_at)}`));

  const actions = el("div", "d-actions");
  actions.append(blessPill(w));
  if (w.has_pin) {
    const del = el("button", "btn danger", "🗑 삭제");
    del.onclick = async () => {
      const pin = prompt("작성할 때 정한 비밀번호를 입력하세요");
      if (pin === null) return;
      try {
        await api(`/api/wishes/${id}`, "DELETE", { pin });
        $("detailDlg").close();
        await loadWishes();
        toast("삭제했어요");
      } catch (e) { toast(e.message); }
    };
    actions.append(del);
  }
  parts.push(actions);

  const sec = el("section", "replies");
  sec.append(el("h4", "", "💬 응원 한마디"));
  const list = el("div");
  sec.append(list);
  const form = el("form", "reply-form");
  const n = el("input"); n.placeholder = "닉네임"; n.maxLength = 12;
  const t = el("input"); t.placeholder = "소원을 응원하는 한마디"; t.maxLength = 140; t.required = true;
  const b = el("button", "", "보내기"); b.type = "submit";
  form.append(n, t, b);
  sec.append(form);
  parts.push(sec);
  box.replaceChildren(...parts);

  const addReply = (r) => {
    const row = el("div", "reply");
    row.append(el("b", "", r.nickname), document.createTextNode(r.body), el("small", "", ago(r.created_at)));
    list.append(row);
  };
  (await api(`/api/wishes/${id}/replies`)).forEach(addReply);
  form.onsubmit = async (e) => {
    e.preventDefault();
    try {
      addReply(await api(`/api/wishes/${id}/replies`, "POST", { nickname: n.value, body: t.value }));
      t.value = "";
      w.replies++;
      loadWishes();
    } catch (err) { toast(err.message); }
  };
  $("detailDlg").showModal();
}

/* ---------- 소원 쓰기 ---------- */
function openWrite() {
  renderWritePickers();
  $("writeDlg").showModal();
}
$("openWrite").onclick = $("openWrite2").onclick = () => openWrite();
$("wMessage").addEventListener("input", () => { $("count").textContent = `${$("wMessage").value.length} / 140`; });
document.querySelectorAll("[data-close]").forEach((b) => (b.onclick = () => b.closest("dialog").close()));
document.querySelectorAll("dialog").forEach((d) =>
  d.addEventListener("click", (e) => { if (e.target === d) d.close(); })
);

$("writeForm").onsubmit = async (e) => {
  e.preventDefault();
  try {
    const created = await api("/api/wishes", "POST", {
      message: $("wMessage").value,
      nickname: $("wNick").value,
      affil: $("wAffil").value,
      color: state.writeColor,
      pin: $("wPin").value,
    });
    try { localStorage.setItem("nick", $("wNick").value); } catch (err) {}
    $("writeForm").reset();
    $("count").textContent = "0 / 140";
    $("writeDlg").close();
    state.q = ""; state.sort = "new"; state.fresh = created.id;
    if (!$("grid").hidden) $("toggleList").click();
    $("search").value = ""; $("sort").value = "new";
    await loadWishes();
    toast("소원을 나무에 걸었어요! 올해는 꼭 이루어질 거예요 🌅");
    confetti(innerWidth / 2, innerHeight / 3, 90);
    $("tree").scrollIntoView({ behavior: "smooth", block: "center" });
  } catch (err) { toast(err.message); }
};

/* ---------- 덕담 뽑기 ---------- */
const drawn = [];
let current = null;

async function drawOne() {
  $("drawCopy").disabled = true;
  $("drawStage").replaceChildren(el("div", "env", "🧧"));
  try {
    const [d] = await Promise.all([
      api(`/api/deokdam/random?exclude=${drawn.join(",")}`),
      new Promise((r) => setTimeout(r, 1100)),
    ]);
    current = d;
    drawn.push(d.id);
    if (drawn.length >= 10) drawn.length = 0; // 한 바퀴 다 뽑으면 처음부터
    const box = el("div", "reveal");
    box.append(el("div", "to", `To. ${d.to}`));
    box.append(el("div", "big", d.message));
    box.append(el("div", "from", "- 새해 덕담"));
    $("drawStage").replaceChildren(box);
    $("drawCopy").disabled = false;
    confetti(innerWidth / 2, innerHeight / 2, 40);
  } catch (err) {
    current = null;
    $("drawStage").replaceChildren(el("div", "reveal", err.message));
  }
}
$("openDraw").onclick = () => { $("drawDlg").showModal(); drawOne(); };
$("drawAgain").onclick = drawOne;
$("drawCopy").onclick = async () => {
  if (!current) return;
  try { await navigator.clipboard.writeText(`To. ${current.to}\n${current.message}`); toast("덕담을 복사했어요"); }
  catch (e) { toast("복사하지 못했어요"); }
};
$("drawWrite").onclick = () => { $("drawDlg").close(); openWrite(); };

/* ---------- 운세 뽑기 ---------- */
function stars5(n) { return "★".repeat(n) + "☆".repeat(5 - n); }

$("openFortune").onclick = () => {
  let nick = "";
  try { nick = localStorage.getItem("nick") || ""; } catch (e) {}
  if (!$("fName").value) $("fName").value = nick;
  $("fortuneStage").hidden = true;
  $("fortuneForm").hidden = false;
  $("fortuneDlg").showModal();
};

$("fortuneForm").onsubmit = async (e) => {
  e.preventDefault();
  const name = $("fName").value.trim();
  const birth = $("fBirth").value.trim();
  const stage = $("fortuneStage");
  const shaker = el("div", "shaker");
  const cup = el("div", "cup");
  cup.append(el("i"), el("i"), el("i"));
  shaker.append(cup);
  stage.replaceChildren(shaker, el("p", "hint", "제비를 흔드는 중…"));
  stage.hidden = false;
  $("fortuneForm").hidden = true;
  try {
    const qs = new URLSearchParams({ name, birth_year: birth });
    const [f] = await Promise.all([api(`/api/fortune?${qs}`), new Promise((r) => setTimeout(r, 1400))]);
    showFortune(f);
  } catch (err) {
    toast(err.message);
    stage.hidden = true;
    $("fortuneForm").hidden = false;
  }
};

function showFortune(f) {
  const card = el("div", "f-card");
  card.append(el("div", `stamp ${f.grade}`, f.grade_label));
  card.append(el("div", "f-msg", f.message));
  card.append(el("div", "f-date", `${f.name} 님 · ${f.date}`));

  const scores = el("div", "scores");
  for (const [label, n] of Object.entries(f.scores)) {
    const row = el("div", "score");
    row.append(el("span", "", label), el("span", "stars-row", stars5(n)));
    scores.append(row);
  }
  card.append(scores);

  const lucky = el("div", "lucky");
  const color = el("span");
  const dot = el("i", "dot");
  dot.style.background = f.lucky.color_hex;
  color.append(dot, document.createTextNode(f.lucky.color));
  lucky.append(color, el("span", "", `행운의 숫자 ${f.lucky.number}`), el("span", "", `행운의 언어 ${f.lucky.language}`), el("span", "", `git commit -m "${f.lucky.commit}"`));
  card.append(lucky);

  const advice = el("div", "f-advice");
  advice.append(el("b", "", "오늘의 한마디 "), document.createTextNode(f.advice));
  card.append(advice);
  if (f.animal) card.append(el("div", "f-animal", `${f.animal.emoji} ${f.animal.text}`));
  card.append(el("p", "hint", f.disclaimer));

  const acts = el("div", "f-actions");
  const copy = el("button", "pill-btn alt", "📋 결과 복사");
  copy.onclick = async () => {
    const text = `🔮 2027 신년 운세 — ${f.name} (${f.grade_label})\n${f.message}\n` +
      Object.entries(f.scores).map(([k, n]) => `${k} ${stars5(n)}`).join(" · ") + `\n오늘의 한마디: ${f.advice}`;
    try { await navigator.clipboard.writeText(text); toast("복사했어요"); } catch (e) { toast("복사하지 못했어요"); }
  };
  const wish = el("button", "pill-btn", "이 운세로 소원 쓰기 🌅");
  wish.onclick = () => { $("fortuneDlg").close(); $("wMessage").value = `${f.grade_label} 운세를 받았어요! ` ; openWrite(); $("count").textContent = `${$("wMessage").value.length} / 140`; };
  const again = el("button", "pill-btn alt", "다른 이름으로");
  again.onclick = () => { $("fortuneStage").hidden = true; $("fortuneForm").hidden = false; };
  acts.append(copy, wish, again);
  card.append(acts);

  $("fortuneStage").replaceChildren(card);
  if (f.grade === "daegil" || f.grade === "gil") confetti(innerWidth / 2, innerHeight / 3, f.grade === "daegil" ? 120 : 50);
}

/* ---------- 검색 · 정렬 ---------- */
let timer;
$("search").oninput = (e) => { clearTimeout(timer); timer = setTimeout(() => { state.q = e.target.value; loadWishes(); }, 250); };
$("sort").onchange = (e) => { state.sort = e.target.value; loadWishes(); };

/* ---------- 효과 줄이기 ---------- */
const fx = $("fxToggle");
function setReduce(on) {
  document.documentElement.toggleAttribute("data-reduce", on);
  fx.setAttribute("aria-pressed", String(on));
  fx.classList.toggle("off", on);
  try { localStorage.setItem("reduceFx", on ? "1" : "0"); } catch (e) {}
}
let savedFx = null;
try { savedFx = localStorage.getItem("reduceFx"); } catch (e) {}
setReduce(savedFx === "1");
fx.onclick = () => setReduce(!document.documentElement.hasAttribute("data-reduce"));

/* ---------- 컨페티 ---------- */
const cv = $("confetti"), ctx = cv.getContext("2d");
let parts = [];
const size = () => { cv.width = innerWidth; cv.height = innerHeight; };
addEventListener("resize", size); size();
function confetti(x, y, count = 40, glyph) {
  if (document.documentElement.hasAttribute("data-reduce") || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const hues = ["#ffd36a", "#ff5a4f", "#ffb23f", "#fff3c0", "#ff8aa5", "#8fd3ff"];
  const idle = !parts.length;
  for (let i = 0; i < count; i++) {
    const a = Math.random() * Math.PI * 2, s = 3 + Math.random() * 8;
    parts.push({ x, y, vx: Math.cos(a) * s, vy: Math.sin(a) * s - 5, life: 60 + Math.random() * 40, c: hues[i % hues.length], g: glyph, r: Math.random() * 6 });
  }
  if (idle) tick();
}
function tick() {
  ctx.clearRect(0, 0, cv.width, cv.height);
  parts = parts.filter((p) => p.life-- > 0);
  for (const p of parts) {
    p.vy += 0.25; p.x += p.vx; p.y += p.vy; p.r += 0.2;
    ctx.globalAlpha = Math.min(1, p.life / 20);
    if (p.g) { ctx.font = "20px serif"; ctx.fillText(p.g, p.x, p.y); }
    else { ctx.fillStyle = p.c; ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.r); ctx.fillRect(-5, -2.5, 10, 5); ctx.restore(); }
  }
  ctx.globalAlpha = 1;
  if (parts.length) requestAnimationFrame(tick); else ctx.clearRect(0, 0, cv.width, cv.height);
}

/* ---------- 시작 ---------- */
renderWritePickers();
loadWishes();
