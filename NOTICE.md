# Third-party notices

## Bundled face detector

MemoryCurator distributes the [YuNet March 2023 face detector](memory_curator_engine/vision/models/face_detection_yunet_2023mar.onnx) from [OpenCV Zoo](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet). Copyright © 2020 Shiqi Yu. The [upstream MIT license](memory_curator_engine/vision/models/LICENSE) accompanies the model in source and wheel distributions.

The expected SHA-256 digest is `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4`. The release tests verify it against the packaged file.

## Separately installed components

Python dependencies and their bundled components, including FFmpeg, have their own licenses. See [package dependencies](pyproject.toml). MemoryCurator does not bundle Whisper, CLIP or OpenCLIP weights. Review the terms for the specific models you download or redistribute. Only use media and music you have permission to include.
