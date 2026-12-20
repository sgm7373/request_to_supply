"""Turns every module's output into (1) one decision and (2) a short, prioritized
list of things a person must check by hand, each with an owner."""
from __future__ import annotations

import html
from dataclasses import dataclass
from datetime import date

from . import brief
from .parser import DataSpec
from .radar import Supplier
from .rights import RightsReport
from .triage import TriageReport

LEVEL_ORDER = {"blocker": 0, "review": 1, "info": 2}


@dataclass
class Item:
    level: str      # blocker | review | info
    title: str
    detail: str
    owner: str      # Legal | Supplier | You
    source: str     # License | Sample | Suppliers


@dataclass
class Decision:
    level: str      # go | conditional | nogo | pending
    label: str      # GO | CONDITIONAL GO | NO GO
    headline: str
    detail: str


def decide(rec: str | None) -> Decision:
    if not rec:
        return Decision("pending", "PENDING", "Run the pipeline to get a decision", "")
    head, _, rest = rec.partition(":")
    head = head.strip()
    rest = rest.strip()
    if head.startswith("NO GO"):
        supplier = head.replace("NO GO on", "").strip()
        return Decision("nogo", "NO GO", f"Do not proceed with {supplier}", rest)
    if head.startswith("CONDITIONAL"):
        return Decision("conditional", "CONDITIONAL GO", "Proceed once the open items are cleared", rest)
    return Decision("go", "GO", "Proceed to pricing and contracts", rest)


# keyword in a triage reason -> (title, owner, action)
_TRIAGE_MAP = [
    ("unreadable", "Corrupt files in sample", "Supplier", "Ask the supplier to resend these files."),
    ("duplicate", "Duplicate files in sample", "Supplier",
     "Duplicates inflate volume. Ask for a deduplicated delivery and price on unique items only."),
    ("faces or gps", "Privacy exposure (faces or GPS)", "Supplier",
     "Confirm consent for people shown, or ask the supplier to strip GPS and blur faces."),
    ("consent_id", "No consent trail per file", "Supplier",
     "Ask for a consent ID per file before any purchase."),
    ("no manifest", "No manifest", "Supplier", "Provenance cannot be verified without a manifest."),
    ("manifest missing", "Manifest incomplete", "Supplier", "Ask the supplier to add the missing fields."),
    ("blank fields", "Manifest rows incomplete", "Supplier", "Ask the supplier to complete these rows."),
    ("not listed", "Files missing from manifest", "Supplier", "Ask the supplier to list every file."),
    ("blurry", "Blurry items", "Supplier", "Exclude or replace these before pricing."),
    ("resolution", "Below required resolution", "Supplier", "Exclude or replace these before pricing."),
    ("fps or duration", "Video spec violations", "Supplier", "Clips do not meet the fps or length spec."),
    ("no license", "No terms file in sample", "Supplier", "Request the license terms in writing."),
]


def attention_items(spec: DataSpec | None, suppliers: list[Supplier] | None,
                    triage: TriageReport | None, rights: RightsReport | None,
                    sample_supplier: str = "the supplier", excluded: str | None = None) -> list[Item]:
    items: list[Item] = []

    if rights:
        for f in rights.flags:
            quote = f' "{f.quote}"' if f.quote else ""
            if f.level == "red":
                items.append(Item("blocker", f"License: {f.topic}", f"{f.note}{quote}", "Legal", "License"))
            elif f.level == "missing":
                items.append(Item("review", f"License silent on {f.topic.lower()}",
                                  f"{f.note}", "Supplier", "License"))
            elif f.level == "yellow":
                items.append(Item("review", f"License: {f.topic}", f"{f.note}{quote}", "Legal", "License"))

    if triage:
        for reason in triage.reasons:
            low = reason.lower()
            is_blocker = low.startswith("blocker")
            text = reason.split(":", 1)[1].strip() if is_blocker else reason
            for key, title, owner, action in _TRIAGE_MAP:
                if key in low:
                    items.append(Item("blocker" if is_blocker else "review", title,
                                      f"{text[0].upper() + text[1:]}. {action}", owner, "Sample"))
                    break
            else:
                items.append(Item("blocker" if is_blocker else "review", text, "", "Supplier", "Sample"))

    if spec and suppliers:
        cov = brief.coverage(spec, suppliers[:5], exclude=excluded)
        if cov["coverage_pct"] < 100:
            items.append(Item("review", "Volume gap",
                              f"Qualified suppliers cover {cov['coverage_pct']:.0f}%. "
                              f"Keep sourcing {cov['gap']:,.0f} {spec.unit}.", "You", "Suppliers"))
        if spec.budget_per_unit and cov["est_cost"]:
            budget = spec.budget_per_unit * spec.volume
            if cov["est_cost"] > budget:
                items.append(Item("review", "Over budget",
                                  f"Estimated ${cov['est_cost']:,.0f} vs budget ${budget:,.0f}. Negotiate.",
                                  "You", "Suppliers"))
        unpriced = [s.name for s in suppliers[:5] if s.qualified and not s.unit_price and s.name != excluded]
        if unpriced:
            items.append(Item("info", "Quotes needed",
                              f"No public price for {', '.join(unpriced)}. Ask in the first email.",
                              "You", "Suppliers"))

    items.sort(key=lambda i: LEVEL_ORDER[i.level])
    return items


