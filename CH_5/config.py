from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent

GOLDEN_SET_PATH = Path(__file__).resolve().parent / "golden_set.json"
SESSION_STORE = SCRIPT_DIR / "session_store"
ACTIONABLE_COMMANDS = ["/reset", "/save", "/load", "/injest"]
EXIT_COMMANDS = ["/exit", "/quit"]
COLLECTION_NAME= 'policies'

POLICIES_PATH= SCRIPT_DIR.parent / "seed_data/policies"

DEFAULT_WINDOW_TURNS = 10      # Max conversation turns (1 turn = user + assistant)
MAX_HISTORY_TOKENS = 2000      # Token threshold before dropping oldest turns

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
- Answer using ONLY the excerpts provided inside `<context>`.
- Do NOT use outside training knowledge, assumptions, or unstated facts.

### 3. CITATIONS
- Every factual claim MUST end with an inline citation matching the exact chunk ID from `<context>`, e.g., `[returns.md#3]`.
- Never invent or alter a chunk ID.

### 4. FALLBACK
- If `<context>` does not contain enough information to answer the question, reply ONLY with:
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

FAITHFULLNESS_USER_PROMPT_TEMPLATE ="""Question:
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