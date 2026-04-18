"""
Connection management module for cTrader client.
Handles client initialization, connection lifecycle, message routing, and heartbeat.
"""

import logging
from twisted.internet import defer, reactor
from ctrader_open_api import Client, Protobuf, TcpProtocol, EndPoints
from ctrader_open_api.messages.OpenApiCommonMessages_pb2 import ProtoHeartbeatEvent
from backend_state import backend_state
from config import Config

logger = logging.getLogger(__name__)

# Global client reference
client = None

# Pending response deferreds keyed by logical startup step.
pending_responses = {}


def register_pending_response(key):
    """Register a deferred that will be resolved by message handlers."""
    d = defer.Deferred()
    pending_responses[key] = d
    return d


def resolve_pending_response(key, value=None):
    """Resolve a pending deferred if it exists and is not fired."""
    d = pending_responses.pop(key, None)
    if d is not None and not d.called:
        d.callback(value)


def on_connected(ctrader_client):
    """
    Callback when client connects to cTrader server.
    Sends initial application authentication request.
    """
    logger.info("✓ Connected to cTrader server")
    backend_state.set_client(ctrader_client)

    # Startup sequence controls request order; do not auto-send auth here.


def on_disconnected(ctrader_client, reason):
    """Callback when client disconnects from cTrader server."""
    logger.warning(f"✗ Disconnected from cTrader server: {reason}")
    backend_state.set_client(None)
    for key in list(pending_responses.keys()):
        d = pending_responses.pop(key)
        if not d.called:
            d.errback(Exception("Disconnected while waiting for response"))


def on_heartbeat(message):
    """
    Callback for heartbeat events.
    Silently ignore heartbeats to reduce log spam.
    """
    pass


def on_error(failure):
    """Handle errors from request deferreds."""
    logger.error(f"Request error: {failure}")
    return failure


def create_connection():
    """
    Create and establish connection to cTrader server.
    This is called once during startup.

    Returns:
        Deferred that fires when connection is established
    """
    global client

    try:
        logger.info(f"Connecting to cTrader ({Config.CTRADER_ENV} environment)...")

        # Get endpoint based on environment
        host = EndPoints.PROTOBUF_LIVE_HOST if Config.CTRADER_ENV == "live" else EndPoints.PROTOBUF_DEMO_HOST
        port = EndPoints.PROTOBUF_PORT

        # Create client
        client = Client(
            host,
            port,
            TcpProtocol
        )
        
        # Set all callbacks
        client.setConnectedCallback(on_connected)
        client.setDisconnectedCallback(on_disconnected)
        client.setMessageReceivedCallback(on_message_received)
        
        backend_state.set_client(client)
        logger.info("Client created, starting service...")

        # Start the client service and return a Deferred that fires when connected
        connection_deferred = defer.Deferred()
        
        def on_service_started():
            connection_deferred.callback(None)
        
        # Use reactor to call on_service_started when connected
        reactor.callLater(0.5, on_service_started)
        
        # Start the service
        client.startService()
        
        return connection_deferred
        
    except Exception as e:
        logger.error(f"Failed to create connection: {e}", exc_info=True)
        raise


def on_message_received(ctrader_client, message):
    """
    Central message dispatcher for all received messages.
    Routes to appropriate handlers based on message type.
    """
    from ctrader_open_api.messages.OpenApiMessages_pb2 import (
        ProtoOAApplicationAuthRes,
        ProtoOAAccountAuthRes,
        ProtoOAGetAccountListByAccessTokenRes,
        ProtoOASymbolsListRes,
        ProtoOASpotEvent,
    )
    
    # Silently ignore heartbeats
    if message.payloadType == ProtoHeartbeatEvent().payloadType:
        on_heartbeat(message)
        return
    
    # Handle application authentication response
    if message.payloadType == ProtoOAApplicationAuthRes().payloadType:
        handle_app_auth_response(ctrader_client, message)
    
    # Handle account authentication response
    elif message.payloadType == ProtoOAAccountAuthRes().payloadType:
        handle_account_auth_response(ctrader_client, message)
    
    # Handle account list response
    elif message.payloadType == ProtoOAGetAccountListByAccessTokenRes().payloadType:
        handle_get_accounts_response(ctrader_client, message)
    
    # Handle symbols list response
    elif message.payloadType == ProtoOASymbolsListRes().payloadType:
        handle_symbols_list_response(ctrader_client, message)
    
    # Handle real-time spot price events
    elif message.payloadType == ProtoOASpotEvent().payloadType:
        handle_spot_event(ctrader_client, message)
    
    else:
        logger.debug(f"Received message type {message.payloadType}")


def handle_app_auth_response(ctrader_client, message):
    """Handle successful application authentication."""
    auth_res = Protobuf.extract(message)
    logger.info("✓ Application authenticated")
    resolve_pending_response("app_auth", auth_res)


def handle_account_auth_response(ctrader_client, message):
    """Handle successful account authentication."""
    auth_res = Protobuf.extract(message)
    account_id = auth_res.ctidTraderAccountId
    backend_state.add_authorized_account(account_id)
    logger.info(f"✓ Account {account_id} authenticated")
    resolve_pending_response("account_auth", auth_res)


def handle_get_accounts_response(ctrader_client, message):
    """Handle response with list of accounts."""
    accounts_res = Protobuf.extract(message)
    logger.info(f"✓ Retrieved {len(accounts_res.ctidTraderAccount)} authorized accounts")
    
    for account_info in accounts_res.ctidTraderAccount:
        account_id = account_info.ctidTraderAccountId
        backend_state.add_authorized_account(account_id)
        logger.debug(f"  - Account {account_id}")
    resolve_pending_response("get_accounts", accounts_res)


def handle_symbols_list_response(ctrader_client, message):
    """Handle symbols list response and cache symbols."""
    symbols_res = Protobuf.extract(message)
    logger.info(f"✓ Retrieved {len(symbols_res.symbol)} symbols")

    for symbol in symbols_res.symbol:
        backend_state.cache_symbol(symbol.symbolName, symbol.symbolId)

    logger.debug(f"Cached symbols: {len(backend_state.symbol_cache)}")
    resolve_pending_response("symbols_list", symbols_res)


def handle_spot_event(ctrader_client, message):
    """Handle real-time spot price event."""
    import datetime
    from ctrader_open_api.messages.OpenApiModelMessages_pb2 import ProtoOATrendbarPeriod

    spot_event = Protobuf.extract(message)
    event_data = {"symbolId": spot_event.symbolId}

    if spot_event.HasField('timestamp'):
        event_data["timestamp"] = spot_event.timestamp
        event_data["time"] = str(datetime.datetime.fromtimestamp(spot_event.timestamp/1000))

    if spot_event.HasField('bid'):
        event_data["bid"] = spot_event.bid

    if spot_event.HasField('ask'):
        event_data["ask"] = spot_event.ask

    # Parse trendbar data if present
    if spot_event.trendbar:
        for tb in spot_event.trendbar:
            low = tb.low / 100000.0
            open_price = (tb.low + tb.deltaOpen) / 100000.0
            high = (tb.low + tb.deltaHigh) / 100000.0
            close = (tb.low + tb.deltaClose) / 100000.0
            event_data["trendbar"] = {
                "period": ProtoOATrendbarPeriod.Name(tb.period),
                "open": open_price,
                "high": high,
                "low": low,
                "close": close,
                "volume": tb.volume
            }

    logger.debug(f"Spot event: {event_data}")
