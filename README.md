# 📦 Request to Supply

**From a customer data request to a sourcing decision in minutes, not a day.**

Built by Sourabh More for the Abaka AI Data Acquisition role.

```
Customer request ──► 1 Parse ──► 2 Radar ──► 3 Sample Triage ──► 4 Rights Check ──► 5 Supply Brief
 "2,000 hrs of      structured   ranked,     quality, dupes,     license flags      GO / CONDITIONAL GO
  egocentric        spec         qualified   privacy, metadata   with quoted        / NO GO, coverage,
  kitchen video"                 suppliers   in seconds          clauses            cost, time saved
```

## The bottleneck this targets

Finding suppliers is not the slowest part of data acquisition. **Judging them is.**
For every candidate, someone has to read the website, write an email, open hundreds of
sample files by hand, read the license, and write it all up. That is roughly
**6 hours per request** (editable assumptions in the app), and most of it is repetitive.

Request to Supply automates the judging and keeps a person in charge of the decisions.

## What you see

* **Decision banner:** GO, CONDITIONAL GO or NO GO, with the reason, before any clicking
* **Five key numbers:** qualified coverage, estimated cost vs budget, sample verdict, license verdict, time saved
* **Needs your attention:** blockers in red at the top, then open items grouped by who acts on them (Legal, Supplier, You)
* **What to do next:** the ruled out supplier is tagged NO GO and the next best one is marked Recommended next
* **Negotiation Prep:** opening offer, target and walk away price from the customer budget and your
  margin, a price ladder, the money at stake, leverage points pulled from the checks, must have terms,
  and a draft email. It prepares you for the call; the negotiation stays with a person
* **Printable decision brief:** one click download, ready to print to PDF and attach to an email

Ruling out a supplier removes its volume and price from coverage and cost. In the demo that
makes the estimate move over the customer's budget, and the app flags it on its own.

## What each step does

| Step | What it does | Why it matters |
|---|---|---|
| **Parse** | Turns a free text request into a spec: modality, volume, unit, regions, license needs, budget, deadline, and 5 search angles | Everyone works from the same definition of "what the customer wants" |
| **Radar** | Finds suppliers (live: Claude with web search), scores each one transparently (40% fit, 25% scale, 20% license, 15% contactability), excludes unusable ones *visibly*, normalizes quotes to price per unit, drafts personalized outreach | Ranked shortlist instead of a pile of tabs |
| **Sample Triage** | Checks every file in a supplier sample: corrupt files, resolution, blur, exact duplicates (md5), near duplicates (perceptual hash), faces, GPS in EXIF, video fps and duration, manifest completeness, license file | Catches padding, privacy exposure and missing provenance before anyone opens a file |
| **Rights Check** | Flags AI training use, commercial use, derivatives, redistribution, consent, personal data, exclusivity, revocation. Every flag quotes the clause | Legal reviews in minutes. A first pass, not legal advice |
| **Supply Brief** | One page decision: recommendation, shortlist, qualified coverage, estimated cost vs customer budget, triage and license results, time saved, next actions | What a lead needs to say yes or no |

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Click **Run the full demo in one click**. No API key needed: demo mode runs fully offline
with clearly labelled demo suppliers and a generated sample folder.

**Live mode** (real supplier search with Claude and web search):

```bash
export ANTHROPIC_API_KEY=sk-ant-...      # Windows PowerShell: $env:ANTHROPIC_API_KEY="..."
streamlit run app.py
```

Optional: `R2S_MODEL` to change the model. Any live call that fails falls back to the
offline path, so a demo never dies on stage.

**Tests:** `pytest -q` (19 tests, including "every planted problem is caught",
"clean files produce no false positives" and "user text in the brief is escaped").

## The demo sample

`scripts/make_demo_sample.py` builds a realistic but flawed supplier sample with known
problems planted: 3 exact duplicates, 2 near duplicates, 3 blurry frames, 2 low resolution
files, 1 corrupt file, 2 photos with GPS coordinates, 1 short 10 fps video, a manifest
with no `consent_id` column, and research only terms. Triage catches all of them.

## Design decisions

* **Gates, not averages.** A sample can score 88/100 and still have 16% duplicates and
  no consent trail. Blockers and warnings decide PASS, REVIEW or REJECT; the score is
  shown but never hides a serious problem.
* **Coverage counts only qualified suppliers.** A big research only dataset makes the
  numbers look great and is useless commercially. It stays visible, marked excluded.
* **Believable time savings.** The "with tool" time includes a person reviewing every
  supplier, every flag and every email. Baseline minutes are editable in the sidebar.
* **Drafts, not sends.** Outreach is drafted for review. Sending stays a human decision.
* **Every flag shows its evidence.** Quoted clauses, file names and duplicate thumbnails,
  so nobody has to trust a black box.

## What I would build next

1. Track negotiation outcomes per supplier to learn real market prices over time
2. Supplier records in a database (or Airtable) with outreach status and reply tracking
3. Reply classifier: interested, pricing, not now, wrong person, opted out
4. Content relevance check with an embedding model: is this video actually first person kitchen footage?
5. Triage for audio (SNR, clipping, language ID) and text (dedupe, PII, language)
6. Supply coverage dashboard across all open customer requests to show where to source next

## Project layout

```
app.py                     Streamlit UI (decision banner, 5 tabs, one click demo)
r2s/actions.py             decision, attention list with owners, printable brief
r2s/negotiate.py           negotiation prep: price anchors, leverage, terms, draft email
r2s/ui.py                  branded UI components (orange and white theme)
r2s/parser.py              request to spec (LLM or rules)
r2s/radar.py               supplier search, scoring, outreach drafts
r2s/triage.py              sample quality checks and decision gates
r2s/rights.py              license clause triage
r2s/brief.py               supply brief, coverage, cost, time model
r2s/llm.py                 Anthropic API wrapper (web search tool for Radar)
scripts/make_demo_sample.py  flawed demo sample generator
demo_data/                 demo suppliers and license texts
tests/                     pytest suite
```
