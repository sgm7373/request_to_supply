"""Turn a free text customer request into a structured data spec."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from . import llm

MODALITIES = {
    "video": ["video", "footage", "clip", "egocentric", "first person", "dashcam"],
    "image": ["image", "photo", "picture", "frames"],
    "audio": ["audio", "speech", "voice", "recording", "podcast"],
    "text": ["text", "document", "transcript", "conversation", "reasoning"],
    "3d": ["3d", "point cloud", "lidar", "mesh", "scan"],
}

UNITS = {
    "hours": ["hour", "hr"],
    "images": ["image", "photo", "picture"],
    "clips": ["clip", "video"],
    "tokens": ["token"],
    "documents": ["document", "doc"],
    "scans": ["scan", "point cloud"],
}

REGIONS = ["north america", "united states", "usa", "europe", "eu", "latin america", "southeast asia",
           "asia", "japan", "india", "africa", "middle east", "global"]


@dataclass
class DataSpec:
    raw_request: str
    modality: str = "unknown"
    domain: str = ""
    volume: float = 0.0
    unit: str = ""
    regions: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    license_needs: list[str] = field(default_factory=list)
    quality_needs: list[str] = field(default_factory=list)
    budget_per_unit: float | None = None
    deadline_weeks: float | None = None
    search_angles: list[str] = field(default_factory=list)
    source: str = "rules"

    def to_dict(self) -> dict:
        return asdict(self)


def _first_number(text: str) -> float:
    m = re.search(r"(\d[\d,]*\.?\d*)\s*(k|m)?\b", text, re.I)
    if not m:
        return 0.0
    value = float(m.group(1).replace(",", ""))
    mult = {"k": 1_000, "m": 1_000_000}.get((m.group(2) or "").lower(), 1)
    return value * mult


def parse_rules(request: str) -> DataSpec:
    """Offline parser. Good enough for demos and as a fallback."""
    low = request.lower()
    spec = DataSpec(raw_request=request)

    for name, words in MODALITIES.items():
        if any(w in low for w in words):
            spec.modality = name
            break

    spec.volume = _first_number(low)
    for unit, words in UNITS.items():
        if any(w in low for w in words):
            spec.unit = unit
            break

    hits = [r for r in REGIONS if re.search(rf"\b{re.escape(r)}\b", low)]
    spec.regions = [r for r in hits if not any(r != o and r in o for o in hits)]
    for lang in ["english", "japanese", "spanish", "hindi", "mandarin", "french",
                 "german", "thai", "vietnamese", "indonesian", "arabic"]:
        if lang in low:
            spec.languages.append(lang)

    if "commercial" in low:
        spec.license_needs.append("commercial use for AI training")
    if "consent" in low:
        spec.license_needs.append("documented consent")
    if "exclusive" in low:
        spec.license_needs.append("exclusivity")
    for q in ["4k", "1080p", "720p", "30fps", "60fps", "annotated", "labeled",
              "no faces", "diverse"]:
        if q in low:
            spec.quality_needs.append(q)

    m = re.search(r"\$\s*(\d+\.?\d*)\s*(?:/|per)\s*(hour|image|clip|scan)", low)
    if m:
        spec.budget_per_unit = float(m.group(1))
    m = re.search(r"(\d+)\s*weeks?", low)
    if m:
        spec.deadline_weeks = float(m.group(1))

    domain_hits = re.findall(r"\b(kitchen|cooking|driving|warehouse|retail|medical|"
                             r"household|manufacturing|sports|street|office|robot\w*)\b", low)
    spec.domain = ", ".join(dict.fromkeys(domain_hits)) or "general"

    spec.search_angles = [
        f"{spec.modality} dataset {spec.domain} licensed",
        f"{spec.domain} {spec.modality} data vendor AI training",
        f"academic {spec.domain} {spec.modality} dataset commercial license",
        f"stock {spec.modality} {spec.domain} bulk licensing",
        f"{spec.domain} creators {spec.modality} data collection",
    ]
    return spec


SYSTEM = """You are a data acquisition analyst at an AI training data company.
Convert a customer data request into a precise sourcing spec. Return only JSON."""

PROMPT = """Customer request:
\"\"\"{request}\"\"\"

Return JSON with keys:
modality (video|image|audio|text|3d|multimodal), domain (short string),
volume (number), unit (hours|images|clips|tokens|documents|scans),
regions (list), languages (list), license_needs (list), quality_needs (list),
budget_per_unit (number or null, USD), deadline_weeks (number or null),
search_angles (5 distinct web search queries a sourcing specialist would run to
find suppliers: marketplaces, academic labs, stock libraries, creator communities,
specialist vendors)."""


def parse(request: str, use_live: bool | None = None) -> DataSpec:
    use_live = llm.live_available() if use_live is None else use_live
    if not use_live:
        return parse_rules(request)
    try:
        data = llm.ask_json(SYSTEM, PROMPT.format(request=request), max_tokens=1500)
        spec = DataSpec(raw_request=request, source="llm")
        for key, value in data.items():
            if hasattr(spec, key) and value is not None:
                setattr(spec, key, value)
        spec.volume = float(spec.volume or 0)
        return spec
    except Exception:
        spec = parse_rules(request)
        spec.source = "rules (llm failed)"
        return spec
