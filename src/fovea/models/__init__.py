"""Configuration and contracts for local model providers."""

from fovea.models.contracts import (
    AnalysisCapability,
    ModelProvider,
    ProviderConfiguration,
    ProviderOutput,
    ProviderRequest,
    ProviderSelection,
)
from fovea.models.errors import (
    ModelProviderError,
    ModelProviderErrorCode,
    ProviderConfigurationError,
)
from fovea.models.florence2 import (
    Florence2CaptionProvider,
    FLORENCE_CAPTION_TASK,
    FLORENCE_MODEL_ID,
    FLORENCE_MODEL_REVISION,
    FLORENCE_PROVIDER_ID,
)
from fovea.models.registry import ProviderRegistration, ProviderRegistry, ProviderRouter
from fovea.models.results import AnalysisResult
from fovea.models.worker import SupervisedInferenceWorker

__all__ = [
    "AnalysisResult",
    "AnalysisCapability",
    "ModelProvider",
    "ModelProviderError",
    "ModelProviderErrorCode",
    "FLORENCE_CAPTION_TASK",
    "FLORENCE_MODEL_ID",
    "FLORENCE_MODEL_REVISION",
    "FLORENCE_PROVIDER_ID",
    "Florence2CaptionProvider",
    "ProviderConfiguration",
    "ProviderConfigurationError",
    "ProviderOutput",
    "ProviderRegistration",
    "ProviderRegistry",
    "ProviderRequest",
    "ProviderRouter",
    "ProviderSelection",
    "SupervisedInferenceWorker",
]
