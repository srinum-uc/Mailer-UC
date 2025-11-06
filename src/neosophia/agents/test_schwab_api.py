"""
Unit tests for Schwab API integration.
"""
import os
import json
import unittest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime, timedelta
from pathlib import Path
import tempfile

# Import the classes to test
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from neosophia.agents.schwab_api import (
    SchwabOAuthManager,
    SchwabAPIClient,
    SchwabAPITool
)


class TestSchwabOAuthManager(unittest.TestCase):
    """Test cases for SchwabOAuthManager."""

    def setUp(self):
        """Set up test fixtures."""
        self.client_id = "test_client_id"
        self.client_secret = "test_client_secret"
        self.redirect_uri = "https://127.0.0.1:8182"

        # Use temporary file for tokens
        self.temp_token_file = tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json')
        self.temp_token_file.close()

        self.oauth = SchwabOAuthManager(
            client_id=self.client_id,
            client_secret=self.client_secret,
            redirect_uri=self.redirect_uri,
            token_file=self.temp_token_file.name
        )

    def tearDown(self):
        """Clean up test fixtures."""
        # Remove temporary token file
        if os.path.exists(self.temp_token_file.name):
            os.remove(self.temp_token_file.name)

    def test_initialization(self):
        """Test OAuth manager initialization."""
        self.assertEqual(self.oauth.client_id, self.client_id)
        self.assertEqual(self.oauth.client_secret, self.client_secret)
        self.assertEqual(self.oauth.redirect_uri, self.redirect_uri)
        self.assertEqual(self.oauth.token_file, self.temp_token_file.name)

    def test_encode_credentials(self):
        """Test credential encoding for Basic Auth."""
        encoded = self.oauth._encode_credentials()
        self.assertTrue(encoded.startswith("Basic "))

        # Decode and verify
        import base64
        decoded = base64.b64decode(encoded.split(" ")[1]).decode()
        self.assertEqual(decoded, f"{self.client_id}:{self.client_secret}")

    def test_get_authorization_url(self):
        """Test authorization URL generation."""
        from urllib.parse import unquote
        auth_url = self.oauth.get_authorization_url()

        self.assertIn("https://api.schwabapi.com/v1/oauth/authorize", auth_url)
        self.assertIn(f"client_id={self.client_id}", auth_url)
        # URL-decode the auth_url to check for redirect_uri
        self.assertIn(self.redirect_uri, unquote(auth_url))
        self.assertIn("response_type=code", auth_url)
        self.assertIn("scope=api", auth_url)

    def test_save_and_load_tokens(self):
        """Test token persistence."""
        # Set test tokens
        self.oauth.access_token = "test_access_token"
        self.oauth.refresh_token = "test_refresh_token"
        self.oauth.token_expiry = datetime.now() + timedelta(minutes=30)

        # Save tokens
        self.oauth._save_tokens()

        # Create new OAuth manager and load tokens
        new_oauth = SchwabOAuthManager(
            client_id=self.client_id,
            client_secret=self.client_secret,
            token_file=self.temp_token_file.name
        )

        # Verify loaded tokens
        self.assertEqual(new_oauth.access_token, "test_access_token")
        self.assertEqual(new_oauth.refresh_token, "test_refresh_token")
        self.assertIsNotNone(new_oauth.token_expiry)

    @patch('requests.post')
    def test_exchange_code_for_token_success(self, mock_post):
        """Test successful token exchange."""
        # Mock successful response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "access_token": "new_access_token",
            "refresh_token": "new_refresh_token",
            "expires_in": 1800
        }
        mock_post.return_value = mock_response

        # Test token exchange
        result = self.oauth.exchange_code_for_token("test_auth_code")

        self.assertTrue(result)
        self.assertEqual(self.oauth.access_token, "new_access_token")
        self.assertEqual(self.oauth.refresh_token, "new_refresh_token")
        self.assertIsNotNone(self.oauth.token_expiry)

    @patch('requests.post')
    def test_exchange_code_for_token_failure(self, mock_post):
        """Test failed token exchange."""
        # Mock failed response
        mock_response = Mock()
        mock_response.status_code = 400
        mock_response.text = "Invalid authorization code"
        mock_post.return_value = mock_response

        # Test token exchange
        result = self.oauth.exchange_code_for_token("invalid_code")

        self.assertFalse(result)
        self.assertIsNone(self.oauth.access_token)

    @patch('requests.post')
    def test_refresh_access_token_success(self, mock_post):
        """Test successful token refresh."""
        # Set initial refresh token
        self.oauth.refresh_token = "test_refresh_token"

        # Mock successful response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "access_token": "refreshed_access_token",
            "expires_in": 1800
        }
        mock_post.return_value = mock_response

        # Test token refresh
        result = self.oauth.refresh_access_token()

        self.assertTrue(result)
        self.assertEqual(self.oauth.access_token, "refreshed_access_token")

    @patch('requests.post')
    def test_refresh_access_token_failure(self, mock_post):
        """Test failed token refresh."""
        # Set initial refresh token
        self.oauth.refresh_token = "expired_refresh_token"

        # Mock failed response
        mock_response = Mock()
        mock_response.status_code = 401
        mock_response.text = "Invalid refresh token"
        mock_post.return_value = mock_response

        # Test token refresh
        result = self.oauth.refresh_access_token()

        self.assertFalse(result)

    def test_ensure_valid_token_no_token(self):
        """Test ensure_valid_token when no token exists."""
        result = self.oauth.ensure_valid_token()
        self.assertFalse(result)

    def test_ensure_valid_token_valid_token(self):
        """Test ensure_valid_token with valid token."""
        # Set valid token
        self.oauth.access_token = "valid_token"
        self.oauth.token_expiry = datetime.now() + timedelta(hours=1)

        result = self.oauth.ensure_valid_token()
        self.assertTrue(result)

    @patch.object(SchwabOAuthManager, 'refresh_access_token')
    def test_ensure_valid_token_expiring_soon(self, mock_refresh):
        """Test ensure_valid_token with token expiring soon."""
        # Set token expiring in 2 minutes
        self.oauth.access_token = "expiring_token"
        self.oauth.refresh_token = "refresh_token"
        self.oauth.token_expiry = datetime.now() + timedelta(minutes=2)

        mock_refresh.return_value = True

        result = self.oauth.ensure_valid_token()

        # Should trigger refresh
        mock_refresh.assert_called_once()


