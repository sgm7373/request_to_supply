"""Radar: find candidate suppliers, score them transparently, draft outreach."""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import llm
from .parser import DataSpec

DEMO_FILE = Path(__file__).resolve().parent.parent / "demo_data" / "demo_suppliers.json"

WEIGHTS = {"fit": 0.40, "scale": 0.25, "license": 0.20, "contact": 0.15}
LICENSE_SCORE = {"commercial": 1.0, "unclear": 0.5, "noncommercial": 0.0}
CONTACT_SCORE = {"email": 1.0, "form": 0.7, "linkedin": 0.5, "none": 0.0}


@dataclass
class Supplier:
    name: str
    url: str = ""
    kind: str = ""                # marketplace | academic | creator | vendor | stock
    modalities: list[str] = field(default_factory=list)
    domains: list[str] = field(default_factory=list)
    regions: list[str] = field(default_factory=list)
    claimed_volume: float = 0.0   # in the request's unit
    license_signal: str = "unclear"
    contact_channel: str = "none"
    contact: str = ""
    price_hint: str = ""
    fit: float = 0.0              # 0..5, relevance to the request
    evidence: str = ""
    # computed
    score: float = 0.0
    breakdown: dict = field(default_factory=dict)
    unit_price: float | None = None
    outreach: str = ""
    qualified: bool = True
    disqualify_reason: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


def normalize_price(hint: str) -> float | None:
    """'$12 per hour', '$0.08/image', '$1,500 for 100 hours' -> USD per unit."""
    if not hint:
        return None
    low = hint.lower().replace(",", "")
    m = re.search(r"\$\s*(\d+\.?\d*)\s*(k)?\s*for\s*(\d+\.?\d*)\s*(k)?", low)
    if m:
        total = float(m.group(1)) * (1000 if m.group(2) else 1)
        qty = float(m.group(3)) * (1000 if m.group(4) else 1)
        return round(total / qty, 4) if qty else None
    m = re.search(r"\$\s*(\d+\.?\d*)\s*(?:/|per)\s*(\d+)?\s*(k)?", low)
    if m:
        per = float(m.group(2) or 1) * (1000 if m.group(3) else 1)
        return round(float(m.group(1)) / per, 4)
    return None


def score_supplier(s: Supplier, spec: DataSpec) -> Supplier:
    fit = max(0.0, min(5.0, float(s.fit))) / 5
    if spec.volume > 0:
        scale = min(1.0, float(s.claimed_volume or 0) / spec.volume)
    else:
        scale = 0.5
    lic = LICENSE_SCORE.get(s.license_signal, 0.5)
    contact = CONTACT_SCORE.get(s.contact_channel, 0.0)
    parts = {"fit": fit, "scale": scale, "license": lic, "contact": contact}
    s.breakdown = {k: round(v, 2) for k, v in parts.items()}
    s.score = round(100 * sum(WEIGHTS[k] * v for k, v in parts.items()), 1)
    s.unit_price = normalize_price(s.price_hint)
    s.qualified, s.disqualify_reason = True, ""
    if s.license_signal == "noncommercial":
        s.qualified, s.disqualify_reason = False, "license is noncommercial or research only"
    elif float(s.fit) < 3:
        s.qualified, s.disqualify_reason = False, "weak fit to the spec"
    return s


def draft_outreach(s: Supplier, spec: DataSpec, sender: str = "Sourabh") -> str:
    volume = f"{spec.volume:,.0f} {spec.unit}".strip() if spec.volume else "a sizable volume"
    region = f" from {', '.join(spec.regions)}" if spec.regions else ""
    hook = s.evidence.rstrip(".") if s.evidence else f"your {', '.join(s.modalities)} data"
    needs = "; ".join(spec.license_needs) or "a license that allows AI model training"
    return (
        f"Subject: Licensing {spec.modality} data for an AI training project\n\n"
        f"Hi {s.name} team,\n\n"
        f"I came across {hook}, and it looks like a strong match for a project we are "
        f"scoping: {volume} of {spec.domain} {spec.modality}{region}.\n\n"
        f"Two quick questions:\n"
        f"1. Could you share a small sample (20 to 50 items) plus any metadata you keep?\n"
        f"2. Do your terms support {needs}?\n\n"
        f"If it is a fit, we can move quickly on pricing and delivery.\n\n"
        f"Best,\n{sender}\nData Acquisition, Abaka AI"
    )


SYSTEM = """You are a senior data sourcing specialist at an AI training data company.
Use web search to find REAL organizations that could supply the requested data:
data marketplaces, specialist vendors, academic labs with licensable datasets,
stock libraries, and creator communities. Never invent organizations or URLs.
If a field is unknown, use the stated defaults. Return only JSON."""

PROMPT = """Sourcing spec:
{spec}

Find 8 to 12 candidate suppliers. Return a JSON array; each item has:
name, url, kind (marketplace|academic|creator|vendor|stock),
modalities (list), domains (list), regions (list),
claimed_volume (number in the spec's unit, 0 if unknown),
license_signal (commercial|unclear|noncommercial, based on what their site says),
contact_channel (email|form|linkedin|none), contact (address or page, "" if unknown),
price_hint (as stated on their site, "" if none),
fit (0 to 5, how well they match THIS spec),
evidence (one sentence citing what on their site makes them relevant)."""


def load_demo() -> list[Supplier]:
    data = json.loads(DEMO_FILE.read_text())
    return [Supplier(**item) for item in data]


def find_suppliers(spec: DataSpec, use_live: bool | None = None) -> tuple[list[Supplier], str]:
    """Returns (ranked suppliers, mode used)."""
    use_live = llm.live_available() if use_live is None else use_live
    mode = "demo"
    suppliers: list[Supplier] = []
    if use_live:
        try:
            raw = llm.ask_json(SYSTEM, PROMPT.format(spec=json.dumps(spec.to_dict(), indent=2)),
                               web_search=True, max_searches=8, max_tokens=6000)
            if isinstance(raw, dict):  # model wrapped the list, e.g. {"suppliers": [...]}
                raw = next((v for v in raw.values() if isinstance(v, list)), [])
            allowed = set(Supplier.__dataclass_fields__)
            suppliers = [Supplier(**{k: v for k, v in item.items() if k in allowed})
                         for item in raw if item.get("name")]
            mode = "live"
        except Exception as exc:  # fall back so the demo never dies
            mode = f"demo (live failed: {type(exc).__name__})"
    if not suppliers:
        suppliers = load_demo()
    for s in suppliers:
        score_supplier(s, spec)
        s.outreach = draft_outreach(s, spec)
    # qualified suppliers first, then by score; excluded ones stay visible at the bottom
    suppliers.sort(key=lambda s: (s.qualified, s.score), reverse=True)
    return suppliers, mode
