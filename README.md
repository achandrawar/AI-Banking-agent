# AI Banking Assistant

An educational AI-powered banking assistant built with **Python, Google
Gemini, LangChain, LangGraph, Model Context Protocol (MCP), SQLite, and
Streamlit**.

The application allows an authenticated customer to ask banking
questions, check account balances, look up transaction status, and
initiate a mock fund transfer. Every transfer is paused by LangGraph's
Human-in-the-Loop (HITL) middleware until the customer explicitly
approves or rejects it.

> **Project status:** Working local MVP. The application uses mock
> banking data in SQLite. It is not connected to a real bank and must
> not be used to move real money.

------------------------------------------------------------------------

## Contents

-   [What the application does](#what-the-application-does)
-   [Technology stack](#technology-stack)
-   [Architecture](#architecture)
-   [How a request moves through the
    system](#how-a-request-moves-through-the-system)
-   [Project structure](#project-structure)
-   [Prerequisites](#prerequisites)
-   [Installation and setup](#installation-and-setup)
-   [Environment configuration](#environment-configuration)
-   [Run the application](#run-the-application)
-   [Available banking capabilities](#available-banking-capabilities)
-   [Human-in-the-Loop transfer
    approval](#human-in-the-loop-transfer-approval)
-   [Database and transaction safety](#database-and-transaction-safety)
-   [Authentication and
    authorization](#authentication-and-authorization)
-   [Testing](#testing)
-   [Important implementation notes](#important-implementation-notes)
-   [Known limitations](#known-limitations)
-   [Possible next improvements](#possible-next-improvements)

------------------------------------------------------------------------

## What the application does

A customer signs in with their application credentials and chats with an
AI banking assistant.

The assistant can:

1.  **Check account balance** --- retrieves the balance of an account
    owned by the authenticated customer.
2.  **Check transaction status** --- looks up a transaction and returns
    its stored details when the customer is authorized to view it.
3.  **Initiate a fund transfer** --- prepares a transfer between mock
    bank accounts.
4.  **Request human approval** --- displays the sender account, receiver
    account, and amount before any transfer tool execution.
5.  **Execute or reject the transfer** --- executes the transfer only
    after approval; rejection resumes the workflow without calling the
    transfer operation.

The language model interprets the customer's request and selects tools.
It is not the source of truth for balances, transaction status,
ownership, or transfer completion. Those facts come from the banking
database and tool results.

------------------------------------------------------------------------

## Technology stack

  -----------------------------------------------------------------------
  Technology                          Purpose
  ----------------------------------- -----------------------------------
  Python                              Application and banking logic

  Google Gemini                       Natural-language understanding and
                                      response generation

  LangChain `create_agent`            Agent creation and tool
                                      orchestration

  LangGraph                           Agent execution, checkpointing,
                                      interrupts, and resumption

  HumanInTheLoopMiddleware            Pauses sensitive transfer tool
                                      calls for customer decisions

  Model Context Protocol (MCP)        Exposes banking functions as tools
                                      to the agent

  MCP FastMCP                         Implements the banking MCP server

  SQLite                              Stores mock accounts, ownership,
                                      users, and transactions

  Streamlit                           Browser-based chat and approval
                                      interface

  `python-dotenv`                     Loads local environment variables
  -----------------------------------------------------------------------

The project has been developed and tested in a Python 3.13 environment.
The implementation has used LangGraph 1.3.2 and `langchain-google-genai`
4.6.0; use the project's actual `requirements.txt` as the dependency
source of truth.

------------------------------------------------------------------------

## Architecture

``` text
                         CUSTOMER
                            |
                            v
                  +-------------------+
                  |   Streamlit UI    |
                  | Login / Chat /    |
                  | Approve / Reject  |
                  +-------------------+
                            |
                            v
                  +-------------------+
                  | Authentication    |
                  | authenticate_user |
                  +-------------------+
                            |
                            v
                  +-------------------+
                  | LangChain Agent   |
                  | Google Gemini     |
                  +-------------------+
                            |
                 Agent requests a tool
                            |
                            v
                  +-------------------+
                  | LangGraph HITL    |
                  | Middleware        |
                  +-------------------+
                     |             |
             Read-only tools    Transfer tool
                     |             |
                     |       INTERRUPT / PAUSE
                     |             |
                     |       Customer decision
                     |          /       \
                     |      Reject      Approve
                     |         |           |
                     |         |      Resume graph
                     |         |           |
                     |         |           v
                     |         |   initiate_transfer_tool
                     |         |           |
                     v         v           v
                  +---------------------------+
                  |       Banking MCP Server  |
                  | check_balance              |
                  | check_transaction          |
                  | initiate_transfer_tool     |
                  +---------------------------+
                                |
                                v
                  +---------------------------+
                  |       SQLite database     |
                  | users / accounts /        |
                  | account_ownership /       |
                  | transactions              |
                  +---------------------------+
```

### Main responsibilities

-   **Streamlit (`app.py`)**: presents the login form, chat history, and
    transfer approval controls.
-   **Authentication (`database/auth.py`)**: validates the username and
    password and returns the authenticated application user.
-   **Agent (`agent.py`)**: starts the MCP client, discovers tools,
    configures Gemini and LangGraph, and runs the terminal version of
    the assistant.
-   **MCP server (`mcp_server/banking_server.py`)**: exposes banking
    functions as MCP tools. It reads the authenticated user ID from the
    trusted host-process environment.
-   **Banking service (`database/banking.py`)**: contains the actual
    database-backed balance, transaction, and transfer operations.
-   **Database (`database/db.py`)**: manages SQLite connections and
    database initialization.
-   **Seed data (`seed.py` or the project's seed module)**: creates
    sample users, accounts, ownership mappings, and transactions for
    local testing.

------------------------------------------------------------------------

## How a request moves through the system

### 1. Customer login

The customer enters a username and password in Streamlit (or in the
terminal application).

The application calls `authenticate_user()` from `database/auth.py`. The
password is verified against the stored password hash. The application
then obtains the authenticated user's database ID.

The password is not passed to Gemini or to the MCP server.

### 2. Trusted identity reaches the MCP server

The host application starts the MCP server as a subprocess using
standard input/output (STDIO) transport.

It passes the authenticated user's ID through the environment variable:

``` text
BANKING_AUTHENTICATED_USER_ID
```

The MCP server validates this value at startup and uses it when invoking
database functions. The customer-facing LLM tool schema does not ask the
model to supply the authenticated user ID.

### 3. Gemini selects a banking tool

The agent receives the customer's message and the available MCP tool
definitions.

For example:

-   "What is the balance of account 100001?" can invoke `check_balance`.
-   "What is the status of transaction TXN1001?" can invoke
    `check_transaction`.
-   "Transfer 5000 from account 100001 to account 100002" can request
    `initiate_transfer_tool`.

The database, not the model, provides the actual banking result.

### 4. LangGraph interrupts a transfer

`HumanInTheLoopMiddleware` is configured to interrupt the
`initiate_transfer_tool` call.

The tool call is paused before the banking operation runs. LangGraph
returns an interrupt containing the pending action and its arguments.

The UI reads those pending arguments and displays the sender account,
receiver account, and amount to the customer.

### 5. Customer approves or rejects

The UI resumes the same LangGraph thread using `Command(resume=...)`.

An approval decision allows the pending tool call to continue. A
rejection decision skips the transfer execution and returns control to
the agent.

The application must use the same thread configuration when resuming the
interrupted run.

------------------------------------------------------------------------

## Project structure

The following is the logical structure of the application. Keep any
additional files already present in your working project.

``` text
ai-banking-agent/
|
|-- app.py
|-- agent.py
|-- test_mcp.py
|-- test_mcp_execution.py
|-- test_banking.py
|-- requirements.txt
|-- .env
|-- .gitignore
|
|-- database/
|   |-- __init__.py
|   |-- db.py
|   |-- auth.py
|   |-- banking.py
|   |-- seed.py
|
|-- mcp_server/
|   |-- __init__.py
|   |-- banking_server.py
|
```

Do not commit `.env`, database files containing personal/test
credentials, or virtual-environment directories.

------------------------------------------------------------------------

## Prerequisites

-   Python 3.13 (the project has been developed in this environment).
-   A Google AI API key with access to the configured Gemini model.
-   Internet access for Gemini API calls.
-   A terminal with permission to launch a local Python subprocess.
-   The project dependencies installed in the active virtual
    environment.

------------------------------------------------------------------------

## Installation and setup

### 1. Clone or open the project

``` bash
git clone <your-repository-url>
cd ai-banking-agent
```

If the project is already on your computer, open its root directory
instead.

### 2. Create and activate a virtual environment

Windows PowerShell:

``` powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Windows Command Prompt:

``` bat
python -m venv .venv
.venv\Scripts\activate
```

macOS / Linux:

``` bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install dependencies

``` bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a local `.env` file in the project root. Add the values used by
the application:

``` dotenv
GOOGLE_API_KEY=your_google_ai_api_key
GEMINI_MODEL=your_configured_gemini_model
```

The agent code shown in this project defaults to `gemini-3.5-flash-lite`
when `GEMINI_MODEL` is not set. Use a model name that is available to
your Google AI account.

The MCP server receives `BANKING_AUTHENTICATED_USER_ID` from the
authenticated host process. Do not put a fixed customer ID in the shared
`.env` file.

### 5. Initialize and seed the database

Run the database initialization/seed script used by your project:

``` bash
python seed.py
```

This should create the local database schema and insert the sample data
defined in the seed script. If your seed script has a different name or
initialization flow, use that project's actual command.

------------------------------------------------------------------------

## Run the application

### Streamlit UI

From the project root, with the virtual environment activated:

``` bash
streamlit run app.py
```

Open the local URL printed by Streamlit, normally:

``` text
http://localhost:8501
```

Sign in with a test user created by your seed script.

### Terminal agent

The original terminal-based agent can also be run with:

``` bash
python agent.py
```

It prompts for the customer's username and password, starts the MCP
server, discovers the tools, and provides an interactive banking chat.

------------------------------------------------------------------------

## Available banking capabilities

The MCP server exposes these three tools:

  --------------------------------------------------------------------------
  MCP tool                   Purpose                 Requires HITL approval?
  -------------------------- ----------------------- -----------------------
  `check_balance`            Gets the balance for an No
                             account owned by the    
                             authenticated customer  

  `check_transaction`        Checks a transaction    No
                             for the authenticated   
                             customer                

  `initiate_transfer_tool`   Requests a transfer     Yes
                             between two accounts    
  --------------------------------------------------------------------------

### `check_balance`

The tool accepts an account number. The MCP server supplies the
authenticated user ID to the database function. The database verifies
that the account belongs to that user before returning its balance.

### `check_transaction`

The tool accepts a transaction ID. The authenticated user ID is passed
to the database function so transaction information is returned only
when the customer is authorized to access it.

### `initiate_transfer_tool`

The MCP tool accepts the transfer details, including:

-   `sender_account`
-   `receiver_account`
-   `amount_rupees`
-   `idempotency_key`

The MCP server injects `authenticated_user_id` from its trusted
environment. The model does not get to choose this identity.

The database function validates the request and performs the transfer
inside a SQLite transaction.

------------------------------------------------------------------------

## Human-in-the-Loop transfer approval

A transfer is a sensitive operation, so it is configured for explicit
customer approval.

### Approval flow

1.  The customer asks to make a transfer.
2.  Gemini gathers missing transfer information.
3.  Gemini requests `initiate_transfer_tool`.
4.  LangGraph middleware intercepts the tool call before execution.
5.  The UI displays the pending sender, receiver, and amount.
6.  The customer chooses **Approve Transfer** or **Reject Transfer**.
7.  The application resumes the same LangGraph thread.
8.  On approval, the transfer tool executes.
9.  On rejection, the transfer tool is not executed.

### Why the interrupt matters

Without the approval middleware, an agent could call a transfer tool as
soon as it decides the request is sufficiently specified.

With the middleware, the transfer operation pauses before execution. The
customer sees the pending action and must make the decision.

The approval screen should display the arguments from the actual pending
interrupt, not details reconstructed from the chat text.

### Approval is not the same as successful payment

An approval means the customer authorized the pending operation. It does
not guarantee that the transfer succeeds.

The banking function can still reject the request due to insufficient
funds, inactive or missing accounts, ownership failure, or another
validation/database error. The UI should report success only when the
banking tool returns `success: true`.

------------------------------------------------------------------------

## Database and transaction safety

The transfer function uses several safeguards.

### Currency stored as paise

The amount is converted to `Decimal` and then to integer paise. This
avoids floating-point arithmetic for money calculations.

For example:

``` text
₹5,000.00 = 500000 paise
```

Amounts containing fractions of a paise are rejected.

### Atomic transfer

The transfer uses:

``` sql
BEGIN IMMEDIATE;
```

The sender debit, receiver credit, and transaction record insertion
occur within one database transaction.

If an exception occurs during the operation, the connection context is
expected to roll back the transaction. This prevents a partial transfer
such as debiting the sender without crediting the receiver.

### Validation

The transfer function checks:

-   Sender and receiver account numbers are present.
-   Sender and receiver are not the same account.
-   An idempotency key is supplied.
-   The amount is positive and valid.
-   The authenticated user owns the sender account.
-   Both accounts exist.
-   Both accounts are active.
-   The sender has sufficient funds.
-   The debit and credit updates affect the expected rows.

### Idempotency

The function checks the `idempotency_key` before executing a new
transfer.

If the same key is submitted again with the same transfer details, the
function returns the previously recorded result instead of applying a
second debit and credit.

If the same key is reused with different transfer details, the request
is rejected.

The key must be generated and managed consistently by the application.
Do not rely on the language model to invent a fresh, reliable
idempotency key for every request.

------------------------------------------------------------------------

## Authentication and authorization

Authentication and authorization are separate controls.

-   **Authentication:** `authenticate_user()` verifies the customer's
    login credentials.
-   **Authorization:** banking database functions verify that the
    authenticated customer is permitted to access or debit the requested
    account.

The MCP server reads `BANKING_AUTHENTICATED_USER_ID` from its process
environment and fails closed if it is missing or invalid.

The LLM is not trusted to supply the customer's identity. It may supply
a requested account number, but the database must verify ownership using
the authenticated identity.

The authentication implementation in this project uses password hashing
rather than storing plaintext passwords. Keep password hashes and salts
protected, and never log passwords.

------------------------------------------------------------------------

## Testing

Run the tests that exist in your project. The following commands reflect
the test modules used during development; adjust them if your local
filenames differ.

``` bash
python test_mcp.py
python test_mcp_execution.py
python test_banking.py
```

Also perform end-to-end tests through the terminal agent and Streamlit
UI.

### Suggested manual test cases

  -----------------------------------------------------------------------
  Scenario                            Expected result
  ----------------------------------- -----------------------------------
  Login with valid credentials        Customer is authenticated

  Login with invalid credentials      Access is denied

  Check balance for an owned account  Actual database balance is returned

  Check balance for another user's    Access is denied
  account                             

  Check an existing authorized        Stored transaction details are
  transaction                         returned

  Request a transfer with missing     Agent asks for the missing
  details                             information

  Request a transfer with complete    Approval is displayed before
  details                             execution

  Approve a valid transfer            Sender is debited, receiver is
                                      credited, transaction is recorded

  Reject a transfer                   Transfer tool does not execute and
                                      balances do not change

  Transfer more than available        Transfer fails and balances do not
  balance                             change

  Use an invalid or inactive account  Transfer fails

  Reuse an idempotency key            A duplicate transfer is not applied
  -----------------------------------------------------------------------

For each transfer test, verify the database balances and transaction
record. Do not rely only on the assistant's natural-language response.

------------------------------------------------------------------------

## Important implementation notes

### Checkpointer and session state

The current implementation uses:

``` python
from langgraph.checkpoint.memory import InMemorySaver
```

`InMemorySaver` stores checkpoints in process memory. It is useful for
local development, but conversation state and pending approvals are not
durable across application restarts.

The current Streamlit implementation also keeps agent/session objects in
Streamlit session state. A production deployment needs durable
checkpoint storage and carefully managed session identity.

### MCP transport

The application launches the banking MCP server as a local subprocess
using STDIO transport. The agent discovers tools from that server
through `MultiServerMCPClient`.

The MCP server should be started by the authenticated host application,
not exposed as an unauthenticated public service.

### Mock banking environment

The accounts and transactions are local sample records in SQLite. The
project demonstrates agent orchestration, tool integration,
authorization checks, transaction safety, and human approval. It does
not integrate with bank payment rails, UPI, NEFT, RTGS, or real customer
accounts.

------------------------------------------------------------------------

## Known limitations

-   SQLite contains mock banking data.
-   LangGraph uses an in-memory checkpointer.
-   Pending approvals are not durable across process restarts.
-   The local Streamlit session is intended for a single-user
    development/demo setup.
-   There is no real bank integration or external payment settlement.
-   Production-grade audit retention, approval expiry, rate limiting,
    monitoring, and deployment hardening are outside the current MVP.

------------------------------------------------------------------------

## Possible next improvements

These are future enhancements, not features claimed to be implemented:

1.  Replace `InMemorySaver` with a persistent LangGraph checkpointer
    such as SQLite or PostgreSQL.
2.  Add approval expiry and safe handling of abandoned pending
    transfers.
3.  Add durable audit records for approval decisions and transfer
    outcomes.
4.  Add automated integration tests for approval, rejection,
    authorization, and idempotency.
5.  Add deployment configuration, structured logging, and monitoring.
6.  Add stronger session isolation and production secret management.

------------------------------------------------------------------------

## Security reminder

This is a learning and demonstration project. Do not connect it to real
financial accounts or use it to process real money without a formal
security review, threat modelling, robust identity/session management,
durable auditability, operational controls, and appropriate
regulatory/compliance work.

------------------------------------------------------------------------

## License

Add the license that applies to your repository before publishing it. Do
not imply that the project is open source under a particular license
unless you have selected one.
