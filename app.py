"""Request to Supply: from a customer data request to a sourcing decision.

Run:  streamlit run app.py
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import pandas as pd
import streamlit as st
from PIL import Image

from r2s import actions, brief, llm, negotiate, parser, radar, rights, triage, ui

ROOT = Path(__file__).resolve().parent
DEMO_SAMPLE = ROOT / "demo_data" / "sample_supplier_A"
DEMO_LICENSES = ROOT / "demo_data" / "licenses"
DEMO_REQUEST = (
    "We need 2,000 hours of first person (egocentric) kitchen and household video for a "
    "robotics client. Southeast Asia and Japan preferred, 1080p 30fps, documented consent, "
    "commercial license for AI training. Budget around $40 per hour, delivery in 6 weeks."
)

st.set_page_config(page_title="Request to Supply", page_icon="🟧", layout="wide",
                   initial_sidebar_state="collapsed")
st.markdown(ui.CSS, unsafe_allow_html=True)
ss = st.session_state
ss.setdefault("timings", {})

if not DEMO_SAMPLE.exists():  # first run: build the flawed demo sample
    with st.spinner("Preparing demo data (first run only)..."):
        subprocess.run([sys.executable, str(ROOT / "scripts" / "make_demo_sample.py")], check=True)

# ------------------------------------------------------------------ settings (sidebar)
live_ok = llm.live_available()
with st.sidebar:
    st.markdown("### Settings")
    mode = st.radio("Mode", ["Live (Claude + web search)", "Demo (offline)"],
                    index=0 if live_ok else 1, disabled=not live_ok,
                    help="Live mode needs ANTHROPIC_API_KEY set before starting the app.")
    use_live = live_ok and mode.startswith("Live")
    if not live_ok:
        st.caption("No API key found, so the app runs on labelled demo data.")
    with st.expander("Sample quality bar"):
        min_w = st.number_input("Min width (px)", 320, 7680, 1280, 160)
        min_h = st.number_input("Min height (px)", 240, 4320, 720, 90)
        blur_t = st.slider("Blur threshold", 10, 300, 60, help="Lower sharpness scores are flagged")
        min_fps = st.slider("Min video fps", 5, 60, 24)
    with st.expander("Manual baseline (minutes)"):
        st.caption("How long each step takes by hand today. Drives the time saved figure.")
        tm = brief.TimeModel(
            research_min=st.number_input("Research one supplier", 1, 120, 20),
            outreach_min=st.number_input("Write one outreach email", 1, 60, 10),
            sample_review_min=st.number_input("Review one sample", 1, 240, 45),
            license_read_min=st.number_input("Read one license", 1, 120, 25),
            writeup_min=st.number_input("Write the recommendation", 1, 120, 20),
        )

cfg = triage.TriageConfig(min_w, min_h, blur_t, min_fps=min_fps)


def run_triage(folder: Path) -> None:
    t0 = time.time()
    ss.triage = triage.run(folder, cfg)
    ss.sample_dir = str(folder)
    ss.timings["triage"] = time.time() - t0
    terms = next((p for p in Path(folder).iterdir() if p.name.lower() in triage.LICENSE_NAMES), None)
    if terms:
        ss.license_text = terms.read_text(errors="replace")
        t1 = time.time()
        ss.rights = rights.check(ss.license_text, use_live=use_live)
        ss.timings["rights"] = time.time() - t1


def run_demo() -> None:
    t0 = time.time()
    ss.request = DEMO_REQUEST
    ss.spec = parser.parse(DEMO_REQUEST, use_live=use_live)
    ss.timings["parse"] = time.time() - t0
    t1 = time.time()
    ss.suppliers, ss.radar_mode = radar.find_suppliers(ss.spec, use_live=use_live)
    ss.timings["radar"] = time.time() - t1
    ss.sample_sel = ss.suppliers[0].name
    run_triage(DEMO_SAMPLE)


# ------------------------------------------------------------------ header
st.markdown(ui.header(use_live), unsafe_allow_html=True)
has_results = "suppliers" in ss

if not has_results:
    st.markdown(ui.hero(), unsafe_allow_html=True)
    c1, c2, _ = st.columns([1.3, 1.6, 4])
    if c1.button("▶  Run the demo", type="primary"):
        with st.spinner("Ranking suppliers, checking 31 sample files, reading the license..."):
            run_demo()
        st.rerun()
    c2.caption("Or open the **Request** tab below and paste your own customer request.")
else:
    sample_supplier = ss.get("sample_sel", ss.suppliers[0].name)
    md, m = brief.build_markdown(ss.spec, ss.suppliers, ss.get("triage"), ss.get("rights"), tm,
                                 sum(ss.timings.values()), sample_supplier=sample_supplier)
    d = actions.decide(m["recommendation"])
    excluded = m["coverage"].get("excluded")
    qualified_live = [x for x in ss.suppliers if x.qualified and x.name != excluded]
    rec_next = qualified_live[0].name if qualified_live else None
    st.markdown(ui.banner(d.level, d.label, d.headline, d.detail), unsafe_allow_html=True)

    cov = m["coverage"]
    spec = ss.spec
    budget = spec.budget_per_unit * spec.volume if spec.budget_per_unit and spec.volume else None
    if cov["est_cost"]:
        cost_v = f"${cov['est_cost'] / 1000:,.0f}K"
        cost_sub = f"budget ${budget / 1000:,.0f}K" if budget else "no budget stated"
        cost_tone = "green" if budget and cov["est_cost"] <= budget else "red" if budget else ""
    else:
        cost_v, cost_sub, cost_tone = "n/a", "quotes needed", ""
    tr, rr = ss.get("triage"), ss.get("rights")
    st.markdown(ui.kpis([
        ("Qualified coverage", f"{cov['coverage_pct']:.0f}%",
         f"{cov['claimed_total']:,.0f} of {spec.volume:,.0f} {spec.unit}"
         + (" · excl. NO GO" if excluded else ""),
         "green" if cov["coverage_pct"] >= 100 else "amber"),
        ("Est. cost", cost_v, cost_sub, cost_tone),
        ("Sample check", tr.decision if tr else "not run",
         f"{tr.overall:.0f}/100 · {len(tr.files)} files" if tr else "upload a sample",
         ui.VERDICT_TONE[tr.decision] if tr else ""),
        ("License check", rr.verdict if rr else "not run",
         f"{sum(f.level == 'red' for f in rr.flags)} blocking clause(s)" if rr else "add terms",
         ui.VERDICT_TONE.get(rr.verdict, "") if rr else ""),
        ("Time saved", f"{m['saved_pct']:.0f}%", f"{m['manual_min']:.0f} → {m['tool_min']:.0f} min", "green"),
    ]), unsafe_allow_html=True)

    st.markdown(ui.steps([True, True, tr is not None, rr is not None, True],
                         ["Request read", "Suppliers ranked", "Sample checked",
                          "License checked", "Decision ready"]), unsafe_allow_html=True)
    rc1, rc2, _ = st.columns([1, 1, 5])
    if rc1.button("↻ Run demo again"):
        run_demo()
        st.rerun()
    if rc2.button("Start over"):
        for k in ["spec", "suppliers", "triage", "rights", "license_text", "request", "sample_sel"]:
            ss.pop(k, None)
        ss.timings = {}
        st.rerun()

tabs = st.tabs(["Overview", "Request", "Suppliers", "Sample Check", "License Check",
                "Negotiation Prep"])

# ------------------------------------------------------------------ overview
with tabs[0]:
    if not has_results:
        st.info("Run the demo above to see the decision overview.")
    else:
        items = actions.attention_items(ss.spec, ss.suppliers, ss.get("triage"), ss.get("rights"),
                                        sample_supplier, excluded)
        blockers = [i for i in items if i.level == "blocker"]
        rest = [i for i in items if i.level != "blocker"]
        st.markdown(f'<div class="section">Needs your attention · {len(items)} items</div>',
                    unsafe_allow_html=True)
        if blockers:
            st.markdown("".join(ui.attention_card(i.level, i.title, i.detail, i.owner)
                                for i in blockers), unsafe_allow_html=True)
        else:
            st.success("No blockers. Only routine checks remain.")
        if rest:
            cols = st.columns(3)
            for col, owner, hint in zip(cols, ["Legal", "Supplier", "You"],
                                        ["Send with quoted clauses", "Include in the next email",
                                         "Your next moves"]):
                group = [i for i in rest if i.owner == owner]
                with col.container(border=True):
                    st.markdown(f'<div class="group"><h4>{owner} · {len(group)}</h4>'
                                f'<div class="muted">{hint}</div></div>', unsafe_allow_html=True)
                    if group:
                        st.markdown("".join(ui.mini_item(i.level, i.title, i.detail) for i in group[:4]),
                                    unsafe_allow_html=True)
                        if len(group) > 4:
                            with st.expander(f"Show {len(group) - 4} more"):
                                st.markdown("".join(ui.mini_item(i.level, i.title, i.detail)
                                                    for i in group[4:]), unsafe_allow_html=True)
                    else:
                        st.caption("Nothing open")

        st.markdown('<div class="section">Top suppliers · what to do next</div>', unsafe_allow_html=True)
        top = [s for s in ss.suppliers if s.qualified][:3]
        cols = st.columns(len(top))
        for col, s in zip(cols, top):
            status = "nogo" if s.name == excluded else "rec" if s.name == rec_next else "ok"
            sub = f"{s.kind.title()} · {', '.join(s.regions)}"
            if s.name == sample_supplier:
                sub += " · sample checked"
            col.markdown(ui.supplier_card(s.name, sub, s.score, f"{s.claimed_volume:,.0f}",
                                          f"${s.unit_price:,.0f}" if s.unit_price else "ask", status),
                         unsafe_allow_html=True)

        if rec_next:
            nxt = next(x for x in ss.suppliers if x.name == rec_next)
            if nxt.unit_price and spec.budget_per_unit and nxt.unit_price > spec.budget_per_unit:
                st.warning(f"**Next move:** {rec_next} quotes ${nxt.unit_price:,.0f}/{spec.unit.rstrip('s')}, "
                           f"above the customer's ${spec.budget_per_unit:,.0f} budget. "
                           "Open **Negotiation Prep** for your numbers and leverage.")
            else:
                st.info(f"**Next move:** contact {rec_next}. Open **Negotiation Prep** for your numbers and leverage.")

        st.markdown('<div class="section">Share the decision</div>', unsafe_allow_html=True)
        html_brief = actions.build_html(ss.spec, ss.suppliers, ss.get("triage"), ss.get("rights"),
                                        tm, sum(ss.timings.values()), sample_supplier)
        d1, d2, _ = st.columns([1.4, 1.4, 4])
        d1.download_button("⬇ Decision brief (printable)", html_brief, "supply_brief.html",
                           mime="text/html", type="primary")
        d2.download_button("⬇ Brief as Markdown", md, "supply_brief.md")
        st.caption("Open the printable brief in a browser and use Print → Save as PDF to attach it to an email.")

# ------------------------------------------------------------------ request
with tabs[1]:
    st.markdown('<div class="section">Customer request</div>', unsafe_allow_html=True)
    request = st.text_area("Paste what the customer asked for", value=ss.get("request", DEMO_REQUEST),
                           height=110, label_visibility="collapsed")
    if st.button("Analyze request", type="primary"):
        t0 = time.time()
        ss.request = request
        ss.spec = parser.parse(request, use_live=use_live)
        ss.timings["parse"] = time.time() - t0
        with st.spinner("Finding and ranking suppliers..."):
            t1 = time.time()
            ss.suppliers, ss.radar_mode = radar.find_suppliers(ss.spec, use_live=use_live)
            ss.timings["radar"] = time.time() - t1
        ss.sample_sel = ss.suppliers[0].name
        for k in ["triage", "rights", "license_text"]:
            ss.pop(k, None)
        st.rerun()
    if "spec" in ss:
        sp = ss.spec
        st.markdown(ui.spec_grid([
            ("Modality", sp.modality), ("Volume", f"{sp.volume:,.0f} {sp.unit}"),
            ("Budget / unit", f"${sp.budget_per_unit:,.0f}" if sp.budget_per_unit else "not stated"),
            ("Deadline", f"{sp.deadline_weeks:.0f} weeks" if sp.deadline_weeks else "not stated"),
            ("Domain", sp.domain), ("Regions", ", ".join(sp.regions) or "any"),
            ("License needs", ", ".join(sp.license_needs) or "not stated"),
            ("Quality", ", ".join(sp.quality_needs) or "not stated"),
        ]), unsafe_allow_html=True)
        with st.expander("Search angles used to find suppliers"):
            for a in sp.search_angles:
                st.write(f"🔎 {a}")
        st.caption(f"Parsed by: {sp.source}")

# ------------------------------------------------------------------ suppliers
with tabs[2]:
    if not has_results:
        st.info("Run the demo or analyze a request first.")
    else:
        sups = ss.suppliers
        qual = [s for s in sups if s.qualified]
        excl = [s for s in sups if not s.qualified]
        st.markdown(f'<div class="section">{len(qual)} qualified suppliers · ranked</div>',
                    unsafe_allow_html=True)
        st.caption(f"Score = 40% fit + 25% scale + 20% license + 15% reachability · source: {ss.radar_mode}")
        df = pd.DataFrame([{
            "#": i, "Supplier": s.name, "Score": s.score, "Type": s.kind,
            f"Volume ({ss.spec.unit})": int(s.claimed_volume), "License": s.license_signal,
            "Price / unit": f"${s.unit_price:,.2f}" if s.unit_price else "ask",
            "Contact": s.contact_channel,
            "Status": ("⛔ NO GO (license)" if s.name == excluded
                       else "★ Recommended next" if s.name == rec_next else "✓ Qualified"),
        } for i, s in enumerate(qual, 1)])
        st.dataframe(df, width="stretch", hide_index=True, column_config={
            "Score": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.0f")})
        if excl:
            with st.expander(f"Excluded · {len(excl)} (kept visible so nothing is dropped silently)"):
                for s in excl:
                    st.markdown(f"⛔ **{s.name}**: {s.disqualify_reason}. "
                                f"<span class='muted'>{s.evidence}</span>", unsafe_allow_html=True)

        st.markdown('<div class="section">Supplier detail and outreach</div>', unsafe_allow_html=True)
        pick = st.selectbox("Supplier", [s.name for s in qual], label_visibility="collapsed")
        s = next(x for x in qual if x.name == pick)
        left, right = st.columns([1, 1.3])
        with left.container(border=True):
            st.markdown(f"**{s.name}**  \n<span class='muted'>{s.evidence}</span>",
                        unsafe_allow_html=True)
            for k, label in [("fit", "Fit to spec"), ("scale", "Scale vs request"),
                             ("license", "License"), ("contact", "Reachability")]:
                st.progress(s.breakdown.get(k, 0), text=f"{label}: {s.breakdown.get(k, 0):.0%}")
            st.caption(f"Contact: {s.contact or s.contact_channel} · {s.url}")
        with right.container(border=True):
            st.markdown("**Drafted first email** <span class='muted'>· review before sending</span>",
                        unsafe_allow_html=True)
            st.text_area("Draft", s.outreach, height=300, label_visibility="collapsed")

# ------------------------------------------------------------------ sample check
with tabs[3]:
    with st.container(border=True):
        c1, c2, c3 = st.columns([2, 1.6, 1])
        if has_results:
            names = [s.name for s in ss.suppliers]
            if ss.get("sample_sel") not in names:
                ss.sample_sel = names[0]
            c1.selectbox("Sample came from", names, key="sample_sel")
        src = c2.radio("Sample", ["Demo sample", "Upload .zip"], horizontal=True)
        folder = None
        if src == "Demo sample":
            folder = DEMO_SAMPLE
        else:
            up = st.file_uploader("Zip of the supplier's sample folder", type=["zip"])
            if up:
                tmp = Path(tempfile.mkdtemp(prefix="sample_"))
                with zipfile.ZipFile(up) as z:
                    for member in z.namelist():  # guard against path traversal
                        target = (tmp / member).resolve()
                        if str(target).startswith(str(tmp.resolve())):
                            z.extract(member, tmp)
                inner = [p for p in tmp.iterdir() if p.is_dir() and not p.name.startswith("__")]
                folder = inner[0] if len(inner) == 1 and not any(tmp.glob("*.*")) else tmp
        c3.write("")
        if folder and c3.button("Check sample", type="primary"):
            with st.spinner("Checking every file..."):
                run_triage(folder)
            st.rerun()

    r = ss.get("triage")
    if r:
        tone = ui.VERDICT_TONE[r.decision]
        st.markdown(f"<h3>{ui.pill(r.decision, tone)} &nbsp;{r.overall:.0f}/100 "
                    f"<span class='muted'>· {len(r.files)} files checked in {r.seconds}s</span></h3>",
                    unsafe_allow_html=True)
        st.markdown(ui.check_bars(r.scores), unsafe_allow_html=True)

        items = [i for i in actions.attention_items(None, None, r, None) if i.source == "Sample"]
        st.markdown(f'<div class="section">Findings · {len(items)}</div>', unsafe_allow_html=True)
        st.markdown(ui.grid2([ui.attention_card(i.level, i.title, i.detail, i.owner) for i in items]),
                    unsafe_allow_html=True)
        if not triage.FACE_CHECK_AVAILABLE:
            st.caption("Face check unavailable in this OpenCV build (install opencv 4.x).")

        groups = r.exact_dupes + r.near_dupes
        if groups:
            st.markdown('<div class="section">Proof: duplicates found</div>', unsafe_allow_html=True)
            sample_dir = Path(ss.sample_dir)
            cols = st.columns(min(len(groups), 3))
            for col, g in zip(cols, groups[:3]):
                with col.container(border=True):
                    kind = "Exact copy" if g in r.exact_dupes else "Near copy (edited)"
                    st.markdown(ui.pill(kind, "amber"), unsafe_allow_html=True)
                    ic = st.columns(2)
                    for c, name in zip(ic, g[:2]):
                        p = next(sample_dir.rglob(name), None)
                        if p and p.suffix.lower() in triage.IMAGE_EXT:
                            c.image(Image.open(p), caption=name, width="stretch")

        problem = [f for f in r.files if f.issues]
        st.markdown(f'<div class="section">Files with problems · {len(problem)} of {len(r.files)}</div>',
                    unsafe_allow_html=True)

        def table(files):
            return pd.DataFrame([{
                "File": f.name, "Type": f.kind, "Resolution": f"{f.width}x{f.height}",
                "Sharpness": f"{f.blur:.0f}" if f.blur is not None else "",
                "GPS": "yes" if f.gps else "", "Faces": str(f.faces) if f.faces else "",
                "FPS": f"{f.fps:g}" if f.fps else "", "Issues": "; ".join(f.issues) or "✓ clean",
            } for f in files])

        st.dataframe(table(problem), width="stretch", hide_index=True)
        with st.expander(f"Show all {len(r.files)} files"):
            st.dataframe(table(r.files), width="stretch", hide_index=True)

# ------------------------------------------------------------------ license check
with tabs[4]:
    with st.container(border=True):
        choice = st.radio("Terms to check", ["From the sample folder", "Demo: clean commercial",
                                             "Demo: risky research", "Paste my own"], horizontal=True)
        if choice == "From the sample folder":
            text = ss.get("license_text", "")
            if not text:
                st.caption("No terms file found yet. Check a sample that includes terms.txt.")
        elif choice == "Demo: clean commercial":
            text = (DEMO_LICENSES / "clean_commercial.txt").read_text()
        elif choice == "Demo: risky research":
            text = (DEMO_LICENSES / "risky_research.txt").read_text()
        else:
            text = st.text_area("Paste supplier terms", height=180)
        b1, b2 = st.columns([1, 5])
        if b1.button("Check license", type="primary") and text:
            t0 = time.time()
            ss.license_text = text
            ss.rights = rights.check(text, use_live=use_live)
            ss.timings["rights"] = time.time() - t0
            st.rerun()
        if text:
            with b2.expander("Read the full terms"):
                st.text(text)

    rr = ss.get("rights")
    if rr:
        tone = ui.VERDICT_TONE.get(rr.verdict, "gray")
        st.markdown(f"<h3>{ui.pill(rr.verdict, tone)} &nbsp;{rr.summary}</h3>", unsafe_allow_html=True)
        order = {"red": 0, "missing": 1, "yellow": 2, "green": 3}
        st.markdown("".join(ui.clause(f.level, f.topic, f.note, f.quote)
                            for f in sorted(rr.flags, key=lambda f: order.get(f.level, 9))),
                    unsafe_allow_html=True)
        st.caption(f"Checked by: {rr.source}. A first pass to speed up Legal review, not legal advice.")

# ------------------------------------------------------------------ negotiation prep
with tabs[5]:
    if not has_results:
        st.info("Run the demo or analyze a request first.")
    else:
        st.markdown('<div class="section">Negotiation prep · you negotiate, this gives you the numbers</div>',
                    unsafe_allow_html=True)
        with st.container(border=True):
            q_names = [x.name for x in ss.suppliers if x.qualified]
            default = q_names.index(rec_next) if rec_next in q_names else 0
            n1, n2, n3 = st.columns([2.2, 1, 1])
            neg_name = n1.selectbox("Supplier to negotiate with", q_names, index=default)
            tgt_m = n2.slider("Target margin", 10, 50, 30, 5, format="%d%%",
                              help="Margin you want to keep. Sets the target price.") / 100
            min_m = n3.slider("Minimum margin", 0, 40, 15, 5, format="%d%%",
                              help="Lowest margin you accept. Sets the walk away price.") / 100
        prep = negotiate.prepare(ss.spec, ss.suppliers, neg_name, ss.get("triage"), ss.get("rights"),
                                 sample_supplier, excluded, target_margin=tgt_m,
                                 min_margin=min(min_m, tgt_m))
        st.markdown(ui.status_bar(prep.status, prep.status_text), unsafe_allow_html=True)
        st.markdown(ui.price_cards(prep.unit, prep.quote, prep.opening, prep.target, prep.walk_away),
                    unsafe_allow_html=True)
        st.markdown(ui.price_ladder(prep.quote, prep.opening, prep.target, prep.walk_away),
                    unsafe_allow_html=True)
        if prep.savings_at_stake:
            st.markdown(f"**${prep.savings_at_stake:,.0f} at stake:** moving from ${prep.quote:,.0f} to "
                        f"${prep.target:,.0f} per {prep.unit} on {prep.volume_from_supplier:,.0f} {ss.spec.unit}.")
        st.caption(prep.basis)

        lc, rc = st.columns([1.35, 1])
        with lc:
            st.markdown('<div class="section">Leverage</div>', unsafe_allow_html=True)
            st.markdown("".join(ui.lever(l.kind, l.title, l.detail) for l in prep.leverage),
                        unsafe_allow_html=True)
        with rc:
            st.markdown('<div class="section">Must have terms</div>', unsafe_allow_html=True)
            with st.container(border=True):
                st.markdown(ui.terms_list(prep.terms), unsafe_allow_html=True)

        st.markdown('<div class="section">Draft email to the supplier</div>', unsafe_allow_html=True)
        st.text_area("Negotiation email", prep.email, height=330, label_visibility="collapsed",
                     key=f"neg_email_{neg_name}_{tgt_m}_{min_m}")
        st.caption("Review and edit before sending. Nothing is sent from this app; the negotiation is yours.")
