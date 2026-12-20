"""Negotiation Prep: the numbers, leverage and terms to bring into a pricing call.

It prepares a person for the conversation. It never contacts a supplier.

Price logic (per unit, USD), all explainable in one sentence each:
  walk away = customer budget x (1 - minimum margin)   "above this we lose money"
  target    = customer budget x (1 - target margin)    "where we want to land"
  opening   = target x 0.9                             "first number we say"
With no customer budget, the anchors come from other suppliers' quotes instead.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median

from .parser import DataSpec
from .radar import Supplier
from .rights import RightsReport
from .triage import TriageReport


@dataclass
class Leverage:
    title: str
    detail: str
    kind: str        # say | internal | check


@dataclass
class NegotiationPrep:
    supplier: str
    unit: str
    quote: float | None
    opening: float | None
    target: float | None
    walk_away: float | None
    status: str          # no_quote | at_target | in_range | above | no_anchor | blocked
    status_text: str
    savings_at_stake: float | None
    volume_from_supplier: float
    basis: str
    leverage: list[Leverage] = field(default_factory=list)
    terms: list[str] = field(default_factory=list)
    email: str = ""


def _money(v: float | None) -> str:
    return "ask" if v is None else (f"${v:,.2f}" if v < 10 else f"${v:,.0f}")


def prepare(spec: DataSpec, suppliers: list[Supplier], supplier_name: str,
            triage: TriageReport | None = None, rights: RightsReport | None = None,
            sample_supplier: str | None = None, excluded: str | None = None,
            target_margin: float = 0.30, min_margin: float = 0.15,
            sender: str = "Sourabh") -> NegotiationPrep:
    s = next(x for x in suppliers if x.name == supplier_name)
    unit = (spec.unit or "unit").rstrip("s")
    others = [x for x in suppliers if x.qualified and x.name not in (s.name, excluded)]
    other_quotes = [x.unit_price for x in others if x.unit_price]

    # ---------------- price anchors
    if spec.budget_per_unit:
        walk = spec.budget_per_unit * (1 - min_margin)
        target = spec.budget_per_unit * (1 - target_margin)
        basis = (f"Customer budget ${spec.budget_per_unit:,.0f}/{unit}: target keeps a "
                 f"{target_margin:.0%} margin, walk away keeps {min_margin:.0%}.")
    elif other_quotes:
        target = min(other_quotes)
        walk = median(other_quotes)
        basis = "No customer budget stated: target is the lowest competing quote, walk away the median."
    else:
        target = walk = None
        basis = "No customer budget and no competing quotes yet: collect quotes first."
    if target is not None and walk is not None and target > walk:
        target = walk
    opening = round(target * 0.9, 2) if target is not None else None
    if opening is not None and opening >= 10:
        opening = float(round(opening))

    q = s.unit_price
    need = spec.volume or 0
    vol = min(s.claimed_volume or 0, need) if need else (s.claimed_volume or 0)
    savings = (q - target) * vol if q and target and q > target and vol else None

    blocked = (rights is not None and rights.verdict == "RED" and s.name == sample_supplier)
    if blocked:
        savings = None
        status, text = "blocked", "License has blocking terms. Do not negotiate price until terms change."
    elif target is None:
        status, text = "no_anchor", "No price anchors yet. Gather a customer budget or competing quotes."
    elif q is None:
        status, text = "no_quote", f"No public price. Ask for their rate, then anchor with {_money(opening)}."
    elif q <= target:
        status, text = "at_target", "Quote is already at or below target. Negotiate terms, not price."
    elif q <= walk:
        status, text = "in_range", f"Quote is inside your range. Push toward {_money(target)}."
    else:
        gap = (q - walk) / q
        status, text = "above", (f"Quote is {gap:.0%} above your walk away price. "
                                 "Negotiate hard or move to the next supplier.")

    # ---------------- leverage
    lev: list[Leverage] = []
    cheaper = sorted((x for x in others if x.unit_price and q and x.unit_price < q),
                     key=lambda x: x.unit_price)
    if cheaper:
        c = cheaper[0]
        lev.append(Leverage("Competing quote",
                            f"{c.name} lists {_money(c.unit_price)}/{unit} for similar data. "
                            "Mention you have lower quotes, without naming them.", "say"))
    if need and s.claimed_volume:
        if s.claimed_volume < need:
            lev.append(Leverage("Volume commitment",
                                f"We need {need:,.0f} {spec.unit}; they have {s.claimed_volume:,.0f}. "
                                "Offer to take their full catalog in exchange for a lower rate.", "say"))
        else:
            lev.append(Leverage("Single supplier deal",
                                f"They can cover the full {need:,.0f} {spec.unit}. A large single order "
                                "justifies a volume discount.", "say"))
    if spec.deadline_weeks:
        lev.append(Leverage("Phased delivery",
                            f"Deadline is {spec.deadline_weeks:.0f} weeks. Propose batches with payment "
                            "on acceptance of each batch, which lowers risk for both sides.", "say"))

    sampled = triage is not None and s.name == sample_supplier
    if sampled:
        n = max(len(triage.files), 1)
        dup_extras = sum(len(g) - 1 for g in triage.exact_dupes + triage.near_dupes)
        if dup_extras:
            lev.append(Leverage("Pay for unique items only",
                                f"{dup_extras} of {n} sample files ({dup_extras / n:.0%}) were duplicates. "
                                "Price on deduplicated volume.", "say"))
        weak = sum(1 for f in triage.files if any(k in " ".join(f.issues)
                                                  for k in ("blurry", "resolution", "fps", "short")))
        if weak:
            lev.append(Leverage("Below spec items",
                                f"{weak} sample items missed the quality spec. Exclude them from the "
                                "count or require free replacements.", "say"))
        if "consent_id" in triage.manifest_missing_fields:
            lev.append(Leverage("Consent before payment",
                                "The sample has no consent ID per file. Make consent records a "
                                "condition of payment.", "say"))
    else:
        lev.append(Leverage("Sample not checked yet",
                            "Request a sample and run Sample Check before agreeing a price. "
                            "Quality problems are the strongest price lever.", "check"))

    if q and spec.budget_per_unit:
        margin = 1 - q / spec.budget_per_unit
        lev.append(Leverage("Your margin at their quote",
                            f"At {_money(q)}/{unit} vs the customer's ${spec.budget_per_unit:,.0f}, "
                            f"margin is {margin:.0%}. Keep this internal.", "internal"))

    terms = [
        "Written license allowing commercial AI training and delivery to our customers",
        "A consent record for every person in the data, traceable per file",
        "Free replacement of corrupt, duplicate or below spec files",
        "Delivery in batches against a clear schedule",
        "Payment on acceptance of each batch, after our quality check",
    ]

    # ---------------- draft email (for a person to review and send)
    vol_txt = f"{vol:,.0f} {spec.unit}" if vol else "a large volume"
    price_line = (f"Based on comparable quotes and our project budget, we would like to propose "
                  f"{_money(opening)} per {unit}" if opening else "Could you share your best rate")
    email = (
        f"Subject: Next steps on {spec.modality} data licensing\n\n"
        f"Hi {s.name.replace(' (demo)', '')} team,\n\n"
        f"Thank you for the information so far. We are interested in licensing up to {vol_txt} "
        f"of {spec.domain} {spec.modality} and would like to move forward quickly.\n\n"
        f"{price_line} for a committed order, with delivery in batches and payment on "
        f"acceptance of each batch.\n\n"
        "To finalize, we would need:\n"
        "1. A written license covering commercial AI model training and delivery to our customers\n"
        "2. Consent records traceable to each file\n"
        "3. Replacement of any corrupt, duplicate or below spec files\n\n"
        "If this works on your side, we can schedule a short call this week to agree the details.\n\n"
        f"Best regards,\n{sender}\nData Acquisition, Abaka AI"
    )

    return NegotiationPrep(
        supplier=s.name, unit=unit, quote=q, opening=opening, target=target, walk_away=walk,
        status=status, status_text=text, savings_at_stake=savings, volume_from_supplier=vol,
        basis=basis, leverage=lev, terms=terms, email=email,
    )
