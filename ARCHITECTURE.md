# Anticipatory Commerce Architecture (AgentX — Challenge 1)

This repository implements a streaming, word-by-word anticipatory shopping agent for **Techfest IIT Bombay × Rezolve AI (Problem Statement 1)**. As words arrive one at a time, the agent maintains structured slot beliefs, resolves mid-request corrections and Hinglish expressions, searches within a strict per-request search budget, and commits early only when wrong-commit risk is near zero.

---

## 1. End-to-End System Flow

```mermaid
flowchart LR
    W["Streamed Word"] --> SM["SlotStateMachine (5 slots + guard flags)"]
    SM --> CP["Local Cache Check (SearchClient)"]
    CP -->|"Superset cache hit"| SC["Local Candidate Scoring"]
    CP -->|"Cache miss"| SP["Search Gate (CommitPolicy + CatalogPriors)"]
    SP -->|"Budget OK & selective"| RS["Counted Search (Local or Rezolve Labs)"]
    RS --> SC
    SC --> CG["Risk-Gated Early Commit"]
    CG -->|"Safe unique match"| OUT["Emit commit + live filters"]
    CG -->|"Wait"| FIL["Emit live filters only"]
```

---

## 2. Module Responsibilities

| File | Responsibility |
|---|---|
| [`agent.py`](agent.py) | `Agent` entrypoint (`start`, `observe`, `finish`) compatible with [`DATA/evaluate.py`](DATA/evaluate.py). |
| [`anticommerce/catalog_priors.py`](anticommerce/catalog_priors.py) | Transiently reads [`DATA/catalogue.csv`](DATA/catalogue.csv) at startup for vocabularies, valid sizes per category, and aggregate group-selectivity priors (no `product_id`s or rows retained). |
| [`anticommerce/lexicon.py`](anticommerce/lexicon.py) | Synonym maps (categories, compound/Hinglish colours, apparel & shoe/waist sizes), English/Hindi number-word evaluator (`saadhe`, `dhai`, `dedh`, `sau`, `hazaar`, `0.8k`), correction cues, and closing cues. |
| [`anticommerce/state_machine.py`](anticommerce/state_machine.py) | Streaming finite-state parser tracking slots (`category`, `colour`, `size`, `brand`, `max_price`), negations, non-destructive slot overrides, multi-word modifier buffers, and closing-tail detection. |
| [`anticommerce/search_client.py`](anticommerce/search_client.py) | Budgeted remote search client (`tools.search` locally or Rezolve Labs API with `tools.record_search(1)`) plus non-truncated superset candidate caching. |
| [`anticommerce/commit_policy.py`](anticommerce/commit_policy.py) | Decides when to spend a remote search and when an early commit passes all safety gates. |
| [`rezolve_setup.py`](rezolve_setup.py) | 3-step Rezolve Labs Knowledge Base creation, `catalogue.csv` upload, and readiness poller. |
| [`run_eval.py`](run_eval.py) | Configurable benchmark runner (`--max-wasted-searches`, `--commit-mode`, `--backend`). |
| [`trap_test.py`](trap_test.py) | Adversarial trap-stream stress tester (mid-reversals, end-reversals, negations, late constraints, unseen Hinglish). |

---

## 3. Core Design Choices

