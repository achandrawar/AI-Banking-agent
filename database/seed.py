from getpass import getpass

from database.db import get_connection, initialize_database
from database.auth import (
    register_user,
    assign_account_to_user
)


def seed_database():
    initialize_database()

    with get_connection() as conn:

        accounts = [
            ("100001", "Ayush", 5_000_000, "ACTIVE"),
            ("100002", "Rahul", 2_000_000, "ACTIVE"),
            ("100003", "Priya", 3_500_000, "ACTIVE")
        ]

        conn.executemany("""
            INSERT OR IGNORE INTO accounts (
                account_number,
                customer_name,
                balance_paise,
                status
            )
            VALUES (?, ?, ?, ?)
        """, accounts)

        transactions = [
            (
                "TXN1001", "100001", "100002",
                200_000, "COMPLETED", "Payment to Rahul"
            ),
            (
                "TXN1002", "100001", "100003",
                150_000, "PENDING", "Payment to Priya"
            ),
            (
                "TXN1003", "100002", "100001",
                50_000, "FAILED", "Payment to Ayush"
            )
        ]

        conn.executemany("""
            INSERT OR IGNORE INTO transactions (
                transaction_id,
                sender_account,
                receiver_account,
                amount_paise,
                status,
                description
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, transactions)

    # Create the initial demo user only if it doesn't exist.
    with get_connection() as conn:
        existing_user = conn.execute("""
            SELECT user_id
            FROM users
            WHERE username = ?
        """, ("Ayush",)).fetchone()

    if existing_user is None:
        print("\nCreate your initial banking login.")

        while True:
            password = getpass("Enter password (minimum 12 characters): ")
            confirm_password = getpass("Confirm password: ")

            if password != confirm_password:
                print("Passwords do not match. Try again.")
                continue

            if len(password) < 12:
                print("Password must contain at least 12 characters.")
                continue

            break

        user = register_user("Ayush", password)
        user_id = user["user_id"]

        assign_account_to_user(user_id, "100001")

        print("Initial user and account ownership created.")

    else:
        print("Initial user already exists. Existing password retained.")

        # Repair the mapping if it is missing.
        with get_connection() as conn:
            ownership = conn.execute("""
                SELECT 1
                FROM account_ownership
                WHERE user_id = ?
                  AND account_number = ?
            """, (existing_user["user_id"], "100001")).fetchone()

        if ownership is None:
            assign_account_to_user(existing_user["user_id"], "100001")

    print("Mock banking data inserted successfully.")


if __name__ == "__main__":
    seed_database()