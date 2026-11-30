# Third-party software and models

alaud's own code is under the [MIT license](LICENSE). It does not bundle the components below:
Python packages are installed by your package manager, and models are downloaded by `alaud setup`
or `scripts/download_models.py`. Each keeps its own license.

## Python packages
| Package | Use | License |
|---|---|---|
| [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), sherpa-onnx-core | speech recognition and synthesis runtime | Apache-2.0 |
| [espeakng-loader](https://pypi.org/project/espeakng-loader/) (ships [espeak-ng](https://github.com/espeak-ng/espeak-ng)) | phonemes for the voice's language | espeak-ng: GPL-3.0-or-later |
| [cmudict](https://pypi.org/project/cmudict/) | pronunciation of English words | GPL-3.0-or-later (package metadata) |
| [wordfreq](https://github.com/rspeer/wordfreq) | word frequencies | Apache-2.0 (code); CC-BY-SA-4.0 (data, with the credits in its README) |
| [sounddevice](https://github.com/spatialaudio/python-sounddevice) | audio input and output (PortAudio) | MIT |
| [pystray](https://github.com/moses-palmer/pystray) | tray icon | LGPL-3.0 |
| [pynput](https://github.com/moses-palmer/pynput) | push-to-talk key | LGPL-3.0 |
| [Pillow](https://python-pillow.org) | tray icon drawing | MIT-CMU |

espeak-ng and cmudict are GPL-licensed. They are separate packages installed alongside alaud;
anyone redistributing a bundle that includes them (for example a frozen standalone app) must
comply with the GPL for that bundle.

## Models (downloaded on demand)
| Model | Use | License |
|---|---|---|
| Silero VAD | voice activity detection | MIT |
| Whisper large-v3-turbo (sherpa-onnx export) | speech recognition | MIT |
| Parakeet TDT 0.6B v3 (sherpa-onnx export, optional) | speech recognition | CC-BY-4.0 |
| Kokoro multi-lang v1.0 (default voices) | speech synthesis | Apache-2.0 |

Parakeet TDT 0.6B v3 is by NVIDIA; alaud downloads the int8 ONNX conversion made by sherpa-onnx.

alaud lists no Piper voice: each one has its own dataset license, to be checked by whoever adds it.