### 3.1 Streaming Slot State Machine & Non-Destructive Overrides
- **Five tracked slots:** `category`, `colour`, `size`, `brand`, `max_price`.
- **Non-destructive corrections:** Cues like `"no wait"`, `"actually"`, `"sorry, I meant"`, `"change that to"`, `"make that"`, `"oops"`, `"or rather"`, `"nahi"`, and `"matlab"` set `in_correction=True` and overwrite **only** the newly mentioned slot (preserving all other slots). When a category change happens (e.g., `shirt` → `dress`), `size` is preserved unless incompatible with the new category.
- **Negation handling:** `"not <X>"` (distinct from `"not more than <price>"`) and `"<NEW> instead of <OLD>"` add `<OLD>` to per-slot `negated` exclusions without overwriting `<NEW>`.
- **Compound & Hinglish resolution:** Protects multi-word phrases (`"navy blue"` → `navy`, `"olive green"` → `olive`, `"running sneakers"` → `running shoes`, `"casual shoes"` → `sneakers`, `"Kesar Loom"`), Hindi colours (`kaala`, `laal`, `gulabi`, `bhura`, `safed`, `neela`, `hara`, `peela`), Hindi sizes (`das number`), and Hindi prices (`pandrah sau se kam`, `satrah sau ke andar`, `saadhe teen hazaar`, `dhai hazaar tak`).
- **Live speculative budget updates:** Valid spoken budgets (`"one thousand"` → `1000`, extending silently to `1500` on `"five hundred"`) update `slots["max_price"]` immediately for accurate telemetry while keeping `price_pending=True` until complete.

### 3.2 Remote-Store Compliance & Search-Budgeted Local Pool
- **Strict remote-store compliance:** `CatalogPriors` discards all CSV rows inside `__init__` after computing field vocabularies and aggregate group sizes; runtime product retrieval relies **exclusively** on counted searches (`tools.search` or Rezolve Labs + `tools.record_search(1)`).
- **Superset candidate caching:** Because `catalogue.csv` has at most 12 products per `(category, colour, size)` tuple, a single search with `k=25` is non-truncated (`len(hits) < 25`). Subsequent constraints (`brand`, tighter `max_price`, negations) filter that cached pool locally at **zero extra search cost**.
- **Configurable wasted-search cap (`--max-wasted-searches`):** Enforces `searches_used <= 1 + max_wasted_searches` per request, holding 1 search in reserve for `finish()` whenever `max_wasted_searches >= 1` so late reversals always recover cleanly.

### 3.3 Risk-Gated Early Commit
Because each wrong commit incurs a **`-1.0` penalty** (wiping out ~15 successful early commits), `CommitPolicy` commits early in default `conservative` mode only when **all** of these hold:
1. A non-truncated search returned **exactly 1 matching product** (`len(candidates) == 1`).
2. No correction, negation, pending budget phrase, or unfinished multi-word modifier is active.
3. Core distinguishing slots (`category`, `colour`, and `size` for sized categories) are filled.
4. The shopper has entered an occasion, recipient, or politeness closing tail (`"for a wedding"`, `"for my brother"`, `"as a gift"`, `"if you have it"`, `"nothing too flashy"`, `"need it this week"`, `"thank you"`, `"chahiye"`, etc.), after which reversals do not occur.

An optional `--commit-mode balanced` adds a 2-word stability lag trigger (`words_since_slot_change >= 2`, no sentence-ending period) after 4+ slots are filled.

---

## 4. Rezolve Labs Integration

- **Capabilities used:**
  1. **Managed Knowledge Retrieval:** [`rezolve_setup.py`](rezolve_setup.py) creates a Knowledge Base, uploads [`DATA/catalogue.csv`](DATA/catalogue.csv), and polls document status until `"ready"`.
  2. **Semantic Product Search:** [`SearchClient`](anticommerce/search_client.py) queries `POST https://api.rezolvelabs.com/api/v1/product-discovery/search` (translating `max_price` to `price_lte`, checking `hasMore` for truncation, and always calling `tools.record_search(1)`) whenever `REZOLVE_API_KEY` and `REZOLVE_KB_ID` are configured, falling back cleanly to `tools.search()` offline.

---

## 5. Measured Evaluation Results

### 5.1 `DATA/dev.jsonl` (300 requests)

