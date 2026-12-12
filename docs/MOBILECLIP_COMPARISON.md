# MobileCLIP vs MobileCLIP2 comparison

This document compares every released MobileCLIP and MobileCLIP2 variant for Fovea's planned image/text embedding provider ([roadmap milestone 5](ROADMAP.md)). It recommends a provisional candidate. **No variant, runtime, or concurrency default has been selected.** The final choice needs measurements on the target machine.

**Target host:** Mac mini M4 with 16 GB unified memory. Local, private processing; inference runs in a separately supervised worker.

**What Fovea needs:**
- Embed cataloged photos and sampled video frames with the image encoder.
- Embed text queries with the matching text encoder.
- Return photos and videos, with matched-frame timestamps for videos.

MobileCLIP is not a native video model. Frame sampling, timestamps, and video-level aggregation and ranking are Fovea's responsibility.

## Recommendation (provisional)

- **Candidate: MobileCLIP2-S2.** Strongest small model on published text→image retrieval, small 512-d embeddings, fast image encoder on Apple's iPhone benchmark, and loadable by name through OpenCLIP.
- **Quality alternative: MobileCLIP2-S3.** About +2 points text→image Recall@1 on published benchmarks, at about 2.5× the weights, 768-d embeddings, and a slower image encoder on iPhone.
- **Speed alternative: MobileCLIP2-S0.** Faster image encoder on iPhone, but about 5 points lower COCO text→image Recall@1.
- **Benchmark candidates:** MobileCLIP2-S0, MobileCLIP2-S2, MobileCLIP2-S3, and original MobileCLIP-S3. The original S3 is included because at larger sizes MobileCLIP matches or beats MobileCLIP2 on published retrieval.

## Sources

