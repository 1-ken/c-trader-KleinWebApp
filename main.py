#!/usr/bin/env python

import logging
import json
import datetime
import calendar
from klein import Klein
from twisted.internet import reactor
from twisted.web.server import Site
from twisted.web.static import File
from twisted.python import log

from config import Config
from backend_state import backend_state
from startup import schedule_startup
from ctrader_open_api import Protobuf
from ctrader_open_api.messages.OpenApiMessages_pb2 import *
from ctrader_open_api.messages.OpenApiModelMessages_pb2 import *

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Redirect Twisted logs to Python logging
observer = log.PythonLoggingObserver("twisted")
observer.start()

app = Klein()


# ============================================================================
# Health & Status Endpoints
# ============================================================================

@app.route('/api/status')
def api_status(request):
    """Return backend health status."""
    request.setHeader(b"Content-Type", b"application/json")

    status = {
        "ready": backend_state.is_backend_ready(),
        "account_id": backend_state.current_account_id,
        "accounts_authorized": backend_state.get_authorized_accounts(),
        "symbols_cached": len(backend_state.symbol_cache)
    }

    return json.dumps(status).encode('utf-8')


@app.route('/api/symbols')
def api_symbols(request):
    """
    Endpoint to query cached symbols.
    Usage:
      /api/symbols - returns all cached symbols
      /api/symbols?name=EURUSD - returns specific symbol
    """
    request.setHeader(b"Content-Type", b"application/json")

    if not backend_state.is_backend_ready():
        request.setResponseCode(503)
        return json.dumps({"error": "Backend not ready"}).encode('utf-8')

    # Check for name query parameter
    name_param = request.args.get(b"name", [None])[0]

    if name_param:
        symbol_name = name_param.decode('utf-8').upper()
        symbol_id = backend_state.get_symbol_id(symbol_name)

        if symbol_id is None:
            request.setResponseCode(404)
            return json.dumps({"error": f"Symbol {symbol_name} not found"}).encode('utf-8')

        return json.dumps({"name": symbol_name, "symbolId": symbol_id}).encode('utf-8')

    # Return all cached symbols
    symbols = backend_state.get_cached_symbols()
    return json.dumps(symbols).encode('utf-8')


# ============================================================================
# Static Files
# ============================================================================

@app.route('/css/', branch=True)
def css(request):
    return File("./css")


@app.route('/js/', branch=True)
def js(request):
    return File("./js")


# ============================================================================
# Helper Functions
# ============================================================================

def check_backend_ready(request):
    """Check if backend is ready, return error if not."""
    if not backend_state.is_backend_ready():
        request.setResponseCode(503)
        return json.dumps({"error": "Backend not ready"}).encode('utf-8')
    return None


def resolve_symbol_id(symbol_or_id):
    """
    Resolve symbol by name or ID.
    If input looks like a number, use it as ID.
    Otherwise, look up in cache.

    Returns: symbolId (int) or None if not found
    """
    try:
        # Try parsing as integer (direct Symbol ID)
        return int(symbol_or_id)
    except (ValueError, TypeError):
        # Try looking up in cache by name
        sid = backend_state.get_symbol_id(str(symbol_or_id).upper())
        return sid


# ============================================================================
# ProtoOA Request Functions (Refactored)
# ============================================================================

def send_request(request_obj, client_msg_id=None):
    """
    Send a protobuf request to cTrader.

    Args:
        request_obj: ProtoOA* request object
        client_msg_id: Optional client message ID

    Returns:
        Deferred
    """
    if not backend_state.client:
        logger.error("Client not initialized")
        return None

    deferred = backend_state.client.send(request_obj, clientMsgId=client_msg_id)
    deferred.addErrback(lambda failure: logger.error(f"Request error: {failure}"))
    return deferred


def sendProtoOAVersionReq(client_msg_id=None):
    request = ProtoOAVersionReq()
    return send_request(request, client_msg_id)


def sendProtoOAGetAccountListByAccessTokenReq(client_msg_id=None):
    request = ProtoOAGetAccountListByAccessTokenReq()
    request.accessToken = backend_state.access_token
    return send_request(request, client_msg_id)


def sendProtoOAAccountLogoutReq(client_msg_id=None):
    request = ProtoOAAccountLogoutReq()
    request.ctidTraderAccountId = backend_state.current_account_id
    return send_request(request, client_msg_id)


def sendProtoOAAccountAuthReq(client_msg_id=None):
    request = ProtoOAAccountAuthReq()
    request.ctidTraderAccountId = backend_state.current_account_id
    request.accessToken = backend_state.access_token
    return send_request(request, client_msg_id)


def sendProtoOAAssetListReq(client_msg_id=None):
    request = ProtoOAAssetListReq()
    request.ctidTraderAccountId = backend_state.current_account_id
    return send_request(request, client_msg_id)


def sendProtoOAAssetClassListReq(client_msg_id=None):
    request = ProtoOAAssetClassListReq()
    request.ctidTraderAccountId = backend_state.current_account_id
    return send_request(request, client_msg_id)


def sendProtoOASymbolCategoryListReq(client_msg_id=None):
    request = ProtoOASymbolCategoryListReq()
    request.ctidTraderAccountId = backend_state.current_account_id
    return send_request(request, client_msg_id)


def sendProtoOASymbolsListReq(include_archived_symbols=False, client_msg_id=None):
    request = ProtoOASymbolsListReq()
    request.ctidTraderAccountId = backend_state.current_account_id
    request.includeArchivedSymbols = bool(include_archived_symbols)
    return send_request(request, client_msg_id)


