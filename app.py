
import asyncio
import os
import sys
import uuid

import streamlit as st

from dotenv import load_dotenv

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from database.auth import authenticate_user


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

load_dotenv()

st.set_page_config(
    page_title="AI Banking Assistant",
    page_icon="🏦",
    layout="centered"
)

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.5-flash-lite"
)

if not GOOGLE_API_KEY:
    st.error("GOOGLE_API_KEY is missing from .env")
    st.stop()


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


# --------------------------------------------------
# LANGGRAPH AGENT INITIALIZATION
# --------------------------------------------------

async def build_agent(authenticated_user_id):

    mcp_env = os.environ.copy()

    mcp_env["BANKING_AUTHENTICATED_USER_ID"] = str(
        authenticated_user_id
    )

    client = MultiServerMCPClient(
        {
            "banking": {
                "transport": "stdio",
                "command": sys.executable,
                "args": [
                    "-m",
                    "mcp_server.banking_server"
                ],
                "env": mcp_env
            }
        }
    )

    tools = await client.get_tools()

    required_tools = {
        "check_balance",
        "check_transaction",
        "initiate_transfer_tool"
    }

    available_tools = {tool.name for tool in tools}

    if not required_tools.issubset(available_tools):
        raise RuntimeError(
            f"Required banking tools missing: "
            f"{required_tools - available_tools}"
        )

    llm = ChatGoogleGenerativeAI(
        model=GEMINI_MODEL,
        google_api_key=GOOGLE_API_KEY
    )

    checkpointer = InMemorySaver()

    agent = create_agent(
        model=llm,
        tools=tools,
        system_prompt=SYSTEM_PROMPT,
        middleware=[
            HumanInTheLoopMiddleware(
                interrupt_on={
                    "initiate_transfer_tool": {
                        "allowed_decisions": [
                            "approve",
                            "reject"
                        ],
                        "description": (
                            "Customer approval required "
                            "for fund transfer."
                        )
                    }
                }
            )
        ],
        checkpointer=checkpointer
    )

    config = {
        "configurable": {
            "thread_id": f"banking-{uuid.uuid4()}"
        },
        "recursion_limit": 10
    }

    return agent, config


# --------------------------------------------------
# RESPONSE HELPERS
# --------------------------------------------------

def get_pending_approval(response):

    interrupts = response.get("__interrupt__", ())

    if not interrupts:
        return None

    return interrupts[0].value


def get_message_text(response):

    for message in reversed(response.get("messages", [])):

        if getattr(message, "type", None) != "ai":
            continue

        content = message.content

        if isinstance(content, str):
            if content.strip():
                return content

        if isinstance(content, list):
            texts = [
                block.get("text", "")
                for block in content
                if isinstance(block, dict)
                and block.get("type") == "text"
            ]

            result = "\n".join(texts).strip()

            if result:
                return result

    return "I couldn't generate a response. Please try again."


def process_response(response):

    approval = get_pending_approval(response)

    if approval is not None:

        actions = approval.get("action_requests", [])

        if len(actions) != 1:
            raise RuntimeError(
                "Unexpected pending banking actions."
            )

        action = actions[0]

        if action.get("name") != "initiate_transfer_tool":
            raise RuntimeError(
                "Unexpected approval action."
            )

        args = action.get("args", {})

        required = [
            "sender_account",
            "receiver_account",
            "amount_rupees"
        ]

        if any(not args.get(key) for key in required):
            raise RuntimeError(
                "Incomplete transfer approval details."
            )

        st.session_state.pending_approval = approval

        st.session_state.messages.append(
            {
                "role": "assistant",
                "content": (
                    "Please review the transfer details "
                    "and approve or reject the transaction."
                )
            }
        )

    else:

        st.session_state.pending_approval = None

        st.session_state.messages.append(
            {
                "role": "assistant",
                "content": get_message_text(response)
            }
        )


# --------------------------------------------------
# SESSION INITIALIZATION
# --------------------------------------------------

if "messages" not in st.session_state:
    st.session_state.messages = []

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False

if "pending_approval" not in st.session_state:
    st.session_state.pending_approval = None


