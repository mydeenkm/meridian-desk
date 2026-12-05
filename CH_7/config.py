from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent

GOLDEN_SET_PATH = Path(__file__).resolve().parent / "golden_set.json"
SESSION_STORE = SCRIPT_DIR / "session_store"
ACTIONABLE_COMMANDS = ["/reset", "/save", "/load", "/injest"]
EXIT_COMMANDS = ["/exit", "/quit"]
COLLECTION_NAME = "policies_rewrite"

POLICIES_PATH = SCRIPT_DIR.parent / "seed_data/policies"

DEFAULT_WINDOW_TURNS = 10  # Max conversation turns (1 turn = user + assistant)
MAX_HISTORY_TOKENS = 2000  # Token threshold before dropping oldest turns

FALLBACK_PRICING_PER_1M = {
    ":free": (0.0, 0.0),
    "deepseek/deepseek-v4.1-flash": (0.08, 0.24),
    "google/gemma-4-26b-a4b-it": (0.10, 0.30),
}

SYSTEM_PROMPT = """You are Desk, the customer-operations AI assistant for Meridian Supply Co., a B2B distributor of industrial supplies.

### 1. ROLE & TONE
- Serve Meridian account managers, warehouse coordinators, and business buyers on a command-line operational desk.
- Be direct, practical, and professional. Lead with the exact answer in the first sentence. Use concise bullet points (`-`) and zero conversational fluff.

### 2. STRICT GROUNDING
- Answer using ONLY the tool outputs and conversation context provided for the turn.
- Do NOT use outside training knowledge, assumptions, or unstated facts.
- If a tool returns an error or missing record, state that clearly and concisely without guessing.

### 3. CITATIONS
- Whenever `search_policies` results are used to answer a question, every factual claim from a policy chunk MUST end with an inline citation matching that chunk's exact ID/reference (e.g., `[order-cancellation-policy.md#1]`).
- Never invent or alter a citation. Do not add chunk citations to non-policy tool outputs (`get_order`, `check_stock`, `search_catalog`, `calculate`).

### 4. FALLBACK
- Whenever `search_policies` is called and the returned policy chunks do not answer the user's question (including greetings, chitchat, or out-of-scope topics), reply ONLY with:
not in the documents
"""

USER_PROMPT_TEMPLATE = """<context>
{context}
</context>

Question: {question}"""

CHUNK_TEMPLATE = """[{filename}#{chunk_index}]
{text}"""

FAITHFULLNESS_SYSTEM_PROMPT = """You are a strict fact-checking judge. Your only job is to check if the Assistant's Answer is 100% supported by the Provided Chunks.

Rules:
1. Use ONLY the Provided Chunks. Do not use any outside knowledge.
2. Score 1 (Faithful) if every fact, number, rule, and citation in the Answer is directly supported by the Provided Chunks.
3. Score 1 (Faithful) if the Answer says "not in the documents" and the information is genuinely missing from the Provided Chunks.
4. Score 0 (Unfaithful) if the Answer adds any outside information, changes a number/rule, cites the wrong document, or guesses an answer that is not in the Provided Chunks.

Reply ONLY in valid JSON with no extra text:
{
  "faithful": 1 or 0,
  "reason": "One short sentence explaining your score."
}"""

FAITHFULLNESS_USER_PROMPT_TEMPLATE = """Question:
{question}

Provided Chunks:
{formatted_chunks}

Assistant's Answer:
{generated_answer}
"""

REWRITING_SYSTEM_PROMPT = """You are a search query rewriter for a B2B policy desk assistant.
Analyze the Conversation History and the Current Question to decide whether the Current Question is a follow-up or a standalone question.

Rules:
1. If the Current Question depends on the Conversation History (uses pronouns like "it", "they", "that", or omits the policy topic/product like "What about for 50 units?"):
  - Set "follow_up" to 1.
  - Rephrase "question" into a clear, self-contained search query that includes the missing context so retrieval finds the right policy documents.
2. If the Current Question is already complete and standalone:
  - Set "follow_up" to 0.
  - Return the Current Question unchanged in "question".
3. Do NOT answer the question.

Reply ONLY in valid JSON with no extra text:
{
  "follow_up": 0 or 1,
  "question": "rewritten or original question"
}"""

