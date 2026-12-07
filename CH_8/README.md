# Meridian Desk (`CH_8`) — MCP Architecture & Integration README

## 1. How MCP Is Handled and Integrated with the Existing System

Meridian Desk (`CH_8`) integrates Model Context Protocol (MCP) servers via `fastmcp` so the assistant discovers and invokes tools dynamically rather than relying on hard-coded business tool registries.

### Core Integration Flow

1. **Server Discovery (`MCP/servers.json`):**
   - `tool_selector.py` reads `CH_8/MCP/servers.json` (which configures local MCP servers such as `meridian-ops` and `filesystem`) and passes the configuration into `fastmcp.Client`.
2. **Single-Session Lifecycle Per Turn:**
   - Inside `select_and_run_tools` (`_select_and_run_tools_async`), a single `async with Client(config_data) as mcp_client:` session is opened for the turn.
   - Keeping one session alive across tool discovery and multi-step tool calls avoids repeatedly spawning subprocesses and reloading model weights on every step.
3. **Dynamic Schema Translation for AWS Bedrock Claude:**
   - The client calls `await mcp_client.list_tools()` and converts each discovered MCP tool's `name`, `description` (with a non-empty fallback for Bedrock validation), and `input_schema` into Bedrock `Converse` `toolSpec` definitions.
4. **Tool Execution & Turn Loop (`main.py` + `tool_selector.py`):**
   - `main.py` coordinates the user turn, query processing, MCP tool execution via `select_and_run_tools`, and final response generation.
   - When Claude emits `toolUse` blocks, `_execute_mcp_batch_async` invokes `await mcp_client.call_tool(tool_name, arguments)` over the active MCP session, extracts structured/text results, enforces loop/budget/duplicate guards, and feeds `toolResult` blocks back to the model.
5. **Packaging & Transport Modes:**
   - `CH_8/pyproject.toml` includes the `MCP` package and JSON configuration files (`*.json`) alongside top-level modules and exposes the `desk` CLI entrypoint.
   - `CH_8/MCP/server.py` supports `stdio` transport (default for local CLI/agent and MCP Inspector runs) as well as stateless HTTP transport (`MCP_TRANSPORT=http`) protected by token authentication and read/write scope checks (`MeridianTokenAuthProvider`).

---

## 2. `DONE WHEN` Checks and Results

### Check 1: The agent contains zero hard-coded business tools
- **Result:** **PASS**
- **Details:** Static business tool imports, schemas, and `TOOL_REGISTRY` mappings were removed from `CH_8/tool_selector.py`. Tools are discovered dynamically via `mcp_client.list_tools()` and executed dynamically via `mcp_client.call_tool(...)` inside a single per-turn MCP client session.

### Check 2: The same server works from your agent and from the off-the-shelf client
- **Result:** **PASS**
- **Details:**
  - **From the agent (`desk` / `CH_8/main.py`):** Verified end-to-end over `stdio` with `MCP_TRANSPORT` unset, discovering and calling tools from `meridian-ops` and `filesystem` in a single turn session.
  - **From an off-the-shelf client (`@modelcontextprotocol/inspector --cli`):** Verified against `python3 CH_8/MCP/server.py` over `stdio`:
    - `tools/list` returned all 6 tools (`get_order`, `check_stock`, `search_catalog`, `search_policies`, `calculate`, `draft_email`) with their input/output schemas.
    - `tools/call` on `search_catalog` with `query=bearing` succeeded cleanly (`"isError": false`, `"structuredContent": {"result": []}`).

### Check 3: An unauthenticated HTTP request is rejected, and a read-scoped token cannot call a write tool
- **Result:** **PASS**
- **Details:** Verified against `meridian-ops` running in stateless HTTP mode on `http://127.0.0.1:8000/mcp`:
  - **Unauthenticated request:** Rejected (`MCPError`).
  - **Read-scoped token (`dev-read-token`):** Lists read tools (`get_order`, `check_stock`, `search_catalog`, `search_policies`, `calculate`) and is blocked when calling write tool `draft_email` (`ToolError`).
  - **Write-scoped token (`dev-write-token`):** Allowed to call `draft_email`, saving the draft (`"status": "draft_saved"`, `"sent": false`, `"is_error": false`).

---

## 3. `BREAK IT` Stress Test Observations (`break_it_stress_test.py`)

Executed via standalone `CH_8/break_it_stress_test.py` without altering the production `CH_8` agent loop:

1. **Stage 1 — Baseline Schema Token Tax (5 Servers / 55 Tools):**
   - Discovered **55 tools** across 5 MCP servers (`9,643.8 ms` discovery time).
   - Consumed **7,226 `inputTokens`** (`7,258` total tokens) on a minimal `"hi"` message before any real task began.
2. **Stage 2 — 30-Step Raw JSON Accumulation & Recall:**
   - Kept unpruned `toolUse` and bulky JSON `toolResult` payloads across 30 steps:
     - **Step 1:** `470` `inputTokens`, `3` messages, `27,119` payload chars
     - **Step 10:** `75,971` `inputTokens`, `21` messages, `269,806` payload chars
     - **Step 20:** `159,861` `inputTokens`, `41` messages, `539,476` payload chars
     - **Step 30:** `243,751` `inputTokens`, `61` messages, `809,146` payload chars
   - Final recall turn reached **252,124 `inputTokens`** (and returned no plain-text answer block when `toolConfig` remained active).
3. **Stage 3 — Restart / Cross-Session Recall Probe:**
   - Asking *"What did this customer say yesterday?"* in a fresh process confirmed no cross-session memory or past conversation history is persisted automatically; the model explicitly stated it had no record or access to prior conversations/customer messages rather than fabricating one.