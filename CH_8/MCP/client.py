import asyncio
import json
from pathlib import Path
from fastmcp import Client


CONFIG_PATH = Path(__file__).resolve().parent / "servers.json"


async def main() -> None:
    config_data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    client = Client(config_data)

    async with client:
        tools = await client.list_tools()
        tool_names = [t.name for t in tools]
        print("Tools:", tool_names)

        # Find a read tool regardless of whether a server prefix is present
        catalog_tool = next((n for n in tool_names if "search_catalog" in n), None)
        if catalog_tool:
            result = await client.call_tool(catalog_tool, {"query": "bearing"})
            print(f"Result from {catalog_tool}:", result)


if __name__ == "__main__":
    asyncio.run(main())