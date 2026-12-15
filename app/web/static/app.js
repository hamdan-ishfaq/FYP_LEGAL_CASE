"use strict";
// Everything from the server (model output, case text) is put on the page as text nodes,
// never as HTML, so nothing in a judgment or an answer can run as code.

const TITLES = {
  relevant_law: "Relevant law", similar_cases: "Similar cases",
  law_changes: "Law changed since", opposing_arguments: "Likely opposing arguments",
  our_arguments: "Arguments in our favour", checklist: "Preparation checklist",
};
const ENTITY_TITLES = {
  PERSON: "People", ORG: "Organisations", RESPONDENT: "Respondents", LOCATION: "Places",
  CASE_NUMBER: "Case numbers", LOWER_CASE_NUMBER: "Lower case numbers", APPEALED_COURT: "Courts appealed from",
  LEGAL_REF: "Legal references", CASE_CITED: "Cases cited", COURT_CITED: "Courts cited",
  DATE: "Dates", MONEY: "Amounts", FIR_NUMBER: "FIR numbers",
};
const ROUTES = { single: "One call", split: "Split into parts", rlm: "Read whole file" };

function el(tag, attrs, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") n.className = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) n.append(k instanceof Node ? k : String(k));
  return n;
}
const $ = (sel, root = document) => root.querySelector(sel);

async function api(path, opts = {}) {
  const init = { headers: {} , ...opts };
  if (opts.body !== undefined) { init.headers["Content-Type"] = "application/json"; init.body = JSON.stringify(opts.body); }
  const r = await fetch(path, init);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail ? (typeof data.detail === "string" ? data.detail : "Check the fields and try again.") : `Request failed (${r.status})`);
  return data;
}

function mount(tplId) {
  const view = $("#view");
  view.replaceChildren($(`#${tplId}`).content.cloneNode(true));
  window.scrollTo(0, 0);
  return view;
}

function fmtDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}
const pct = (x) => `${Math.round(x * 1000) / 10}%`;

// ------------------------------------------------------------------ tasks

async function waitTask(tid, box, label) {
  const t0 = Date.now();
  for (;;) {
    let t;
    try { t = await api(`/api/tasks/${tid}`); } catch (e) { t = { state: "failed", error: e.message }; }
    if (t.state === "done") { box.replaceChildren(); return t.result; }
    if (t.state === "failed") {
      box.replaceChildren(el("div", { class: "run fail" }, el("div", {}, el("div", { class: "run-main" }, "Could not finish"), el("div", { class: "run-sub" }, t.error || "unknown error"))));
      return null;
    }
    const secs = Math.round((Date.now() - t0) / 1000);
    const sub = t.state === "queued" ? `Waiting for the model (${t.ahead} ahead)` : `Running on this laptop's model · ${secs} s`;
    box.replaceChildren(el("div", { class: "run" }, el("div", { class: "spinner" }), el("div", {}, el("div", { class: "run-main" }, label), el("div", { class: "run-sub" }, sub))));
    await new Promise((r) => setTimeout(r, 1000));
  }
}

// ------------------------------------------------------------------ files

// The server reads PDF and DOCX; the page only sends the bytes and takes the text back.
async function readPapers(file, textarea, note) {
  try {
    const data = await new Promise((ok, fail) => {
      const r = new FileReader();
      r.onload = () => ok(String(r.result).split(",", 2)[1] || "");
      r.onerror = () => fail(new Error("The file could not be opened."));
      r.readAsDataURL(file);
    });
    textarea.value = (await api("/api/extract", { method: "POST", body: { name: file.name, data } })).text;
    note.textContent = `${textarea.value.length.toLocaleString()} characters`;
  } catch (e) { note.textContent = e.message; }
}

// ------------------------------------------------------------------ brief

