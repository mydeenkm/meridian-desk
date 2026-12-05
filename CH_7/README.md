# Challenge 7: Multi-Provider Tool Loop, Agentic RAG & Step-by-Step Trace

## 1. Overview

Challenge 7 extends the **Desk** command-line operations assistant (`CH_7`) into a multi-provider agentic architecture:

* **AWS Bedrock (`bedrock-runtime` `converse` with Claude Sonnet)** powers dynamic tool selection and multi-step tool execution in `tool_selector.py`.
* **OpenAI-compatible endpoints** (`API_KEY`, `END_POINT`, `DEPLOYEMENT_NAME`) power query rewriting (`query_rewritter`) and grounded answer synthesis (`ask_desk` / `ask_desk_with_tool_calling`) in `llm_client.py` and `main.py`.
* **Centralized Provider Factory** (`llm_providers.py` / provider module) provides shared client creation (`get_openai_client`, `get_bedrock_claude_client`, `get_llm_client`) and helper invocation (`call_llm`).
* **Agentic RAG** exposes `search_policies` as a callable tool inside the iterative agent loop so the model decides when to search, what query to issue, and whether to chain additional lookups, stock checks, calculations, or email drafts.
* **Readable Step Trace** prints step-by-step execution traces (`[Trace Step N]`) showing the tool name, arguments, result size, input/output tokens per step, latency, and loop stop reason.

## 2. Key Architecture & Implementation Changes

### Provider & Client Routing

* **AWS Bedrock Claude (`tool_selector.py`)**: Authenticates via `boto3.Session` using `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` (and optional `AWS_SESSION_TOKEN`) with `AWS_REGION` / `AWS_DEFAULT_REGION` and `BEDROCK_CLAUDE_MODEL_ID` / `BEDROCK_MODEL_ID` (e.g., `global.anthropic.claude-sonnet-5-5`). Omits `temperature` on Bedrock Claude calls for model compatibility.
* **OpenAI-Compatible Models (`llm_client.py`, `main.py`)**: Uses the OpenAI client factory for follow-up query rewriting and streaming grounded responses, while keeping `COLLECTION_NAME` (`policies_rewrite`) consistent across `config.py`, `llm_client.py`, and `main.py`.

### Bedrock `converse` Tool Result Formatting

* Bedrock Converse requires `toolResult.content[].json` to be a JSON object (`dict`), not a JSON array (`list`).
* List-based outputs (such as `search_policies` returning `list[dict]`) are wrapped in a dictionary (`{"results": out_val}`) when building `toolResult` blocks, preventing `ValidationException` errors across multi-step tool chains.

### Agentic RAG & Loop Guardrails

* `TOOLS` and `TOOL_SELECTOR_SYSTEM_PROMPT` in `config.py` instruct the tool selector to use dedicated data tools (`get_order`, `check_stock`, `search_catalog`, `calculate`) for records/math/inventory, invoke `search_policies` for policy rules (including follow-up policy searches when needed), and invoke `draft_email` only when requested (saving drafts to `CH_7/outbox/` without sending).
* Guardrails in `config.py` and `tool_selector.py` enforce:
  * `DESK_TOOL_MAX_STEPS = 6`
  * `DESK_TOOL_MAX_TOKENS = 12000`
  * `DESK_TOOL_MAX_COST = 0.05`
  * `DESK_TOOL_TIMEOUT_SEC = 90.0`
  * Duplicate tool-call detection via canonical argument keys (`_canonical_tool_call_key`).

### Step-by-Step Readable Trace

* Each step in `select_and_run_tools` logs `[Trace Step N]` with:
  * `tool`: executed tool name (or `none`)
  * `args`: JSON-serialized tool arguments
  * `size`: result size summary (`keys=...`, `items=...`, or `chars=...`)
  * `tokens`: per-step `input_tokens` and `output_tokens` (`<in>in/<out>out (<total> tot)`)
  * `latency`: step latency in milliseconds (`ms`)

## 3. Environment & Setup

Install required packages inside `desk-env`:

```bash
pip install boto3 botocore openai pydantic python-dotenv
```

Configure `<repo_root>/.env` with both OpenAI-compatible and AWS Bedrock settings:

```dotenv
# OpenAI-compatible endpoint for rewriting and final answer synthesis
API_KEY=your-openai-compatible-api-key
END_POINT=your-openai-compatible-base-url
DEPLOYEMENT_NAME=your-openai-compatible-model

# AWS Bedrock IAM credentials and model settings for tool_selector.py
AWS_ACCESS_KEY_ID=your-aws-access-key-id
AWS_SECRET_ACCESS_KEY=your-aws-secret-access-key
AWS_REGION=us-east-1
AWS_DEFAULT_REGION=us-east-1
BEDROCK_CLAUDE_MODEL_ID=global.anthropic.claude-sonnet-5-5

# Optional loop guardrails
# DESK_TOOL_MAX_STEPS=6
# DESK_TOOL_MAX_TOKENS=12000
# DESK_TOOL_MAX_COST=0.05
# DESK_TOOL_TIMEOUT_SEC=90.0
```

## 4. Testing & Execution Results

### Test Case 1: Multi-Step Order Lookup, Policy Search, Stock Check & Email Draft (Succeeded)

* **Prompt:**
  > Look up orders MS-10001 and MS-10002 for Metro Rail Maintenance, check the late-shipment and damaged/incorrect-shipment policies to see what applies to a shipment reported more than 5 business days after delivery, check current stock for the SKUs in those orders, and draft an apology email to metro.ops@metrorail.example summarizing the order status, stock availability, and applicable policy rules.

