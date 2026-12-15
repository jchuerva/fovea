from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Dict, Mapping, Optional

from fovea.models.contracts import (
    AnalysisCapability,
    ProviderOutput,
    ProviderRequest,
    ProviderSelection,
)
from fovea.models.registry import ProviderRegistry

if TYPE_CHECKING:
    from PIL.Image import Image

FLORENCE_PROVIDER_ID = "florence-2"
FLORENCE_CAPTION_TASK = "<MORE_DETAILED_CAPTION>"
FLORENCE_DETECTION_TASK = "<OD>"


@dataclass(frozen=True)
class FlorenceModel:
    id: str
    revision: str
    capabilities: frozenset[AnalysisCapability]


_ALL_CAPABILITIES = frozenset({AnalysisCapability.CAPTION, AnalysisCapability.TAGS})
FLORENCE_MODELS: Dict[str, FlorenceModel] = {
    model.id: model
    for model in (
        FlorenceModel(
            "microsoft/Florence-2-base-ft",
            "f6c1a25888ffc1d945ee8a1a77ac833c7303d46e",
            _ALL_CAPABILITIES,
        ),
        FlorenceModel(
            "microsoft/Florence-2-large-ft",
            "4a12a2b54b7016a48a22037fbd62da90cd566f2a",
            _ALL_CAPABILITIES,
        ),
        # PromptGen documents <MORE_DETAILED_CAPTION> but not <OD>, so it is caption-only.
        FlorenceModel(
            "MiaoshouAI/Florence-2-base-PromptGen-v2.0",
            "59b6e4bf75d0f3e8a6b1a14211f6a50fcdd48d63",
            frozenset({AnalysisCapability.CAPTION}),
        ),
    )
}
FLORENCE_MODEL_ID = "microsoft/Florence-2-base-ft"
FLORENCE_MODEL_REVISION = FLORENCE_MODELS[FLORENCE_MODEL_ID].revision


def florence_model(model_id: str) -> FlorenceModel:
    try:
        return FLORENCE_MODELS[model_id]
    except KeyError:
        supported = ", ".join(FLORENCE_MODELS)
        message = f"Unsupported Florence model '{model_id}'. Supported: {supported}."
        raise ValueError(message) from None


RAW_SUFFIXES = frozenset(
    {".arw", ".cr2", ".cr3", ".dng", ".nef", ".nrw", ".orf", ".pef", ".raf", ".rw2", ".srw"}
)
CAPTION_TASKS = frozenset(
    {
        "<CAPTION>",
        "<DETAILED_CAPTION>",
        "<MORE_DETAILED_CAPTION>",
    }
)


def load_rgb_image(source_path: str) -> "Image":
    """Decode Pillow formats, HEIC/HEIF via pillow-heif, and camera RAW via rawpy."""
    from PIL import Image, ImageOps

    if Path(source_path).suffix.lower() in RAW_SUFFIXES:
        import rawpy

        with rawpy.imread(source_path) as raw:
            # Half size is ample for Florence's 768px input and much faster to demosaic.
            pixels = raw.postprocess(use_camera_wb=True, half_size=True, output_bps=8)
        return Image.fromarray(pixels).convert("RGB")

    from pillow_heif import register_heif_opener

    register_heif_opener()
    with Image.open(source_path) as original:
        return ImageOps.exif_transpose(original).convert("RGB")