def sendProtoOATraderReq(client_msg_id=None):
    request = ProtoOATraderReq()
    request.ctidTraderAccountId = backend_state.current_account_id
    return send_request(request, client_msg_id)


def sendProtoOASubscribeSpotsReq(symbol_id_or_name, client_msg_id=None):
    """Subscribe to spot prices. Accepts symbol ID or name."""
    request = ProtoOASubscribeSpotsReq()
    request.ctidTraderAccountId = backend_state.current_account_id

    symbol_id = resolve_symbol_id(symbol_id_or_name)
    if symbol_id is None:
        logger.error(f"Symbol not found: {symbol_id_or_name}")
        return None

    request.symbolId.append(int(symbol_id))
    return send_request(request, client_msg_id)


def sendProtoOAUnsubscribeSpotsReq(symbol_id_or_name, client_msg_id=None):
    """Unsubscribe from spot prices. Accepts symbol ID or name."""
    request = ProtoOAUnsubscribeSpotsReq()
    request.ctidTraderAccountId = backend_state.current_account_id

    symbol_id = resolve_symbol_id(symbol_id_or_name)
    if symbol_id is None:
        logger.error(f"Symbol not found: {symbol_id_or_name}")
        return None

    request.symbolId.append(int(symbol_id))
    return send_request(request, client_msg_id)


def sendProtoOASubscribeLiveTrendbarReq(symbol_id_or_name, period, client_msg_id=None):
    """Subscribe to live trendbar. Accepts symbol ID or name."""
    request = ProtoOASubscribeLiveTrendbarReq()
    request.ctidTraderAccountId = backend_state.current_account_id

    symbol_id = resolve_symbol_id(symbol_id_or_name)
    if symbol_id is None:
        logger.error(f"Symbol not found: {symbol_id_or_name}")
        return None

    request.symbolId = int(symbol_id)

    try:
        request.period = int(period)
    except ValueError:
        request.period = ProtoOATrendbarPeriod.Value(period)

    return send_request(request, client_msg_id)


def sendProtoOAUnsubscribeLiveTrendbarReq(symbol_id_or_name, period, client_msg_id=None):
    """Unsubscribe from live trendbar. Accepts symbol ID or name."""
    request = ProtoOAUnsubscribeLiveTrendbarReq()
    request.ctidTraderAccountId = backend_state.current_account_id

    symbol_id = resolve_symbol_id(symbol_id_or_name)
    if symbol_id is None:
        logger.error(f"Symbol not found: {symbol_id_or_name}")
        return None

    request.symbolId = int(symbol_id)

    try:
        request.period = int(period)
    except ValueError:
        request.period = ProtoOATrendbarPeriod.Value(period)

    return send_request(request, client_msg_id)


def sendProtoOAReconcileReq(client_msg_id=None):
    request = ProtoOAReconcileReq()
    request.ctidTraderAccountId = backend_state.current_account_id
    return send_request(request, client_msg_id)


def sendProtoOAGetTrendbarsReq(weeks, period, symbol_id_or_name, client_msg_id=None):
    """Get historical trendbar data. Accepts symbol ID or name."""
    request = ProtoOAGetTrendbarsReq()
    request.ctidTraderAccountId = backend_state.current_account_id
    request.period = ProtoOATrendbarPeriod.Value(period)
    request.fromTimestamp = int(calendar.timegm(
        (datetime.datetime.utcnow() - datetime.timedelta(weeks=int(weeks))).utctimetuple()
    )) * 1000
    request.toTimestamp = int(calendar.timegm(datetime.datetime.utcnow().utctimetuple())) * 1000

    symbol_id = resolve_symbol_id(symbol_id_or_name)
    if symbol_id is None:
        logger.error(f"Symbol not found: {symbol_id_or_name}")
        return None

    request.symbolId = int(symbol_id)
    return send_request(request, client_msg_id)


def sendProtoOAGetTickDataReq(days, quote_type, symbol_id_or_name, client_msg_id=None):
    """Get historical tick data. Accepts symbol ID or name."""
    request = ProtoOAGetTickDataReq()
    request.ctidTraderAccountId = backend_state.current_account_id
    request.type = ProtoOAQuoteType.Value(quote_type.upper())
    request.fromTimestamp = int(calendar.timegm(
        (datetime.datetime.utcnow() - datetime.timedelta(days=int(days))).utctimetuple()
    )) * 1000
    request.toTimestamp = int(calendar.timegm(datetime.datetime.utcnow().utctimetuple())) * 1000

    symbol_id = resolve_symbol_id(symbol_id_or_name)
    if symbol_id is None:
        logger.error(f"Symbol not found: {symbol_id_or_name}")
        return None

    request.symbolId = int(symbol_id)
    return send_request(request, client_msg_id)


# ============================================================================
# Application Startup
# ============================================================================

if __name__ == '__main__':
    try:
        logger.info("Starting cTrader Backend...")
        logger.info(f"Server: {Config.SERVER_HOST}:{Config.SERVER_PORT}")

        # Schedule startup sequence to run after reactor initialization
        schedule_startup()

        # Start the Klein web server
        logger.info(f"Starting Klein web server...")
        site = Site(app.resource())
        reactor.listenTCP(Config.SERVER_PORT, site, interface=Config.SERVER_HOST)
        reactor.run()

    except Exception as e:
        logger.error(f"Failed to start application: {e}", exc_info=True)
        import sys
        sys.exit(1)
