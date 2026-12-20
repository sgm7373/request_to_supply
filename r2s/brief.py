"""Supply Brief: one page decision document combining every module."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .parser import DataSpec
from .radar import Supplier
from .rights import RightsReport
from .triage import TriageReport


@dataclass
class TimeModel:
    """Minutes a person spends per supplier doing it by hand. Editable in the UI."""
    research_min: float = 20     # find, read site, judge fit
    outreach_min: float = 10     # write a personalized first email
    sample_review_min: float = 45  # open files, check quality, dupes, metadata
    license_read_min: float = 25  # read terms, summarize for Legal
    writeup_min: float = 20      # consolidate into a recommendation
    # human time still needed WITH the tool
    review_per_supplier_min: float = 2   # sanity check each ranked supplier
    review_flags_min: float = 10         # look at triage and license flags
    edit_outreach_min: float = 5         # tweak the drafted emails


def manual_minutes(tm: TimeModel, n_suppliers: int, n_samples: int = 1) -> float:
    return (n_suppliers * (tm.research_min + tm.outreach_min)
            + n_samples * (tm.sample_review_min + tm.license_read_min)
            + tm.writeup_min)


def tool_minutes(tm: TimeModel, n_suppliers: int, run_seconds: float) -> float:
    return (run_seconds / 60 + n_suppliers * tm.review_per_supplier_min
            + tm.review_flags_min + tm.edit_outreach_min)


def coverage(spec: DataSpec, shortlist: list[Supplier], exclude: str | None = None) -> dict:
    """Coverage counts only qualified suppliers (usable license, real fit), minus any
    supplier already ruled out (NO GO)."""
    shortlist = [s for s in shortlist if s.qualified and s.name != exclude]
    total = sum(s.claimed_volume or 0 for s in shortlist)
    pct = (total / spec.volume * 100) if spec.volume else 0
    priced = [s.unit_price for s in shortlist if s.unit_price]
    return {
        "claimed_total": total,
        "coverage_pct": round(min(pct, 999), 1),
        "gap": max(0.0, spec.volume - total),
        "median_unit_price": sorted(priced)[len(priced) // 2] if priced else None,
        "est_cost": (sorted(priced)[len(priced) // 2] * spec.volume) if priced and spec.volume else None,
        "excluded": exclude,
    }


def recommendation(cov: dict, triage: TriageReport | None, rights: RightsReport | None,
                   sample_supplier: str = "the sampled supplier") -> str:
    blockers = []
    if triage and triage.decision == "REJECT":
        blockers.append("sample failed quality triage")
    if rights and rights.verdict == "RED":
        blockers.append("license has blocking terms")
    if blockers:
        return (f"NO GO on {sample_supplier}: " + "; ".join(blockers)
                + ". Move to the next ranked qualified supplier.")
    caveats = []
    if triage and triage.decision == "REVIEW":
        caveats.append(f"{sample_supplier} to fix sample issues")
    if rights and rights.verdict == "YELLOW":
        caveats.append("Legal to confirm open license terms")
    if cov["coverage_pct"] < 100:
        caveats.append(f"qualified suppliers cover only {cov['coverage_pct']:.0f}%, keep sourcing the gap")
    head = "CONDITIONAL GO" if caveats else "GO"
    return head + (f": {'; '.join(caveats)}." if caveats else ": proceed to pricing and contracts.")


def build_markdown(spec: DataSpec, suppliers: list[Supplier], triage: TriageReport | None,
                   rights: RightsReport | None, tm: TimeModel, tool_seconds: float,
                   top_n: int = 5, sample_supplier: str = "the sampled supplier") -> tuple[str, dict]:
    shortlist = suppliers[:top_n]
    cov = coverage(spec, shortlist)
    manual = manual_minutes(tm, len(suppliers))
    tool_min = tool_minutes(tm, len(suppliers), tool_seconds)
    saved_pct = 100 * (1 - tool_min / manual) if manual else 0
    rec = recommendation(cov, triage, rights, sample_supplier)
    if rec.startswith("NO GO"):  # a ruled out supplier no longer counts toward supply
        cov = coverage(spec, shortlist, exclude=sample_supplier)

    unit = spec.unit or "units"
    lines = [
        f"# Supply Brief: {spec.domain} {spec.modality}",
        f"_Generated {date.today().isoformat()} by Request to Supply_",
        "",
        f"## Recommendation\n**{rec}**",
        "",
        "## The request",
        f"> {spec.raw_request}",
        "",
        f"| Field | Value |\n|---|---|\n| Modality | {spec.modality} |\n| Domain | {spec.domain} |"
        f"\n| Volume | {spec.volume:,.0f} {unit} |\n| Regions | {', '.join(spec.regions) or 'any'} |"
        f"\n| License needs | {', '.join(spec.license_needs) or 'not stated'} |"
        f"\n| Deadline | {str(spec.deadline_weeks) + ' weeks' if spec.deadline_weeks else 'not stated'} |",
        "",
        f"## Shortlist (top {len(shortlist)} of {len(suppliers)} found)",
        "| Rank | Supplier | Score | Volume | License | Price per unit | Status |",
        "|---|---|---|---|---|---|---|",
    ]
    for i, s in enumerate(shortlist, 1):
        price = f"${s.unit_price:,.2f}" if s.unit_price else "ask"
        status = "qualified" if s.qualified else f"excluded: {s.disqualify_reason}"
        lines.append(f"| {i} | [{s.name}]({s.url}) | {s.score} | {s.claimed_volume:,.0f} | "
                     f"{s.license_signal} | {price} | {status} |")
    est = f"${cov['est_cost']:,.0f}" if cov["est_cost"] else "needs quotes"
    lines += [
        "",
        "## Coverage and cost",
        f"- Qualified suppliers in the shortlist claim **{cov['claimed_total']:,.0f} {unit}**, or "
        f"**{cov['coverage_pct']:.0f}%** of the request"
        + (f" (excluding {cov['excluded']}, ruled out)" if cov.get("excluded") else ""),
        f"- Gap to source: **{cov['gap']:,.0f} {unit}**",
        f"- Estimated cost at median quoted price: **{est}**",
    ]
    if spec.budget_per_unit and spec.volume:
        budget = spec.budget_per_unit * spec.volume
        verdict = ("within budget" if cov["est_cost"] and cov["est_cost"] <= budget
                   else "over budget or unpriced, negotiate")
        lines.append(f"- Customer budget: **${budget:,.0f}** ({verdict})")
    lines.append("")
    if triage:
        lines += [
            f"## Sample triage ({sample_supplier}): {triage.decision} ({triage.overall}/100)",
            f"{len(triage.files)} files checked in {triage.seconds}s.",
            "",
            "| Check | Score |\n|---|---|",
            *[f"| {k.replace('_', ' ')} | {v:.0%} |" for k, v in triage.scores.items()],
            "",
            *[f"- {r}" for r in triage.reasons],
            "",
        ]
    if rights:
        lines += [f"## License triage ({sample_supplier}): {rights.verdict}", rights.summary, ""]
        for f in rights.flags:
            q = f' "{f.quote}"' if f.quote else ""
            lines.append(f"- **{f.topic}** [{f.level.upper()}] {f.note}{q}")
        lines.append("\n_License triage is a first pass to speed up Legal review, not legal advice._")
        lines.append("")
    lines += [
        "## Time saved",
        f"- Manual estimate: **{manual:.0f} min** ({len(suppliers)} suppliers researched and "
        "contacted, 1 sample reviewed, 1 license read, 1 writeup)",
        f"- With this tool: **{tool_min:.0f} min** (run time, plus a person reviewing every "
        "ranked supplier, the flags, and the drafted emails)",
        f"- Saving: **{saved_pct:.0f}%** per request",
        "",
        "## Next actions",
        "1. Send the drafted outreach to the top 3 suppliers and request samples",
        "2. Run every incoming sample through Triage before anyone opens it manually",
        "3. Route YELLOW or RED license flags to Legal with the quoted clauses",
    ]
    metrics = {"coverage": cov, "manual_min": manual, "tool_min": tool_min,
               "saved_pct": saved_pct, "recommendation": rec}
    return "\n".join(lines), metrics
