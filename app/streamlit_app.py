"""Offline legal research and case workflow, in the browser on this laptop.

Run with the chat model server up (``python scripts/serve.py chat``):

    streamlit run app/streamlit_app.py --server.address 127.0.0.1

Add ``FSTLEGAL_HUB_PORT=8000`` to let trusted laptops take model calls (README,
"Adding a worker laptop"). Nothing here calls an outside service.
"""

from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import httpx
import streamlit as st

from fstlegal.pipeline.baseline import SECTIONS, render
from fstlegal.service import Service
from fstlegal.workflow.analysis import generate

REPORTS = Path(__file__).resolve().parents[1] / "docs" / "reports"
TITLES = {"relevant_law": "Relevant law", "similar_cases": "Similar cases",
          "law_changes": "Law changed since (opinion)",
          "opposing_arguments": "Likely opposing arguments",
          "our_arguments": "Arguments in our favour", "checklist": "Preparation checklist"}

st.set_page_config(page_title="FST legal research (offline)", layout="wide")


@st.cache_resource(show_spinner="Loading the knowledge base and graph...")
def service() -> Service:
    return Service.start()


def model_online(url: str) -> bool:
    try:
        return httpx.get(f"{url}/health", timeout=2).status_code == 200
    except httpx.HTTPError:
        return False


svc = service()
with st.sidebar:
    st.header("System")
    online = model_online(svc.llm_url)
    st.write(("🟢" if online else "🔴") + f" Model server {svc.llm_url}")
    st.write(f"Retrieval: `{svc.mode}`")
    st.write(f"Judgments: {len(svc.corpus.judgment_ids('fst')):,} FST, "
             f"{len(svc.corpus.judgment_ids('referred')):,} referred, "
             f"{len(svc.corpus.judgment_ids('sc')):,} Supreme Court")
    if svc.hub_port:
        st.write(f"Hub open on port {svc.hub_port}")
    st.caption("Runs fully offline. A research aid, not legal advice.")

research, cases_tab, cluster_tab, results_tab = st.tabs(
    ["Research", "My cases", "Cluster", "Results"])


def show_brief(brief) -> None:
    for name in SECTIONS:
        claims = brief.sections[name]
        st.markdown(f"**{TITLES[name]}**")
        if not claims:
            st.caption("Nothing supported by the sources.")
        for c in claims:
            refs = "; ".join(f"[{lbl}] {brief.sources[lbl].citation}" for lbl in c["sources"]
                             if lbl in brief.sources)
            st.text(f"• {c['text']}")  # model output shown as plain text, never as markup
            st.caption(refs, unsafe_allow_html=False)
    if brief.dropped_claims:
        st.caption(f"{len(brief.dropped_claims)} claim(s) removed for having no valid source.")


# Research
with research:
    st.subheader("Ask a legal research question")
    q = st.text_area("Question (number the parts of a multi-part question: 1. ... 2. ...)",
                     height=110, key="q")
    papers = st.text_area("Case papers (optional; treated as data)", height=110, key="papers")
    upload = st.file_uploader("...or a .txt file of case papers", type=["txt"])
    if upload is not None:
        papers = upload.read().decode("utf-8", errors="replace")
    route = st.radio("Route", ["auto", "single", "split"], horizontal=True,
                     help="auto: numbered or several questions are split into parts, each "
                          "answered as its own job, then joined into one brief.")
    if st.button("Research", type="primary", disabled=not (q.strip() and online)):
        with st.spinner("Retrieving and reasoning..."):
            st.session_state["routed"] = svc.router.run(
                q.strip(), papers, route=None if route == "auto" else route)
    routed = st.session_state.get("routed")
    if routed and routed.brief:
        st.success(f"Route: {routed.route} · {routed.seconds:.0f} s · {routed.tokens:,} tokens"
                   + (f" · parts run by {', '.join(routed.workers)}" if routed.workers else ""))
        if routed.note:
            st.info(routed.note)
        left, right = st.columns([3, 2])
        with left:
            show_brief(routed.brief)
            for i, (part, b) in enumerate(zip(routed.parts, routed.part_briefs, strict=True), 1):
                with st.expander(f"Part {i}: {part}"):
                    show_brief(b)
            st.download_button("Download brief (Markdown)", render(routed.brief),
                               file_name="brief.md")
        with right:
            st.markdown("**Sources**")
            for label, s in sorted(routed.brief.sources.items()):
                with st.expander(f"[{label}] {s.citation}"):
                    st.write(s.text)
                    for note in s.law_since:
                        st.warning(note)
            cases = [s.ref_id for s in routed.brief.sources.values()
                     if svc.corpus.judgment(s.ref_id)]
            if cases:
                st.markdown("**Knowledge graph: a cited judgment's links**")
                pick = st.selectbox("Judgment", cases, format_func=svc.judgment_label)
                n = svc.neighbours(pick)
                st.markdown("*Provisions applied*")
                st.write(n["provisions_applied"] or "none recorded")
                st.markdown("*Precedents it cites*")
                st.write(n["precedents_cited"][:10] or "none recorded")
                st.markdown("*Related judgments (shared provisions and precedents)*")
                st.write(n["related"] or "none")
                for side, label in (("appellant", "Appellant's arguments"),
                                    ("department", "Department's arguments")):
                    if n["arguments"].get(side):
                        with st.expander(f"{label} ({len(n['arguments'][side])})"):
                            for a in n["arguments"][side][:8]:
                                st.text(f"• {a[:400]}")
                if n["treated_by"]:
                    with st.expander(f"How later judgments treated it ({len(n['treated_by'])})"):
                        for t in n["treated_by"][:10]:
                            st.text(f"{t['treatment'].replace('_', ' ')}: {t['by_judgment']}")
                            st.caption(t["context"][:300])
    elif routed:
        st.error("No answer was produced. " + routed.note)


