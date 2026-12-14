from database.auth import (
    authenticate_user,
    user_owns_account
)

username = input("Username: ")
password = input("Password: ")

user = authenticate_user(username, password)

if user is None:
    print("Login failed.")
else:
    print("Login successful:", user["username"])

    print(
        "Owns account 100001:",
        user_owns_account(user["user_id"], "100001")
    )

    print(
        "Owns account 100002:",
        user_owns_account(user["user_id"], "100002")
    )