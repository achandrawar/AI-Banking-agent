
import os

from mcp.server.fastmcp import FastMCP
from database.banking import (check_transaction_status,get_account_balance,initiate_transfer)

# Initialize the server
mcp = FastMCP("Banking MCP Server")


def get_authenticated_user_id() -> int:
    """
    Read the authenticated identity supplied by the trusted
    agent host process.

    Fail closed if identity is missing or invalid.
    """

    user_id = os.getenv("BANKING_AUTHENTICATED_USER_ID")

    if not user_id:
        raise RuntimeError(
            "Authentication required. No authenticated user found."
        )

    try:
        authenticated_user_id = int(user_id)
    except ValueError:
        raise RuntimeError("Invalid authenticated user identity.")

    if authenticated_user_id <= 0:
        raise RuntimeError("Invalid authenticated user identity.")

    return authenticated_user_id


AUTHENTICATED_USER_ID = get_authenticated_user_id()


@mcp.tool()
def check_transaction(transaction_id: str) -> dict:
    """
    Check transaction status for the authenticated customer.
    """

    return check_transaction_status(
        transaction_id,
        AUTHENTICATED_USER_ID
    )


@mcp.tool()
def check_balance(account_number: str) -> dict:
    """
    Retrieve balance for an account owned by the authenticated customer.
    """

    return get_account_balance(
        account_number,
        AUTHENTICATED_USER_ID
    )

@mcp.tool()
def initiate_transfer_tool(
    sender_account: str,
    receiver_account: str,
    amount_rupees: str,
    idempotency_key: str
) -> dict:
    """
    Initiate a fund transfer for the authenticated customer.

    This tool must be protected by LangGraph human approval.
    Authenticated user identity is injected server-side.
    """

    return initiate_transfer(
        sender_account=sender_account,
        receiver_account=receiver_account,
        amount_rupees=amount_rupees,
        authenticated_user_id=AUTHENTICATED_USER_ID,
        idempotency_key=idempotency_key
    )


if __name__ == "__main__":
    mcp.run()
