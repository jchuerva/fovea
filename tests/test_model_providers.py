import json
import os
import time
from dataclasses import replace
from datetime import datetime, timezone
from unittest.mock import MagicMock, Mock

import pytest

from fovea.models import florence2
from fovea.models import (
    AnalysisResult,
    AnalysisCapability,
    FLORENCE_CAPTION_TASK,
    FLORENCE_MODEL_ID,
    Florence2CaptionProvider,
    ModelProviderError,
    ModelProviderErrorCode,
    ProviderConfiguration,
    ProviderConfigurationError,
    ProviderOutput,
    ProviderRegistry,
    ProviderRequest,
    ProviderRouter,
    ProviderSelection,
    SupervisedInferenceWorker,
)


class FakeProvider:
    def __init__(self, selection):
        self.selection = selection

    def analyze(self, request):
        return ProviderOutput(data={"provider": self.selection.provider})


class RecoverableFakeProvider:
    def __init__(self, selection):
        self.selection = selection

    def analyze(self, request):
        if request.source_reference == "crash":
            os._exit(23)
        if request.source_reference == "timeout":
            time.sleep(1)
        return ProviderOutput(data={"caption": "Recovered"})


class FakeFlorenceRuntime:
    def __init__(self):
        self.calls = []

    def generate(
        self,
        source_path,
        task_prompt,
        *,
        max_new_tokens,
        num_beams,
    ):
        self.calls.append(
            {
                "source_path": source_path,
                "task_prompt": task_prompt,
                "max_new_tokens": max_new_tokens,
                "num_beams": num_beams,
            }
        )
        return ProviderOutput(
            data={"caption": "A person standing beside a bicycle."},
            diagnostics={"runtime": "fake", "device": "test"},
        )


def provider_request(reference):
    return ProviderRequest(
        request_id=reference,
        capability=AnalysisCapability.CAPTION,
        source_reference=reference,
        source_fingerprint=f"sha256:{reference}",
    )


def test_provider_configuration_routes_capabilities_independently():
    registry = ProviderRegistry()
    registry.register(
        "caption-provider",
        {AnalysisCapability.CAPTION},
        FakeProvider,
    )
    registry.register(
        "embedding-provider",
        {AnalysisCapability.IMAGE_EMBEDDING},
        FakeProvider,
    )
    configuration = ProviderConfiguration.from_dict(
        {
            "schema": "fovea-model-providers-v1",
            "providers": {
                "caption": {
                    "provider": "caption-provider",
                    "model_id": "caption-model",
                    "revision": "caption-v1",
                },
                "image_embedding": {
                    "provider": "embedding-provider",
                    "model_id": "embedding-model",
                    "revision": "embedding-v1",
                },
            },
        }
    )

    router = ProviderRouter(configuration, registry)

    caption = router.provider_for(AnalysisCapability.CAPTION)
    embedding = router.provider_for(AnalysisCapability.IMAGE_EMBEDDING)

    assert caption.selection.model_id == "caption-model"
    assert embedding.selection.model_id == "embedding-model"
    assert caption.selection.provider == "caption-provider"
    assert embedding.selection.provider == "embedding-provider"


def test_unsupported_assignment_is_rejected_before_provider_creation():
    created = []

    def factory(selection):
        created.append(selection)
        return FakeProvider(selection)

    registry = ProviderRegistry()
    registry.register(
        "embedding-only",
        {AnalysisCapability.IMAGE_EMBEDDING},
        factory,
    )
    configuration = ProviderConfiguration(
        assignments={
            AnalysisCapability.CAPTION: ProviderSelection(
                provider="embedding-only",
                model_id="embedding-model",
                revision="embedding-v1",
            )
        }
    )

    with pytest.raises(ProviderConfigurationError) as error:
        ProviderRouter(configuration, registry)

    assert error.value.code is ModelProviderErrorCode.UNSUPPORTED_CAPABILITY
    assert created == []


def test_provider_request_round_trip_uses_model_neutral_values():
    request = ProviderRequest(
        request_id="request-1",
        capability=AnalysisCapability.CAPTION,
        source_reference="fovea:v1:abc123",
        source_fingerprint="sha256:abc123",
        source_path="/private/trip/photo.jpg",
        options={"task": "caption"},
    )

    restored = ProviderRequest.from_dict(request.to_dict())

    assert restored == request


def test_florence_adapter_maps_caption_request_without_model_download():
    runtime = FakeFlorenceRuntime()
    selection = ProviderSelection(
        provider="florence-2",
        model_id=FLORENCE_MODEL_ID,
        revision="explicit-model-revision",
    )
    provider = Florence2CaptionProvider(selection, runtime=runtime)
    request = ProviderRequest(
        request_id="caption-1",
        capability=AnalysisCapability.CAPTION,
        source_reference="fovea:isolated:v1:abc123",
        source_fingerprint="sha256:abc123",
        source_path="/isolated/photo.jpg",
    )

    output = provider.analyze(request)

    assert runtime.calls == [
        {
            "source_path": "/isolated/photo.jpg",
            "task_prompt": FLORENCE_CAPTION_TASK,
            "max_new_tokens": 256,
            "num_beams": 3,
        }
    ]
    assert output.data["caption"] == "A person standing beside a bicycle."
    assert "tags" not in output.data
    assert output.diagnostics["model_revision"] == "explicit-model-revision"