class TestSchwabAPIClient(unittest.TestCase):
    """Test cases for SchwabAPIClient."""

    def setUp(self):
        """Set up test fixtures."""
        # Create mock OAuth manager
        self.mock_oauth = Mock(spec=SchwabOAuthManager)
        self.mock_oauth.get_valid_token.return_value = "test_access_token"

        self.client = SchwabAPIClient(oauth_manager=self.mock_oauth)

    @patch('requests.request')
    def test_get_account_numbers_success(self, mock_request):
        """Test successful account numbers retrieval."""
        # Mock response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = [
            {"accountNumber": "12345", "hashValue": "hash1"},
            {"accountNumber": "67890", "hashValue": "hash2"}
        ]
        mock_response.raise_for_status = Mock()
        mock_request.return_value = mock_response

        # Test
        result = self.client.get_account_numbers()

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["accountNumber"], "12345")

    @patch('requests.request')
    def test_get_account_success(self, mock_request):
        """Test successful account details retrieval."""
        # Mock response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "securitiesAccount": {
                "type": "CASH",
                "accountNumber": "12345"
            }
        }
        mock_response.raise_for_status = Mock()
        mock_request.return_value = mock_response

        # Test
        result = self.client.get_account("hash1", fields="positions")

        self.assertIn("securitiesAccount", result)
        self.assertEqual(result["securitiesAccount"]["type"], "CASH")

    @patch('requests.request')
    def test_get_transactions_success(self, mock_request):
        """Test successful transactions retrieval."""
        # Mock response
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = [
            {"type": "TRADE", "description": "Buy AAPL", "netAmount": -1000},
            {"type": "DIVIDEND", "description": "DIV", "netAmount": 50}
        ]
        mock_response.raise_for_status = Mock()
        mock_request.return_value = mock_response

        # Test
        start_date = datetime(2024, 1, 1)
        end_date = datetime(2024, 12, 31)
        result = self.client.get_transactions("hash1", start_date=start_date, end_date=end_date)

        self.assertEqual(len(result), 2)
        self.assertEqual(result[0]["type"], "TRADE")


