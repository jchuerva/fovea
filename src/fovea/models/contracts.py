from dataclasses import dataclass, field
from enum import Enum
from types import MappingProxyType
from typing import Any, Dict, Mapping, Optional, Protocol

from fovea.models.errors import ModelProviderErrorCode, ProviderConfigurationError

PROVIDER_CONFIGURATION_SCHEMA = "fovea-model-providers-v1"


class AnalysisCapability(str, Enum):
    CAPTION = "caption"
    TAGS = "tags"
    IMAGE_EMBEDDING = "image_embedding"
    TEXT_EMBEDDING = "text_embedding"


@dataclass(frozen=True)
class ProviderSelection:
    provider: str
    model_id: str
    revision: str

    def __post_init__(self) -> None:
        for field_name in ("provider", "model_id", "revision"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ProviderConfigurationError(
                    ModelProviderErrorCode.INVALID_CONFIGURATION,
                    f"Provider configuration field '{field_name}' must be a "
                    "non-empty string.",
                    "Set an explicit provider, model ID, and model revision.",
                )

    def to_dict(self) -> Dict[str, str]:
        return {
            "provider": self.provider,
            "model_id": self.model_id,
            "revision": self.revision,
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ProviderSelection":
        if not isinstance(value, Mapping):
            raise ProviderConfigurationError(
                ModelProviderErrorCode.INVALID_CONFIGURATION,
                "A provider selection must be an object.",
                "Configure provider, model_id, and revision fields.",
            )
        return cls(
            provider=value.get("provider"),
            model_id=value.get("model_id"),
            revision=value.get("revision"),
        )


@dataclass(frozen=True)
class ProviderConfiguration:
    assignments: Mapping[AnalysisCapability, ProviderSelection]
    schema: str = PROVIDER_CONFIGURATION_SCHEMA

    def __post_init__(self) -> None:
        if self.schema != PROVIDER_CONFIGURATION_SCHEMA:
            raise ProviderConfigurationError(
                ModelProviderErrorCode.INVALID_CONFIGURATION,
                f"Unsupported model provider configuration schema '{self.schema}'.",
                f"Use schema '{PROVIDER_CONFIGURATION_SCHEMA}'.",
            )
        normalized = {}
        if not isinstance(self.assignments, Mapping):
            raise ProviderConfigurationError(
                ModelProviderErrorCode.INVALID_CONFIGURATION,
                "Provider assignments must be an object.",
                "Map each configured capability to one provider selection.",
            )
        for raw_capability, selection in self.assignments.items():
            try:
                capability = AnalysisCapability(raw_capability)
            except ValueError as error:
                raise ProviderConfigurationError(
                    ModelProviderErrorCode.INVALID_CONFIGURATION,
                    f"Unknown analysis capability '{raw_capability}'.",
                    "Use a capability defined by Fovea.",
                ) from error
            if not isinstance(selection, ProviderSelection):
                raise ProviderConfigurationError(
                    ModelProviderErrorCode.INVALID_CONFIGURATION,
                    f"Provider selection for '{capability.value}' is invalid.",
                    "Use a complete ProviderSelection value.",
                )
            normalized[capability] = selection
        object.__setattr__(
            self,
            "assignments",
            MappingProxyType(normalized),
        )

    def selection_for(self, capability: AnalysisCapability) -> ProviderSelection:
        try:
            return self.assignments[capability]
        except KeyError as error:
            raise ProviderConfigurationError(
                ModelProviderErrorCode.INVALID_CONFIGURATION,
                f"No provider is configured for '{capability.value}'.",
                "Add a provider, model ID, and revision for this capability.",
            ) from error

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema,
            "providers": {
                capability.value: selection.to_dict()
                for capability, selection in self.assignments.items()
            },
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ProviderConfiguration":
        if not isinstance(value, Mapping):
            raise ProviderConfigurationError(
                ModelProviderErrorCode.INVALID_CONFIGURATION,
                "Model provider configuration must be an object.",
                "Use a versioned configuration with a providers object.",
            )
        raw_assignments = value.get("providers", {})
        if not isinstance(raw_assignments, Mapping):
            raise ProviderConfigurationError(
                ModelProviderErrorCode.INVALID_CONFIGURATION,
                "The providers configuration must be an object.",
                "Map capabilities to provider selections.",
            )
        return cls(
            schema=value.get("schema", ""),
            assignments={
                capability: ProviderSelection.from_dict(selection)
                for capability, selection in raw_assignments.items()
            },
        )


@dataclass(frozen=True)
class ProviderRequest:
    request_id: str
    capability: AnalysisCapability
    source_reference: str
    source_fingerprint: str
    source_path: Optional[str] = None
    text: Optional[str] = None
    frame_context: Mapping[str, Any] = field(default_factory=dict)
    options: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for field_name in (
            "request_id",
            "source_reference",
            "source_fingerprint",
        ):
            if not getattr(self, field_name):
                raise ValueError(f"{field_name} must not be empty")
        if not isinstance(self.capability, AnalysisCapability):
            object.__setattr__(
                self,
                "capability",
                AnalysisCapability(self.capability),
            )
        object.__setattr__(self, "frame_context", MappingProxyType(dict(self.frame_context)))
        object.__setattr__(self, "options", MappingProxyType(dict(self.options)))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "request_id": self.request_id,
            "capability": self.capability.value,
            "source_reference": self.source_reference,
            "source_fingerprint": self.source_fingerprint,
            "source_path": self.source_path,
            "text": self.text,
            "frame_context": dict(self.frame_context),
            "options": dict(self.options),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ProviderRequest":
        return cls(
            request_id=value["request_id"],
            capability=AnalysisCapability(value["capability"]),
            source_reference=value["source_reference"],
            source_fingerprint=value["source_fingerprint"],
            source_path=value.get("source_path"),
            text=value.get("text"),
            frame_context=value.get("frame_context", {}),
            options=value.get("options", {}),
        )


@dataclass(frozen=True)
class ProviderOutput:
    data: Mapping[str, Any]
    diagnostics: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "data", MappingProxyType(dict(self.data)))
        object.__setattr__(
            self,
            "diagnostics",
            MappingProxyType(dict(self.diagnostics)),
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "data": dict(self.data),
            "diagnostics": dict(self.diagnostics),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "ProviderOutput":
        return cls(
            data=value.get("data", {}),
            diagnostics=value.get("diagnostics", {}),
        )


class ModelProvider(Protocol):
    def analyze(self, request: ProviderRequest) -> ProviderOutput:
        """Analyze a single request without persisting its result."""
