"""
Backend state management module.
Maintains global application state including client connection, authentication tokens,
account information, symbol cache, and readiness status.
"""

from threading import Lock

class BackendState:
    """Singleton state manager for the cTrader backend."""

    _instance = None
    _lock = Lock()

    def __init__(self):
        """Initialize backend state."""
        # Client connection
        self.client = None

        # Authentication
        self.access_token = None

        # Account management
        self.current_account_id = None
        self.authorized_accounts = []  # List of account IDs authorized with current token

        # Symbol cache: {symbol_name → symbol_id}
        # Example: {"EURUSD": 1, "GBPUSD": 2}
        self.symbol_cache = {}

        # Readiness flag: True when startup sequence is complete
        self.is_ready = False
        self.ready_lock = Lock()

    @classmethod
    def get_instance(cls):
        """Get singleton instance of BackendState."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def set_client(self, client):
        """Set the cTrader client connection."""
        self.client = client

    def set_access_token(self, token):
        """Set the access token."""
        self.access_token = token

    def set_account(self, account_id):
        """Set the current account ID."""
        self.current_account_id = account_id

    def add_authorized_account(self, account_id):
        """Add an account ID to the list of authorized accounts."""
        if account_id not in self.authorized_accounts:
            self.authorized_accounts.append(account_id)

    def get_authorized_accounts(self):
        """Get list of all authorized accounts."""
        return self.authorized_accounts.copy()

    def cache_symbol(self, name, symbol_id):
        """Cache a symbol name → ID mapping."""
        self.symbol_cache[name] = symbol_id

    def get_symbol_id(self, name):
        """Get symbolId by symbol name from cache."""
        return self.symbol_cache.get(name)

    def get_cached_symbols(self):
        """Get all cached symbols as list of dicts."""
        return [{"name": name, "symbolId": sid} for name, sid in self.symbol_cache.items()]

    def mark_ready(self):
        """Mark backend as ready for requests."""
        with self.ready_lock:
            self.is_ready = True

    def is_backend_ready(self):
        """Check if backend is ready."""
        with self.ready_lock:
            return self.is_ready

    def reset(self):
        """Reset state (useful for debugging/testing)."""
        with self.ready_lock:
            self.client = None
            self.access_token = None
            self.current_account_id = None
            self.authorized_accounts = []
            self.symbol_cache = {}
            self.is_ready = False


# Global singleton instance
backend_state = BackendState.get_instance()
