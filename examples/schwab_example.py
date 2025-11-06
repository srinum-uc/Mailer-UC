"""
Example usage of the Schwab API Tool.

This script demonstrates how to:
1. Initialize the Schwab API tool
2. Run OAuth authorization
3. Fetch account numbers
4. Get transaction history
5. Get account positions
"""
import os
import json
from datetime import datetime, timedelta
from pathlib import Path

# Add parent directory to path to import neosophia
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from neosophia.agents.schwab_api import SchwabAPITool


def main():
    """Main example function."""

    print("=" * 60)
    print("Schwab API Tool Example")
    print("=" * 60)

    # Check if credentials are set
    if not os.environ.get("SCHWAB_CLIENT_ID"):
        print("\n⚠️  SCHWAB_CLIENT_ID not set in environment variables")
        print("Please set your credentials:")
        print("  export SCHWAB_CLIENT_ID='your_client_id'")
        print("  export SCHWAB_CLIENT_SECRET='your_client_secret'")
        print("\nOr create a .env file and load it with python-dotenv")
        return

    try:
        # Initialize the tool
        print("\n1. Initializing Schwab API Tool...")
        tool = SchwabAPITool()
        print("   ✓ Tool initialized")

        # Check if we have valid tokens
        has_valid_token = tool.oauth.ensure_valid_token()

        if not has_valid_token:
            print("\n2. Running OAuth Authorization...")
            print("   This will open your browser for Schwab login.")

            if tool.authorize():
                print("   ✓ Authorization successful!")
            else:
                print("   ❌ Authorization failed")
                return
        else:
            print("\n2. ✓ Already authorized with valid token")

        # Get account numbers
        print("\n3. Fetching account numbers...")
        accounts_json = tool._run("", "account_numbers")
        accounts_data = json.loads(accounts_json)

        if "error" in accounts_data:
            print(f"   ❌ Error: {accounts_data['error']}")
            print(f"   Message: {accounts_data.get('message', 'Unknown error')}")
            return

        print(f"   ✓ Found {len(accounts_data)} account(s)")

        for idx, account in enumerate(accounts_data):
            print(f"\n   Account {idx + 1}:")
            print(f"     Account Number: {account.get('accountNumber', 'N/A')}")
            print(f"     Hash Value: {account.get('hashValue', 'N/A')}")

        if not accounts_data:
            print("   No accounts found")
            return

        # Use the first account for examples
        account_hash = accounts_data[0].get("hashValue")

        # Get account details with positions
        print(f"\n4. Fetching account details for {account_hash}...")
        account_json = tool._run(account_hash, "positions")
        account_info = json.loads(account_json)

        if "error" not in account_info:
            print("   ✓ Account details retrieved")
            # Print summary (avoid printing sensitive data in full)
            if "securitiesAccount" in account_info:
                sec_account = account_info["securitiesAccount"]
                print(f"     Account Type: {sec_account.get('type', 'N/A')}")

                # Check for current balances
                if "currentBalances" in sec_account:
                    balances = sec_account["currentBalances"]
                    print(f"     Liquid Value: ${balances.get('liquidationValue', 0):,.2f}")

                # Check for positions
                if "positions" in sec_account:
                    positions = sec_account["positions"]
                    print(f"     Number of Positions: {len(positions)}")

                    if positions:
                        print("\n     Top 3 Positions:")
                        for pos in positions[:3]:
                            instrument = pos.get("instrument", {})
                            symbol = instrument.get("symbol", "N/A")
                            quantity = pos.get("longQuantity", 0)
                            market_value = pos.get("marketValue", 0)
                            print(f"       • {symbol}: {quantity} shares (${market_value:,.2f})")
        else:
            print(f"   ❌ Error: {account_info['error']}")

        # Get transaction history
        print(f"\n5. Fetching transaction history (last 30 days)...")
        transactions_json = tool.get_transactions(
            account_hash=account_hash,
            days_back=30
        )
        transactions = json.loads(transactions_json)

        if "error" not in transactions:
            if isinstance(transactions, list):
                print(f"   ✓ Found {len(transactions)} transaction(s)")

                if transactions:
                    print("\n   Recent Transactions:")
                    for trans in transactions[:5]:  # Show first 5
                        trans_type = trans.get("type", "N/A")
                        trans_date = trans.get("transactionDate", "N/A")
                        description = trans.get("description", "N/A")
                        amount = trans.get("netAmount", 0)

                        print(f"     • {trans_date}: {trans_type} - {description} (${amount:,.2f})")
            else:
                print("   No transactions found")
        else:
            print(f"   ❌ Error: {transactions.get('error')}")
            print(f"   Message: {transactions.get('message', 'Unknown error')}")

        # Example: Get transactions for a specific date range
        print(f"\n6. Fetching transactions for specific date range...")
        start_date = datetime.now() - timedelta(days=7)
        end_date = datetime.now()

        range_transactions_json = tool._run(
            account_id=account_hash,
            data_request="transactions",
            start_date=start_date,
            end_date=end_date
        )
        range_transactions = json.loads(range_transactions_json)

        if "error" not in range_transactions:
            if isinstance(range_transactions, list):
                print(f"   ✓ Found {len(range_transactions)} transaction(s) in last 7 days")
        else:
            print(f"   ❌ Error: {range_transactions.get('error')}")

        print("\n" + "=" * 60)
        print("✓ Example completed successfully!")
        print("=" * 60)

    except Exception as e:
        print(f"\n❌ An error occurred: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    # Optional: Load environment variables from .env file
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        print("Note: python-dotenv not installed. Using system environment variables.")

    main()
