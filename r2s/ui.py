"""Small HTML building blocks for a clean, branded Streamlit UI."""
from __future__ import annotations

import html

ORANGE = "#FF6B1A"
INK = "#1D2433"
MUTED = "#667085"

TONES = {
    "red": ("#FEF3F2", "#B42318", "#D92D20"),
    "amber": ("#FFFAEB", "#B54708", "#DC6803"),
    "green": ("#ECFDF3", "#027A48", "#039855"),
    "gray": ("#F2F4F7", "#344054", "#98A2B3"),
    "orange": ("#FFF4EC", "#C4480A", ORANGE),
}
VERDICT_TONE = {"PASS": "green", "REVIEW": "amber", "REJECT": "red",
                "GREEN": "green", "YELLOW": "amber", "RED": "red",
                "go": "green", "conditional": "amber", "nogo": "red", "pending": "gray"}

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"], .stMarkdown, .stText, button, input, textarea {{
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important; }}
[data-testid="stAppDeployButton"], [data-testid="stStatusWidget"], footer {{ display:none !important; }}
[data-testid="stHeader"] {{ background: transparent; height: 0; }}
.block-container {{ padding-top: 1.2rem; max-width: 1240px; }}
h1, h2, h3 {{ color:{INK}; letter-spacing:-0.01em; }}