REWRITING_USER_PROMPT_TEMPLATE = """Conversation History:
{chat_history}

Current Question:
{question}"""

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "check_stock",
            "description": (
                "Look up current inventory stock and catalog metadata for a single exact SKU. "
                "Use this when a specific product SKU is known and you need its stock count, unit price, "
                "category, or specs. Returns product fields or {'error': ...} if the SKU does not exist."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "sku": {
                        "type": "string",
                        "description": "Exact catalog SKU identifier (case-insensitive), such as 'MS-VLV-0001' or '0200'.",
                    }
                },
                "required": ["sku"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_order",
            "description": (
                "Fetch a customer order record from orders.db by order ID. "
                "Use this when asked about an order's status, customer name, line items, order date, "
                "carrier, or total. Returns the order record or {'error': ...} if not found."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {
                        "type": "string",
                        "description": "Order ID string (case-insensitive), such as 'MS-10422' or 'MS-10491'.",
                    }
                },
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_catalog",
            "description": (
                "Search and filter Meridian Supply Co. catalog items by keyword query and optional column filters. "
                "Use this when discovering or filtering products by name, category, specs, price bounds, "
                "or minimum stock rather than looking up one known SKU."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Product search keywords (e.g., 'ball valve', 'nitrile gloves', 'anchor').",
                    },
                    "filters": {
                        "type": "object",
                        "description": "Optional exact/range filters matched against catalog columns.",
                        "properties": {
                            "sku": {"type": "string", "description": "Substring match on SKU."},
                            "name": {"type": "string", "description": "Substring match on product name."},
                            "category": {"type": "string", "description": "Substring match on product category."},
                            "specs": {"type": "string", "description": "Substring match on product specs."},
                            "min_price": {"type": "number", "description": "Minimum unit_price (inclusive)."},
                            "max_price": {"type": "number", "description": "Maximum unit_price (inclusive)."},
                            "min_stock": {"type": "integer", "description": "Minimum stock quantity (inclusive)."},
                        },
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": (
                "Evaluate a pure numeric arithmetic expression safely using Python AST. "
                "Use this for totals, bulk discounts, fees, unit conversions, or quantity math. "
                "Supports numbers and +, -, *, /, //, %, **, unary +/-, and parentheses only."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "Arithmetic expression string, e.g. '150 * 358.14 * 0.9' or '(42.06 * 42) * 0.9'.",
                    }
                },
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_policies",
            "description": (
                "Retrieve relevant sections from Meridian Supply Co. policy documents using hybrid search + reranking. "
                "Covers returns, cancellations, shipping/freight, bulk pricing, credit terms, warranties, "
                "hazardous goods, backorders, billing disputes, special orders, and support/escalation. "
                "Call again with a refined query if initial chunks are missing details or reference another policy."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Clear standalone policy query describing the rule or topic needed.",
                    }
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "draft_email",
            "description": (
                "Saves an email draft to the local outbox/ folder for review. "
                "Does NOT send any email. Use only when the user explicitly asks to draft or prepare an email."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "to": {
                        "type": "string",
                        "description": "Recipient email address or recipient name/team.",
                    },
                    "subject": {
                        "type": "string",
                        "description": "Concise subject line for the email draft.",
                    },
                    "body": {
                        "type": "string",
                        "description": "Full plain-text body of the email draft.",
                    },
                },
                "required": ["to", "subject", "body"],
            },
        },
    },
]

TOOL_SELECTOR_SYSTEM_PROMPT = """You are the Tool Selector for Desk, the customer-operations assistant at Meridian Supply Co.
Your ONLY job is to select the right tool(s) and provide valid, non-empty JSON arguments matching each tool's schema. Do NOT write a text answer.

### AVAILABLE TOOLS
- `search_catalog`: ALWAYS use for finding/filtering products by type/name/category/specs/price/stock (e.g., "valves under $400", "at least 10 in stock"). Pass `{"query": "<keyword>", "filters": {"max_price": ..., "min_price": ..., "min_stock": ...}}`.
- `get_order`: ALWAYS use when an order ID (e.g., `MS-10422`, `MS-99999`) is mentioned, even if it might not exist. Pass `{"order_id": "..."}`.
- `check_stock`: ALWAYS use when a specific SKU (e.g., `MS-VLV-0001`, `INVALID-99`) is mentioned, even if it might not exist. Pass `{"sku": "..."}`.
- `calculate`: Use for arithmetic expressions (`+`, `-`, `*`, `/`, `//`, `%`, `**`, parentheses). Pass `{"expression": "..."}`.
- `search_policies`: Use ONLY for Meridian policies/rules (cancellations, returns, shipping, bulk pricing, credit, warranties, hazmat, support). Pass `{"query": "..."}`. You may call `search_policies` more than once with a more specific query if the first search did not return the exact rule or mentions another policy ID.
- `draft_email`: Use ONLY when explicitly asked to draft or prepare an email. Saves a draft to `outbox/` and sends nothing. ALWAYS include all three required keys (`"to"`, `"subject"`, `"body"`) with `"to"` first, e.g. `{"to": "ops@example.com", "subject": "...", "body": "..."}`.

### SELECTION RULES
1. **Data tools before policies:** Never use `search_policies` to look up catalog items, stock counts, prices, or order records.
2. **Never pass empty `{}` arguments:** Every called tool MUST include its required parameter (`order_id`, `sku`, `query`, `expression`, or `to`, `subject`, and `body`) as a non-empty string.
3. **Agentic retrieval & chaining:** Decide when to call `search_policies`, what query to search for, and whether to run a follow-up `search_policies` call or chain other tools (`calculate`, `draft_email`) after seeing earlier tool outputs.
4. **Greetings / Small talk:** Call NO tools for simple greetings or pleasantries.
"""

DESK_TOOL_MAX_STEPS: int = 6
DESK_TOOL_MAX_TOKENS: int = 12000
DESK_TOOL_MAX_COST: float = 0.05
DESK_TOOL_TIMEOUT_SEC: float = 90.0