# --------------------------------------------------
# APPLICATION HEADER
# --------------------------------------------------

st.title("🏦 AI Banking Assistant")
st.caption("Secure banking powered by Gemini and LangGraph")

st.divider()


# --------------------------------------------------
# LOGIN
# --------------------------------------------------

if not st.session_state.authenticated:

    st.subheader("Customer Login")

    with st.form("login_form"):

        username = st.text_input("Username")

        password = st.text_input(
            "Password",
            type="password"
        )

        login_button = st.form_submit_button(
            "Login",
            use_container_width=True
        )

    if login_button:

        user = authenticate_user(
            username.strip(),
            password
        )

        if user is None:

            st.error("Invalid username or password.")

        else:

            with st.spinner("Connecting to banking services..."):

                try:

                    agent, config = asyncio.run(
                        build_agent(user["user_id"])
                    )

                    st.session_state.agent = agent
                    st.session_state.config = config
                    st.session_state.username = user["username"]
                    st.session_state.user_id = user["user_id"]
                    st.session_state.authenticated = True

                    st.session_state.messages = [
                        {
                            "role": "assistant",
                            "content": (
                                f"Welcome, {user['username']}! "
                                "How can I help with your banking today?"
                            )
                        }
                    ]

                    st.rerun()

                except Exception as e:

                    st.error(f"Unable to initialize agent: {e}")

    st.stop()


# --------------------------------------------------
# AUTHENTICATED USER
# --------------------------------------------------

col1, col2 = st.columns([3, 1])

with col1:
    st.write(f"Welcome, **{st.session_state.username}**")

with col2:

    if st.button("Logout", use_container_width=True):

        for key in [
            "authenticated",
            "agent",
            "config",
            "username",
            "user_id",
            "messages",
            "pending_approval"
        ]:
            st.session_state.pop(key, None)

        st.rerun()


st.divider()


# --------------------------------------------------
# CHAT HISTORY
# --------------------------------------------------

for message in st.session_state.messages:

    with st.chat_message(message["role"]):

        st.markdown(message["content"])


# --------------------------------------------------
# HUMAN-IN-THE-LOOP APPROVAL
# --------------------------------------------------

pending = st.session_state.pending_approval

if pending is not None:

    action = pending["action_requests"][0]
    args = action["args"]

    st.warning("Transfer approval required")

    st.subheader("Review Transfer")

    st.write("**Sender Account:**", args["sender_account"])

    st.write("**Receiver Account:**", args["receiver_account"])

    st.write(
        "**Transfer Amount:**",
        f"₹{args['amount_rupees']}"
    )

    col1, col2 = st.columns(2)

    with col1:

        approve = st.button(
            "Approve Transfer",
            type="primary",
            use_container_width=True
        )

    with col2:

        reject = st.button(
            "Reject Transfer",
            use_container_width=True
        )

    if approve or reject:

        decision = (
            {
                "type": "approve"
            }
            if approve
            else {
                "type": "reject",
                "message": "Customer rejected the transfer."
            }
        )

        resume_payload = {
            "decisions": [decision]
        }

        try:

            with st.spinner("Processing your decision..."):

                response = asyncio.run(
                    st.session_state.agent.ainvoke(
                        Command(resume=resume_payload),
                        config=st.session_state.config
                    )
                )

                process_response(response)

            st.rerun()

        except Exception as e:

            st.error(f"Unable to process approval: {e}")


# --------------------------------------------------
# CHAT INPUT
# --------------------------------------------------

else:

    prompt = st.chat_input(
        "Ask your banking assistant..."
    )

    if prompt:

        st.session_state.messages.append(
            {
                "role": "user",
                "content": prompt
            }
        )

        with st.spinner("Banking assistant is thinking..."):

            try:

                response = asyncio.run(
                    st.session_state.agent.ainvoke(
                        {
                            "messages": [
                                {
                                    "role": "user",
                                    "content": prompt
                                }
                            ]
                        },
                        config=st.session_state.config
                    )
                )

                process_response(response)

                st.rerun()

            except Exception as e:

                st.error(f"Something went wrong: {e}")
