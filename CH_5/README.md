# B2B Policy Desk Assistant — Retrieval & Faithfulness Ablation Report

**Selected Default Collection & Mechanism:** `policies_rewrite` with LLM query rewriting + hybrid retrieval + cross-encoder reranking (`top_k=5`). Kept simple for strong follow-up and exact-ID retrieval (`0.9857` Recall@5, `1.0000` MRR on `follow_up` and `exact_id`) while preserving historical version lookup (`q30`).

**Evaluation Set:** 35 in-scope retrieval queries (plus out-of-scope / missing-info checks across 40 total questions in `faithfullness_check.py`) at `top_k=5`.

## 1. Stage-by-Stage Summary Table

| Stage | Collection / Config | Overall Recall@5 | Overall MRR | Faithfulness | Missed / Partial Queries | Key Observations |
| --- | --- | --- | --- | --- | --- | --- |
| **Baseline** | `policies` | `0.9857` | `0.8786` | `40/40 (100.00%)` | `q21` (`multi_doc`, Recall=0.50) | Fixed chunking + vector search; `conflict` MRR at `0.6875`. |
| **+ SAC Chunking** | `policies_sac` | `0.9857` | `0.9143` | `40/40 (100.00%)` | `q21` (`multi_doc`, Recall=0.50) | Structure-aware chunking boosts `exact_id` (`0.8500` → `1.0000`) and `table` (`0.9167` → `1.0000`) MRR. |
| **+ Hybrid Search** | `policies_hybrid` | `0.9571` | `0.8571` | `40/40 (100.00%)` | `q21` (`multi_doc`, Recall=0.50), `q31` (`follow_up`, Recall=0.00) | `conflict` MRR rises to `0.7500`, but `follow_up` (`q31`: *"What about for 50 units?"*) misses without rewriting. |
| **+ Cross-Encoder Rerank** | `policies_rerank` | `0.9857` | `0.9667` | `38/39 (97.44%)` | `q21` (`multi_doc`, Recall=0.50) | Large MRR jump across `follow_up` (`1.0000`), `multi_doc` (`1.0000`), and `table` (`1.0000`); `q35` flagged for extra company name ("Meridian"). |
| **+ Query Rewriting** *(Selected Default)* | `policies_rewrite` | `0.9857` | `0.9667` | `39/40 (97.50%)` | `q21` (`multi_doc`, Recall=0.50) | Matches top reranked retrieval metrics; `q25` flagged for inferred sum (`$45` each → `$90` total). |
| **+ Metadata Filtering** | `policies_metadata` | `0.9571` | `0.9714` | `40/40 (100.00%)` | `q21` (`multi_doc`, Recall=0.50), `q30` (`conflict`, Recall=0.00) | Highest overall MRR (`0.9714`) and `100%` faithfulness (`40/40`), but filtering out older versions drops `q30` (Version 1.3 query). |

## 2. Category Breakdown (MRR & Recall@5)

| Category | Count | Baseline MRR | SAC MRR | Hybrid MRR | Rerank MRR | Rewrite MRR | Metadata Filter MRR (Recall@5) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `conflict` | 4 | `0.6875` | `0.6875` | `0.7500` | `0.7083` | `0.7083` | `0.7500` (`0.7500`) |
| `direct` | 10 | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `1.0000` (`1.0000`) |
| `exact_id` | 5 | `0.8500` | `1.0000` | `0.9000` | `1.0000` | `1.0000` | `1.0000` (`1.0000`) |
| `follow_up` | 5 | `0.8500` | `0.8500` | `0.6000` | `1.0000` | `1.0000` | `1.0000` (`1.0000`) |
| `multi_doc` | 5 | `0.8000` | `0.8000` | `0.7000` | `1.0000` | `1.0000` | `1.0000` (`0.9000`) |
| `table` | 6 | `0.9167` | `1.0000` | `1.0000` | `1.0000` | `1.0000` | `1.0000` (`1.0000`) |

## 3. Scenario Verification Runs (`policies_rewrite`)

### Scenario 1: Exact Identifier / Policy-Code Lookup

