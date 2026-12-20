"""Tests for every module. Run: pytest -q"""
import subprocess
import sys
from pathlib import Path

import pytest

from r2s import brief, llm, parser, radar, rights, triage

ROOT = Path(__file__).resolve().parent.parent
REQUEST = ("We need 2,000 hours of first person kitchen video, Southeast Asia and Japan, "
           "documented consent, commercial license. Budget $40 per hour, 6 weeks.")


@pytest.fixture(scope="session")
def sample(tmp_path_factory):
    out = tmp_path_factory.mktemp("sample")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "make_demo_sample.py"), str(out)],
                   check=True, capture_output=True)
    return out


@pytest.fixture(scope="session")
def report(sample):
    return triage.run(sample)


# ---------------- parser
def test_parser_extracts_core_fields():
    spec = parser.parse(REQUEST, use_live=False)
    assert spec.modality == "video"
    assert spec.volume == 2000 and spec.unit == "hours"
    assert spec.regions == ["southeast asia", "japan"]   # no duplicate "asia"
    assert spec.budget_per_unit == 40 and spec.deadline_weeks == 6
    assert "documented consent" in spec.license_needs


# ---------------- radar
def test_price_normalization():
    assert radar.normalize_price("$35 per hour") == 35
    assert radar.normalize_price("$0.08/image") == 0.08
    assert radar.normalize_price("$60,000 for 1000 hours") == 60
    assert radar.normalize_price("$12 per 1k tokens") == 0.012
    assert radar.normalize_price("") is None


def test_radar_ranks_and_disqualifies():
    spec = parser.parse(REQUEST, use_live=False)
    sups, mode = radar.find_suppliers(spec, use_live=False)
    assert mode == "demo"
    flags = [s.qualified for s in sups]
    assert flags == sorted(flags, reverse=True)          # qualified suppliers come first
    q = [s.score for s in sups if s.qualified]
    assert q == sorted(q, reverse=True)
    research = next(s for s in sups if "OpenEgo" in s.name)
    assert not research.qualified and "noncommercial" in research.disqualify_reason
    assert all(s.outreach.startswith("Subject:") for s in sups)


def test_radar_accepts_wrapped_llm_output(monkeypatch):
    monkeypatch.setattr(llm, "ask_json", lambda *a, **k: {"suppliers": [
        {"name": "Real Co", "fit": 4, "license_signal": "commercial", "extra": 1}]})
    sups, mode = radar.find_suppliers(parser.parse_rules(REQUEST), use_live=True)
    assert mode == "live" and sups[0].name == "Real Co"