# ------------------------------------------------------------------ printable brief
_CSS = """
body{font-family:Inter,-apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:#1d2433;
max-width:860px;margin:32px auto;padding:0 24px;line-height:1.5;font-size:14px}
h1{font-size:24px;margin:0}h2{font-size:15px;margin:28px 0 10px;color:#1d2433;
border-bottom:2px solid #FF6B1A;padding-bottom:4px;text-transform:uppercase;letter-spacing:.04em}
.sub{color:#6b7280;margin-bottom:20px}.banner{border-radius:10px;padding:16px 20px;margin:16px 0;
border-left:6px solid}.nogo{background:#FEF3F2;border-color:#D92D20}.conditional{background:#FFFAEB;
border-color:#DC6803}.go{background:#ECFDF3;border-color:#039855}.banner b{font-size:18px}
.kpis{display:grid;grid-template-columns:repeat(5,1fr);gap:10px}.kpi{border:1px solid #eee;
border-radius:8px;padding:10px}.kpi .l{font-size:11px;color:#6b7280;text-transform:uppercase}
.kpi .v{font-size:18px;font-weight:700}table{border-collapse:collapse;width:100%}
td,th{border-bottom:1px solid #eee;padding:6px 8px;text-align:left;font-size:13px}
th{background:#FFF4EC}.item{padding:8px 12px;border-left:4px solid;margin:6px 0;border-radius:4px}
.blocker{border-color:#D92D20;background:#FEF3F2}.review{border-color:#DC6803;background:#FFFAEB}
.info{border-color:#98A2B3;background:#F8F9FB}.owner{float:right;font-size:11px;color:#6b7280}
.foot{color:#98A2B3;font-size:11px;margin-top:32px}@media print{body{margin:0}}
"""


def build_html(spec: DataSpec, suppliers: list[Supplier], triage: TriageReport | None,
               rights: RightsReport | None, tm: brief.TimeModel, tool_seconds: float,
               sample_supplier: str) -> str:
    e = html.escape
    _, m = brief.build_markdown(spec, suppliers, triage, rights, tm, tool_seconds,
                                sample_supplier=sample_supplier)
    d = decide(m["recommendation"])
    cov = m["coverage"]
    items = attention_items(spec, suppliers, triage, rights, sample_supplier, cov.get("excluded"))
    budget = spec.budget_per_unit * spec.volume if spec.budget_per_unit and spec.volume else None
    cost = f"${cov['est_cost']:,.0f}" if cov["est_cost"] else "quotes needed"
    kpis = [
        ("Qualified coverage", f"{cov['coverage_pct']:.0f}%"),
        ("Est. cost", cost + (f" / ${budget:,.0f}" if budget else "")),
        ("Sample", f"{triage.decision}" if triage else "not run"),
        ("License", rights.verdict if rights else "not run"),
        ("Time saved", f"{m['saved_pct']:.0f}%"),
    ]
    rows = "".join(
        f"<tr><td>{i}</td><td>{e(s.name)}</td><td>{s.score:.0f}</td><td>{s.claimed_volume:,.0f}</td>"
        f"<td>{e(s.license_signal)}</td><td>{'$%.2f' % s.unit_price if s.unit_price else 'ask'}</td></tr>"
        for i, s in enumerate([s for s in suppliers if s.qualified and s.name != cov.get("excluded")][:5], 1))
    item_html = "".join(
        f'<div class="item {i.level}"><span class="owner">{e(i.owner)}</span>'
        f"<b>{e(i.title)}</b><br>{e(i.detail)}</div>" for i in items) or "<p>Nothing open.</p>"
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Supply Brief</title>
<style>{_CSS}</style></head><body>
<h1>Supply Brief: {e(spec.domain)} {e(spec.modality)}</h1>
<div class="sub">{date.today().isoformat()} · Request to Supply · {spec.volume:,.0f} {e(spec.unit)}
 · {e(', '.join(spec.regions) or 'any region')}</div>
<div class="banner {d.level}"><b>{d.label}</b> · {e(d.headline)}<br>{e(d.detail)}</div>
<div class="kpis">{''.join(f'<div class="kpi"><div class="l">{l}</div><div class="v">{e(v)}</div></div>' for l, v in kpis)}</div>
<h2>Needs attention ({len(items)})</h2>{item_html}
<h2>Qualified shortlist</h2><table><tr><th>#</th><th>Supplier</th><th>Score</th>
<th>Volume ({e(spec.unit)})</th><th>License</th><th>Price / unit</th></tr>{rows}</table>
<h2>Request</h2><p>{e(spec.raw_request)}</p>
<h2>Time</h2><p>Manual {m['manual_min']:.0f} min · With tool {m['tool_min']:.0f} min
 (includes human review) · Saved {m['saved_pct']:.0f}%</p>
<div class="foot">License findings are a first pass to speed up Legal review, not legal advice.
Demo suppliers are labelled examples.</div></body></html>"""