@pytest.mark.parametrize(("labels", "expected_tags"), [
    ([" Car ", "car", "Traffic  Light", "", "scene/road", ".."], ["car", "traffic light"]),
    ([], []),
])
def test_florence_routes_independent_caption_and_tag_requests(
    monkeypatch, labels, expected_tags,
):
    runtime = florence2.Florence2Runtime(
        ProviderSelection("florence-2", FLORENCE_MODEL_ID, "test-revision"),
    )
    image = MagicMock()
    image.__enter__.return_value = image
    load_image = Mock(return_value=image)
    monkeypatch.setattr(florence2, "load_rgb_image", load_image)
    monkeypatch.setattr(runtime, "_load", Mock())

    def generate(source, task, max_tokens, beams):
        assert source is image
        if task == FLORENCE_CAPTION_TASK:
            return "A car passing a traffic light."
        assert task == "<OD>"
        return {"bboxes": [[0, 0, 1, 1] for _ in labels], "labels": labels}

    run_task = Mock(side_effect=generate)
    monkeypatch.setattr(runtime, "_generate", run_task)
    provider = Florence2CaptionProvider(runtime.selection, runtime=runtime)
    request = replace(provider_request("photo"), source_path="/isolated/photo.jpg")
    result = provider.analyze(replace(request, capability=AnalysisCapability.TAGS))
    load_image.assert_called_once_with("/isolated/photo.jpg")
    run_task.assert_called_once_with(image, "<OD>", 1024, 3)
    assert result.data == {"tags": expected_tags}
    assert provider.analyze(request).data == {"caption": "A car passing a traffic light."}
    assert run_task.call_args.args[1] == FLORENCE_CAPTION_TASK
    assert ProviderRequest.from_dict(replace(
        request, capability=AnalysisCapability.TAGS,
    ).to_dict()).capability is AnalysisCapability.TAGS
    run_task.side_effect = RuntimeError("detection failed")
    with pytest.raises(RuntimeError, match="detection failed"):
        provider.analyze(replace(request, capability=AnalysisCapability.TAGS))
    assert result.data == {"tags": expected_tags}


def test_analysis_result_round_trip_preserves_provenance():
    result = AnalysisResult(
        capability=AnalysisCapability.CAPTION,
        provider="caption-provider",
        model_id="caption-model",
        model_revision="caption-v1",
        source_reference="fovea:v1:abc123",
        source_fingerprint="sha256:abc123",
        analyzed_at=datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc),
        data={"caption": "A test photo."},
        diagnostics={"runtime": "fake"},
    )

    restored = AnalysisResult.from_dict(
        json.loads(json.dumps(result.to_dict()))
    )

    assert restored == result
    assert restored.model_revision == "caption-v1"
    assert restored.source_fingerprint == "sha256:abc123"
    assert "source_path" not in restored.to_dict()


def test_analysis_result_is_stale_when_source_or_model_revision_changes():
    result = AnalysisResult(
        capability=AnalysisCapability.CAPTION,
        provider="caption-provider",
        model_id="caption-model",
        model_revision="caption-v1",
        source_reference="fovea:v1:abc123",
        source_fingerprint="sha256:abc123",
        analyzed_at=datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc),
        data={"caption": "A test photo."},
    )

    assert not result.is_stale(
        source_fingerprint="sha256:abc123",
        model_revision="caption-v1",
    )
    assert result.is_stale(
        source_fingerprint="sha256:changed",
        model_revision="caption-v1",
    )
    assert result.is_stale(
        source_fingerprint="sha256:abc123",
        model_revision="caption-v2",
    )


def test_supervised_worker_returns_result_from_separate_process():
    selection = ProviderSelection(
        provider="fake",
        model_id="fake-model",
        revision="fake-v1",
    )
    provider = RecoverableFakeProvider(selection)

    with SupervisedInferenceWorker(
        provider,
        selection,
        timeout_seconds=2,
    ) as worker:
        process_id = worker._process.pid
        result = worker.analyze(provider_request("success"))

    assert process_id != os.getpid()
    assert result.data["caption"] == "Recovered"
    assert result.provider == "fake"
    assert result.diagnostics["worker_peak_rss_bytes"] > 0


@pytest.mark.parametrize(
    ("failure_reference", "expected_code"),
    [
        ("crash", ModelProviderErrorCode.WORKER_CRASH),
        ("timeout", ModelProviderErrorCode.WORKER_TIMEOUT),
    ],
)
def test_supervised_worker_recovers_after_failure(
    failure_reference,
    expected_code,
):
    selection = ProviderSelection(
        provider="fake",
        model_id="fake-model",
        revision="fake-v1",
    )
    provider = RecoverableFakeProvider(selection)

    with SupervisedInferenceWorker(
        provider,
        selection,
        timeout_seconds=0.1,
    ) as worker:
        with pytest.raises(ModelProviderError) as error:
            worker.analyze(provider_request(failure_reference))
        recovered = worker.analyze(provider_request("after-failure"))

    assert error.value.code is expected_code
    assert recovered.data["caption"] == "Recovered"
