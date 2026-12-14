
import asyncio
import sys

from langchain_mcp_adapters.client import MultiServerMCPClient


async def main():

    client = MultiServerMCPClient(
        {
            "banking": {
                "transport": "stdio",
                "command": sys.executable,
                "args": [
                    "-m",
                    "mcp_server.banking_server"
                ],
            }
        }
    )

    tools = await client.get_tools()

    print("\nAvailable tools:")
    for tool in tools:
        print(tool.name)

    # Test 1: Check transaction
    transaction_tool = next(
        tool for tool in tools
        if tool.name == "check_transaction"
    )

    print("\n--- Transaction Test ---")

    transaction_result = await transaction_tool.ainvoke(
        {"transaction_id": "TXN1001"}
    )

    print(transaction_result)

    # Test 2: Check account balance
    balance_tool = next(
        tool for tool in tools
        if tool.name == "check_balance"
    )

    print("\n--- Balance Test ---")

    balance_result = await balance_tool.ainvoke(
    {"account_number": "100001"}
    )

    print(balance_result)


if __name__ == "__main__":
    asyncio.run(main())
