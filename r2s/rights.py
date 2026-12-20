"""Rights Check: first pass license triage that helps Legal review faster.

Not legal advice. It flags clauses and quotes them so a human can verify quickly.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from . import llm

# (topic, pattern, level, explanation). Order matters: first red match wins per topic.
RULES = [
    ("AI training use", r"(not|no|prohibit\w*|may not|shall not)[^.]{0,80}"
     r"(machine learning|artificial intelligence|\bAI\b|train\w*|text and data mining|TDM)",
     "red", "Terms appear to forbid using the data to train models."),
    ("AI training use", r"(machine learning|artificial intelligence|\bAI\b|model training|"
     r"train\w* (?:of )?models?)", "green", "Terms explicitly mention AI or ML training."),
    ("Commercial use", r"non[\s-]?commercial|noncommercial|personal use only|"
     r"research purposes only|academic use only", "red", "Use is restricted to noncommercial or research."),
    ("Commercial use", r"commercial (use|purposes)", "green", "Commercial use is mentioned."),
    ("Derivatives", r"no derivative|may not (modify|adapt|create derivative)|\bND\b",
     "red", "Derivative works may be prohibited (models can count as derivatives)."),
    ("Redistribution", r"(may not|shall not|no)[^.]{0,40}(redistribut|resell|sublicens|transfer)",
     "yellow", "Resale or sublicensing is restricted; check if delivery to our customers is allowed."),
    ("Redistribution", r"(may|right to)[^.]{0,40}(sublicens|redistribut|resell)", "green",
     "Sublicensing or redistribution appears permitted."),
    ("Consent and releases", r"model release|consent (form|was obtained|obtained|records)|"
     r"informed consent|signed release", "green", "Mentions consent or releases for people in the data."),
    ("Personal data", r"\bGDPR\b|personal data|biometric|\bPII\b|\bCCPA\b|BIPA", "yellow",
     "Personal data regulations are referenced; confirm lawful basis and deletion handling."),
    ("Exclusivity", r"exclusiv", "yellow", "Exclusivity terms present; check pricing and scope."),
    ("Attribution", r"attribut|credit the", "yellow", "Attribution may be required in downstream use."),
    ("Term and revocation", r"revoc|terminat\w* at any time|may withdraw|takedown",
     "yellow", "Licensor can revoke or demand takedowns; trained models may be affected."),
    ("Share alike", r"share[\s-]?alike|\bSA\b|copyleft", "yellow",
     "Share alike obligations may attach to outputs."),
]

REQUIRED_TOPICS = ["AI training use", "Commercial use", "Consent and releases"]


@dataclass
class Flag:
    topic: str
    level: str      # red | yellow | green | missing
    note: str
    quote: str = ""


@dataclass
class RightsReport:
    flags: list[Flag] = field(default_factory=list)
    verdict: str = "unknown"
    summary: str = ""
    source: str = "rules"

    def to_dict(self) -> dict:
        return asdict(self)


def _sentence_around(text: str, start: int, end: int) -> str:
    left = max(text.rfind(".", 0, start), text.rfind("\n", 0, start)) + 1
    right_dot = text.find(".", end)
    right = right_dot + 1 if right_dot != -1 else len(text)
    quote = " ".join(text[left:right].split())
    if len(quote) < 30 and right < len(text):  # caught a heading like "4. Personal data."
        nxt = text.find(".", right)
        quote = " ".join(text[left:(nxt + 1 if nxt != -1 else len(text))].split())
    return quote[:280] + ("..." if len(quote) > 280 else "")


def check_rules(text: str) -> RightsReport:
    flags: dict[str, Flag] = {}
    for topic, pattern, level, note in RULES:
        if topic in flags and flags[topic].level == "red":
            continue
        m = re.search(pattern, text, re.I)
        if not m:
            continue
        if topic in flags and level == "green":
            continue  # keep an earlier red/yellow over a later green
        flags[topic] = Flag(topic, level, note, _sentence_around(text, m.start(), m.end()))
    for topic in REQUIRED_TOPICS:
        if topic not in flags:
            flags[topic] = Flag(topic, "missing", "Not addressed; ask the supplier to confirm in writing.")
    report = RightsReport(flags=list(flags.values()))
    _verdict(report)
    return report


def _verdict(report: RightsReport) -> None:
    levels = [f.level for f in report.flags]
    if "red" in levels:
        report.verdict = "RED"
        report.summary = "Blocking terms found. Do not proceed without renegotiation."
    elif "missing" in levels or levels.count("yellow") >= 2:
        report.verdict = "YELLOW"
        report.summary = "Workable, but key terms are unclear or need Legal review."
    else:
        report.verdict = "GREEN"
        report.summary = "No blocking terms found. Send to Legal for standard sign off."


SYSTEM = """You help a data acquisition team at an AI training data company triage
supplier license terms before Legal review. You are not giving legal advice.
Quote the exact clause for every flag. Return only JSON."""

PROMPT = """Use case: we license data from suppliers, use it to train and evaluate AI
models, and deliver datasets to AI company customers.

Supplier terms:
\"\"\"{text}\"\"\"

Return JSON: {{"flags": [{{"topic": str, "level": "red|yellow|green|missing",
"note": str, "quote": str}}]}}. Always cover: AI training use, Commercial use,
Derivatives, Redistribution, Consent and releases, Personal data, Exclusivity,
Term and revocation. Use "missing" when the terms are silent."""


def check(text: str, use_live: bool | None = None) -> RightsReport:
    use_live = llm.live_available() if use_live is None else use_live
    if not text.strip():
        report = RightsReport(source="none")
        report.flags = [Flag(t, "missing", "No terms provided.") for t in REQUIRED_TOPICS]
        _verdict(report)
        return report
    if use_live:
        try:
            data = llm.ask_json(SYSTEM, PROMPT.format(text=text[:30000]), max_tokens=3000)
            report = RightsReport(flags=[Flag(**f) for f in data["flags"]], source="llm")
            _verdict(report)
            return report
        except Exception:
            pass
    return check_rules(text)
