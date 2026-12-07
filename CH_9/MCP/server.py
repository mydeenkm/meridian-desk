from pathlib import Path
from fastmcp import FastMCP
from fastmcp.prompts import Message
from fastmcp.server.auth import require_scopes
from config import POLICIES_PATH
from fastmcp.tools import Tool
from tools import (
    calculate,
    check_stock,
    draft_email,
    get_order,
    search_catalog,
    search_policies,
)
from MeridianTokenAuthProvider import MeridianTokenAuthProvider
import os

transport = os.getenv("MCP_TRANSPORT", "stdio").strip().lower()
is_http = transport in ("http", "streamable-http", "streamable_http")

auth_provider = MeridianTokenAuthProvider.from_env() if is_http else None
mcp = FastMCP("meridian-ops", auth=auth_provider)


for read_fn in (get_order, check_stock, search_catalog, search_policies, calculate):
    mcp.add_tool(Tool.from_function(read_fn, auth=require_scopes("meridian:read")))

mcp.add_tool(Tool.from_function(draft_email, auth=require_scopes("meridian:write")))


@mcp.resource("meridian://docs/{doc_name}", mime_type="text/plain")
def read_document(doc_name: str) -> str:
    """Read a document from the policies directory by filename."""
    docs_dir = Path(POLICIES_PATH).resolve()
    docs_dir.mkdir(parents=True, exist_ok=True)
    target = (docs_dir / doc_name).resolve()

    # Prevent path traversal outside docs_dir (e.g., ../../etc/passwd)
    if target.parent != docs_dir or not target.is_file():
        raise FileNotFoundError(f"Document '{doc_name}' not found.")

    return target.read_text(encoding="utf-8")


@mcp.resource("meridian://docs", mime_type="text/plain")
def read_all_documents() -> str:
    """Read all documents from the policies directory."""
    docs_dir = Path(POLICIES_PATH).resolve()
    docs_dir.mkdir(parents=True, exist_ok=True)

    chunks: list[str] = []
    for file_path in sorted(docs_dir.iterdir()):
        resolved = file_path.resolve()
        # Ensure the file stays inside docs_dir and skip hidden files/subdirectories
        if (
            resolved.parent == docs_dir
            and resolved.is_file()
            and not file_path.name.startswith(".")
        ):
            content = resolved.read_text(encoding="utf-8")
            chunks.append(f"=== {file_path.name} ===\n{content}")

    if not chunks:
        return f"No documents found in {docs_dir}."

    return "\n\n".join(chunks)


@mcp.prompt
def delay_apology_email(
    order_id: str,
    customer_name: str,
    customer_email: str,
    reason: str,
    revised_eta: str,
) -> list[Message]:
    """Generate a polite delay apology email prompt for an affected order."""
    return [
        Message(
            role="user",
            content=(
                f"Write a clear, empathetic delay apology email to {customer_name} "
                f"({customer_email}) regarding order '{order_id}'.\n"
                f"Delay reason: {reason}\n"
                f"Revised ETA: {revised_eta}\n"
                "Check order details, stock/backorder status, and relevant shipping or "
                "damage/delay policy clauses with citations, then call `draft_email` to "
                "save the draft without sending it."
            ),
        ),
        Message(
            role="assistant",
            content=(
                "I will review the order, stock, and policy rules first, then save a "
                "polite delay apology draft with the updated ETA."
            ),
        ),
    ]



def main() -> None:
    transport = os.getenv("MCP_TRANSPORT", "stdio").strip().lower()
    if transport in ("http", "streamable-http", "streamable_http"):
        host = os.getenv("MCP_HOST", "127.0.0.1")
        port = int(os.getenv("MCP_PORT", "8000"))
        mcp.run(
            transport="http",
            host=host,
            port=port,
            stateless_http=True,
        )
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()