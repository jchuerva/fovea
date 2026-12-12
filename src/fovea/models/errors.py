from enum import Enum
from typing import Any, Dict


class ModelProviderErrorCode(str, Enum):
    INVALID_CONFIGURATION = "invalid_configuration"
    UNKNOWN_PROVIDER = "unknown_provider"
    UNSUPPORTED_CAPABILITY = "unsupported_capability"
    PROVIDER_FAILURE = "provider_failure"
    WORKER_TIMEOUT = "worker_timeout"
    WORKER_CRASH = "worker_crash"


class ModelProviderError(Exception):
    def __init__(
        self,
        code: ModelProviderErrorCode,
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


class ProviderConfigurationError(ModelProviderError):
    pass
