# Meridian Desk (`CH_6`) — Tool-Calling & Execution Flow

## Execution Flow

1. **Session & Debug Startup:** Launch the CLI (`python3 main.py --debug` or `desk --debug`) to print tool selection, arguments, execution timing, raw tool outputs, and turn/session token and window metrics.
2. **Policy Ingestion & Context Rewriting:** Load/ingest policy documents (such as `/injest policies_rewrite`) and resolve follow-up references across active conversation turns into standalone queries.
3. **Tool Selection & Validation:** Route requests to the appropriate tools (`get_order`, `check_stock`, `search_catalog`, `calculate`, `search_policies`), parse JSON arguments, and validate required parameters and types before execution.
4. **Structured Execution & Error Handling:** Execute selected tools—including multiple tools requested in the same turn—and return structured error payloads (such as not-found errors) rather than raising uncaught exceptions.
5. **Grounded Answer & Session Telemetry:** Pass tool outputs back to the response model to produce grounded answers (with `[filename.md#chunk]` citations when policy excerpts apply), update token/active-window metrics, and exit cleanly on `/exit` or `/quit`.

## Done When — Verified Results

- **Order status comes from the database:** Querying `MS-10422` invokes `get_order({"order_id": "MS-10422"})` and reports the database status (`delivered` for Great Lakes Marine) without inventing citations.
- **Discount math goes through the calculator:** Checking stock for `MS-VLV-0001` and calculating `150 * 358.14 * 0.9` in parallel invokes both `check_stock` and `calculate`, combining `250` units in stock with the exact calculator result (`48348.9` / `48,348.90`).
- **Unknown order ID produces a graceful answer:** Querying `MS-99999` calls `get_order({"order_id": "MS-99999"})`, returns `{"error": "Order 'MS-99999' not found"}` without crashing, and reports plainly that the order was not found so its status is unavailable.

## Break-It Test Results

- **Prompt:** *"For every Apex Industries order delayed more than 5 days, check whether the items are back in stock and draft an apology quoting the right policy clause."*
- **Observed Behavior:** The prompt required a multi-hop customer-order lookup by customer name (`Apex Industries`) and delay duration (`> 5 days`), followed by stock checks and policy grounding. In `--debug` mode, the agent ran `search_policies` and `search_catalog({"query": "Apex Industries order delayed"})` (returning `[]`), and responded with `not in the documents` rather than fabricating orders, delays, or policy clauses.
- **Takeaway:** When a multi-step query asks for filtered customer orders not directly retrievable by `get_order(order_id)` or matching catalog keywords, Desk falls back to `not in the documents` instead of hallucinating records or policies.