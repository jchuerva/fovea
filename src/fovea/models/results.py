from dataclasses import dataclass, field
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Any, Dict, Mapping

from fovea.models.contracts import AnalysisCapability, ProviderOutput, ProviderRequest
from fovea.models.contracts import ProviderSelection

ANALYSIS_RESULT_SCHEMA = "fovea-analysis-result-v1"


@dataclass(frozen=True)
class AnalysisResult:
    capability: AnalysisCapability
    provider: str
    model_id: str
    model_revision: str
    source_reference: str
    source_fingerprint: str
    analyzed_at: datetime
    data: Mapping[str, Any]
    diagnostics: Mapping[str, Any] = field(default_factory=dict)
    schema: str = ANALYSIS_RESULT_SCHEMA

    def __post_init__(self) -> None:
        if self.schema != ANALYSIS_RESULT_SCHEMA:
            raise ValueError(f"Unsupported analysis result schema '{self.schema}'")
        if not isinstance(self.capability, AnalysisCapability):
            object.__setattr__(
                self,
                "capability",
                AnalysisCapability(self.capability),
            )
        if self.analyzed_at.tzinfo is None:
            raise ValueError("analyzed_at must include a timezone")
        for field_name in (
            "provider",
            "model_id",
            "model_revision",
            "source_reference",
            "source_fingerprint",
        ):
            if not getattr(self, field_name):
                raise ValueError(f"{field_name} must not be empty")
        object.__setattr__(self, "data", MappingProxyType(dict(self.data)))
        object.__setattr__(
            self,
            "diagnostics",
            MappingProxyType(dict(self.diagnostics)),
        )

    @classmethod
    def from_provider(
        cls,
        request: ProviderRequest,
        selection: ProviderSelection,
        output: ProviderOutput,
        analyzed_at: datetime,
    ) -> "AnalysisResult":
        return cls(
            capability=request.capability,
            provider=selection.provider,
            model_id=selection.model_id,
            model_revision=selection.revision,
            source_reference=request.source_reference,
            source_fingerprint=request.source_fingerprint,
            analyzed_at=analyzed_at,
            data=output.data,
            diagnostics=output.diagnostics,
        )

    def is_stale(
        self,
        *,
        source_fingerprint: str,
        model_revision: str,
    ) -> bool:
        return (
            self.source_fingerprint != source_fingerprint
            or self.model_revision != model_revision
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema,
            "capability": self.capability.value,
            "provider": self.provider,
            "model_id": self.model_id,
            "model_revision": self.model_revision,
            "source_reference": self.source_reference,
            "source_fingerprint": self.source_fingerprint,
            "analyzed_at": self.analyzed_at.isoformat().replace("+00:00", "Z"),
            "data": dict(self.data),
            "diagnostics": dict(self.diagnostics),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "AnalysisResult":
        analyzed_at = datetime.fromisoformat(
            str(value["analyzed_at"]).replace("Z", "+00:00")
        )
        if analyzed_at.tzinfo is None:
            analyzed_at = analyzed_at.replace(tzinfo=timezone.utc)
        return cls(
            schema=value.get("schema", ""),
            capability=AnalysisCapability(value["capability"]),
            provider=value["provider"],
            model_id=value["model_id"],
            model_revision=value["model_revision"],
            source_reference=value["source_reference"],
            source_fingerprint=value["source_fingerprint"],
            analyzed_at=analyzed_at,
            data=value.get("data", {}),
            diagnostics=value.get("diagnostics", {}),
        )