class Florence2Runtime:
    def __init__(self, selection: ProviderSelection) -> None:
        self.selection = selection
        self._model = None
        self._processor = None
        self._torch = None
        self._device = None
        self._dtype = None

    def generate(
        self,
        source_path: str,
        task_prompt: str,
        *,
        max_new_tokens: int,
        num_beams: int,
    ) -> ProviderOutput:
        self._load()
        with load_rgb_image(source_path) as image:
            value = self._generate(image, task_prompt, max_new_tokens, num_beams)
        data: Dict[str, object]
        if task_prompt == FLORENCE_DETECTION_TASK:
            data = {"tags": _object_tags(value)}
        else:
            if not isinstance(value, str) or not value.strip():
                raise RuntimeError("Florence-2 returned no caption text")
            data = {"caption": value.strip()}
        return ProviderOutput(
            data=data,
            diagnostics={
                "runtime": "transformers",
                "device": self._device,
                "task_prompt": task_prompt,
                "max_new_tokens": max_new_tokens,
                "num_beams": num_beams,
            },
        )

    def _generate(
        self, image: "Image", task_prompt: str, max_new_tokens: int, num_beams: int,
    ) -> object:
        inputs = self._processor(
            text=task_prompt,
            images=image,
            return_tensors="pt",
        )

        prepared = {}
        for name, value in inputs.items():
            if hasattr(value, "to"):
                kwargs = {}
                if getattr(value, "is_floating_point", lambda: False)():
                    kwargs["dtype"] = self._dtype
                prepared[name] = value.to(self._device, **kwargs)
            else:
                prepared[name] = value

        with self._torch.inference_mode():
            generated_ids = self._model.generate(
                input_ids=prepared["input_ids"],
                pixel_values=prepared["pixel_values"],
                max_new_tokens=max_new_tokens,
                do_sample=False,
                num_beams=num_beams,
            )
        generated_text = self._processor.batch_decode(
            generated_ids,
            skip_special_tokens=False,
        )[0]
        parsed = self._processor.post_process_generation(
            generated_text,
            task=task_prompt,
            image_size=image.size,
        )
        return parsed.get(task_prompt)

    def _load(self) -> None:
        if self._model is not None:
            return
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoProcessor
        except ImportError as error:
            raise RuntimeError(
                "Florence-2 runtime dependencies are not installed. "
                "Run uv sync --locked --extra florence."
            ) from error

        self._torch = torch
        if torch.cuda.is_available():
            self._device = "cuda:0"
            self._dtype = torch.float16
        elif torch.backends.mps.is_available():
            self._device = "mps"
            self._dtype = torch.float32
        else:
            self._device = "cpu"
            self._dtype = torch.float32

        self._processor = AutoProcessor.from_pretrained(
            self.selection.model_id,
            revision=self.selection.revision,
            trust_remote_code=True,
        )
        self._model = AutoModelForCausalLM.from_pretrained(
            self.selection.model_id,
            revision=self.selection.revision,
            trust_remote_code=True,
            torch_dtype=self._dtype,
        ).to(self._device)
        self._model.eval()


class Florence2CaptionProvider:
    def __init__(
        self,
        selection: ProviderSelection,
        runtime: Optional[Florence2Runtime] = None,
    ) -> None:
        if selection.provider != FLORENCE_PROVIDER_ID:
            raise ValueError("This adapter requires the florence-2 provider")
        self.selection = selection
        self._runtime = runtime or Florence2Runtime(selection)

    def analyze(self, request: ProviderRequest) -> ProviderOutput:
        if request.capability not in {AnalysisCapability.CAPTION, AnalysisCapability.TAGS}:
            raise ValueError("Florence-2 supports only photo captions and object tags")
        if not request.source_path:
            raise ValueError("Florence-2 requires a local source path")
        if request.capability not in florence_model(self.selection.model_id).capabilities:
            raise ValueError(
                f"{self.selection.model_id} does not support {request.capability.value}"
            )
        tagging = request.capability is AnalysisCapability.TAGS
        default_task = FLORENCE_DETECTION_TASK if tagging else FLORENCE_CAPTION_TASK
        task_prompt = str(request.options.get("task_prompt", default_task))
        if task_prompt not in ({FLORENCE_DETECTION_TASK} if tagging else CAPTION_TASKS):
            raise ValueError(f"Unsupported Florence-2 task '{task_prompt}' for the output")
        max_new_tokens = _bounded_integer(
            request.options.get("max_new_tokens", 1024 if tagging else 256),
            name="max_new_tokens",
            minimum=1,
            maximum=1024,
        )
        num_beams = _bounded_integer(
            request.options.get("num_beams", 3),
            name="num_beams",
            minimum=1,
            maximum=3,
        )
        output = self._runtime.generate(
            str(Path(request.source_path)),
            task_prompt,
            max_new_tokens=max_new_tokens,
            num_beams=num_beams,
        )
        return ProviderOutput(
            data=output.data,
            diagnostics={
                **output.diagnostics,
                "model_id": self.selection.model_id,
                "model_revision": self.selection.revision,
            },
        )


def register_florence_provider(registry: ProviderRegistry) -> None:
    registry.register(
        FLORENCE_PROVIDER_ID,
        {AnalysisCapability.CAPTION, AnalysisCapability.TAGS},
        Florence2CaptionProvider,
    )


def _object_tags(detections: object) -> list[str]:
    labels = detections.get("labels") if isinstance(detections, Mapping) else None
    if not isinstance(labels, list) or any(not isinstance(label, str) for label in labels):
        raise RuntimeError("Florence-2 returned invalid object detection labels")
    normalized = (" ".join(label.lower().split()) for label in labels)
    return list(dict.fromkeys(
        label for label in normalized
        if label not in {"", ".", ".."} and "/" not in label and "\\" not in label
    ))


def _bounded_integer(
    value,
    *,
    name: str,
    minimum: int,
    maximum: int,
) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer")
    try:
        parsed = int(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f"{name} must be an integer") from error
    if parsed < minimum or parsed > maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return parsed
