# Preserved v1 project requirements

The following v1 project-specific requirements are retained as baseline detail only where they are not superseded by v2. If wording conflicts, v2 wins.

Document 1 — C9 RetakeLab (Category 1: VAL/GC)
1.1 One-line definition
A post-plant retake decision tool: given a VALORANT post-plant state and the defenders' remaining utility, compute whether the retake is viable, what utility budget it requires, and — on eco rounds — which utility must be conserved for the next buy.

1.2 Non-goals (do not implement)
Draft or agent-composition tools.

Pre-plant utility placement heatmaps (this is the crowded lane we are deliberately avoiding).

Live in-game tracking or screen capture.

Video/CV analysis of gameplay.

Player rating or MVP scoring.

Full-round win probability (post-plant segment only).

Any "scouting database" browsing UI.

1.3 Data contract
GridAdapter exposes exactly three methods:

python
def list_series(league: str, season: str) -> list[SeriesRef]
def get_rounds(series_id: str) -> list[RoundRecord]
def get_economy(series_id: str) -> list[BuyRecord]
Normalized internal schema — the agent must implement this and not depend on GRID field names anywhere outside src/adapter/:

python
class RoundRecord(BaseModel):
    round_id: str
    map: str                    # "Ascent" | "Bind" | "Haven" | ...
    site: str                   # "A" | "B" | "C"
    spike_planted: bool
    plant_time_sec: float
    round_time_sec: float
    attackers_alive_at_plant: int      # 1..5
    defenders_alive_at_plant: int      # 1..5
    defuse_kits: int                    # 0..defenders_alive
    utility_remaining: dict[str, int]   # {"smoke":0..2,"flash":0..4,"recon":0..2,"molly":0..2}
    ultimates_available: int
    plant_cluster: int | None           # filled by FR-3
    retake_won: bool                    # label
    synthetic: bool
Fixture requirement: ship data/fixtures/rounds_sample.json with ≥ 400 labeled rounds and a header block {"synthetic": true|false, "dataset_id": "...", "n": 400, "source": "..."}. If real GRID data is unavailable, the fixture must be labeled "synthetic": true per R4.

1.4 Functional requirements
FR-1 — Data adapter
Implement FixtureAdapter (reads bundled JSON) and GridAdapter (stub raising NotConfigured unless credentials + verified schema are supplied). Selection via --source fixture|grid, default fixture.
AC: App runs with --source fixture --offline; --source grid without config exits with a clear message, not a traceback.

FR-2 — State bucketing
Bucket each round by (map, site, attackers_alive, defenders_alive). Buckets with n < 30 are marked low_confidence=True.
AC: tests/test_bucketing.py asserts the low-confidence flag is set for a fixture bucket with n=12.

FR-3 — Plant cluster assignment
Assign plant_cluster using k-means, k=4, random_state=42, features = normalized (x, y) plant coordinates. If coordinates are absent from the data, set plant_cluster = None and drop the feature — do not invent coordinates.
AC: Running twice yields identical cluster labels (determinism test).

FR-4 — Retake win-probability model
Logistic regression, features exactly:
attackers_alive, defenders_alive, defuse_kits, smoke, flash, recon, molly, ultimates_available, spike_time_remaining_bucket (bucket = t<15, 15–30, 30–45, >45).

Training is an offline script src/core/train.py, 5-fold CV, reports ROC-AUC and Brier score to docs/methodology.md.

Coefficients serialized to model.json. Inference is pure arithmetic from model.json.

No retraining at runtime. No deep learning. No feature engineering beyond the list above.
AC: predict(state) is deterministic and returns (p, confidence, n_bucket); if n_bucket < 30 it returns (None, "INSUFFICIENT DATA").

FR-5 — Utility threshold solver
Given a post-plant state, enumerate all subsets of the defender's available utility inventory (max 8 items → ≤ 256 subsets; if more, cap and report TRUNCATED). For each subset, compute p via FR-4. Report:

minimal_viable_set: smallest subset with p >= 0.50 (threshold from parameters.json, default 0.50)

If none reaches threshold: output "NO VIABLE RETAKE — CONSERVE UTILITY"
AC: Solver returns a set of size ≤ available inventory; test asserts the returned set's p ≥ threshold and that removing any single item drops p below threshold.

FR-6 — Eco-round utility conservation advisor
Requires BuyRecord with credits_spent, credits_remaining, utility_bought.

Cost table utility_costs.json must cite a source URL and patch version. If no source is available, mark "source": "design" per R5.

Compute for each utility purchase: now_gain = P(round_win | bought) - P(round_win | not bought) (empirical from fixtures, same bucket) and next_gain = P(next_round_win | credits_remaining - cost) - P(next_round_win | credits_remaining) (empirical).

Output ratio now_gain / next_gain; if next_gain == 0, output "UNBOUNDED".
AC: Every ratio renders with n= for both empirical terms. If either term has n < 30, output INSUFFICIENT DATA (R7).

FR-7 — Opponent post-plant profiler
Aggregate fixture rounds by opponent_id, map, site. Report top-2 most frequent utility-usage patterns (from utility_remaining at plant, binarized) with frequency and n.
AC: Frequencies for a given opponent/map/site sum to ≤ 1.0 and each carries n.

FR-8 — Coach card export
Emit Markdown per opponent to out/cards/<opponent_id>.md using a fixed template:

text
# <Opponent> — <Map> <Site>
## Retake Trigger
If <attackers_alive>/<defenders_alive> and utility ≥ <minimal_viable_set>:
   RETAKE (p=<p>, n=<n>)
Else: CONSERVE
## Eco Rule
<utility item>: <CONSERVE|SPEND> — now_gain=<..> (n=..), next_gain=<..> (n=..)
## Opponent Tendency
<pattern> (<freq>%, n=<n>)
## Provenance
dataset_id=<..> generated=<UTC> model=<hash of model.json>
AC: A test parses the generated card and asserts every n= token is an integer and dataset_id is present.

FR-9 — Dashboard
Single screen: opponent selector → map/site selector → state inputs (alive counts, utility checkboxes, spike timer) → outputs: p with confidence badge, minimal viable set, eco rule, tendency card. Every output shows n= inline.

FR-10 — Reproducibility CLI
python -m src.cli --source fixture --out out/ regenerates all cards deterministically.

1.5 Drift guardrails for the AI agent
The agent must refuse to: add a draft tool, add heatmaps, add player ratings, add a database that is not fixture-derived, add any feature not listed in FR-1..FR-10, or introduce a model more complex than logistic regression.

1.6 Test plan
Test	Asserts
test_offline_runs	Full pipeline with no network
test_determinism	k-means + inference byte-identical across runs
test_low_confidence	n<30 → INSUFFICIENT DATA
test_threshold_minimality	Returned subset is minimal
test_provenance	Every card number has n= and dataset_id
test_no_network	Adapter raises on accidental HTTP