# Schwab API Integration Setup Guide

This guide explains how to set up and use the production-ready Schwab API integration for fetching account data and transaction history.

## Table of Contents

1. [Overview](#overview)
2. [Prerequisites](#prerequisites)
3. [Setup Instructions](#setup-instructions)
4. [Usage](#usage)
5. [OAuth Flow](#oauth-flow)
6. [API Reference](#api-reference)
7. [Troubleshooting](#troubleshooting)

## Overview

The Schwab API integration provides:

- ✅ Complete OAuth 2.0 authentication flow
- ✅ Automatic token refresh
- ✅ Secure token storage
- ✅ Transaction history retrieval
- ✅ Account balance and position data
- ✅ Production-ready error handling

## Prerequisites

### 1. Schwab Developer Account

1. Go to [Schwab Developer Portal](https://developer.schwab.com/)
2. Create a developer account (separate from your trading account)
3. Verify your email address

### 2. Register Your Application

1. Log into the [Developer Dashboard](https://developer.schwab.com/dashboard)
2. Click "Create New App"
3. Fill in the application details:
   - **App Name**: Your application name
   - **Callback URL**: `https://127.0.0.1:8182` (or your preferred local URL)
   - **API Products**: Select "Accounts and Trading Production"

4. Wait for app approval (can take 1-3 business days)
5. Once approved (status: "Ready For Use"), note your credentials:
   - **Client ID** (App Key)
   - **Client Secret** (App Secret)

### 3. Python Environment

- Python 3.8 or higher
- Required packages (see `requirements.txt`)

## Setup Instructions

### Step 1: Install Dependencies

```bash
pip install -r requirements.txt
```

### Step 2: Configure Credentials

Create a `.env` file in the project root (copy from `.env.example`):

```bash
cp .env.example .env
```

Edit `.env` and add your credentials:

```bash
# Schwab API Credentials
SCHWAB_CLIENT_ID=your_client_id_here
SCHWAB_CLIENT_SECRET=your_client_secret_here
```

**Important**: Never commit your `.env` file to version control!

### Step 3: Run Initial Authorization

Run the example script to authorize the application:

```bash
python examples/schwab_example.py
```

This will:
1. Open your browser for Schwab login
2. Redirect you to authorize the application
3. Save the tokens securely to `~/.schwab_tokens.json`

## Usage

### Basic Example

```python
from neosophia.agents.schwab_api import SchwabAPITool
from datetime import datetime, timedelta

# Initialize the tool (reads credentials from environment)
tool = SchwabAPITool()

# First-time authorization (only needed once or when tokens expire)
if not tool.oauth.ensure_valid_token():
    tool.authorize()

# Get account numbers
accounts_json = tool._run("", "account_numbers")
print(accounts_json)

# Get transaction history (last 30 days)
account_hash = "your_account_hash"
transactions = tool.get_transactions(account_hash, days_back=30)
print(transactions)

# Get account positions
positions = tool._run(account_hash, "positions")
print(positions)
```

### Advanced Usage

#### Get Transactions for Date Range

```python
from datetime import datetime, timedelta

start_date = datetime(2024, 1, 1)
end_date = datetime(2024, 12, 31)

transactions = tool._run(
    account_id=account_hash,
    data_request="transactions",
    start_date=start_date,
    end_date=end_date
)
```

#### Filter Transactions by Symbol

```python
transactions = tool._run(
    account_id=account_hash,
    data_request="transactions",
    symbol="AAPL"
)
```

#### Get Account Details

```python
account_details = tool._run(
    account_id=account_hash,
    data_request="account",
    fields="positions"
)
```

## OAuth Flow

### Token Lifecycle

```
┌─────────────────────────────────────────────────────────────┐
│                     OAuth 2.0 Flow                          │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  1. User Authorization                                      │
│     └─> Browser opens to Schwab login                      │
│                                                             │
│  2. Authorization Code                                      │
│     └─> Redirect with code to localhost                    │
│                                                             │
│  3. Token Exchange                                          │
│     └─> Exchange code for access + refresh tokens          │
│                                                             │
│  4. Token Storage                                           │
│     └─> Save tokens to ~/.schwab_tokens.json               │
│                                                             │
│  5. API Requests                                            │
│     └─> Use access token for API calls                     │
│                                                             │
│  6. Token Refresh (every 30 minutes)                        │
│     └─> Automatic refresh using refresh token              │
│                                                             │
│  7. Re-authorization (every 7 days)                         │
│     └─> Refresh token expires, need new authorization      │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### Token Details

- **Access Token**: Valid for 30 minutes
  - Used for API requests
  - Automatically refreshed before expiry

- **Refresh Token**: Valid for 7 days
  - Used to obtain new access tokens
  - After 7 days, manual re-authorization required

## API Reference

### SchwabAPITool

Main class for interacting with Schwab API.

#### Methods

##### `__init__(client_id, client_secret, redirect_uri, token_file)`

Initialize the tool.

**Parameters:**
- `client_id` (str, optional): Schwab Client ID (defaults to `SCHWAB_CLIENT_ID` env var)
- `client_secret` (str, optional): Schwab Client Secret (defaults to `SCHWAB_CLIENT_SECRET` env var)
- `redirect_uri` (str, optional): OAuth redirect URI (default: `https://127.0.0.1:8182`)
- `token_file` (str, optional): Token storage path (default: `~/.schwab_tokens.json`)

##### `authorize()`

Run interactive OAuth authorization flow.

**Returns:** `bool` - True if successful

##### `_run(account_id, data_request, **kwargs)`

Execute API call.

**Parameters:**
- `account_id` (str): Account hash or account number
- `data_request` (str): Type of data to fetch
  - `"account_numbers"`: Get all account numbers
  - `"account"`: Get account details
  - `"positions"`: Get account positions
  - `"transactions"`: Get transaction history
- `**kwargs`: Additional parameters

**Returns:** `str` - JSON string with results or error

##### `get_transactions(account_hash, start_date, end_date, days_back)`

Convenience method for transaction history.

**Parameters:**
- `account_hash` (str): Account identifier
- `start_date` (datetime, optional): Start date
- `end_date` (datetime, optional): End date
- `days_back` (int, optional): Days to look back (default: 30)

**Returns:** `str` - JSON string of transactions

### SchwabAPIClient

Low-level API client (used internally).

#### Methods

- `get_account_numbers()`: Get all account numbers
- `get_account(account_hash, fields)`: Get account details
- `get_transactions(account_hash, start_date, end_date, types, symbol)`: Get transactions
- `get_transaction(account_hash, transaction_id)`: Get specific transaction

### SchwabOAuthManager

OAuth manager (used internally).

#### Methods

- `authorize_interactive()`: Run OAuth flow
- `refresh_access_token()`: Refresh access token
- `ensure_valid_token()`: Check and refresh if needed
- `get_valid_token()`: Get valid access token

## Troubleshooting

### Common Issues

#### 1. "Authentication required" Error

**Cause:** No valid tokens available.

**Solution:**
```python
tool.authorize()  # Run authorization flow
```

#### 2. "Refresh token expired" Error

**Cause:** Refresh token is older than 7 days.

**Solution:**
```python
tool.authorize()  # Re-authorize the application
```

#### 3. Browser doesn't open

**Cause:** Headless environment or browser issues.

**Solution:**
Manually visit the authorization URL:
```python
auth_url = tool.oauth.get_authorization_url()
print(f"Visit this URL: {auth_url}")
```

#### 4. Port 8182 already in use

**Cause:** Another process using the port.

**Solution:**
Use a different port:
```python
tool = SchwabAPITool(redirect_uri="https://127.0.0.1:8183")
```

**Note:** Update the redirect URI in your Schwab app settings!

#### 5. HTTP 403 Forbidden

**Cause:** App not approved or incorrect credentials.

**Solution:**
1. Check app status in [Developer Dashboard](https://developer.schwab.com/dashboard)
2. Verify `SCHWAB_CLIENT_ID` and `SCHWAB_CLIENT_SECRET` are correct
3. Ensure app status is "Ready For Use"

#### 6. HTTP 401 Unauthorized

**Cause:** Invalid or expired access token.

**Solution:**
The tool automatically refreshes tokens. If issue persists:
```python
tool.oauth.refresh_access_token()
```

### Debug Mode

Enable detailed logging:

```python
import logging
logging.basicConfig(level=logging.DEBUG)
```

### Token Location

Tokens are stored in `~/.schwab_tokens.json` by default.

To use a custom location:
```python
tool = SchwabAPITool(token_file="/path/to/tokens.json")
```

## Security Best Practices

1. **Never commit credentials**
   - Add `.env` to `.gitignore`
   - Don't hardcode credentials in code

2. **Protect token files**
   - Tokens are saved with 600 permissions (owner read/write only)
   - Keep `~/.schwab_tokens.json` secure

3. **Use environment variables**
   - Store credentials in environment or `.env` file
   - Use different credentials for dev/prod

4. **Rotate credentials regularly**
   - Generate new app credentials periodically
   - Delete unused apps from Developer Dashboard

5. **Monitor API usage**
   - Check Developer Dashboard for API usage
   - Watch for unauthorized access

## Rate Limits

Schwab API has rate limits:

- **Per second**: 120 requests
- **Per day**: Varies by endpoint

The tool doesn't implement rate limiting - consider adding it for production use.

## Support

- **Schwab Developer Portal**: https://developer.schwab.com/
- **API Documentation**: https://developer.schwab.com/products/trader-api--individual
- **Developer Forum**: https://developer.schwab.com/forum

## License

This integration is provided as-is for use with Schwab's API. Ensure compliance with Schwab's Terms of Service and API usage guidelines.
