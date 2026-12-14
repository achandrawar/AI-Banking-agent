import hashlib
import hmac
import secrets

from database.db import get_connection

PASSWORD_ITERATIONS = 600_000


def hash_password(password: str):
    if not password or len(password) < 12:
        raise ValueError("Password must contain at least 12 characters.")

    salt = secrets.token_bytes(16)

    password_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        PASSWORD_ITERATIONS
    )

    return salt, password_hash


def register_user(username: str, password: str):
    username = username.strip()

    if not username:
        raise ValueError("Username cannot be empty.")

    salt, password_hash = hash_password(password)

    with get_connection() as conn:
        conn.execute("""
            INSERT INTO users (
                username,
                password_salt,
                password_hash,
                password_iterations
            )
            VALUES (?, ?, ?, ?)
        """, (
            username,
            salt,
            password_hash,
            PASSWORD_ITERATIONS
        ))

        user = conn.execute("""
            SELECT user_id, username
            FROM users
            WHERE username = ?
        """, (username,)).fetchone()

        return dict(user)


def authenticate_user(username: str, password: str):
    if not username or not username.strip() or not password:
        return None
    with get_connection() as conn:
        user = conn.execute("""
            SELECT
                user_id,
                username,
                password_salt,
                password_hash,
                password_iterations
            FROM users
            WHERE username = ?
        """, (username.strip(),)).fetchone()

        if user is None:
            return None

        candidate_hash = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            user["password_salt"],
            user["password_iterations"]
        )

        if not hmac.compare_digest(
            candidate_hash,
            user["password_hash"]
        ):
            return None

        return {
            "user_id": user["user_id"],
            "username": user["username"]
        }


def assign_account_to_user(user_id: int, account_number: str):
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO account_ownership (
                user_id,
                account_number
            )
            VALUES (?, ?)
        """, (user_id, account_number))


def user_owns_account(user_id: int, account_number: str) -> bool:
    with get_connection() as conn:
        ownership = conn.execute("""
            SELECT 1
            FROM account_ownership
            WHERE user_id = ?
              AND account_number = ?
        """, (user_id, account_number)).fetchone()

        return ownership is not None