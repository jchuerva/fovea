from dataclasses import dataclass
from typing import Callable, Dict, FrozenSet, Iterable

from fovea.models.contracts import (
    AnalysisCapability,
    ModelProvider,
    ProviderConfiguration,
    ProviderSelection,
)
from fovea.models.errors import (
    ModelProviderErrorCode,
    ProviderConfigurationError,
)

ProviderFactory = Callable[[ProviderSelection], ModelProvider]


@dataclass(frozen=True)
class ProviderRegistration:
    provider_id: str
    capabilities: FrozenSet[AnalysisCapability]
    factory: ProviderFactory


class ProviderRegistry:
    def __init__(self) -> None:
        self._registrations: Dict[str, ProviderRegistration] = {}

    def register(
        self,
        provider_id: str,
        capabilities: Iterable[AnalysisCapability],
        factory: ProviderFactory,
    ) -> None:
        if not provider_id.strip():
            raise ValueError("provider_id must not be empty")
        if provider_id in self._registrations:
            raise ValueError(f"Provider '{provider_id}' is already registered")
        normalized = frozenset(capabilities)
        if not normalized:
            raise ValueError(f"Provider '{provider_id}' must support a capability")
        if not callable(factory):
            raise ValueError(f"Provider '{provider_id}' factory must be callable")
        self._registrations[provider_id] = ProviderRegistration(
            provider_id=provider_id,
            capabilities=normalized,
            factory=factory,
        )

    def registration_for(self, provider_id: str) -> ProviderRegistration:
        try:
            return self._registrations[provider_id]
        except KeyError as error:
            raise ProviderConfigurationError(
                ModelProviderErrorCode.UNKNOWN_PROVIDER,
                f"Provider '{provider_id}' is not registered.",
                "Choose an installed provider for this capability.",
            ) from error

    def validate(self, configuration: ProviderConfiguration) -> None:
        for capability, selection in configuration.assignments.items():
            registration = self.registration_for(selection.provider)
            if capability not in registration.capabilities:
                raise ProviderConfigurationError(
                    ModelProviderErrorCode.UNSUPPORTED_CAPABILITY,
                    (
                        f"Provider '{selection.provider}' does not support "
                        f"'{capability.value}'."
                    ),
                    "Assign a provider that declares this capability.",
                )

    def create_provider(
        self,
        capability: AnalysisCapability,
        configuration: ProviderConfiguration,
    ) -> ModelProvider:
        selection = configuration.selection_for(capability)
        registration = self.registration_for(selection.provider)
        if capability not in registration.capabilities:
            raise ProviderConfigurationError(
                ModelProviderErrorCode.UNSUPPORTED_CAPABILITY,
                (
                    f"Provider '{selection.provider}' does not support "
                    f"'{capability.value}'."
                ),
                "Assign a provider that declares this capability.",
            )
        return registration.factory(selection)


class ProviderRouter:
    def __init__(
        self,
        configuration: ProviderConfiguration,
        registry: ProviderRegistry,
    ) -> None:
        registry.validate(configuration)
        self.configuration = configuration
        self.registry = registry

    def selection_for(self, capability: AnalysisCapability) -> ProviderSelection:
        return self.configuration.selection_for(capability)

    def provider_for(self, capability: AnalysisCapability) -> ModelProvider:
        return self.registry.create_provider(capability, self.configuration)
