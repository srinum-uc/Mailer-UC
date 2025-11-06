"""
Production-ready Schwab API OAuth integration for fetching account data and transactions.

This module implements the complete OAuth 2.0 authorization flow for Schwab API,
including token management, automatic refresh, and transaction history retrieval.
"""
import os
import json
import time
import base64
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional, Any
from urllib.parse import urlencode, parse_qs, urlparse
import http.server
import socketserver
import threading

import requests


class SchwabOAuthManager:
    """
    Manages OAuth 2.0 authentication flow for Schwab API.

    Handles authorization, token exchange, token refresh, and secure token storage.
    """

    # Schwab API OAuth endpoints
    AUTHORIZATION_URL = "https://api.schwabapi.com/v1/oauth/authorize"
    TOKEN_URL = "https://api.schwabapi.com/v1/oauth/token"
    BASE_API_URL = "https://api.schwabapi.com"

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        redirect_uri: str = "https://127.0.0.1:8182",
        token_file: Optional[str] = None
    ):
        """
        Initialize the OAuth manager.

        Args:
            client_id: Schwab application client ID (App Key)
            client_secret: Schwab application client secret
            redirect_uri: OAuth redirect URI (must match app registration)
            token_file: Path to store tokens (defaults to ~/.schwab_tokens.json)
        """
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri

        # Set default token file location
        if token_file is None:
            token_file = str(Path.home() / ".schwab_tokens.json")
        self.token_file = token_file

        self.access_token: Optional[str] = None
        self.refresh_token: Optional[str] = None
        self.token_expiry: Optional[datetime] = None

        # Load existing tokens if available
        self._load_tokens()

    def _encode_credentials(self) -> str:
        """Encode client credentials for Basic Authentication."""
        credentials = f"{self.client_id}:{self.client_secret}"
        encoded = base64.b64encode(credentials.encode()).decode()
        return f"Basic {encoded}"

    def _save_tokens(self) -> None:
        """Save tokens to file securely."""
        token_data = {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "token_expiry": self.token_expiry.isoformat() if self.token_expiry else None,
            "last_updated": datetime.now().isoformat()
        }

        try:
            # Write with secure permissions (600)
            with open(self.token_file, 'w') as f:
                json.dump(token_data, f, indent=2)
            os.chmod(self.token_file, 0o600)
            print(f"✓ Tokens saved to {self.token_file}")
        except Exception as e:
            print(f"Error saving tokens: {e}")

    def _load_tokens(self) -> bool:
        """
        Load tokens from file.

        Returns:
            bool: True if tokens loaded successfully, False otherwise
        """
        if not os.path.exists(self.token_file):
            return False

        try:
            with open(self.token_file, 'r') as f:
                token_data = json.load(f)

            self.access_token = token_data.get("access_token")
            self.refresh_token = token_data.get("refresh_token")

            expiry_str = token_data.get("token_expiry")
            if expiry_str:
                self.token_expiry = datetime.fromisoformat(expiry_str)

            print(f"✓ Tokens loaded from {self.token_file}")
            return True
        except Exception as e:
            print(f"Error loading tokens: {e}")
            return False

    def get_authorization_url(self) -> str:
        """
        Generate the authorization URL for user login.

        Returns:
            str: Authorization URL to redirect user to
        """
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": "api"  # Schwab uses 'api' scope for full access
        }

        return f"{self.AUTHORIZATION_URL}?{urlencode(params)}"

    def authorize_interactive(self) -> bool:
        """
        Run interactive OAuth authorization flow with local callback server.

        Opens browser for user login and captures the authorization code.

        Returns:
            bool: True if authorization successful, False otherwise
        """
        # Parse redirect URI to get port
        parsed_uri = urlparse(self.redirect_uri)
        port = parsed_uri.port or 8182

        # Variable to store authorization code
        auth_code_container = {"code": None, "error": None}

        class CallbackHandler(http.server.SimpleHTTPRequestHandler):
            def do_GET(self):
                # Parse query parameters
                query = parse_qs(urlparse(self.path).query)

                if "code" in query:
                    auth_code_container["code"] = query["code"][0]
                    self.send_response(200)
                    self.send_header("Content-type", "text/html")
                    self.end_headers()
                    self.wfile.write(b"""
                    <html>
                    <body>
                    <h1>Authorization Successful!</h1>
                    <p>You can close this window and return to your application.</p>
                    </body>
                    </html>
                    """)
                elif "error" in query:
                    auth_code_container["error"] = query["error"][0]
                    self.send_response(400)
                    self.send_header("Content-type", "text/html")
                    self.end_headers()
                    self.wfile.write(b"<html><body><h1>Authorization Failed</h1></body></html>")
                else:
                    self.send_response(400)
                    self.send_header("Content-type", "text/html")
                    self.end_headers()
                    self.wfile.write(b"<html><body><h1>Invalid Request</h1></body></html>")

            def log_message(self, format, *args):
                # Suppress console logs
                pass

        # Start local server
        try:
            with socketserver.TCPServer(("", port), CallbackHandler) as httpd:
                print(f"🌐 Starting callback server on port {port}...")

                # Open authorization URL in browser
                auth_url = self.get_authorization_url()
                print(f"\n🔐 Opening browser for Schwab login...")
                print(f"If browser doesn't open, visit: {auth_url}\n")
                webbrowser.open(auth_url)

                # Wait for callback (timeout after 5 minutes)
                timeout = 300
                start_time = time.time()
                while auth_code_container["code"] is None and auth_code_container["error"] is None:
                    httpd.handle_request()
                    if time.time() - start_time > timeout:
                        print("❌ Authorization timeout")
                        return False

                if auth_code_container["error"]:
                    print(f"❌ Authorization error: {auth_code_container['error']}")
                    return False

                if auth_code_container["code"]:
                    print("✓ Authorization code received")
                    return self.exchange_code_for_token(auth_code_container["code"])

        except Exception as e:
            print(f"❌ Error during authorization: {e}")
            return False

    def exchange_code_for_token(self, authorization_code: str) -> bool:
        """
        Exchange authorization code for access and refresh tokens.

        Args:
            authorization_code: The authorization code from OAuth callback

        Returns:
            bool: True if token exchange successful, False otherwise
        """
        headers = {
            "Authorization": self._encode_credentials(),
            "Content-Type": "application/x-www-form-urlencoded"
        }

        data = {
            "grant_type": "authorization_code",
            "code": authorization_code,
            "redirect_uri": self.redirect_uri
        }

        try:
            response = requests.post(self.TOKEN_URL, headers=headers, data=data)

            if response.status_code == 200:
                token_data = response.json()
                self.access_token = token_data["access_token"]
                self.refresh_token = token_data["refresh_token"]

                # Calculate token expiry (default 30 minutes)
                expires_in = token_data.get("expires_in", 1800)
                self.token_expiry = datetime.now() + timedelta(seconds=expires_in)

                self._save_tokens()
                print("✓ Access token obtained successfully")
                return True
            else:
                print(f"❌ Token exchange failed: {response.status_code}")
                print(f"Response: {response.text}")
                return False

        except Exception as e:
            print(f"❌ Error exchanging code for token: {e}")
            return False

    def refresh_access_token(self) -> bool:
        """
        Refresh the access token using the refresh token.

        Returns:
            bool: True if refresh successful, False otherwise
        """
        if not self.refresh_token:
            print("❌ No refresh token available")
            return False

        headers = {
            "Authorization": self._encode_credentials(),
            "Content-Type": "application/x-www-form-urlencoded"
        }

        data = {
            "grant_type": "refresh_token",
            "refresh_token": self.refresh_token
        }

        try:
            response = requests.post(self.TOKEN_URL, headers=headers, data=data)

            if response.status_code == 200:
                token_data = response.json()
                self.access_token = token_data["access_token"]

                # Refresh token may be updated
                if "refresh_token" in token_data:
                    self.refresh_token = token_data["refresh_token"]

                # Calculate token expiry
                expires_in = token_data.get("expires_in", 1800)
                self.token_expiry = datetime.now() + timedelta(seconds=expires_in)

                self._save_tokens()
                print("✓ Access token refreshed successfully")
                return True
            else:
                print(f"❌ Token refresh failed: {response.status_code}")
                print(f"Response: {response.text}")

                # If refresh token is invalid/expired, need to re-authorize
                if response.status_code == 401:
                    print("⚠️  Refresh token expired. Re-authorization required.")

                return False

        except Exception as e:
            print(f"❌ Error refreshing token: {e}")
            return False

    def ensure_valid_token(self) -> bool:
        """
        Ensure we have a valid access token, refreshing if necessary.

        Returns:
            bool: True if valid token available, False otherwise
        """
        # Check if we have tokens
        if not self.access_token:
            print("⚠️  No access token available. Authorization required.")
            return False

        # Check if token is expired or expiring soon (within 5 minutes)
        if self.token_expiry:
            time_until_expiry = self.token_expiry - datetime.now()
            if time_until_expiry.total_seconds() < 300:  # 5 minutes
                print("🔄 Access token expiring soon, refreshing...")
                return self.refresh_access_token()

        return True

    def get_valid_token(self) -> Optional[str]:
        """
        Get a valid access token, refreshing if necessary.

        Returns:
            Optional[str]: Valid access token or None if unavailable
        """
        if self.ensure_valid_token():
            return self.access_token
        return None


