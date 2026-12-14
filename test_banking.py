
from database.banking import (
    check_transaction_status,
    get_account_balance
)


print("\n--- Transaction Status Test ---")

result = check_transaction_status("TXN1001")
print(result)

print("\n--- Account Balance Test ---")

balance = get_account_balance("100001")
print(balance)

print("\n--- Invalid Transaction Test ---")

invalid = check_transaction_status("TXN9999")
print(invalid)