def test_radar_falls_back_when_api_fails(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("down")
    monkeypatch.setattr(llm, "ask_json", boom)
    sups, mode = radar.find_suppliers(parser.parse_rules(REQUEST), use_live=True)
    assert mode.startswith("demo") and sups


# ---------------- triage: every planted problem must be caught
def test_triage_catches_planted_problems(report):
    by = {f.name: f for f in report.files}
    assert len(report.files) == 31
    assert len(report.exact_dupes) == 3
    assert {tuple(g) for g in report.near_dupes} == {
        ("kitchen_005.jpg", "kitchen_005_v2.jpg"), ("kitchen_009.jpg", "kitchen_009_v2.jpg")}
    assert all("blurry" in " ".join(by[f"kitchen_blur_{i}.jpg"].issues) for i in range(3))
    assert all("resolution" in " ".join(by[f"kitchen_small_{i}.jpg"].issues) for i in range(2))
    assert not by["kitchen_broken.jpg"].ok
    assert by["kitchen_004.jpg"].gps and by["kitchen_011.jpg"].gps
    clip = by["pov_clip_02.mp4"]
    assert clip.fps == 10 and any("fps" in i for i in clip.issues)
    assert "consent_id" in report.manifest_missing_fields
    assert report.license_found


def test_triage_no_false_positives_on_clean_files(report):
    clean = [f for f in report.files if f.name in {f"kitchen_{i:03d}.jpg" for i in (0, 1, 3, 6, 8)}]
    assert clean and all(not f.issues for f in clean)


def test_triage_gates_decision(report):
    assert report.decision == "REVIEW"   # flawed but salvageable


def test_triage_rejects_without_manifest(tmp_path, sample):
    for p in sample.iterdir():
        if p.suffix == ".jpg" and "kitchen_00" in p.name:
            (tmp_path / p.name).write_bytes(p.read_bytes())
    assert triage.run(tmp_path).decision == "REJECT"


# ---------------- rights
def test_rights_clean_is_green():
    r = rights.check((ROOT / "demo_data/licenses/clean_commercial.txt").read_text(), use_live=False)
    assert r.verdict == "GREEN"


def test_rights_research_only_is_red_with_quotes():
    r = rights.check((ROOT / "demo_data/licenses/risky_research.txt").read_text(), use_live=False)
    assert r.verdict == "RED"
    red = [f for f in r.flags if f.level == "red"]
    assert red and all(f.quote for f in red)


def test_rights_silent_terms_are_missing():
    r = rights.check("Fees are due within 30 days.", use_live=False)
    assert r.verdict == "YELLOW"
    assert {f.topic for f in r.flags if f.level == "missing"} >= {"AI training use", "Commercial use"}


# ---------------- brief
def test_brief_coverage_ignores_unqualified_and_saving_is_believable(report):
    spec = parser.parse(REQUEST, use_live=False)
    sups, _ = radar.find_suppliers(spec, use_live=False)
    rr = rights.check((ROOT / "demo_data/licenses/risky_research.txt").read_text(), use_live=False)
    md, m = brief.build_markdown(spec, sups, report, rr, brief.TimeModel(), 10,
                                 sample_supplier=sups[0].name)
    assert m["recommendation"].startswith("NO GO")
    # the ruled out supplier no longer counts toward supply
    assert m["coverage"]["excluded"] == sups[0].name
    assert m["coverage"]["claimed_total"] == sum(
        s.claimed_volume for s in sups[1:5] if s.qualified)
    assert 70 < m["saved_pct"] < 97
    assert "# Supply Brief" in md


# ---------------- actions (decision + attention list + printable brief)
def _full_run(report):
    from r2s import actions
    spec = parser.parse(REQUEST, use_live=False)
    sups, _ = radar.find_suppliers(spec, use_live=False)
    rr = rights.check((ROOT / "demo_data/licenses/risky_research.txt").read_text(), use_live=False)
    return actions, spec, sups, rr


def test_decision_parsing():
    from r2s import actions
    assert actions.decide("NO GO on X: license has blocking terms.").level == "nogo"
    assert actions.decide("CONDITIONAL GO: Legal to confirm.").label == "CONDITIONAL GO"
    assert actions.decide("GO: proceed to pricing and contracts.").level == "go"
    assert actions.decide(None).level == "pending"


def test_attention_items_prioritized_with_owners(report):
    actions, spec, sups, rr = _full_run(report)
    items = actions.attention_items(spec, sups, report, rr, sups[0].name, sups[0].name)
    levels = [i.level for i in items]
    assert levels == sorted(levels, key=actions.LEVEL_ORDER.get)        # blockers first
    blockers = [i for i in items if i.level == "blocker"]
    assert blockers and all(i.owner == "Legal" and '"' in i.detail for i in blockers)  # quoted
    assert {i.owner for i in items} <= {"Legal", "Supplier", "You"}
    assert any("Duplicate" in i.title for i in items)
    assert not any(sups[0].name in i.detail for i in items if i.title == "Quotes needed")


def test_printable_brief_is_safe_html(report):
    actions, spec, sups, rr = _full_run(report)
    spec.raw_request = "<script>alert(1)</script> 2,000 hours"
    out = actions.build_html(spec, sups, report, rr, brief.TimeModel(), 5, sups[0].name)
    assert out.startswith("<!DOCTYPE html>") and "NO GO" in out
    assert "<script>" not in out   # user text is escaped


# ---------------- negotiation prep
def _neg_setup(report):
    from r2s import negotiate
    spec = parser.parse(REQUEST, use_live=False)
    sups, _ = radar.find_suppliers(spec, use_live=False)
    rr = rights.check((ROOT / "demo_data/licenses/risky_research.txt").read_text(), use_live=False)
    return negotiate, spec, sups, rr


def test_negotiation_price_anchors_follow_budget(report):
    negotiate, spec, sups, rr = _neg_setup(report)
    p = negotiate.prepare(spec, sups, sups[1].name, report, rr, sups[0].name, sups[0].name)
    assert p.walk_away == pytest.approx(34)          # $40 budget, 15% minimum margin
    assert p.target == pytest.approx(28)             # 30% target margin
    assert p.opening < p.target < p.walk_away
    assert p.status == "above" and p.savings_at_stake == pytest.approx((42 - 28) * 1200)
    assert any(l.title == "Competing quote" for l in p.leverage)
    assert any(l.kind == "check" for l in p.leverage)   # its sample was not checked


def test_negotiation_blocked_when_license_red(report):
    negotiate, spec, sups, rr = _neg_setup(report)
    p = negotiate.prepare(spec, sups, sups[0].name, report, rr, sups[0].name, sups[0].name)
    assert p.status == "blocked" and p.savings_at_stake is None
    titles = {l.title for l in p.leverage}
    assert {"Pay for unique items only", "Consent before payment"} <= titles


def test_negotiation_without_budget_uses_market(report):
    negotiate, spec, sups, rr = _neg_setup(report)
    spec.budget_per_unit = None
    p = negotiate.prepare(spec, sups, sups[1].name)
    assert p.target is not None and p.target <= p.walk_away
    assert "Subject:" in p.email and "(demo)" not in p.email.split("\n")[2]