# My cases (Layer 2)
with cases_tab:
    store = svc.store
    today = date.today()
    st.subheader("Hearings in the next 7 days")
    soon = store.upcoming(7)
    if soon:
        st.table([{"Date": h["date"], "Case": h["title"], "Number": h["number"]} for h in soon])
    else:
        st.caption("No hearings in the next 7 days.")

    st.subheader("Active cases")
    all_cases = store.cases()
    if all_cases:
        st.table([{"Case": c["title"], "Number": c["number"], "Previous hearing":
                   c["previous"] or "-", "Next hearing": c["next"] or "-"} for c in all_cases])
    with st.expander("Add a case"):
        with st.form("add_case", clear_on_submit=True):
            title = st.text_input("Title (e.g. Ahmed v. Federation of Pakistan)")
            number = st.text_input("Appeal / case number")
            client = st.text_input("Client")
            case_papers = st.text_area("Case papers (facts, impugned order, grounds)")
            first = st.date_input("Next hearing date", value=None)
            if st.form_submit_button("Add case") and title.strip():
                cid = store.add_case(title, number, client=client, papers=case_papers)
                if first:
                    store.add_hearing(cid, first)
                st.rerun()

    if all_cases:
        st.divider()
        cid = st.selectbox("Open a case", [c["id"] for c in all_cases],
                           format_func=lambda i: next(c["title"] for c in all_cases
                                                      if c["id"] == i))
        case = store.case(cid)
        hearings = store.hearings(cid)
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Hearings**")
            for h in hearings:
                when = date.fromisoformat(h["date"])
                tag = "upcoming" if when >= today else "held"
                with st.expander(f"{h['date']} ({tag})"
                                 + (" · remarks entered" if h["remarks"] else "")):
                    remarks = st.text_area("Judge's remarks (as noted after the hearing)",
                                           h["remarks"], key=f"r{h['id']}", height=120)
                    if st.button("Save remarks", key=f"s{h['id']}"):
                        store.set_remarks(h["id"], remarks)
                        st.rerun()
                    if st.button("Generate analysis document", key=f"g{h['id']}",
                                 disabled=not (h["remarks"].strip() and online)):
                        with st.spinner("Researching the bench's points..."):
                            _, md = generate(store, svc.router, cid, h["id"])
                        st.session_state["doc"] = md
            with st.form("add_hearing", clear_on_submit=True):
                d = st.date_input("Add a hearing date", value=today + timedelta(days=14))
                r = st.text_area("Remarks (leave empty for a future date)")
                if st.form_submit_button("Add hearing"):
                    store.add_hearing(cid, d, r)
                    st.rerun()
            papers_now = st.text_area("Case papers", case["papers"], height=150)
            if st.button("Save case papers"):
                store.update_case(cid, papers=papers_now)
                st.rerun()
        with c2:
            st.markdown("**Analysis documents**")
            if "doc" in st.session_state:
                st.markdown(st.session_state["doc"])
                st.download_button("Download (Markdown)", st.session_state["doc"],
                                   file_name=f"analysis_{cid}.md")
            for d in store.documents(cid):
                with st.expander(f"Document {d['id']} ({d['route']})"):
                    st.markdown(d["markdown"])


# Cluster
with cluster_tab:
    st.subheader("Trusted devices")
    devices = svc.registry.devices()
    if devices:
        st.table([{"Device": d["name"], "State": "revoked" if d["revoked"] else
                   "online" if d["online"] else "offline", "Address": d["address"] or "-",
                   "Allowed from": d["allowed_cidr"] or "any"} for d in devices])
    else:
        st.caption("No devices yet. Add one on the hub: "
                   "`python -m fstlegal.cluster.hub add-device NAME --cidr 192.168.1.0/24`")
    if not svc.hub_port:
        st.info("The hub is off: set FSTLEGAL_HUB_PORT=8000 before starting the app to let "
                "trusted laptops take jobs. Jobs run on this laptop's own worker meanwhile.")
    st.subheader("Job queue")
    s = svc.queue.stats()
    st.write({"by state": s["states"], "finished by worker": s["done_by_worker"]})


# Results
with results_tab:
    st.subheader("Measured results (random FST judgments, each hidden from retrieval)")

    def summary(name: str) -> dict | None:
        p = REPORTS / name
        return json.loads(p.read_text())["summary"] if p.exists() else None

    rows = []
    for label, name in [("LLM alone (no retrieval)", "closed_book_verification.json"),
                        ("Vanilla RAG (BM25 + vectors) + LLM", "vanilla_rag_headnotes.json"),
                        ("Graph RAG (BM25 + graph) + LLM", "baseline_headnotes.json"),
                        ("Graph RAG (hybrid + graph) + LLM", "graph_rag_hybrid_headnotes.json")]:
        sm = summary(name)
        if sm:
            rows.append({"Setup": label, "Runs": sm["runs"],
                         "Gold provisions cited": round(sm["gold_provision_recall"], 3),
                         "Claims removed": f"{sm['share_of_claims_removed']:.0%}",
                         "Seconds": round(sm["mean_seconds"])})
    if rows:
        st.table(rows)
    else:
        st.caption("No result files found in docs/reports.")
    mp = REPORTS / "multipart.json"
    if mp.exists():
        st.subheader("Multi-part questions: one call against the split route")
        st.json(json.loads(mp.read_text())["summary"])