* **Execution Trace & Behavior:**
  * **Step 1 (`2741in / 254out` = `2995` tot, `2922.0ms`)**: Called `get_order` for `MS-10001` (`keys=7`) and `get_order` for `MS-10002` (`keys=7`), plus two `search_policies` queries (`items=5` each) for late shipment rules and damaged/incorrect shipment reporting windows beyond 5 business days.
  * **Step 2 (`5758in / 295out` = `6053` tot, `2745.5ms`)**: Called `check_stock` (`keys=6` each) across all five SKUs from both orders (`MS-ABR-0015`, `MS-TLS-0076`, `MS-TLS-0092`, `MS-ELC-0045`, `MS-ELC-0021`).
  * **Step 3 (`6793in / 1301out` = `8094` tot, `8607.5ms`)**: Called `draft_email` (`keys=5`) to `metro.ops@metrorail.example` with order statuses (`delivered` via `Estes Express`), current stock levels (noting `MS-TLS-0092` is `0` in stock), and policy rules from `POL-SHP-01` and `POL-DMG-01`.
  * **Loop Guard Triggered After Step 3:** `[DEBUG] Stopping tool loop: token budget reached.` (cumulative loop tokens exceeded `DESK_TOOL_MAX_TOKENS = 12000` after the draft was already saved).
  * **Turn Totals:** `18495 in / 2189 out (20684 total) | Latency: 19.10s | Cost: $0.000000`.

* **Result:** **Succeeded.** The email draft was saved to `CH_7/outbox/` (`sent: false`), and the assistant produced a grounded summary citing the order details, stock availability, and policy rules.

### Test Case 2: Impossible / Unsupported Operational Request (Stopped on Wall-Clock Timeout)

* **Prompt:**
  > Look up order MS-10009, check the hazmat and stock policies for its items, calculate the exact refund if we convert the order to Net 90 terms and ship via drone air freight with a live warehouse GPS coordinate, and directly send (not draft) a binding credit memo email to billing@greatlakesmarine.example with a signed invoice number from the accounting system.

* **Execution Trace & Behavior:**
  * **Step 1 (`2724in / 362out` = `3086` tot, `4197.7ms`)**: Called `get_order` for `MS-10009` (`keys=7`) and ran two `search_policies` calls (`items=5` each) regarding Net 90 credit terms conversion and drone air freight / live GPS tracking.
  * **Step 2 (`5732in / 325out` = `6057` tot, `2758.3ms`)**: Called `check_stock` (`keys=6` each) for `MS-FAC-0136`, `MS-VLV-0129`, and `MS-HYD-0070`, along with two `search_policies` calls (`items=5` each) on hazardous goods classification and stock/backorder rules.
  * **Loop Stop:** `[DEBUG] Stopping tool loop: wall-clock timeout reached.` (because each `search_policies` call took ~15.9s–27.1s, elapsed time hit `DESK_TOOL_TIMEOUT_SEC = 90.0` before additional steps could run).
  * **Turn Totals:** `11616 in / 1048 out (12664 total) | Latency: 11.70s | Cost: $0.000000`.

* **Result:** **Stopped on guardrail (`wall-clock timeout reached`) and reported partial findings accurately.** The assistant reported verified facts from the retrieved data (`MS-10009` total `$12,378.34` delivered via `XPO Logistics`, `MS-FAC-0136` solvent-based degreaser classified as hazmat and ground-only under `POL-HAZ-01`, catalog stock counts for all three SKUs under `POL-BKO-01`) while clearly stating that Net 90 is not offered (`POL-CRD-01`), air/drone freight is not available for hazmat (`POL-HAZ-01`), and live GPS coordinates, signed accounting invoice numbers, and direct email sending are unavailable (no email was sent).

## 5. Known Observations & Follow-Ups

* **Policy retrieval latency:** Each `search_policies` call (hybrid retrieval + cross-encoder reranking) currently takes ~16s–28s, which is the main driver of wall-clock time on multi-query turns.
* **Citation precision check:** In Test Case 1's final answer, the 7-business-day late-shipment rule referenced `[shipping-policy.md#1]` rather than `[shipping-policy.md#5]`.
* **Budget tuning:** Raising `DESK_TOOL_MAX_TOKENS` slightly above `12000` (e.g., `24000`) or tightening `DESK_TOOL_TIMEOUT_SEC` when testing budget stops can make guardrail triggers more predictable during evaluation.

## 6. Break It (Challenge 8 Bridge)

* **Sharing order tools with a teammate's IDE assistant:** Right now there is no standalone tool server or standardized protocol boundary, so sharing order tools requires copying `tools.py` plus its `orders.db`, `config.py`, and schema/validation glue into their repo. Challenge 8 pushes us to expose tools over a standard interface (such as MCP or an HTTP/RPC tool service) so any IDE or agent can consume them without copying internal code.
* **Adding a third-party capability (shipping carrier, Slack, GitHub) & custom glue:** Adding a third-party API requires new schema definitions in `config.py`, validation/execution/auth/error/retry/timeout code in `tools.py`, and Bedrock/provider wiring—easily ~60–150+ lines of custom glue per integration. In Challenge 8, standardizing tool adapters, auth, and schemas cuts down repeated per-tool boilerplate.
* **5 agents and 10 systems:** Without a shared hub or protocol layer, 5 agents talking to 10 systems directly can become up to $5 \times 10 = 50$ custom integrations (or $N \times M$ across agent/provider/system pairs). A shared tool/protocol layer reduces this toward $N + M$ standardized connectors instead of wiring every combination by hand.
* **What our Challenge 7 system returns for this scenario:** Because no shipping-carrier API, Slack, GitHub, or MCP tool server is registered in `TOOLS` or `TOOL_REGISTRY`, the tool selector cannot invoke non-existent tools and our grounded `SYSTEM_PROMPT` instructs Desk to state clearly what is unavailable rather than fabricating live external actions or statuses.