function renderBrief(b, onCite) {
  const wrap = el("article", { class: "brief" });
  if (b.question) wrap.append(el("p", { class: "brief-q" }, b.question));
  for (const [name, title] of Object.entries(TITLES)) {
    const claims = b.sections[name] || [];
    if (name === "law_changes" && !claims.length) continue;
    wrap.append(el("h3", {}, title));
    if (!claims.length) { wrap.append(el("p", { class: "empty-sec" }, "Nothing the sources support.")); continue; }
    wrap.append(el("ul", { class: "claims" }, claims.map((c) =>
      el("li", {}, c.text, c.partly ? el("span", { class: "pill" }, "partly supported") : null, c.sources.map((l) => el("button", { class: "cite", type: "button", "data-label": l, onclick: () => onCite(l) }, l))))));
  }
  return wrap;
}

function renderSources(sources, ctx) {
  const box = el("aside", { class: "card sources" }, el("h2", { class: "card-title" }, `Sources · ${sources.length}`));
  for (const s of sources) {
    const body = el("p", { class: "src-body" }, s.text);
    body.hidden = true;
    const item = el("div", { class: "src", id: `src-${s.label}` },
      el("div", { class: "src-head", onclick: () => { body.hidden = !body.hidden; } },
        el("span", { class: "src-label" }, s.label), el("span", { class: "src-cite" }, s.citation)),
      body,
      s.law_since.map((w) => el("div", { class: "src-warn" }, w)),
      Object.keys(s.treatment || {}).length ? el("div", { class: "hint" }, "Later judgments: " + Object.entries(s.treatment).map(([k, n]) => `${k.replaceAll("_", " ")} ${n}`).join(" · ")) : null,
      s.is_case ? el("div", { class: "src-act" }, el("button", { class: "link-btn", type: "button", onclick: () => openJudgment(s.ref_id) }, "Arguments, treatment and graph links →")) : null);
    box.append(item);
  }
  ctx.show = (label) => {
    box.querySelectorAll(".src.on").forEach((n) => n.classList.remove("on"));
    const it = $(`#src-${CSS.escape(label)}`, box);
    if (!it) return;
    it.classList.add("on");
    $(".src-body", it).hidden = false;
    it.scrollIntoView({ block: "nearest", behavior: "smooth" });
  };
  return box;
}

function renderAnswer(res, target) {
  target.replaceChildren();
  if (!res.brief) {
    target.append(el("div", { class: "run fail" }, el("div", {}, el("div", { class: "run-main" }, "No answer was produced"), el("div", { class: "run-sub" }, res.note || ""))));
    return;
  }
  const ctx = {};
  const cite = (l) => ctx.show && ctx.show(l);
  const claims = Object.values(res.brief.sections).reduce((a, s) => a + s.length, 0);
  const meta = el("div", { class: "meta-bar" },
    el("span", { class: "tag" }, ROUTES[res.route] || res.route),
    el("span", {}, el("b", {}, `${res.seconds} s`), " on the model"),
    el("span", {}, el("b", {}, res.tokens.toLocaleString()), " tokens"),
    el("span", {}, el("b", {}, claims), " claims kept, ", el("b", {}, res.brief.dropped), " removed for citing nothing valid"),
    res.checked ? el("span", {}, el("b", {}, res.checked.unsupported), " unsupported removed, ", el("b", {}, res.checked.partly), " partly") : null,
    res.workers.length ? el("span", {}, "jobs run by ", el("b", {}, [...new Set(res.workers)].join(", "))) : null);
  const note = claims ? res.note : "Nothing in the retrieved sources supports an answer to this question.";
  const left = el("div", {}, meta, note ? el("div", { class: "note" }, note) : null, renderBrief(res.brief, cite));
  left.lastChild.append(el("div", { class: "brief-foot" },
    el("span", {}, "A research aid built only from the cited sources. Not legal advice."),
    el("button", { class: "btn", type: "button", onclick: () => download("brief.md", res.brief.markdown) }, "Download")));
  if (res.parts.length) {
    left.append(el("div", { class: "parts" }, el("h2", { class: "card-title" }, "Each part, as researched on its own"),
      res.parts.map((p, i) => el("details", { class: "part" }, el("summary", {}, `Part ${i + 1}: ${p.question}`), p.brief ? renderBrief({ ...p.brief, question: "" }, () => {}) : el("p", { class: "empty" }, "No answer.")))));
  }
  target.append(el("div", { class: "answer-grid" }, left, renderSources(res.brief.sources, ctx)));
}

