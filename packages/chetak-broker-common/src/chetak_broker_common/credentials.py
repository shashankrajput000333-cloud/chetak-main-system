"""Broker credentials shared across pods.

Source: Feed Processor models.py, Security Architecture
"""

from __future__ import annotations

from dataclasses import dataclass

from chetak_broker_common.enums import BrokerName


@dataclass(slots=True)
class BrokerCredentials:
    """Credentials needed to authenticate with a broker SDK.

    Only the fields relevant to a given broker need to be populated;
    the adapter ignores inapplicable fields.
    """

    broker: BrokerName

    # Common
    access_token: str = ""
    api_key: str = ""
    api_secret: str = ""

    # Fyers-specific
    client_id: str = ""

    # Zerodha-specific
    request_token: str = ""

    # Shoonya-specific
    user_id: str = ""
    password: str = ""
    vendor_code: str = ""
    totp_secret: str = ""
    imei: str = "abc1234"
