"""Tests for Fyers REST API -- token format + symbol conversion."""
from __future__ import annotations

from unittest.mock import MagicMock, patch


class TestFyersSymbolConversion:
    """Verify canonical → Fyers symbol conversion for REST API."""

    def test_equity_gets_eq_suffix(self):
        from src.broker_adapters.fyers_adapter import _to_fyers_symbol
        assert _to_fyers_symbol("NSE:RELIANCE") == "NSE:RELIANCE-EQ"

    def test_index_gets_index_suffix(self):
        from src.broker_adapters.fyers_adapter import _to_fyers_symbol
        assert _to_fyers_symbol("NSE:NIFTY50") == "NSE:NIFTY50-INDEX"
        assert _to_fyers_symbol("NSE:NIFTYBANK") == "NSE:NIFTYBANK-INDEX"

    def test_already_suffixed_unchanged(self):
        from src.broker_adapters.fyers_adapter import _to_fyers_symbol
        assert _to_fyers_symbol("NSE:RELIANCE-EQ") == "NSE:RELIANCE-EQ"
        assert _to_fyers_symbol("NSE:NIFTY50-INDEX") == "NSE:NIFTY50-INDEX"

    def test_fno_symbol_gets_eq_suffix(self):
        """F&O symbols without -EQ suffix get treated as equity (safe default)."""
        from src.broker_adapters.fyers_adapter import _to_fyers_symbol
        assert _to_fyers_symbol("NSE:NIFTY24FEB18000CE") == "NSE:NIFTY24FEB18000CE-EQ"

    def test_roundtrip_equity(self):
        from src.broker_adapters.fyers_adapter import (
            _normalize_fyers_symbol,
            _to_fyers_symbol,
        )
        canonical = "NSE:TCS"
        assert _normalize_fyers_symbol(_to_fyers_symbol(canonical)) == canonical

    def test_roundtrip_index(self):
        from src.broker_adapters.fyers_adapter import (
            _normalize_fyers_symbol,
            _to_fyers_symbol,
        )
        canonical = "NSE:NIFTY50"
        assert _normalize_fyers_symbol(_to_fyers_symbol(canonical)) == canonical


class TestFyersDateConversion:
    """Verify epoch -> YYYY-MM-DD conversion for Fyers REST API."""

    def test_epoch_string_converted_to_date(self):
        from src.broker_adapters.fyers_adapter import FyersAdapter
        # 2026-03-09 09:15:00 IST = epoch 1773027900
        result = FyersAdapter._to_date_str("1773027900")
        assert result == "2026-03-09"

    def test_date_string_passes_through(self):
        from src.broker_adapters.fyers_adapter import FyersAdapter
        assert FyersAdapter._to_date_str("2026-03-09") == "2026-03-09"

    def test_non_numeric_passes_through(self):
        from src.broker_adapters.fyers_adapter import FyersAdapter
        assert FyersAdapter._to_date_str("today") == "today"


class TestFyersTokenFormat:
    """Verify FyersModel gets raw token, not double-prefixed."""

    def _make_model_mock(self, access_token: str, client_id: str):
        """Helper: create FyersAdapter, mock SDK imports, call connect().

        Returns the FyersModel mock class so we can inspect constructor args.
        """
        import asyncio

        from src.broker_adapters.fyers_adapter import FyersAdapter

        loop = asyncio.new_event_loop()
        adapter = FyersAdapter(loop)

        mock_fyersModel = MagicMock()
        mock_fyersModel.FyersModel.return_value = MagicMock()

        mock_ws_mod = MagicMock()
        mock_ws_mod.FyersDataSocket.return_value = MagicMock()

        mock_ws_pkg = MagicMock()
        mock_ws_pkg.data_ws = mock_ws_mod

        with patch.dict("sys.modules", {
            "fyers_apiv3": MagicMock(fyersModel=mock_fyersModel),
            "fyers_apiv3.FyersWebsocket": mock_ws_pkg,
            "fyers_apiv3.FyersWebsocket.data_ws": mock_ws_mod,
            "fyers_apiv3.FyersWebsocket.order_ws": MagicMock(),
            "fyers_apiv3.fyersModel": mock_fyersModel,
        }):
            adapter.connect({
                "access_token": access_token,
                "client_id": client_id,
            })

        loop.close()
        return mock_fyersModel.FyersModel

    def test_rest_client_gets_raw_token_not_double_prefixed(self):
        """FyersModel must receive raw access_token (SDK adds client_id: internally).

        Bug: FyersModel.__init__ constructs header as f"{client_id}:{token}".
        If we pass token="CLIENT_ID:ACCESS_TOKEN", header becomes
        "CLIENT_ID:CLIENT_ID:ACCESS_TOKEN" -- double-prefixed, auth fails.
        """
        model_cls = self._make_model_mock(
            access_token="ABCDEF-100:eyJhbGciOiJIUzI1NiJ9",
            client_id="ABCDEF-100",
        )

        model_cls.assert_called_once()
        call_kwargs = model_cls.call_args
        token_passed = call_kwargs.kwargs.get("token", "")
        # Token must NOT contain the client_id prefix
        assert token_passed == "eyJhbGciOiJIUzI1NiJ9", \
            f"FyersModel got double-prefixed token: {token_passed}"
        # Client ID should be passed separately
        assert call_kwargs.kwargs.get("client_id", "") == "ABCDEF-100"

    def test_raw_token_without_prefix(self):
        """When access_token has no colon (env-provided), REST gets raw token."""
        model_cls = self._make_model_mock(
            access_token="raw_token_no_prefix",
            client_id="ABCDEF-100",
        )

        token_passed = model_cls.call_args.kwargs.get("token", "")
        assert token_passed == "raw_token_no_prefix"

    def test_empty_client_id_passes_token_as_is(self):
        """With no client_id, token passes through unchanged."""
        model_cls = self._make_model_mock(
            access_token="some_jwt_token",
            client_id="",
        )

        token_passed = model_cls.call_args.kwargs.get("token", "")
        assert token_passed == "some_jwt_token"