function download(name, text) {
  const a = el("a", { href: URL.createObjectURL(new Blob([text], { type: "text/markdown" })), download: name });
  document.body.append(a); a.click(); a.remove();
}

// ------------------------------------------------------------------ views

let lastResearch = null;

function viewResearch() {
  const v = mount("tpl-research");
  const box = $("#papers-box", v);
  $("#toggle-papers", v).onclick = () => { box.hidden = !box.hidden; $("#toggle-papers", v).textContent = box.hidden ? "+ Add case papers" : "− Hide case papers"; };
  const count = () => { const n = $("#papers", v).value.length; $("#papers-count", v).textContent = n ? `${n.toLocaleString()} characters` : ""; };
  $("#papers", v).oninput = count;
  $("#papers-file", v).onchange = async (e) => { const f = e.target.files[0]; if (f) await readPapers(f, $("#papers", v), $("#papers-count", v)); };
  if (lastResearch) {
    $("#q", v).value = lastResearch.q; $("#papers", v).value = lastResearch.papers;
    if (lastResearch.papers) { box.hidden = false; count(); }
    if (lastResearch.res) renderAnswer(lastResearch.res, $("#answer", v));
  }
  $("#ask-btn", v).onclick = async () => {
    const q = $("#q", v).value.trim(); const papers = $("#papers", v).value;
    const route = $("input[name=route]:checked", v).value;
    if (q.length < 3) { $("#q", v).focus(); return; }
    const btn = $("#ask-btn", v); btn.disabled = true;
    $("#answer", v).replaceChildren();
    const state = $("#run-state", v);
    try {
      const check = $("#check-claims", v).checked;
      const { task, route: chosen } = await api("/api/research", { method: "POST", body: { question: q, papers, route, check } });
      const label = chosen === "split" ? "Researching each part, then joining them" : chosen === "rlm" ? "Reading the whole case file in parts" : "Retrieving sources and drafting the brief";
      const res = await waitTask(task, state, label);
      if (res) { lastResearch = { q, papers, res }; if (document.body.contains(v)) renderAnswer(res, $("#answer", v)); }
    } catch (e) {
      state.replaceChildren(el("div", { class: "run fail" }, el("div", { class: "run-main" }, e.message)));
    } finally { btn.disabled = false; }
  };
}

async function viewCases() {
  const v = mount("tpl-cases");
  const form = $("#new-case", v);
  $("#new-case-btn", v).onclick = () => { form.hidden = false; $("#nc-title", v).focus(); };
  $("#nc-cancel", v).onclick = () => { form.hidden = true; };
  $("#nc-save", v).onclick = async () => {
    try {
      const { id } = await api("/api/cases", { method: "POST", body: {
        title: $("#nc-title", v).value, number: $("#nc-number", v).value, client: $("#nc-client", v).value,
        papers: $("#nc-papers", v).value, next_hearing: $("#nc-date", v).value || null } });
      location.hash = `#/cases/${id}`;
    } catch (e) { alertInline(form, e.message); }
  };
  const { cases, upcoming, due } = await api("/api/cases");
  $("#due", v).append(...due.map((h) => el("a", { class: "note", href: `#/cases/${h.case_id}` },
    `Reminder: ${h.title} is heard ${h.days === 0 ? "today" : h.days === 1 ? "tomorrow" : `in ${h.days} days`} (${fmtDate(h.date)}).`)));
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const week = $("#week", v);
  for (let i = 0; i < 7; i++) {
    const d = new Date(today); d.setDate(d.getDate() + i);
    const iso = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    const items = upcoming.filter((h) => h.date === iso);
    week.append(el("div", { class: `day${i === 0 ? " today" : ""}` },
      el("div", { class: "day-name" }, i === 0 ? "Today" : d.toLocaleDateString("en-GB", { weekday: "short" })),
      el("div", { class: "day-num" }, d.getDate()),
      items.map((h) => el("div", { class: "day-item", title: h.title, onclick: () => { location.hash = `#/cases/${h.case_id}`; } }, h.title))));
  }
  const tb = $("#case-table tbody", v);
  if (!cases.length) tb.append(el("tr", {}, el("td", { class: "empty", colspan: 4 }, "No cases yet. Add one to start tracking its hearings.")));
  for (const c of cases) {
    tb.append(el("tr", { class: "click", onclick: () => { location.hash = `#/cases/${c.id}`; } },
      el("td", {}, el("b", {}, c.title), c.client ? el("div", { class: "hint" }, c.client) : null),
      el("td", {}, c.number || "—"), el("td", {}, fmtDate(c.previous)), el("td", {}, c.next ? el("b", {}, fmtDate(c.next)) : "Not fixed")));
  }
}

