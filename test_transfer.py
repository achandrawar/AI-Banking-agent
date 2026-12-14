
from getpass import getpass
from uuid import uuid4

from database.auth import authenticate_user
from database.banking import (
    initiate_transfer,
    get_account_balance
)

username = input("Username: ")
password = getpass("Password: ")

user = authenticate_user(username, password)

if user is None:
    print("Authentication failed.")
    raise SystemExit(1)

# Use the same key for both calls to simulate a retry.
idempotency_key = str(uuid4())

print("\nInitial balances:")

print(get_account_balance("100001", user["user_id"]))
print(get_account_balance("100002", user["user_id"]))

print("\nInitiating ₹1 test transfer...")

result = initiate_transfer(
    sender_account="100001",
    receiver_account="100002",
    amount_rupees=1,
    authenticated_user_id=user["user_id"],
    idempotency_key=idempotency_key
)

print("\nTransfer result:")
print(result)

print("\nRetrying the same request...")

retry_result = initiate_transfer(
    sender_account="100001",
    receiver_account="100002",
    amount_rupees=1,
    authenticated_user_id=user["user_id"],
    idempotency_key=idempotency_key
)

print(retry_result)

print("\nFinal balances:")

print(get_account_balance("100001", user["user_id"]))
print(get_account_balance("100002", user["user_id"]))