- Apple repository README, variant table, and usage: <https://github.com/apple-aiml-research/ml-mobileclip> (formerly `apple/ml-mobileclip`), checked at commit [`48faa0f`](https://github.com/apple-aiml-research/ml-mobileclip/tree/48faa0fea4b08d74188b3841771aca6ff2c92852).
- Per-dataset evaluation results: <https://github.com/apple-aiml-research/ml-mobileclip/tree/main/results>
- Model configs (embedding size, input resolution): [MobileCLIP2](https://github.com/apple-aiml-research/ml-mobileclip/tree/main/mobileclip2/model_configs), [MobileCLIP](https://github.com/apple-aiml-research/ml-mobileclip/tree/main/mobileclip/configs)
- Model weights license: <https://github.com/apple-aiml-research/ml-mobileclip/blob/main/LICENSE_MODELS>
- Code license (MIT): <https://github.com/apple-aiml-research/ml-mobileclip/blob/main/LICENSE>
- MobileCLIP paper (CVPR 2024): <https://arxiv.org/abs/2311.17049>
- MobileCLIP2 paper (TMLR 2025): <https://arxiv.org/abs/2508.20691>
- Hugging Face collections: [MobileCLIP2](https://huggingface.co/collections/apple/mobileclip2-68ac947dcb035c54bcd20c47), [MobileCLIP](https://huggingface.co/collections/apple/mobileclip-models-datacompdr-data-665789776e1aa2b59f35f7c8). Model cards follow `https://huggingface.co/apple/<name>`, for example <https://huggingface.co/apple/MobileCLIP2-S2>.

## All released variants

- **Params, latency, ImageNet-1k zero-shot, 38-dataset average:** Apple README table (also on the Hugging Face cards).
- **Retrieval:** text→image Recall@1 (Fovea's search direction) from `results/*.jsonl`.
- **Embedding dimension and input resolution:** model configs.
- **Checkpoint:** Hugging Face `.pt` file size.

| Variant | Params M (img + txt) | iPhone 12 Pro Max latency ms (img + txt) | IN-1k zero-shot % | 38-dataset avg % | COCO T→I R@1 % | Flickr30k T→I R@1 % | Embedding dim / input px | Checkpoint |
|---|---|---|---|---|---|---|---|---|
| MobileCLIP2-S0 | 11.4 + 63.4 | 1.5 + 3.3 | 71.5 | 59.7 | 43.7 | 69.2 | 512 / 256 | 300 MB |
| **MobileCLIP2-S2** | 35.7 + 63.4 | 3.6 + 3.3 | 77.2 | 64.1 | 48.8 | 74.8 | 512 / 256 | 398 MB |
| MobileCLIP2-B | 86.3 + 63.4 | 10.4 + 3.3 | 79.4 | 65.8 | 49.9 | 76.5 | 512 / 224 | 599 MB |
| MobileCLIP2-S3 | 125.1 + 123.6 | 8.0 + 6.6 | 80.7 | 66.8 | 50.9 | 77.3 | 768 / 256 | 997 MB |
| MobileCLIP2-L/14 | 304.3 + 123.6 | 57.9 + 6.6 | 81.9 | 67.8 | 51.6 | 77.7 | 768 / 224 | 1.71 GB |
| MobileCLIP2-S4 | 321.6 + 123.6 | 19.6 + 6.6 | 81.9 | 67.5 | 51.5 | 78.0 | 768 / 256 | 1.78 GB |
| MobileCLIP-S0 | 11.4 + 42.4 | 1.5 + 1.6 | 67.8 | 58.1 | 40.4 | 67.7 | 512 / 256 | 216 MB |
| MobileCLIP-S1 | 21.5 + 63.4 | 2.5 + 3.3 | 72.6 | 61.3 | 44.0 | 71.0 | 512 / 256 | 341 MB |
| MobileCLIP-S2 | 35.7 + 63.4 | 3.6 + 3.3 | 74.4 | 63.7 | 45.4 | 73.4 | 512 / 256 | 398 MB |
| MobileCLIP-B | 86.3 + 63.4 | 10.4 + 3.3 | 76.8 | 65.2 | 50.6 | 77.3 | 512 / 224 | 599 MB |
| MobileCLIP-B (LT) | 86.3 + 63.4 | 10.4 + 3.3 | 77.2 | 65.8 | 50.0 | 76.9 | 512 / 224 | 599 MB |
| MobileCLIP-S3 | 125.1 + 123.6 | 8.0 + 6.6 | 78.3 | 66.3 | 51.3 | 77.9 | 768 / 256 | 997 MB |
| MobileCLIP-L/14 | 304.3 + 123.6 | 57.9 + 6.6 | 79.5 | 66.9 | 47.6 | 75.2 | 768 / 224 | 1.71 GB |
| MobileCLIP-S4 | 321.6 + 123.6 | 19.6 + 6.6 | 79.4 | 68.1 | 52.1 | 79.5 | 768 / 256 | 1.78 GB |

All variants were trained on 13B seen samples, except MobileCLIP-B (LT) at 36B. MobileCLIP2 uses DFNDR-2B; MobileCLIP uses DataCompDR-1B.

## Published, estimated, and unknown

**Published:** parameter counts, ImageNet and 38-dataset scores, and retrieval recalls. Latency is measured on an **iPhone 12 Pro Max** (iOS 17, Core ML Tools 7 exports), per the MobileCLIP paper; the MobileCLIP2 README uses the same device.

**Unknown:**
- No published Mac M4 (or other Apple Silicon Mac) latency or memory measurements were found, and Fovea has not run any yet.
- iPhone latency does not transfer to a Mac M4 with PyTorch/MPS or Core ML. Relative ordering is at most a rough hint and may change between runtimes.
- Parameter count and checkpoint size do not prove memory fit. Real peak memory depends on the runtime, precision, batch size, preprocessing, video decoding, and Florence-2 running alongside.

**Not a library-quality measure:** ImageNet, COCO, and Flickr30k are public-benchmark proxies. They do not measure retrieval quality on a personal photo and video library, and none of them measure sampled-video-frame search.

## Retrieval vs ImageNet

ImageNet accuracy and text→image retrieval do not rank the variants the same way.

- At small sizes MobileCLIP2 clearly wins retrieval (COCO T→I R@1): S0 43.7 vs 40.4, S2 48.8 vs 45.4.
- At larger sizes MobileCLIP matches or beats MobileCLIP2 on retrieval, even though MobileCLIP2 wins on ImageNet:

| Size | MobileCLIP2 COCO R@1 | MobileCLIP COCO R@1 |
|---|---|---|
| B | 49.9 | 50.6 |
| S3 | 50.9 | 51.3 |
| S4 | 51.5 | 52.1 |

- MobileCLIP2-S2 → S3: +2.1 COCO and +2.5 Flickr30k R@1, for about 2.5× the weights, 768-d embeddings (1.5× index storage), and a slower image encoder on iPhone (8.0 vs 3.6 ms).
- Beyond S3, S4 and L/14 add 0.6–0.7 COCO R@1 for about 1.8× the S3 weights. L/14 has the slowest image encoder in the family on iPhone (57.9 ms).

## Tradeoffs

- **MobileCLIP2-S0 (smaller, faster):** image encoder about 2.4× faster on iPhone; the text encoder is the same size, so query latency barely changes. −5.1 COCO R@1. Worth choosing if measured indexing throughput or memory on the Mac is the bottleneck.
- **MobileCLIP2-S3 / MobileCLIP-S3 (larger, more accurate):** about +2 R@1, 768-d storage, slower image encoding. The most credible upgrade if measured quality on user samples justifies the cost.
- **MobileCLIP2-B:** lower published quality than S3 and a slower image encoder on iPhone, but fewer parameters, a smaller checkpoint, and 512-d embeddings. S3 does not dominate it on every resource dimension.
- **S4 and L/14:** marginal benchmark gains for much larger weights; L/14 is especially slow on iPhone.

## Availability

- All 14 checkpoints are public and ungated on Hugging Face (`apple/MobileCLIP-*`, `apple/MobileCLIP2-*`) as PyTorch `.pt` files.
- OpenCLIP loads all MobileCLIP2 variants (`dfndr2b`) and MobileCLIP-S1, S2, B (`datacompdr`), and B (LT) (`datacompdr_lt`) by name. MobileCLIP-S0, S3, L/14, and S4 need Apple's `mobileclip` package or the repository's OpenCLIP patch.
- Run every variant in `eval()` mode and reparameterize it (`reparameterize_model`) before inference or export.
- Per the README, MobileCLIP2-S0, S2, and B need `image_mean=(0,0,0)` and `image_std=(1,1,1)` when loaded from a local checkpoint path.
- Apple's iOS demo uses Core ML; official Core ML exports for the Mac were not verified.

## License

- **Code:** MIT.
- **Model weights (every variant):** Apple Machine Learning Research Model License Agreement (`LICENSE_MODELS`; Hugging Face tag `apple-amlr`). It grants a personal, non-exclusive, revocable license "exclusively for Research Purposes", defined as non-commercial scientific research and academic development that "does not include any commercial exploitation, product development or use in any commercial product or service". Derivatives such as fine-tunes are limited the same way; redistribution must include the license and identify changes; the license terminates on breach.
- **Inconsistent metadata:** the Hugging Face cards for MobileCLIP-S1, S2, and B (LT) also list `apple-ascl` linking to `LICENSE_weights_data`, which no longer exists in the repository. Treat `LICENSE_MODELS` as governing unless Apple clarifies.
- **Applicability to Fovea is unresolved.** The restriction is identical for every variant, so it does not change which variant fits best; whether Fovea's use qualifies is for the owner to decide before adopting any of them.

## Before choosing a default

Measure on the 16 GB Mac mini M4, using representative, isolated, user-approved photos and sampled video frames:

- Peak and steady memory of the inference worker, alone and alongside Florence-2.
- Photo and frame throughput for batch indexing, and text-query latency, for each runtime under consideration (PyTorch/MPS and/or Core ML).
- Retrieval quality on user-style queries (for example Recall@k on labeled query-to-item pairs) and usefulness of matched-frame timestamps for videos.
