"""
Startup sequence module for automated cTrader backend initialization.
Orchestrates authentication, account selection, and symbol caching on app launch.
"""

import logging
import sys
from twisted.internet import defer, reactor, task
from ctrader_open_api import Protobuf
from ctrader_open_api.messages.OpenApiMessages_pb2 import (
    ProtoOAApplicationAuthReq,
    ProtoOAGetAccountListByAccessTokenReq,
    ProtoOAAccountAuthReq,
    ProtoOASymbolsListReq,
)

from config import Config
from backend_state import backend_state
from connection import create_connection, on_error, register_pending_response

logger = logging.getLogger(__name__)


@defer.inlineCallbacks
def run_startup_sequence():
    """
    Automated startup sequence executed on app launch.

    Steps:
    1. Validate configuration
    2. Create connection to cTrader
    3. Authenticate with ClientId/Secret
    4. Fetch account list
    5. Select default account and authorize
    6. Fetch and cache symbols
    7. Mark backend as ready

    Raises:
        SystemExit if any step fails (fail-fast approach)
    """

    logger.info("=" * 60)
    logger.info("Starting automated startup sequence...")
    logger.info("=" * 60)

    try:
        # Step 1: Validate configuration
        logger.info("\n[1/6] Validating configuration...")
        Config.validate()
        logger.info("✓ Configuration valid")

        # Step 2: Create connection
        logger.info("\n[2/6] Connecting to cTrader server...")
        backend_state.set_access_token(Config.CTRADER_ACCESS_TOKEN)

        yield create_connection()
        logger.info("✓ Connected to cTrader")

        # Give connection time to stabilize
        yield task.deferLater(reactor, 0.5, lambda: None)

        # Step 3: Authenticate application
        logger.info("\n[3/6] Authenticating with cTrader...")
        request = ProtoOAApplicationAuthReq()
        request.clientId = Config.CTRADER_CLIENT_ID
        request.clientSecret = Config.CTRADER_CLIENT_SECRET

        app_auth_wait = register_pending_response("app_auth")
        backend_state.client.send(request).addErrback(on_error)
        yield app_auth_wait.addTimeout(10, reactor)
        logger.info("✓ Application authenticated")

        # Step 4: Get account list
        logger.info("\n[4/6] Fetching authorized accounts...")
        request = ProtoOAGetAccountListByAccessTokenReq()
        request.accessToken = Config.CTRADER_ACCESS_TOKEN

        accounts_wait = register_pending_response("get_accounts")
        backend_state.client.send(request).addErrback(on_error)
        yield accounts_wait.addTimeout(15, reactor)
        logger.info(f"✓ Retrieved accounts: {backend_state.get_authorized_accounts()}")

        # Step 5: Select and authorize account
        logger.info("\n[5/6] Selecting default account...")

        if not backend_state.authorized_accounts:
            raise RuntimeError("No authorized accounts found. Check your access token.")

        # Use first account as default
        default_account_id = backend_state.authorized_accounts[0]
        backend_state.set_account(default_account_id)

        logger.info(f"  Account selected: {default_account_id}")

        # Authorize the account
        request = ProtoOAAccountAuthReq()
        request.ctidTraderAccountId = default_account_id
        request.accessToken = Config.CTRADER_ACCESS_TOKEN

        account_auth_wait = register_pending_response("account_auth")
        backend_state.client.send(request).addErrback(on_error)
        yield account_auth_wait.addTimeout(10, reactor)
        logger.info(f"✓ Account {default_account_id} authorized")

        # Step 6: Cache symbols
        logger.info("\n[6/6] Caching symbol list...")
        request = ProtoOASymbolsListReq()
        request.ctidTraderAccountId = default_account_id
        request.includeArchivedSymbols = False

        symbols_wait = register_pending_response("symbols_list")
        backend_state.client.send(request).addErrback(on_error)
        yield symbols_wait.addTimeout(20, reactor)
        logger.info(f"✓ Cached {len(backend_state.symbol_cache)} symbols")

        # Mark backend as ready
        backend_state.mark_ready()

        logger.info("\n" + "=" * 60)
        logger.info("✓ STARTUP COMPLETE - Backend is ready for requests")
        logger.info("=" * 60)

        return True

    except Exception as e:
        logger.error("\n" + "=" * 60)
        logger.error(f"✗ STARTUP FAILED: {e}", exc_info=True)
        logger.error("=" * 60)
        logger.error("Exiting due to startup failure (fail-fast approach)")

        # Exit immediately
        reactor.stop()
        sys.exit(1)


def schedule_startup():
    """
    Schedule the startup sequence to run after reactor initialization.
    Call this from main.py during app setup.
    """
    # Schedule startup after reactor is ready
    reactor.callLater(0.1, lambda: run_startup_sequence().addErrback(on_error))
