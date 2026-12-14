import sqlite3
from pathlib import Path
from contextlib import contextmanager

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = BASE_DIR / "banking.db"


@contextmanager
def get_connection():
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row

    # SQLite foreign-key enforcement is connection-specific.
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database():
    with get_connection() as conn:

        conn.execute("""
            CREATE TABLE IF NOT EXISTS accounts (
                account_number TEXT PRIMARY KEY,
                customer_name TEXT NOT NULL,
                balance_paise INTEGER NOT NULL
                    CHECK(balance_paise >= 0),
                status TEXT NOT NULL DEFAULT 'ACTIVE'
                    CHECK(status IN ('ACTIVE', 'BLOCKED'))
            )
        """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                transaction_id TEXT PRIMARY KEY,
                sender_account TEXT NOT NULL,
                receiver_account TEXT NOT NULL,
                amount_paise INTEGER NOT NULL
                    CHECK(amount_paise > 0),
                status TEXT NOT NULL
                    CHECK(status IN (
                        'PENDING', 'COMPLETED', 'FAILED', 'REJECTED'
                    )),
                description TEXT,
                idempotency_key TEXT UNIQUE,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY(sender_account)
                    REFERENCES accounts(account_number),

                FOREIGN KEY(receiver_account)
                    REFERENCES accounts(account_number)
            )
        """)

        # authentication table.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_salt BLOB NOT NULL,
                password_hash BLOB NOT NULL,
                password_iterations INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # A user can own multiple accounts.
        # An account can be associated with multiple users if needed.
        conn.execute("""
            CREATE TABLE IF NOT EXISTS account_ownership (
                user_id INTEGER NOT NULL,
                account_number TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

                PRIMARY KEY (user_id, account_number),

                FOREIGN KEY(user_id)
                    REFERENCES users(user_id),

                FOREIGN KEY(account_number)
                    REFERENCES accounts(account_number)
            )
        """)

    print("Database initialized successfully.")


if __name__ == "__main__":
    initialize_database()