class TestSchwabAPITool(unittest.TestCase):
    """Test cases for SchwabAPITool."""

    def setUp(self):
        """Set up test fixtures."""
        # Set environment variables for testing
        os.environ["SCHWAB_CLIENT_ID"] = "test_client_id"
        os.environ["SCHWAB_CLIENT_SECRET"] = "test_client_secret"

        # Use temporary file for tokens
        self.temp_token_file = tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json')
        self.temp_token_file.close()

        self.tool = SchwabAPITool(token_file=self.temp_token_file.name)

    def tearDown(self):
        """Clean up test fixtures."""
        # Remove temporary token file
        if os.path.exists(self.temp_token_file.name):
            os.remove(self.temp_token_file.name)

        # Clean up environment variables
        if "SCHWAB_CLIENT_ID" in os.environ:
            del os.environ["SCHWAB_CLIENT_ID"]
        if "SCHWAB_CLIENT_SECRET" in os.environ:
            del os.environ["SCHWAB_CLIENT_SECRET"]

    def test_initialization_from_env(self):
        """Test tool initialization from environment variables."""
        self.assertEqual(self.tool.client_id, "test_client_id")
        self.assertEqual(self.tool.client_secret, "test_client_secret")

    def test_initialization_without_credentials(self):
        """Test tool initialization without credentials."""
        # Remove environment variables
        del os.environ["SCHWAB_CLIENT_ID"]
        del os.environ["SCHWAB_CLIENT_SECRET"]

        with self.assertRaises(ValueError):
            SchwabAPITool()

    @patch.object(SchwabAPIClient, 'get_account_numbers')
    @patch.object(SchwabOAuthManager, 'ensure_valid_token')
    def test_run_account_numbers(self, mock_ensure_token, mock_get_accounts):
        """Test _run method with account_numbers request."""
        mock_ensure_token.return_value = True
        mock_get_accounts.return_value = [
            {"accountNumber": "12345", "hashValue": "hash1"}
        ]

        result = self.tool._run("", "account_numbers")
        result_data = json.loads(result)

        self.assertEqual(len(result_data), 1)
        self.assertEqual(result_data[0]["accountNumber"], "12345")

    @patch.object(SchwabAPIClient, 'get_transactions')
    @patch.object(SchwabOAuthManager, 'ensure_valid_token')
    def test_run_transactions(self, mock_ensure_token, mock_get_transactions):
        """Test _run method with transactions request."""
        mock_ensure_token.return_value = True
        mock_get_transactions.return_value = [
            {"type": "TRADE", "description": "Buy AAPL"}
        ]

        result = self.tool._run("hash1", "transactions")
        result_data = json.loads(result)

        self.assertEqual(len(result_data), 1)
        self.assertEqual(result_data[0]["type"], "TRADE")

    @patch.object(SchwabOAuthManager, 'ensure_valid_token')
    def test_run_invalid_request_type(self, mock_ensure_token):
        """Test _run method with invalid request type."""
        mock_ensure_token.return_value = True

        result = self.tool._run("hash1", "invalid_type")
        result_data = json.loads(result)

        self.assertIn("error", result_data)
        self.assertEqual(result_data["error"], "Invalid data request type")

    @patch.object(SchwabOAuthManager, 'ensure_valid_token')
    def test_run_no_auth(self, mock_ensure_token):
        """Test _run method without authentication."""
        mock_ensure_token.return_value = False

        result = self.tool._run("hash1", "transactions")
        result_data = json.loads(result)

        self.assertIn("error", result_data)
        self.assertEqual(result_data["error"], "Authentication required")


if __name__ == "__main__":
    unittest.main()
