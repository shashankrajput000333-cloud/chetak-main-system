"""
Event Serialization Utilities.

Handles conversion between Event objects and wire formats (JSON/Protobuf).
Uses orjson for high-performance JSON serialization.
"""

from typing import Any
import orjson
from google.protobuf.json_format import MessageToDict, ParseDict
from google.protobuf.message import Message

from .base import BaseEvent

class EventSerializer:
    """Serializer for Chetak events."""

    @staticmethod
    def serialize_to_json(event: BaseEvent) -> bytes:
        """
        Serialize event to JSON bytes.
        
        Args:
            event: The event object to serialize
            
        Returns:
            bytes: JSON string encoded as bytes
        """
        # Get dictionary representation
        data = event.to_dict()
        
        # distinct separation between payload and metadata if needed?
        # For now, to_dict() returns the flat structure.
        
        # Use orjson for fast serialization (returns bytes)
        return orjson.dumps(data)

    @staticmethod
    def deserialize_from_json(data: bytes | str) -> dict[str, Any]:
        """
        Deserialize event from JSON bytes/string.
        
        Args:
            data: JSON bytes or string
            
        Returns:
            dict: Event data dictionary
        """
        return orjson.loads(data)

    @staticmethod
    def to_proto(event: BaseEvent, proto_class: type[Message]) -> Message:
        """
        Convert BaseEvent to Protobuf message.
        
        Args:
            event: The source event
            proto_class: The target Protobuf message class
            
        Returns:
            Message: Populated Protobuf message
        """
        # This is a placeholder. Real implementation would map fields more efficiently
        # or use the dict as an intermediate (slower).
        data = event.to_dict()
        message = proto_class()
        ParseDict(data, message)
        return message

    @staticmethod
    def from_proto(proto_msg: Message, event_class: type[BaseEvent]) -> BaseEvent:
        """
        Convert Protobuf message to BaseEvent.
        
        Args:
            proto_msg: The source Protobuf message
            event_class: The target Event class
            
        Returns:
            BaseEvent: Rehydrated event
        """
        data = MessageToDict(
            proto_msg,
            preserving_proto_field_name=True,
            use_integers_for_enums=False
        )
        return event_class.from_dict(data)
