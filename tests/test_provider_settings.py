import json

import pytest

from fovea.models import AnalysisCapability, ModelProviderError
from fovea.models.settings import ProviderSettings


def test_all_providers_start_disabled_and_choices_survive_restart(tmp_path):
    path = tmp_path / "providers.json"
    settings = ProviderSettings(path)
    assert settings.configuration.assignments
    assert not settings.enabled_configuration().assignments
    assert json.loads(path.read_text())["enabled"] == {"florence-2": False}
    assert "model_id" not in path.read_text()
    settings.set_enabled(AnalysisCapability.CAPTION, True)
    restarted = ProviderSettings(path)
    assert restarted.is_enabled(AnalysisCapability.CAPTION)
    assert restarted.enabled_configuration().selection_for(
        AnalysisCapability.CAPTION
    ) == settings.configuration.selection_for(AnalysisCapability.CAPTION)
    restarted.set_enabled(AnalysisCapability.CAPTION, False)
    assert not ProviderSettings(path).enabled_configuration().assignments


def test_legacy_choices_are_copied_once_without_overwriting_repository_settings(tmp_path):
    legacy_path = tmp_path / "legacy.json"
    legacy = ProviderSettings(legacy_path)
    legacy.set_enabled(AnalysisCapability.CAPTION, True)
    path = tmp_path / "repository" / ".fovea" / "provider-settings.json"
    settings = ProviderSettings(path, legacy_path=legacy_path)
    assert settings.is_enabled(AnalysisCapability.CAPTION)
    assert path.read_text() == legacy_path.read_text()
    settings.set_enabled(AnalysisCapability.CAPTION, False)
    assert not ProviderSettings(path, legacy_path=legacy_path).is_enabled(AnalysisCapability.CAPTION)
    assert ProviderSettings(legacy_path).is_enabled(AnalysisCapability.CAPTION)


@pytest.mark.parametrize("invalid", ["invalid_toggle", "unavailable_provider", "invalid_json"])
def test_invalid_config_is_rejected_without_replacing_the_file(tmp_path, invalid):
    path = tmp_path / "providers.json"
    settings = ProviderSettings(path)
    data = settings.data
    if invalid == "invalid_toggle":
        data["enabled"]["florence-2"] = "true"
    elif invalid == "unavailable_provider":
        data["enabled"]["MobileCLIP"] = True
    text = "invalid json" if invalid == "invalid_json" else json.dumps(data)
    path.write_text(text)
    with pytest.raises((ValueError, ModelProviderError)):
        ProviderSettings(path)
    assert path.read_text() == text
