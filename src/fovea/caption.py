import argparse
import hashlib
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Optional, Sequence

from fovea.models import (
    AnalysisCapability,
    AnalysisResult,
    ModelProviderError,
    ProviderConfiguration,
    ProviderRegistry,
    ProviderRequest,
    ProviderRouter,
    ProviderSelection,
    SupervisedInferenceWorker,
)
from fovea.models.florence2 import (
    FLORENCE_CAPTION_TASK,
    FLORENCE_MODEL_ID,
    FLORENCE_MODEL_REVISION,
    FLORENCE_PROVIDER_ID,
    register_florence_provider,
)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Caption one isolated photo with a supervised Florence-2 worker."
    )
    parser.add_argument("--photo", type=Path, required=True)
    parser.add_argument("--model-id", default=FLORENCE_MODEL_ID)
    parser.add_argument("--model-revision", default=FLORENCE_MODEL_REVISION)
    parser.add_argument("--timeout-seconds", type=float, default=900)
    args = parser.parse_args(argv)

    try:
        result = caption_photo(
            args.photo,
            model_id=args.model_id,
            model_revision=args.model_revision,
            timeout_seconds=args.timeout_seconds,
        )
    except (ModelProviderError, OSError, ValueError) as error:
        if isinstance(error, ModelProviderError):
            payload = {"ok": False, "error": error.to_public_dict()}
        else:
            payload = {
                "ok": False,
                "error": {
                    "category": "invalid_input",
                    "message": "Fovea could not analyze the selected photo.",
                    "action": "Choose a readable local photo and valid runtime options.",
                },
            }
        print(json.dumps(payload, sort_keys=True), file=sys.stderr)
        return 1

    payload = result.to_dict()
    payload["ok"] = True
    print(json.dumps(payload, sort_keys=True))
    return 0


def caption_photo(
    photo_path: Path,
    *,
    model_id: str = FLORENCE_MODEL_ID,
    model_revision: str = FLORENCE_MODEL_REVISION,
    timeout_seconds: float = 900,
) -> AnalysisResult:
    source_path = Path(photo_path)
    if not source_path.is_file():
        raise ValueError("The selected photo is not a regular file")
    if not os.access(str(source_path), os.R_OK):
        raise ValueError("The selected photo is not readable")

    selection = ProviderSelection(
        provider=FLORENCE_PROVIDER_ID,
        model_id=model_id,
        revision=model_revision,
    )
    configuration = ProviderConfiguration(
        assignments={AnalysisCapability.CAPTION: selection}
    )
    registry = ProviderRegistry()
    register_florence_provider(registry)
    router = ProviderRouter(configuration, registry)
    request = _caption_request(source_path)

    with SupervisedInferenceWorker(
        router.provider_for(AnalysisCapability.CAPTION),
        router.selection_for(AnalysisCapability.CAPTION),
        timeout_seconds=timeout_seconds,
    ) as worker:
        return worker.analyze(request)


def _caption_request(photo_path: Path) -> ProviderRequest:
    resolved = photo_path.resolve()
    fingerprint = _source_fingerprint(resolved)
    return ProviderRequest(
        request_id=uuid.uuid4().hex,
        capability=AnalysisCapability.CAPTION,
        source_reference=f"fovea:isolated:v1:{fingerprint.split(':', 1)[1][:24]}",
        source_fingerprint=fingerprint,
        source_path=str(resolved),
        options={
            "task_prompt": FLORENCE_CAPTION_TASK,
            "max_new_tokens": 256,
            "num_beams": 3,
        },
    )


def _source_fingerprint(photo_path: Path) -> str:
    digest = hashlib.sha256()
    with photo_path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return f"sha256:{digest.hexdigest()}"


if __name__ == "__main__":
    raise SystemExit(main())