class SchwabAPIClient:
    """
    Client for interacting with Schwab API endpoints.

    Provides methods for fetching account data, positions, transactions, etc.
    """

    def __init__(self, oauth_manager: SchwabOAuthManager):
        """
        Initialize API client.

        Args:
            oauth_manager: Configured OAuth manager instance
        """
        self.oauth = oauth_manager
        self.base_url = SchwabOAuthManager.BASE_API_URL

    def _make_request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict] = None,
        data: Optional[Dict] = None
    ) -> requests.Response:
        """
        Make authenticated API request.

        Args:
            method: HTTP method (GET, POST, etc.)
            endpoint: API endpoint path
            params: Query parameters
            data: Request body data

        Returns:
            requests.Response: API response
        """
        token = self.oauth.get_valid_token()
        if not token:
            raise Exception("No valid access token available")

        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }

        url = f"{self.base_url}{endpoint}"

        response = requests.request(
            method=method,
            url=url,
            headers=headers,
            params=params,
            json=data
        )

        return response

    def get_account_numbers(self) -> Dict[str, Any]:
        """
        Get all account numbers linked to the user.

        Returns:
            Dict: Account numbers and hash values
        """
        response = self._make_request("GET", "/trader/v1/accounts/accountNumbers")
        response.raise_for_status()
        return response.json()

    def get_account(
        self,
        account_hash: str,
        fields: Optional[str] = "positions"
    ) -> Dict[str, Any]:
        """
        Get specific account details.

        Args:
            account_hash: Encrypted account identifier
            fields: Fields to include (positions, orders)

        Returns:
            Dict: Account details
        """
        params = {}
        if fields:
            params["fields"] = fields

        response = self._make_request(
            "GET",
            f"/trader/v1/accounts/{account_hash}",
            params=params
        )
        response.raise_for_status()
        return response.json()

    def get_transactions(
        self,
        account_hash: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        types: Optional[str] = None,
        symbol: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Get transaction history for an account.

        Args:
            account_hash: Encrypted account identifier
            start_date: Start date for transaction history
            end_date: End date for transaction history
            types: Transaction types to filter (comma-separated)
            symbol: Symbol to filter transactions

        Returns:
            List[Dict]: List of transactions
        """
        params = {}

        if start_date:
            params["startDate"] = start_date.strftime("%Y-%m-%d")

        if end_date:
            params["endDate"] = end_date.strftime("%Y-%m-%d")

        if types:
            params["types"] = types

        if symbol:
            params["symbol"] = symbol

        response = self._make_request(
            "GET",
            f"/trader/v1/accounts/{account_hash}/transactions",
            params=params
        )
        response.raise_for_status()
        return response.json()

    def get_transaction(
        self,
        account_hash: str,
        transaction_id: str
    ) -> Dict[str, Any]:
        """
        Get details of a specific transaction.

        Args:
            account_hash: Encrypted account identifier
            transaction_id: Transaction identifier

        Returns:
            Dict: Transaction details
        """
        response = self._make_request(
            "GET",
            f"/trader/v1/accounts/{account_hash}/transactions/{transaction_id}"
        )
        response.raise_for_status()
        return response.json()


class SchwabAPITool:
    """
    Production-ready tool for Schwab API integration.

    Handles OAuth authentication and provides access to account data and transactions.
    """

    name: str = "Schwab Financial Data Retriever"
    description: str = (
        "Connects to Schwab's API to fetch real-time and historical account data "
        "(balances, positions, transactions) using OAuth 2.0 authentication."
    )

    def __init__(
        self,
        client_id: Optional[str] = None,
        client_secret: Optional[str] = None,
        redirect_uri: str = "https://127.0.0.1:8182",
        token_file: Optional[str] = None
    ):
        """
        Initialize Schwab API Tool.

        Args:
            client_id: Schwab app client ID (defaults to SCHWAB_CLIENT_ID env var)
            client_secret: Schwab app secret (defaults to SCHWAB_CLIENT_SECRET env var)
            redirect_uri: OAuth redirect URI
            token_file: Path to token storage file
        """
        # Get credentials from environment if not provided
        self.client_id = client_id or os.environ.get("SCHWAB_CLIENT_ID")
        self.client_secret = client_secret or os.environ.get("SCHWAB_CLIENT_SECRET")

        if not self.client_id or not self.client_secret:
            raise ValueError(
                "Schwab credentials not provided. Set SCHWAB_CLIENT_ID and "
                "SCHWAB_CLIENT_SECRET environment variables or pass them to constructor."
            )

        # Initialize OAuth manager
        self.oauth = SchwabOAuthManager(
            client_id=self.client_id,
            client_secret=self.client_secret,
            redirect_uri=redirect_uri,
            token_file=token_file
        )

        # Initialize API client
        self.client = SchwabAPIClient(self.oauth)

    def authorize(self) -> bool:
        """
        Run interactive OAuth authorization flow.

        Returns:
            bool: True if authorization successful
        """
        return self.oauth.authorize_interactive()

    def _run(self, account_id: str, data_request: str, **kwargs) -> str:
        """
        Execute API call to fetch requested data.

        Args:
            account_id: Schwab account hash or account number
            data_request: Type of data to fetch (transactions, account, positions)
            **kwargs: Additional parameters for the request

        Returns:
            str: JSON string containing requested data or error message
        """
        try:
            # Ensure we have a valid token
            if not self.oauth.ensure_valid_token():
                return json.dumps({
                    "error": "Authentication required",
                    "message": "Please run authorize() method first"
                })

            print(f"--- 🛠️ Tool Executing: Fetching {data_request} for account {account_id} ---")

            # Handle different data request types
            if data_request.lower() == "transactions":
                # Get transactions with optional filters
                start_date = kwargs.get("start_date")
                end_date = kwargs.get("end_date")
                types = kwargs.get("types")
                symbol = kwargs.get("symbol")

                data = self.client.get_transactions(
                    account_hash=account_id,
                    start_date=start_date,
                    end_date=end_date,
                    types=types,
                    symbol=symbol
                )

            elif data_request.lower() == "account":
                # Get account details
                fields = kwargs.get("fields", "positions")
                data = self.client.get_account(
                    account_hash=account_id,
                    fields=fields
                )

            elif data_request.lower() == "account_numbers":
                # Get all account numbers
                data = self.client.get_account_numbers()

            elif data_request.lower() == "positions":
                # Get account with positions
                data = self.client.get_account(
                    account_hash=account_id,
                    fields="positions"
                )

            else:
                return json.dumps({
                    "error": "Invalid data request type",
                    "message": f"Unknown request type: {data_request}",
                    "supported_types": [
                        "transactions",
                        "account",
                        "account_numbers",
                        "positions"
                    ]
                })

            return json.dumps(data, indent=2)

        except requests.HTTPError as e:
            return json.dumps({
                "error": "HTTP Error",
                "status_code": e.response.status_code,
                "message": e.response.text
            })

        except Exception as e:
            return json.dumps({
                "error": "Execution Error",
                "message": str(e)
            })

    def get_transactions(
        self,
        account_hash: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        days_back: int = 30
    ) -> str:
        """
        Convenience method to get transaction history.

        Args:
            account_hash: Account identifier
            start_date: Start date for transactions
            end_date: End date for transactions
            days_back: Number of days to look back (if dates not provided)

        Returns:
            str: JSON string of transactions
        """
        if not start_date:
            start_date = datetime.now() - timedelta(days=days_back)

        if not end_date:
            end_date = datetime.now()

        return self._run(
            account_id=account_hash,
            data_request="transactions",
            start_date=start_date,
            end_date=end_date
        )


# Example usage
if __name__ == "__main__":
    # Initialize the tool (credentials from environment variables)
    tool = SchwabAPITool()

    # Run authorization flow (only needed once or when tokens expire)
    print("Starting Schwab API authorization...")
    if tool.authorize():
        print("\n✓ Authorization complete!")

        # Get account numbers
        print("\nFetching account numbers...")
        accounts_json = tool._run("", "account_numbers")
        accounts = json.loads(accounts_json)
        print(json.dumps(accounts, indent=2))

        if accounts and len(accounts) > 0:
            account_hash = accounts[0].get("hashValue")

            # Get transaction history for last 30 days
            print(f"\nFetching transactions for account {account_hash}...")
            transactions_json = tool.get_transactions(account_hash, days_back=30)
            print(transactions_json)
    else:
        print("❌ Authorization failed")
