
from database.db import get_connection
from decimal import Decimal, InvalidOperation
from uuid import uuid4



def check_transaction_status(transaction_id: str,authenticated_user_id: int):
    """
    Return transaction details only if the authenticated
    user owns either the sender or receiver account.
    """

    with get_connection() as conn:

        transaction = conn.execute("""
            SELECT
                t.transaction_id,
                t.sender_account,
                t.receiver_account,
                t.amount_paise,
                t.status,
                t.description,
                t.created_at
            FROM transactions t
            WHERE t.transaction_id = ?
              AND (
                  EXISTS (
                      SELECT 1
                      FROM account_ownership ao
                      WHERE ao.user_id = ?
                        AND ao.account_number = t.sender_account
                  )
                  OR EXISTS (
                      SELECT 1
                      FROM account_ownership ao
                      WHERE ao.user_id = ?
                        AND ao.account_number = t.receiver_account
                  )
              )
        """, (
            transaction_id,
            authenticated_user_id,
            authenticated_user_id
        )).fetchone()

        if transaction is None:
            return {
                "success": False,
                "message": (
                    "Transaction not found or you are "
                    "not authorized to access it."
                )
            }

        result = dict(transaction)

        result["amount_rupees"] = (
            result["amount_paise"] / 100
        )

        return {
            "success": True,
            "transaction": result
        }


def get_account_balance(account_number: str, authenticated_user_id: int):
    """
    Return account balance only if the authenticated
    user owns the requested account.
    """

    with get_connection() as conn:

        account = conn.execute("""
            SELECT
                a.account_number,
                a.customer_name,
                a.balance_paise,
                a.status
            FROM accounts a
            INNER JOIN account_ownership ao
                ON a.account_number = ao.account_number
            WHERE a.account_number = ?
              AND ao.user_id = ?
        """, (
            account_number,
            authenticated_user_id
        )).fetchone()

        if account is None:
            return {
                "success": False,
                "message": (
                    "Account not found or you are "
                    "not authorized to access it."
                )
            }

        return {
            "success": True,
            "account_number": account["account_number"],
            "customer_name": account["customer_name"],
            "balance_rupees": account["balance_paise"] / 100,
            "status": account["status"]
        }



def initiate_transfer(
    sender_account: str,
    receiver_account: str,
    amount_rupees,
    authenticated_user_id: int,
    idempotency_key: str
):
    """
    Execute an approved transfer between two mock accounts.

    Only the authenticated owner's account can be debited.
    Debit, credit and transaction insertion are atomic.
    """

    # Validate account numbers
    if not sender_account or not receiver_account:
        return {
            "success": False,
            "message": "Sender and receiver accounts are required."
        }

    if sender_account == receiver_account:
        return {
            "success": False,
            "message": "Sender and receiver accounts cannot be the same."
        }

    if not idempotency_key or not idempotency_key.strip():
        return {
            "success": False,
            "message": "Idempotency key is required."
        }

    # Convert rupees into paise without floating-point arithmetic
    try:
        amount = Decimal(str(amount_rupees))

        if not amount.is_finite() or amount <= 0:
            raise ValueError("Invalid amount.")

        amount_in_paise = amount * 100

        if amount_in_paise != amount_in_paise.to_integral_value():
            raise ValueError("Amount cannot contain fractions of a paise.")

        amount_in_paise = int(amount_in_paise)

    except (InvalidOperation, ValueError, TypeError):
        return {
            "success": False,
            "message": "Invalid transfer amount."
        }

    try:
        with get_connection() as conn:

            # Acquire write lock before reading balances.
            # This prevents concurrent transfers from overspending.
            conn.execute("BEGIN IMMEDIATE")

            # Check whether this request was already executed.
            existing = conn.execute("""
                SELECT
                    transaction_id,
                    sender_account,
                    receiver_account,
                    amount_paise,
                    status
                FROM transactions
                WHERE idempotency_key = ?
            """, (idempotency_key,)).fetchone()

            if existing is not None:

                if (
                    existing["sender_account"] != sender_account
                    or existing["receiver_account"] != receiver_account
                    or existing["amount_paise"] != amount_in_paise
                ):
                    return {
                        "success": False,
                        "message": "Idempotency key already used for a different transfer."
                    }

                return {
                    "success": existing["status"] == "COMPLETED",
                    "message": "Transfer request already processed.",
                    "transaction_id": existing["transaction_id"],
                    "status": existing["status"]
                }

            # Verify sender account ownership
            ownership = conn.execute("""
                SELECT 1
                FROM account_ownership
                WHERE user_id = ?
                  AND account_number = ?
            """, (
                authenticated_user_id,
                sender_account
            )).fetchone()

            if ownership is None:
                return {
                    "success": False,
                    "message": "You are not authorized to debit this account."
                }

            # Validate sender and receiver accounts
            accounts = conn.execute("""
                SELECT account_number, balance_paise, status
                FROM accounts
                WHERE account_number IN (?, ?)
            """, (
                sender_account,
                receiver_account
            )).fetchall()

            account_map = {
                account["account_number"]: account
                for account in accounts
            }

            sender = account_map.get(sender_account)
            receiver = account_map.get(receiver_account)

            if sender is None or receiver is None:
                return {
                    "success": False,
                    "message": "Sender or receiver account not found."
                }

            if sender["status"] != "ACTIVE":
                return {
                    "success": False,
                    "message": "Sender account is not active."
                }

            if receiver["status"] != "ACTIVE":
                return {
                    "success": False,
                    "message": "Receiver account is not active."
                }

            if sender["balance_paise"] < amount_in_paise:
                return {
                    "success": False,
                    "message": "Insufficient account balance."
                }

            # Debit sender account
            debit = conn.execute("""
                UPDATE accounts
                SET balance_paise = balance_paise - ?
                WHERE account_number = ?
                  AND status = 'ACTIVE'
                  AND balance_paise >= ?
            """, (
                amount_in_paise,
                sender_account,
                amount_in_paise
            ))

            if debit.rowcount != 1:
                return {
                    "success": False,
                    "message": "Debit failed. Please retry."
                }

            # Credit receiver account
            credit = conn.execute("""
                UPDATE accounts
                SET balance_paise = balance_paise + ?
                WHERE account_number = ?
                  AND status = 'ACTIVE'
            """, (
                amount_in_paise,
                receiver_account
            ))

            if credit.rowcount != 1:
                raise RuntimeError("Credit failed. Rolling back transfer.")

            # Generate transaction ID
            transaction_id = f"TXN{uuid4().hex[:12].upper()}"

            # Record completed transaction
            conn.execute("""
                INSERT INTO transactions (
                    transaction_id,
                    sender_account,
                    receiver_account,
                    amount_paise,
                    status,
                    description,
                    idempotency_key
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                transaction_id,
                sender_account,
                receiver_account,
                amount_in_paise,
                "COMPLETED",
                f"Transfer to {receiver_account}",
                idempotency_key
            ))

            return {
                "success": True,
                "message": "Transfer completed successfully.",
                "transaction_id": transaction_id,
                "sender_account": sender_account,
                "receiver_account": receiver_account,
                "amount_rupees": float(amount),
                "status": "COMPLETED"
            }

    except Exception:
        # The connection context manager rolls back on exceptions.
        raise

