"""
Configuration module for cTrader backend.
Loads environment variables from .env file and validates required fields.
"""

import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

class Config:
    """Configuration class that loads and validates all required environment variables."""

    # cTrader API Credentials
    CTRADER_CLIENT_ID = os.getenv("CTRADER_CLIENT_ID", "").strip()
    CTRADER_CLIENT_SECRET = os.getenv("CTRADER_CLIENT_SECRET", "").strip()
    CTRADER_ACCESS_TOKEN = os.getenv("CTRADER_ACCESS_TOKEN", "").strip()
    CTRADER_ACCOUNT_ID = os.getenv("CTRADER_ACCOUNT_ID", "").strip()
    CTRADER_ENV = os.getenv("CTRADER_ENV", "demo").lower()

    # Server Settings
    SERVER_HOST = os.getenv("SERVER_HOST", "localhost")
    SERVER_PORT = int(os.getenv("SERVER_PORT", 8080))
    REDIRECT_URI = os.getenv("REDIRECT_URI", "http://localhost:8080/redirect")

    @staticmethod
    def validate():
        """Validate all required configuration fields."""
        errors = []

        if not Config.CTRADER_CLIENT_ID:
            errors.append("CTRADER_CLIENT_ID is missing or empty")
        if not Config.CTRADER_CLIENT_SECRET:
            errors.append("CTRADER_CLIENT_SECRET is missing or empty")
        if not Config.CTRADER_ACCESS_TOKEN:
            errors.append("CTRADER_ACCESS_TOKEN is missing or empty")
        if Config.CTRADER_ENV not in ["demo", "live"]:
            errors.append(f"CTRADER_ENV must be 'demo' or 'live', got '{Config.CTRADER_ENV}'")

        if errors:
            error_msg = "Configuration validation failed:\n" + "\n".join(f"  - {e}" for e in errors)
            raise ValueError(error_msg)

        return True

    @staticmethod
    def get_endpoint():
        """Return cTrader API endpoint based on environment."""
        return "live" if Config.CTRADER_ENV == "live" else "demo"


if __name__ == "__main__":
    # Test configuration loading
    print("Configuration loaded:")
    print(f"  CLIENT_ID: {Config.CTRADER_CLIENT_ID[:20]}...")
    print(f"  ENV: {Config.CTRADER_ENV}")
    print(f"  Server: {Config.SERVER_HOST}:{Config.SERVER_PORT}")

    try:
        Config.validate()
        print("\n✓ Configuration is valid")
    except ValueError as e:
        print(f"\n✗ Configuration error:\n{e}")