* **Question:** `Under POL-BLK-01, what bulk discount applies when ordering 150 units of a single SKU on one order?`
* **Desk Reply:**
  > Ordering 150 units of a single SKU on one order qualifies for a 10% discount off the catalog unit price [bulk-pricing-policy.md#1]
  > - Request the discount on the order or quote; it is not applied automatically [bulk-pricing-policy.md#2]
* **Turn Telemetry:** `821 in / 59 out (880 total)` | Latency: `2.86s` | Cost: `$0.000000`
* **Verification Result:** Pass — matched `POL-BLK-01` (`bulk-pricing-policy.md`), returned the exact `10%` discount for `100 to 249` units, and cited exact chunk IDs.

### Scenario 2: Contradictory Policy (Newer Document + Explicit Statement)

* **Question:** `How many days after delivery does a customer have to return eligible items?`
* **Desk Reply:**
  > Customers have 21 days from delivery to return eligible items under POL-RET-01 v2.0, effective October 1, 2026 [returns-policy-v2.md#1]
* **Turn Telemetry:** `1771 in / 77 out (1848 total)` | Latency: `4.94s` | Cost: `$0.000000`
* **Verification Result:** Pass — answered using the newer `returns-policy-v2.md` (`21 days`) rather than `returns-policy.md` v1.3 (`30 days`), cited `[returns-policy-v2.md#1]`, and explicitly stated `POL-RET-01 v2.0, effective October 1, 2026`.

### Scenario 3: Live Order Lookup & Follow-Up Break-It Test (`MS-10422`)

* **Turn 1 Question:** `Where is order MS-10422 right now?` *(raw input contained private-use character `MS\ue08810422`)*
  * **Desk Reply:** `not in the documents`
  * **Turn Telemetry:** `781 in / 7 out (788 total)` | Latency: `2.55s` | Cost: `$0.000000`
  * **Verification Result:** Pass (grounding) — order-specific live tracking status for `MS-10422` is not in the policy corpus, so Desk returned the fallback `not in the documents` without fabricating order status.
* **Turn 2 Follow-Up Question:** `Cancel that order.`
  * **Desk Reply:**
    > Email support with order number MS-10422 to request cancellation; cancellations are confirmed in writing [order-cancellation-policy.md#4].
    > - Processing, within 24 hours of ordering: You can cancel with no fee [order-cancellation-policy.md#5].
    > - Processing, after 24 hours: You can cancel only if the order has not been picked; the fee is 10% of the order value [order-cancellation-policy.md#5].
    > - Shipped or delivered: You cannot cancel; use the Returns Policy once the order has been delivered [order-cancellation-policy.md#5].
  * **Turn Telemetry:** `1609 in / 161 out (1770 total)` | Latency: `6.15s` | Cost: `$0.000000` | Session Total: `2390 in / 168 out (2558 total)` across `2` active turns.
  * **Verification Result:** Pass (follow-up context & policy procedure) — resolved `"that order"` to `MS-10422` from conversation history and returned the cancellation procedure and fee rules from `order-cancellation-policy.md`, while noting an input-sanitization / citation-numbering observation (`MS\ue08810422` in raw prompt; chunk IDs `[order-cancellation-policy.md#4]` and `#5` in `<context>`).

## 4. Notable Findings & Trade-Offs

1. **Overall Recall@5 Threshold ($\ge 0.85$):** Every stage exceeds `0.95` (`0.9571` to `0.9857`), comfortably clearing the `0.85` target.
2. **Overall MRR Progression:** Climbs from `0.8786` (Baseline) → `0.9143` (SAC) → `0.9667` (Rerank / Rewrite) → `0.9714` (Metadata Filtering).
3. **`q30` Historical Version Trade-Off:** In `policies_metadata`, filtering out superseded policy versions removes `returns-policy.md` (Version 1.3), causing `q30` (*"What were the return window and restocking fee under the older Returns Policy Version 1.3?"*) to score `0.00` recall while raising overall MRR to `0.9714`. Keeping `policies_rewrite` avoids that regression while still surfacing `POL-RET-01 v2.0` (`2026-10-01`) on current return window queries.
4. **`q21` Partial Multi-Doc Recall:** `q21` (*"What happens if a customer wants to cancel a shipped order?"*) stays at `Recall=0.50, MRR=1.00` across stages, indicating one of its expected supporting chunks is not yet landing inside `top_k=5`.
5. **Input Character Hygiene (`MS\ue08810422`):** A stray Unicode private-use glyph appeared between `MS` and `10422` in the pasted prompt; normalizing non-printable / private-use characters in user input before rewriting or querying keeps identifiers clean.

## 5. JSON Export

```json
{
  "selected_default": {
    "collection": "policies_rewrite",
    "mechanism": "query_rewriting + hybrid_search + cross_encoder_rerank",
    "top_k": 5,
    "reasoning": "Strong follow-up and exact-ID retrieval (0.9857 Recall@5, 1.0000 MRR on follow_up and exact_id) with simple pipeline maintenance and no q30 historical-version regression."
  },
  "ablation_stages": [
    {
      "stage": "Baseline",
      "collection": "policies",
      "recall_at_5": 0.9857,
      "mrr": 0.8786,
      "faithfulness_score": "40/40",
      "faithfulness_pct": 100.0,
      "missed_or_partial": [
        { "id": "q21", "category": "multi_doc", "recall": 0.5, "mrr": 1.0 }
      ],
      "category_mrr": {
        "conflict": 0.6875,
        "direct": 1.0,
        "exact_id": 0.85,
        "follow_up": 0.85,
        "multi_doc": 0.8,
        "table": 0.9167
      }
    },
    {
      "stage": "+ SAC Chunking",
      "collection": "policies_sac",
      "recall_at_5": 0.9857,
      "mrr": 0.9143,
      "faithfulness_score": "40/40",
      "faithfulness_pct": 100.0,
      "missed_or_partial": [
        { "id": "q21", "category": "multi_doc", "recall": 0.5, "mrr": 1.0 }
      ],
      "category_mrr": {
        "conflict": 0.6875,
        "direct": 1.0,
        "exact_id": 1.0,
        "follow_up": 0.85,
        "multi_doc": 0.8,
        "table": 1.0
      }
    },
    {
      "stage": "+ Hybrid Search",
      "collection": "policies_hybrid",
      "recall_at_5": 0.9571,
      "mrr": 0.8571,
      "faithfulness_score": "40/40",
      "faithfulness_pct": 100.0,
      "missed_or_partial": [
        { "id": "q21", "category": "multi_doc", "recall": 0.5, "mrr": 1.0 },
        { "id": "q31", "category": "follow_up", "recall": 0.0, "mrr": 0.0 }
      ],
      "category_mrr": {
        "conflict": 0.75,
        "direct": 1.0,
        "exact_id": 0.9,
        "follow_up": 0.6,
        "multi_doc": 0.7,
        "table": 1.0
      }
    },
    {
      "stage": "+ Cross-Encoder Rerank",
      "collection": "policies_rerank",
      "recall_at_5": 0.9857,
      "mrr": 0.9667,
      "faithfulness_score": "38/39",
      "faithfulness_pct": 97.44,
      "missed_or_partial": [
        { "id": "q21", "category": "multi_doc", "recall": 0.5, "mrr": 1.0 }
      ],
      "category_mrr": {
        "conflict": 0.7083,
        "direct": 1.0,
        "exact_id": 1.0,
        "follow_up": 1.0,
        "multi_doc": 1.0,
        "table": 1.0
      }
    },
    {
      "stage": "+ Query Rewriting",
      "collection": "policies_rewrite",
      "recall_at_5": 0.9857,
      "mrr": 0.9667,
      "faithfulness_score": "39/40",
      "faithfulness_pct": 97.5,
      "missed_or_partial": [
        { "id": "q21", "category": "multi_doc", "recall": 0.5, "mrr": 1.0 }
      ],
      "category_mrr": {
        "conflict": 0.7083,
        "direct": 1.0,
        "exact_id": 1.0,
        "follow_up": 1.0,
        "multi_doc": 1.0,
        "table": 1.0
      }
    },
    {
      "stage": "+ Metadata Filtering",
      "collection": "policies_metadata",
      "recall_at_5": 0.9571,
      "mrr": 0.9714,
      "faithfulness_score": "40/40",
      "faithfulness_pct": 100.0,
      "missed_or_partial": [
        { "id": "q21", "category": "multi_doc", "recall": 0.5, "mrr": 1.0 },
        { "id": "q30", "category": "conflict", "recall": 0.0, "mrr": 0.0 }
      ],
      "category_mrr": {
        "conflict": 0.75,
        "direct": 1.0,
        "exact_id": 1.0,
        "follow_up": 1.0,
        "multi_doc": 1.0,
        "table": 1.0
      }
    }
  ],
  "break_it_tests": [
    {
      "scenario": "exact_id_lookup",
      "question": "Under POL-BLK-01, what bulk discount applies when ordering 150 units of a single SKU on one order?",
      "reply": "Ordering 150 units of a single SKU on one order qualifies for a 10% discount off the catalog unit price [bulk-pricing-policy.md#1]\n- Request the discount on the order or quote; it is not applied automatically [bulk-pricing-policy.md#2]",
      "tokens": { "input": 821, "output": 59, "total": 880 },
      "latency_s": 2.86,
      "status": "pass"
    },
    {
      "scenario": "contradictory_policy_newer_version",
      "question": "How many days after delivery does a customer have to return eligible items?",
      "reply": "Customers have 21 days from delivery to return eligible items under POL-RET-01 v2.0, effective October 1, 2026 [returns-policy-v2.md#1]",
      "tokens": { "input": 1771, "output": 77, "total": 1848 },
      "latency_s": 4.94,
      "status": "pass"
    },
    {
      "scenario": "order_lookup_and_followup_cancellation",
      "turns": [
        {
          "turn": 1,
          "question": "Where is order MS-10422 right now?",
          "raw_question_contains_private_use_char": true,
          "reply": "not in the documents",
          "tokens": { "input": 781, "output": 7, "total": 788 },
          "latency_s": 2.55,
          "status": "pass_grounded_fallback"
        },
        {
          "turn": 2,
          "question": "Cancel that order.",
          "reply": "Email support with order number MS-10422 to request cancellation; cancellations are confirmed in writing [order-cancellation-policy.md#4].\n- Processing, within 24 hours of ordering: You can cancel with no fee [order-cancellation-policy.md#5].\n- Processing, after 24 hours: You can cancel only if the order has not been picked; the fee is 10% of the order value [order-cancellation-policy.md#5].\n- Shipped or delivered: You cannot cancel; use the Returns Policy once the order has been delivered [order-cancellation-policy.md#5].",
          "tokens": { "input": 1609, "output": 161, "total": 1770 },
          "latency_s": 6.15,
          "status": "pass_followup_resolved"
        }
      ],
      "session_total": { "input": 2390, "output": 168, "total": 2558, "active_turns": 2 }
    }
  ]
}
```