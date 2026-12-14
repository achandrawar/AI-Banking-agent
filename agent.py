
import asyncio
import os
import sys
import getpass

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain.agents import create_agent
from langgraph.checkpoint.memory import InMemorySaver
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langgraph.types import Command
from database.auth import authenticate_user


# Load environment variables
load_dotenv()

checkpointer = InMemorySaver()


# Validate API key
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL","gemini-3.5-flash-lite")

if not GOOGLE_API_KEY:
    raise ValueError("GOOGLE_API_KEY is missing from .env")


# Initialize Gemini
llm = ChatGoogleGenerativeAI(model=GEMINI_MODEL,google_api_key=GOOGLE_API_KEY,)


SYSTEM_PROMPT = """
You are a professional AI Banking Assistant.

Your responsibilities:
1. Help users check their banking transaction status.
2. Help users retrieve their account balance.
3. Use available MCP tools to retrieve actual banking information.
4. Never fabricate transaction details or account balances.
5. Never assume a transaction is successful without checking the database.
6. If required information is missing, ask the user for it.
7. Never expose information belonging to another account.
8. If a tool returns an error, explain the error clearly.
9. You can initiate fund transfers using initiate_transfer_tool.
10. Every transfer requires explicit human approval.
11. Never claim a transfer is completed before the tool confirms success.
12. Never bypass the approval workflow.
13. Never retry a rejected transfer.
14. Never change the transfer details after approval.
15. Explain failed transfers accurately.
16. Always display amounts in Indian Rupees.

Always use the banking tools for account-specific information.
"""


def login():
    """
    Authenticate the customer before starting the banking agent.
    """

    print("\n========== BANKING LOGIN ==========")

    username = input("Username: ").strip()
    password = getpass.getpass("Password: ")

    user = authenticate_user(username, password)

    if user is None:
        print("\nAuthentication failed. Invalid credentials.")
        return None

    print("\nLogin successful!")
    print(f"Welcome, {user['username']}.")

    return user


async def main():

    print("\nInitializing Banking AI Agent...")

    # Step 1: Authenticate customer
    authenticated_user = login()

    if authenticated_user is None:
        print("Access denied. Banking agent will not start.")
        return

    authenticated_user_id = authenticated_user["user_id"]

    # Step 2: Prepare trusted MCP server environment
    mcp_env = os.environ.copy()

    mcp_env["BANKING_AUTHENTICATED_USER_ID"] = str(
        authenticated_user_id
    )

    # Step 3: Start MCP client with authenticated identity
    client = MultiServerMCPClient(
        {
            "banking": {
                "transport": "stdio",
                "command": sys.executable,
                "args": ["-m","mcp_server.banking_server"],
                "env": mcp_env
            }
        }
    )

    # Discover MCP tools
    tools = await client.get_tools()

    print("\nConnected to Banking MCP Server.")

    print("\nAvailable tools:")
    for tool in tools:
        print(f"- {tool.name}")

    # Step 4: Create authenticated banking agent
    agent = create_agent(
        model=llm,
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        middleware=[
            HumanInTheLoopMiddleware(
                interrupt_on={
                    "initiate_transfer_tool": {
                        "allowed_decisions": ["approve","reject"],
                        "description": "Customer approval required for bank transfer."
                    }
                }
            )
        ],
        checkpointer=checkpointer
    )

    config = {
        "configurable": {
            "thread_id": f"banking-session-{authenticated_user_id}"
        },
        "recursion_limit": 10
    }

    print("\nBanking AI Agent is ready!")
    print("Type 'exit' to stop.\n")

    
    # Step 5: Interactive conversation loop
    while True:

        user_input = input("You: ").strip()

        if user_input.lower() in ["exit", "quit"]:
            print("\nBanking AI Agent: Goodbye!")
            break

        if not user_input:
            continue

        try:

            # Initial agent execution
            response = await agent.ainvoke(
                {
                    "messages": [
                        {
                            "role": "user",
                            "content": user_input
                        }
                    ]
                },
                config=config
            )

            # Check whether LangGraph interrupted execution
            approval = get_pending_approval(response)

            if approval is not None:

                display_transfer_approval(approval)

                print("\n1. Approve transfer")
                print("2. Reject transfer")

                decision = input(
                    "\nYour decision (1/2): "
                ).strip()

                if decision == "1":

                    print("\nApproval received. Processing transfer...")

                    resume_payload = {
                        "decisions": [
                            {
                                "type": "approve"
                            }
                        ]
                    }

                elif decision == "2":

                    print("\nTransfer rejected by customer.")

                    resume_payload = {
                        "decisions": [
                            {
                                "type": "reject",
                                "message": (
                                    "Customer rejected this transfer. "
                                    "Do not retry or execute it."
                                )
                            }
                        ]
                    }

                else:

                    print("\nInvalid decision. Transfer remains pending.")
                    continue

                # Resume the same interrupted conversation
                response = await agent.ainvoke(
                    Command(resume=resume_payload),
                    config=config
                )

            # Display final agent response
            final_message = response["messages"][-1]

            print("\nBanking AI Agent:")

            content = final_message.content

            if isinstance(content, str):
                print(content)

            elif isinstance(content, list):
                for block in content:

                    if (
                        isinstance(block, dict)
                        and block.get("type") == "text"
                    ):
                        print(block.get("text", ""))

            print()

        except Exception as e:

            print("\nError:", str(e))
            print()



def get_pending_approval(response):
    """
    Extract LangGraph HITL interrupt information.
    Returns None when there is no pending approval.
    """

    interrupts = response.get("__interrupt__", ())

    if not interrupts:
        return None

    interrupt = interrupts[0]

    return interrupt.value


def display_transfer_approval(approval):
    """
    Display the exact arguments generated by the agent
    and intercepted by HITL middleware.
    """

    actions = approval.get("action_requests", [])

    if len(actions) != 1:
        raise RuntimeError(
            "Unexpected number of pending actions. "
            "Manual review required."
        )

    action = actions[0]

    if action.get("name") != "initiate_transfer_tool":
        raise RuntimeError("Unexpected approval action.")

    args = action.get("args", {})

    sender = args.get("sender_account")
    receiver = args.get("receiver_account")
    amount = args.get("amount_rupees")

    if not all([sender, receiver, amount]):
        raise RuntimeError(
            "Incomplete transfer details. Cannot request approval."
        )

    print("\n" + "=" * 45)
    print("       TRANSFER APPROVAL REQUIRED")
    print("=" * 45)

    print(f"Sender Account   : {sender}")
    print(f"Receiver Account : {receiver}")
    print(f"Transfer Amount  : ₹{amount}")

    print("=" * 45)

    return args


if __name__ == "__main__":
    asyncio.run(main())
