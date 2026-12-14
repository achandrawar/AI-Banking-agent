import asyncio

from langchain_mcp_adapters.client import MultiServerMCPClient


async def main():
    client = MultiServerMCPClient(
        {
            "banking": {
                "transport": "stdio",
                "command": "python",
                "args": ["-m", "mcp_server.banking_server"]
            }
        }
    )

    tools = await client.get_tools()

    print("\nAvailable MCP Tools:")

    for tool in tools:
        print(f"- {tool.name}: {tool.description}")


if __name__ == "__main__":
    asyncio.run(main())