/* header */
.r2s-top {{ display:flex; align-items:center; justify-content:space-between;
  padding: 14px 4px 18px; border-bottom: 1px solid #EEF0F3; margin-bottom: 18px; }}
.r2s-brand {{ display:flex; align-items:center; gap:12px; }}
.r2s-logo {{ width:40px; height:40px; border-radius:10px; background:{ORANGE}; color:#fff;
  display:flex; align-items:center; justify-content:center; font-weight:800; font-size:15px;
  box-shadow: 0 4px 12px rgba(255,107,26,.30); }}
.r2s-name {{ font-size:20px; font-weight:800; color:{INK}; line-height:1.1; }}
.r2s-tag {{ font-size:13px; color:{MUTED}; }}

/* pills */
.pill {{ display:inline-block; padding:3px 10px; border-radius:999px; font-size:12px;
  font-weight:600; border:1px solid transparent; white-space:nowrap; }}

/* hero */
.hero {{ background: linear-gradient(135deg,#FFF4EC 0%,#FFFFFF 70%); border:1px solid #FFE1CC;
  border-radius:18px; padding:42px 44px 30px; margin: 6px 0 18px; }}
.hero h1 {{ font-size:34px; font-weight:800; margin:0 0 8px; }}
.hero p {{ font-size:16px; color:{MUTED}; margin:0 0 22px; max-width:760px; }}
.flow {{ display:flex; gap:10px; flex-wrap:wrap; margin-bottom:6px; }}
.flow div {{ background:#fff; border:1px solid #EEF0F3; border-radius:10px; padding:10px 14px;
  font-size:13px; color:{INK}; font-weight:600; }}
.flow span {{ color:{ORANGE}; margin-right:6px; }}

/* decision banner */
.banner {{ border-radius:14px; padding:20px 24px; border-left:8px solid; margin: 4px 0 16px;
  display:flex; align-items:center; gap:22px; }}
.banner .label {{ font-size:26px; font-weight:800; white-space:nowrap; }}
.banner .head {{ font-size:17px; font-weight:700; color:{INK}; }}
.banner .det {{ font-size:14px; color:#475467; margin-top:2px; }}

/* kpi cards */
.kpis {{ display:grid; grid-template-columns: repeat(5, 1fr); gap:12px; margin-bottom:16px; }}
.kpi {{ background:#fff; border:1px solid #EEF0F3; border-radius:12px; padding:14px 16px;
  box-shadow: 0 1px 2px rgba(16,24,40,.04); }}
.kpi .l {{ font-size:12px; color:{MUTED}; font-weight:600; text-transform:uppercase; letter-spacing:.04em; }}
.kpi .v {{ font-size:26px; font-weight:800; color:{INK}; margin:4px 0 2px; }}
.kpi .s {{ font-size:12px; color:{MUTED}; }}

/* progress tracker */
.steps {{ display:flex; gap:8px; margin: 0 0 6px; flex-wrap:wrap; }}
.step {{ flex:1; min-width:150px; display:flex; align-items:center; gap:8px; padding:9px 12px;
  border-radius:10px; font-size:13px; font-weight:600; border:1px solid #EEF0F3; color:{MUTED}; background:#FAFAFB; }}
.step.done {{ color:{INK}; background:#fff; border-color:#FFD3B5; }}
.step .dot {{ width:22px; height:22px; border-radius:50%; display:flex; align-items:center;
  justify-content:center; font-size:12px; background:#EAECF0; color:#fff; }}
.step.done .dot {{ background:{ORANGE}; }}

/* attention items */
.att {{ border-radius:10px; padding:12px 14px; margin:8px 0; border-left:5px solid; }}
.att .t {{ font-weight:700; color:{INK}; font-size:14px; }}
.att .d {{ font-size:13px; color:#475467; margin-top:3px; }}
.att .o {{ float:right; font-size:11px; font-weight:700; text-transform:uppercase; letter-spacing:.05em; }}
.group h4 {{ font-size:13px; text-transform:uppercase; letter-spacing:.05em; color:{MUTED}; margin:4px 0 6px; }}
.mini {{ border-bottom:1px solid #F2F4F7; padding:8px 2px; font-size:13px; }}
.mini b {{ color:{INK}; }}
.mini .d {{ color:#667085; font-size:12px; margin-top:2px; }}

/* check bars */
.bars {{ display:grid; grid-template-columns: repeat(7, 1fr); gap:10px; margin:6px 0 14px; }}
.bar {{ border:1px solid #EEF0F3; border-radius:10px; padding:10px 12px; background:#fff; }}
.bar .l {{ font-size:11px; color:{MUTED}; font-weight:600; text-transform:uppercase; }}
.bar .v {{ font-size:18px; font-weight:800; color:{INK}; }}
.bar .track {{ height:6px; background:#F2F4F7; border-radius:4px; margin-top:6px; overflow:hidden; }}
.bar .fill {{ height:6px; border-radius:4px; }}

/* clause cards */
.clause {{ border:1px solid #EEF0F3; border-left:5px solid; border-radius:10px; padding:12px 14px; margin:8px 0; background:#fff; }}
.clause .t {{ font-weight:700; color:{INK}; }}
.clause .q {{ font-size:13px; color:#475467; font-style:italic; margin-top:6px;
  background:#F9FAFB; padding:8px 10px; border-radius:6px; }}

/* spec chips */
.spec {{ display:grid; grid-template-columns: repeat(4, 1fr); gap:10px; margin: 10px 0; }}
.spec div {{ border:1px solid #EEF0F3; border-radius:10px; padding:10px 12px; background:#fff; }}
.spec .l {{ font-size:11px; color:{MUTED}; font-weight:600; text-transform:uppercase; }}
.spec .v {{ font-size:15px; font-weight:700; color:{INK}; margin-top:2px; }}

.stTabs [data-baseweb="tab-list"] {{ gap: 6px; border-bottom:1px solid #EEF0F3; }}
.stTabs [data-baseweb="tab"] {{ font-weight:600; font-size:15px; padding: 10px 14px; }}
div.stButton > button[kind="primary"] {{ font-weight:700; border-radius:10px; padding: 0.55rem 1.2rem;
  box-shadow: 0 4px 12px rgba(255,107,26,.25); }}
div.stButton > button, div.stDownloadButton > button {{ border-radius:10px; font-weight:600; }}
.muted {{ color:{MUTED}; font-size:13px; }}
.ladder {{ position:relative; height:74px; margin: 8px 6px 26px; }}
.ladder .rail {{ position:absolute; top:34px; left:0; right:0; height:10px; border-radius:6px;
  background: linear-gradient(90deg, #ECFDF3 0%, #ECFDF3 var(--t), #FFFAEB var(--t), #FFFAEB var(--w),
  #FEF3F2 var(--w), #FEF3F2 100%); border:1px solid #EEF0F3; }}
.ladder .mk {{ position:absolute; top:0; transform:translateX(-50%); text-align:center; white-space:nowrap; }}
.ladder .mk .lb {{ font-size:11px; color:{MUTED}; font-weight:700; text-transform:uppercase; letter-spacing:.04em; }}
.ladder .mk .pin {{ width:4px; height:26px; margin: 3px auto 0; border-radius:2px; }}
.ladder .mk .vl {{ font-size:14px; font-weight:800; color:{INK}; margin-top:2px; }}
.prices {{ display:grid; grid-template-columns: repeat(4, 1fr); gap:12px; margin: 6px 0 14px; }}
.lev {{ border-radius:10px; padding:11px 13px; margin:7px 0; border:1px solid #EEF0F3; background:#fff; border-left:5px solid; }}
.lev .t {{ font-weight:700; color:{INK}; font-size:14px; }}
.lev .d {{ font-size:13px; color:#475467; margin-top:3px; }}
.terms div {{ padding:8px 2px; border-bottom:1px solid #F2F4F7; font-size:13px; color:{INK}; }}
.grid2 {{ display:grid; grid-template-columns: 1fr 1fr; gap: 0 12px; }}
.stTabs [data-baseweb="tab"] p {{ font-size:15px !important; font-weight:600; }}
.sup {{ border:1px solid #EEF0F3; border-radius:12px; padding:14px 16px; background:#fff; height:100%; }}
.sup.rec {{ border:2px solid {ORANGE}; box-shadow: 0 4px 14px rgba(255,107,26,.15); }}
.sup.out {{ background:#FCFCFD; opacity:.75; }}
.sup .n {{ font-weight:700; color:{INK}; font-size:15px; margin:8px 0 2px; }}
.sup .m {{ display:flex; gap:18px; margin-top:10px; }}
.sup .m div {{ font-size:11px; color:{MUTED}; text-transform:uppercase; font-weight:600; }}
.sup .m b {{ display:block; font-size:18px; color:{INK}; text-transform:none; }}
.section {{ font-size:13px; font-weight:700; text-transform:uppercase; letter-spacing:.06em;
  color:{MUTED}; margin: 18px 0 6px; }}
</style>
"""

e = html.escape


def pill(text: str, tone: str = "gray") -> str:
    bg, fg, border = TONES[tone]
    return (f'<span class="pill" style="background:{bg};color:{fg};border-color:{border}33">'
            f"{e(text)}</span>")


def header(mode_live: bool) -> str:
    mode = pill("● Live: Claude + web search", "green") if mode_live else pill("● Demo mode (offline)", "orange")
    return (f'<div class="r2s-top"><div class="r2s-brand"><div class="r2s-logo">R2S</div>'
            f'<div><div class="r2s-name">Request to Supply</div>'
            f'<div class="r2s-tag">Data acquisition copilot · built for Abaka AI</div></div></div>'
            f"<div>{mode}</div></div>")


def hero() -> str:
    steps = ["Read the request", "Rank suppliers", "Check the sample", "Check the license", "Decide"]
    flow = "".join(f"<div><span>{i}</span>{s}</div>" for i, s in enumerate(steps, 1))
    return ('<div class="hero"><h1>From customer request to supplier decision in minutes.</h1>'
            "<p>Ranks suppliers, checks every sample file, flags license risks with the exact "
            "clause, and tells you what still needs a human. You stay in charge of every decision.</p>"
            f'<div class="flow">{flow}</div></div>')


def banner(level: str, label: str, head: str, detail: str) -> str:
    bg, fg, border = TONES[VERDICT_TONE[level]]
    return (f'<div class="banner" style="background:{bg};border-color:{border}">'
            f'<div class="label" style="color:{fg}">{e(label)}</div>'
            f'<div><div class="head">{e(head)}</div><div class="det">{e(detail)}</div></div></div>')


def kpis(cards: list[tuple[str, str, str, str]]) -> str:
    """cards: (label, value, subtext, tone or '')"""
    out = []
    for label, value, sub, tone in cards:
        color = TONES[tone][1] if tone else "#1D2433"
        out.append(f'<div class="kpi"><div class="l">{e(label)}</div>'
                   f'<div class="v" style="color:{color}">{e(value)}</div>'
                   f'<div class="s">{e(sub)}</div></div>')
    return f'<div class="kpis">{"".join(out)}</div>'


def steps(done: list[bool], labels: list[str]) -> str:
    out = []
    for i, (d, lab) in enumerate(zip(done, labels), 1):
        out.append(f'<div class="step {"done" if d else ""}"><div class="dot">{"✓" if d else i}</div>{e(lab)}</div>')
    return f'<div class="steps">{"".join(out)}</div>'


def attention_card(level: str, title: str, detail: str, owner: str) -> str:
    tone = {"blocker": "red", "review": "amber", "info": "gray"}[level]
    bg, fg, border = TONES[tone]
    return (f'<div class="att" style="background:{bg};border-color:{border}">'
            f'<span class="o" style="color:{fg}">{e(owner)}</span>'
            f'<div class="t">{e(title)}</div><div class="d">{e(detail)}</div></div>')


def mini_item(level: str, title: str, detail: str) -> str:
    dot = {"blocker": "🔴", "review": "🟠", "info": "⚪"}[level]
    return f'<div class="mini">{dot} <b>{e(title)}</b><div class="d">{e(detail)}</div></div>'


def check_bars(scores: dict) -> str:
    out = []
    for k, v in scores.items():
        tone = "green" if v >= 0.95 else "amber" if v >= 0.8 else "red"
        color = TONES[tone][2]
        out.append(f'<div class="bar"><div class="l">{e(k.replace("_", " "))}</div>'
                   f'<div class="v">{v:.0%}</div><div class="track">'
                   f'<div class="fill" style="width:{v*100:.0f}%;background:{color}"></div></div></div>')
    return f'<div class="bars">{"".join(out)}</div>'


def clause(level: str, topic: str, note: str, quote: str) -> str:
    tone = {"red": "red", "yellow": "amber", "green": "green", "missing": "gray"}.get(level, "gray")
    label = {"red": "Blocker", "yellow": "Review", "green": "OK", "missing": "Not addressed"}.get(level, level)
    border = TONES[tone][2]
    q = f'<div class="q">“{e(quote)}”</div>' if quote else ""
    return (f'<div class="clause" style="border-left-color:{border}">{pill(label, tone)} '
            f'<span class="t">&nbsp;{e(topic)}</span><div class="muted" style="margin-top:4px">'
            f"{e(note)}</div>{q}</div>")


def spec_grid(items: list[tuple[str, str]]) -> str:
    return '<div class="spec">' + "".join(
        f'<div><div class="l">{e(l)}</div><div class="v">{e(v)}</div></div>' for l, v in items) + "</div>"


def supplier_card(name: str, sub: str, score: float, volume: str, price: str, status: str) -> str:
    """status: 'nogo' | 'rec' | 'ok'"""
    tag = {"nogo": pill("NO GO · license", "red"), "rec": pill("★ Recommended next", "orange"),
           "ok": pill("Qualified", "green")}[status]
    cls = {"nogo": "out", "rec": "rec", "ok": ""}[status]
    return (f'<div class="sup {cls}">{tag}<div class="n">{e(name)}</div>'
            f'<div class="muted">{e(sub)}</div><div class="m">'
            f"<div>Score<b>{score:.0f}</b></div><div>Volume<b>{e(volume)}</b></div>"
            f"<div>Price<b>{e(price)}</b></div></div></div>")


def grid2(cards: list[str]) -> str:
    return f'<div class="grid2">{"".join(cards)}</div>'


def status_bar(status: str, text: str) -> str:
    tone = {"blocked": "red", "above": "red", "in_range": "amber", "at_target": "green",
            "no_quote": "gray", "no_anchor": "gray"}.get(status, "gray")
    label = {"blocked": "Do not negotiate", "above": "Above walk away", "in_range": "In range",
             "at_target": "At target", "no_quote": "No quote yet", "no_anchor": "No anchors"}[status]
    bg, fg, border = TONES[tone]
    return (f'<div class="att" style="background:{bg};border-color:{border}">'
            f'{pill(label, tone)}<div class="d" style="margin-top:6px;font-size:14px;color:#344054">'
            f"{e(text)}</div></div>")


def price_cards(unit: str, quote, opening, target, walk) -> str:
    def m(v):
        return "ask" if v is None else (f"${v:,.2f}" if v < 10 else f"${v:,.0f}")
    cards = [("Their quote", m(quote), "what they list", "red" if quote and walk and quote > walk else ""),
             ("Opening offer", m(opening), "first number you say", "orange"),
             ("Target", m(target), "where you want to land", "green"),
             ("Walk away", m(walk), "above this, move on", "red")]
    out = []
    for label, v, sub, tone in cards:
        color = TONES[tone][1] if tone else "#1D2433"
        out.append(f'<div class="kpi"><div class="l">{e(label)} / {e(unit)}</div>'
                   f'<div class="v" style="color:{color}">{e(v)}</div><div class="s">{e(sub)}</div></div>')
    return f'<div class="prices">{"".join(out)}</div>'


def price_ladder(quote, opening, target, walk) -> str:
    pts = [v for v in (quote, opening, target, walk) if v]
    if len(pts) < 2:
        return ""
    lo, hi = min(pts) * 0.85, max(pts) * 1.12
    pos = lambda v: (v - lo) / (hi - lo) * 100  # noqa: E731
    marks = [("Opening", opening, ORANGE), ("Target", target, TONES["green"][2]),
             ("Walk away", walk, TONES["red"][2])]
    if quote:
        marks.append(("Their quote", quote, INK))
    html_marks = "".join(
        f'<div class="mk" style="left:{pos(v):.1f}%"><div class="lb">{e(l)}</div>'
        f'<div class="pin" style="background:{c}"></div><div class="vl">${v:,.0f}</div></div>'
        for l, v, c in marks if v)
    return (f'<div class="ladder" style="--t:{pos(target):.1f}%;--w:{pos(walk):.1f}%">'
            f'<div class="rail"></div>{html_marks}</div>')


def lever(kind: str, title: str, detail: str) -> str:
    tone = {"say": "orange", "check": "gray", "internal": "gray"}[kind]
    tag = {"say": "Use in the call", "check": "Do first", "internal": "Keep internal"}[kind]
    border = TONES[tone][2]
    return (f'<div class="lev" style="border-left-color:{border}">{pill(tag, tone)} '
            f'<span class="t">&nbsp;{e(title)}</span><div class="d">{e(detail)}</div></div>')


def terms_list(terms: list[str]) -> str:
    return '<div class="terms">' + "".join(f"<div>☐ &nbsp;{e(t)}</div>" for t in terms) + "</div>"