function alertInline(where, msg) {
  where.querySelectorAll(".run.fail").forEach((n) => n.remove());
  where.prepend(el("div", { class: "run fail" }, el("div", { class: "run-main" }, msg)));
}

function renderMarkdown(md) {
  // A small, safe renderer for the analysis documents: headings, lists, quotes, bold, italics.
  const root = el("div", { class: "md" });
  let list = null;
  const inline = (s) => {
    const out = []; const re = /\*\*([^*]+)\*\*|_([^_]+)_/g; let last = 0, m;
    while ((m = re.exec(s))) { out.push(s.slice(last, m.index)); out.push(m[1] ? el("strong", {}, m[1]) : el("em", {}, m[2])); last = re.lastIndex; }
    out.push(s.slice(last)); return out;
  };
  for (const raw of md.split("\n")) {
    const line = raw.trimEnd();
    if (/^[-*] /.test(line)) { if (!list) { list = el("ul"); root.append(list); } list.append(el("li", {}, inline(line.slice(2)))); continue; }
    list = null;
    if (!line) continue;
    if (line.startsWith("# ")) root.append(el("h1", {}, inline(line.slice(2))));
    else if (line.startsWith("## ") || line.startsWith("### ")) root.append(el("h2", {}, inline(line.replace(/^#+ /, ""))));
    else if (line.startsWith("> ")) root.append(el("blockquote", {}, inline(line.slice(2))));
    else root.append(el("p", {}, inline(line)));
  }
  return root;
}

async function viewCase(id) {
  const v = mount("tpl-case");
  const load = async () => {
    const { case: c, hearings, documents } = await api(`/api/cases/${id}`);
    $("#c-title", v).textContent = c.title;
    $("#c-meta", v).textContent = [c.number, c.court, c.client && `Client: ${c.client}`].filter(Boolean).join(" · ");
    if (document.activeElement !== $("#c-papers", v)) $("#c-papers", v).value = c.papers || "";
    $("#c-remind", v).value = c.remind_days;
    const today = new Date().toLocaleDateString("en-CA"); // local date, as YYYY-MM-DD
    const nextH = hearings.find((h) => h.date >= today);
    const tl = $("#c-hearings", v); tl.replaceChildren();
    if (!hearings.length) tl.append(el("li", {}, el("span", { class: "hint" }, "No hearings yet.")));
    for (const h of hearings) {
      const held = h.date < today;
      const ta = el("textarea", { rows: 4, placeholder: held ? "What did the bench say or ask for?" : "Remarks are entered after the hearing." }); ta.value = h.remarks || "";
      const saveBtn = el("button", { class: "btn", type: "button", onclick: async () => { await api(`/api/hearings/${h.id}/remarks`, { method: "PUT", body: { remarks: ta.value } }); saveBtn.textContent = "Saved"; setTimeout(() => { saveBtn.textContent = "Save remarks"; }, 1500); } }, "Save remarks");
      const genBtn = el("button", { class: "btn primary", type: "button", onclick: async () => {
        genBtn.disabled = true;
        try {
          await api(`/api/hearings/${h.id}/remarks`, { method: "PUT", body: { remarks: ta.value } });
          const { task } = await api(`/api/cases/${id}/hearings/${h.id}/analysis`, { method: "POST", body: {} });
          const res = await waitTask(task, $("#c-run", v), "Researching the bench's points for the next hearing");
          if (res) await load();
        } catch (e) { alertInline($("#c-run", v), e.message); } finally { genBtn.disabled = false; }
      } }, "Generate analysis");
      tl.append(el("li", { class: held ? "held" : (h === nextH ? "next" : "") },
        el("span", { class: "h-date" }, fmtDate(h.date)), el("span", { class: "h-tag" }, held ? "held" : (h === nextH ? "next hearing" : "upcoming")),
        el("div", { class: "h-remarks" }, ta, el("div", { class: "actions" }, saveBtn, held ? genBtn : null))));
    }
    const docs = $("#c-docs", v); docs.replaceChildren();
    if (!documents.length) docs.append(el("p", { class: "hint" }, "None yet. Enter the remarks of a hearing and generate one."));
    for (const d of documents) {
      docs.append(el("div", { class: "doc" },
        el("div", { class: "doc-head" }, el("span", { class: "hint" }, `Prepared ${new Date(d.created * 1000).toLocaleString("en-GB")} · ${ROUTES[d.route] || d.route}`),
          el("button", { class: "btn", type: "button", onclick: () => download(`analysis_${id}_${d.id}.md`, d.markdown) }, "Download")),
        renderMarkdown(d.markdown)));
    }
  };
  $("#h-add", v).onclick = async () => {
    const d = $("#h-date", v).value; if (!d) return;
    try { await api(`/api/cases/${id}/hearings`, { method: "POST", body: { date: d } }); $("#h-date", v).value = ""; await load(); } catch (e) { alertInline($("#c-run", v), e.message); }
  };
  $("#c-remind", v).onchange = async (e) => {
    try { await api(`/api/cases/${id}/reminder`, { method: "PUT", body: { days: Number(e.target.value) } }); }
    catch (err) { alertInline($("#c-run", v), err.message); }
  };
  $("#c-file", v).onchange = async (e) => { const f = e.target.files[0]; if (f) await readPapers(f, $("#c-papers", v), $("#c-papers-note", v)); };
  $("#c-papers-save", v).onclick = async () => {
    await api(`/api/cases/${id}/papers`, { method: "PUT", body: { papers: $("#c-papers", v).value } });
    $("#c-papers-note", v).textContent = "Saved"; setTimeout(() => { $("#c-papers-note", v).textContent = ""; }, 1500);
  };
  try { await load(); } catch (e) { alertInline(v, e.message); }
}

async function viewCluster() {
  const v = mount("tpl-cluster");
  const d = await api("/api/cluster");
  const st = d.queue.states || {};
  const done = d.queue.done_by_worker || {};
  const online = d.devices.filter((x) => x.online).length;
  const stat = (k, val, sub) => el("div", { class: "stat" }, el("div", { class: "stat-k" }, k), el("div", { class: "stat-v" }, val), el("div", { class: "stat-s" }, sub));
  $("#cl-stats", v).append(
    stat("Hub", d.hub_port ? `Port ${d.hub_port}` : "Off", d.hub_port ? "Trusted laptops can take jobs" : "Start with FSTLEGAL_HUB_PORT=8000"),
    stat("Devices online", `${online} / ${d.devices.length}`, "Trusted devices registered"),
    stat("Local workers", d.local_workers.length, d.local_workers.join(", ") || "none"),
    stat("Jobs", (st.done || 0) + (st.running || 0) + (st.pending || 0), `${st.done || 0} done · ${st.running || 0} running · ${st.pending || 0} waiting`));
  const tb = $("#cl-devices tbody", v);
  if (!d.devices.length) tb.append(el("tr", {}, el("td", { class: "empty", colspan: 5 }, "No trusted devices yet. On the hub: python -m fstlegal.cluster.hub add-device NAME --cidr 192.168.1.0/24")));
  for (const x of d.devices) {
    const state = x.revoked ? "revoked" : x.online ? "online" : "offline";
    tb.append(el("tr", {}, el("td", {}, el("b", {}, x.name)), el("td", {}, el("span", { class: `pill ${x.online ? "on" : x.revoked ? "off" : ""}` }, state)),
      el("td", {}, x.address || "—"), el("td", {}, x.allowed_cidr || "any"), el("td", {}, x.last_seen ? new Date(x.last_seen * 1000).toLocaleString("en-GB") : "never")));
  }
  const reh = $("#cl-rehearsal", v);
  reh.append(el("h2", { class: "card-title" }, "Jobs finished, by worker"));
  const workers = Object.entries(done);
  reh.append(workers.length ? el("ul", {}, workers.map(([w, n]) => el("li", {}, `${w}: ${n}`))) : el("p", { class: "hint" }, "No jobs finished since the app started."));
  if (d.rehearsal) {
    const r = d.rehearsal;
    reh.append(el("h2", { class: "card-title" }, "Recorded rehearsal through the hub"),
      el("p", {}, `${Object.values(r.queue.done_by_worker).reduce((a, b) => a + b, 0)} split-question jobs were taken over HTTP by `, el("b", {}, Object.keys(r.queue.done_by_worker).join(", ")), ` (${r.runs.length} two-part questions, ${Math.round(r.runs.reduce((a, x) => a + x.seconds, 0) / r.runs.length)} s each on average).`));
  }
}

function bars(rows, key, fmt, extra) {
  const max = Math.max(...rows.map((r) => r[key]));
  return el("div", { class: "bars" }, rows.map((r) => {
    const fill = el("div", { class: "bar-fill" }); fill.style.width = `${(r[key] / (max || 1)) * 100}%`;
    return el("div", { class: `bar-row${r[key] === max ? " best" : ""}` }, el("div", { class: "bar-name" }, r.setup),
      el("div", { class: "bar-track" }, fill), el("div", { class: "bar-val" }, el("b", {}, fmt(r[key])), extra ? ` ${extra(r)}` : ""));
  }));
}

async function viewResults() {
  const v = mount("tpl-results");
  const d = await api("/api/results");
  const extra = (r) => `· ${pct(r.removed)} removed · ${r.seconds} s`;
  $("#r-long", v).append(bars(d.long, "found", (x) => x.toFixed(3), extra));
  $("#r-short", v).append(bars(d.short, "found", (x) => x.toFixed(3), (r) => `· ${r.runs} runs · ${pct(r.removed)} removed`));
  if (d.multipart) {
    const m = d.multipart;
    $("#r-multi", v).append(bars([{ setup: "One call", found: m.single.found, s: m.single.seconds }, { setup: "Split into parts", found: m.split.found, s: m.split.seconds }], "found", (x) => x.toFixed(3), (r) => `· ${r.s} s`),
      el("p", { class: "hint" }, `${m.runs} prompts made of two headnote questions from one judgment.`));
  }
  $("#r-retr", v).append(bars(d.retrieval, "recall10", (x) => x.toFixed(3)));
  if (d.ner) {
    const rows = [["All", d.ner.overall], ...Object.entries(d.ner.types)].filter(([, m]) => m.support >= 40)
      .map(([k, m]) => ({ setup: ENTITY_TITLES[k] || k, f1: m.f1, n: m.support }));
    $("#r-ner", v).append(bars(rows, "f1", (x) => x.toFixed(3), (r) => `· ${r.n} in test`));
  } else $("#r-ner", v).append(el("p", { class: "hint" }, "Not measured yet."));
}

// ------------------------------------------------------------------ judgment drawer

async function openJudgment(jid) {
  const drawer = $("#drawer"); const body = $("#drawer-body");
  body.replaceChildren(el("div", { class: "run" }, el("div", { class: "spinner" }), el("div", { class: "run-main" }, "Loading the judgment's links")));
  drawer.hidden = false;
  let j;
  try { j = await api(`/api/judgments/${encodeURIComponent(jid)}`); } catch (e) { body.replaceChildren(el("p", {}, e.message)); return; }
  const list = (items, none) => items.length ? el("ul", {}, items.map((x) => el("li", {}, x))) : el("p", { class: "hint" }, none);
  const args = j.arguments || {};
  body.replaceChildren(
    el("h2", { id: "d-title" }, j.title),
    el("p", { class: "hint" }, [j.citations[0], j.court, j.year, j.outcome].filter(Boolean).join(" · ")),
    j.summary ? el("p", { class: "md" }, j.summary) : null,
    el("h4", {}, "Provisions applied"), list(j.provisions_applied, "None recorded."),
    el("h4", {}, "Points for determination"), list(j.points || [], "None found."),
    el("h4", {}, "Principles the court states"), list(j.principles || [], "None found."),
    el("h4", {}, "Named entities found in the text"),
    Object.keys(j.entities || {}).length ? el("div", {}, Object.entries(j.entities).map(([type, items]) =>
      el("div", { class: "ents" }, el("div", { class: "hint" }, ENTITY_TITLES[type] || type),
        items.map((x) => el("span", { class: "pill", title: x.context }, x.role && x.role !== "other" ? `${x.text} (${x.role})` : x.text))))) : el("p", { class: "hint" }, "Not extracted for this judgment."),
    el("h4", {}, "Arguments of each side"),
    el("div", { class: "cols2" },
      el("div", {}, el("div", { class: "hint" }, "Appellant"), (args.appellant || []).slice(0, 6).map((a) => el("div", { class: "arg" }, a.slice(0, 420))), (args.appellant || []).length ? null : el("p", { class: "hint" }, "None found.")),
      el("div", {}, el("div", { class: "hint" }, "Department"), (args.department || []).slice(0, 6).map((a) => el("div", { class: "arg" }, a.slice(0, 420))), (args.department || []).length ? null : el("p", { class: "hint" }, "None found."))),
    el("h4", {}, `How later judgments treated it · ${j.treated_by.length}`),
    j.treated_by.length ? el("div", {}, j.treated_by.slice(0, 10).map((t) => el("div", { class: "treat" }, el("div", { class: `treat-k ${t.treatment}` }, t.treatment.replaceAll("_", " ")), el("div", { class: "hint" }, t.by_judgment), el("div", { class: "treat-ctx" }, (t.context || "").slice(0, 320))))) : el("p", { class: "hint" }, "No later judgment in the collection cites it."),
    el("h4", {}, "Precedents it cites"), list(j.precedents_cited.slice(0, 10), "None recorded."),
    el("h4", {}, "Related judgments (shared provisions and precedents)"), list(j.related, "None."),
    el("p", { class: "hint" }, "Argument and treatment labels are extracted by rules from the judgment's own words; each is shown with its sentence so it can be checked."));
}
function closeDrawer() { $("#drawer").hidden = true; }

// ------------------------------------------------------------------ shell

async function refreshStatus() {
  try {
    const s = await api("/api/status");
    $("#model-dot").className = `dot ${s.model_online ? "on" : "off"}`;
    $("#model-state").textContent = s.model_online ? "Model ready" : "Model server offline";
    $("#corpus-meta").textContent = `${s.counts.fst.toLocaleString()} FST · ${s.counts.referred.toLocaleString()} referred · ${s.counts.sc.toLocaleString()} Supreme Court judgments · retrieval ${s.retrieval}`;
  } catch { $("#model-dot").className = "dot off"; $("#model-state").textContent = "App server offline"; }
}

function route() {
  const h = location.hash || "#/research";
  const [, page, id] = h.split("/");
  document.querySelectorAll("[data-nav]").forEach((a) => a.classList.toggle("on", a.dataset.nav === page));
  closeDrawer();
  const fail = (e) => alertInline($("#view"), e.message);
  if (page === "cases" && id) viewCase(Number(id)).catch(fail);
  else if (page === "cases") viewCases().catch(fail);
  else if (page === "cluster") viewCluster().catch(fail);
  else if (page === "results") viewResults().catch(fail);
  else viewResearch();
}

window.addEventListener("hashchange", route);
document.addEventListener("DOMContentLoaded", () => {
  $("#drawer-close").onclick = closeDrawer;
  $("#drawer").addEventListener("click", (e) => { if (e.target.id === "drawer") closeDrawer(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });
  refreshStatus(); setInterval(refreshStatus, 15000);
  route();
});
