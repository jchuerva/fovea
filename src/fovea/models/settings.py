import json
from pathlib import Path
from typing import Any, Dict, Optional

from fovea.models.contracts import AnalysisCapability, ProviderConfiguration, ProviderSelection
from fovea.models.florence2 import (
    FLORENCE_MODEL_ID,
    FLORENCE_MODEL_REVISION,
    FLORENCE_PROVIDER_ID,
)

SETTINGS_SCHEMA = "fovea-provider-settings-v1"


class ProviderSettings:
    def __init__(self, path: Path, *, legacy_path: Optional[Path] = None) -> None:
        self.path = path
        self.configuration = ProviderConfiguration(assignments={
            AnalysisCapability.CAPTION: ProviderSelection(
                provider=FLORENCE_PROVIDER_ID,
                model_id=FLORENCE_MODEL_ID,
                revision=FLORENCE_MODEL_REVISION,
            ),
        })
        save_new = False
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            save_new = True
            if legacy_path is not None and legacy_path.is_file():
                data = json.loads(legacy_path.read_text(encoding="utf-8"))
            else:
                data = {
                    "schema": SETTINGS_SCHEMA,
                    "enabled": {
                        selection.provider: False
                        for selection in self.configuration.assignments.values()
                    },
                }
        if not isinstance(data, dict) or data.get("schema") != SETTINGS_SCHEMA:
            raise ValueError("The provider toggle file has an unsupported schema.")
        enabled = data.get("enabled")
        if not isinstance(enabled, dict):
            raise ValueError("The provider toggle file must contain an enabled object.")
        known = {selection.provider for selection in self.configuration.assignments.values()}
        if set(enabled).difference(known) or any(
            not isinstance(value, bool) for value in enabled.values()
        ):
            raise ValueError("Provider toggles must be booleans for supported providers.")
        self.data = data
        if save_new:
            self._save(data)

    def is_enabled(self, capability: AnalysisCapability) -> bool:
        selection = self.configuration.selection_for(capability)
        return self.data["enabled"].get(selection.provider, False)

    def enabled_configuration(self) -> ProviderConfiguration:
        return ProviderConfiguration(assignments={
            capability: selection
            for capability, selection in self.configuration.assignments.items()
            if self.is_enabled(capability)
        })

    def set_enabled(self, capability: AnalysisCapability, enabled: bool) -> None:
        if capability not in self.configuration.assignments:
            raise ValueError("This capability has no configured provider.")
        updated = json.loads(json.dumps(self.data))
        provider = self.configuration.selection_for(capability).provider
        updated["enabled"][provider] = enabled
        self._save(updated)
        self.data = updated

    def _save(self, data: Dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        temporary = self.path.with_suffix(".tmp")
        with temporary.open("w", encoding="utf-8") as destination:
            json.dump(data, destination, indent=2)
            destination.write("\n")
        temporary.replace(self.path)