| Configuration | Accuracy | Wrong Commits | Earliness | Searches / Req (Wasted) | Latency / Word | Score |
|---|---:|---:|---:|---:|---:|---:|
| Baseline (`DATA/evaluate.py`) | 0.527 | 0 | 0.0% | 1.53 (0.53) | 0.00 ms | **20.0** |
| Ours (`conservative`, `max_wasted=2`, default) | **1.000** | **0** | 5.1% | 1.08 (0.08) | 0.05 ms | **42.9** |
| Ours (`conservative`, `max_wasted=1`) | **1.000** | **0** | 4.8% | 1.08 (0.08) | 0.05 ms | **42.7** |
| Ours (`conservative`, `max_wasted=0`) | **1.000** | **0** | 5.1% | **1.00 (0.00)** | 0.03 ms | **43.0** |
| Ours (`balanced`, `max_wasted=2`) | **1.000** | **0** | 5.2% | 1.09 (0.09) | 0.06 ms | **42.9** |

Final-word slot accuracy on `dev.jsonl` (300/300): `category=1.00`, `colour=1.00`, `size=1.00`, `brand=1.00`, `max_price=1.00`.

### 5.2 Adversarial Trap-Stream Suites (`trap_test.py`, 200 requests)

| Trap Suite (`n=40` each) | Accuracy (Ours / Baseline) | Wrong Commits | Earliness | Searches (Max Wasted) | Score (Ours / Baseline) |
|---|---:|---:|---:|---:|---:|
| `mid_reversal` | **1.000** / 0.500 | **0** | 4.3% | 1.23 (1) | **42.1** / 19.2 |
| `end_reversal` | **1.000** / 0.500 | **0** | 2.1% | 1.85 (1) | **39.6** / 19.0 |
| `negation_override` | **1.000** / 0.225 | **0** | 4.8% | 1.00 (0) | **42.9** / 6.6 |
| `late_constraint` | **1.000** / 0.525 | **0** | 8.3% | 1.00 (0) | **45.0** / 19.5 |
| `hinglish_stress` | **1.000** / 0.075 | **0** | 8.7% | 1.00 (0) | **45.2** / 3.0 |
| **Overall (200 traps)** | **1.000** | **0** | **5.6%** | **1.22** | **42.9** |

---

## 6. Launching the Visual Demo (`demo_ui`)

An interactive **Brutalist Radar & Forensic Suspect-Board** demo lives in [`demo_ui/`](demo_ui/server.py) and runs purely on Python 3.9+ standard library (`http.server`) plus zero-build HTML/CSS/JS—without modifying `agent.py`, `anticommerce/`, or `DATA/`:

```bash
python demo_ui/server.py          # starts http://127.0.0.1:8765
python demo_ui/server.py --open   # optional: auto-opens your browser
```

- **100% Local Execution:** Every demo session forces `Agent(..., backend="local")` so all streaming steps run locally through `tools.search()` (`DATA/search.py`) with zero external API calls.
- **4 Synchronized Forensic Modules:**
  1. **Top Telemetry & Scoreboard Bar:** Live comparison (`42.9` vs `20.0` baseline), configurable `max_wasted_searches` (`0–5`), and `Play / Pause / Step +1 / Reset / Speed` controls.
  2. **Kinetic Word Hammer & Reversal Fuse:** Streams words onto center stage alongside live `in_correction`, `pending_negation`, `in_unfinished_modifier`, `price_pending`, and `in_closing_tail` fuse cells explaining *why* the Commit Gate holds or fires early.
  3. **1,074-Node Catalog Suspect Constellation + Locked Specimen Card:** HTML5 Canvas visual aid (`Catalog Topology Map — Visual Aid Only`) paired with the winning SKU card and side-by-side `BaselineAgent` verdict.
  4. **5-Slot Patch Channels & Live Trap-Injection Deck:** Displays active slot locks, strikethrough ghost pills on overridden values, live Search Budget meter, curated `dev.jsonl` / `trap_test.py` presets, custom inputs, mid-stream `+ "no wait, white"` / `+ "under 900"` / `+ "actually large"` trap buttons, and `.jsonl` trace export.

