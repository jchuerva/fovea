from enum import Enum
from typing import Any, Dict


class CatalogErrorCode(str, Enum):
    NOT_FOUND = "not_found"
    NOT_READABLE = "not_readable"
    NOT_SQLITE = "not_sqlite"
    CATALOG_LOCKED = "catalog_locked"
    UNSUPPORTED_SCHEMA = "unsupported_schema"
    INVALID_SCOPE = "invalid_scope"
    CONNECTION_FAILED = "connection_failed"


class CatalogError(Exception):
    """A path-safe error safe to show to ordinary callers."""

    def __init__(
        self,
        code: CatalogErrorCode,
        message: str,
        action: str,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.action = action

    def to_public_dict(self) -> Dict[str, Any]:
        return {
            "category": self.code.value,
            "message": self.message,
            "action": self.action,
        }
