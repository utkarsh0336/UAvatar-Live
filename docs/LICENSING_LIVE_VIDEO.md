# Live Video Call: production licence review (primary sources, fetched 2026-12-12)

**Verdict: evaluation and a private pilot are not restricted. A commercial release is NOT cleared** until items 1–2
below are resolved by a lawyer. This is a document review, not legal advice.

| Component (where it runs) | Licence | Commercial use | Conditions / open questions |
|---|---|---|---|
| MuseTalk 1.5 UNet + code (live, GPU) | MIT | **Unclear** | README: "available for any purpose, even commercially". Also: "trained on the HDTF and private dataset. Please, communicate with the HDTF owner about commercialization issues" (README + NOTICE). The private dataset is not identified. |
| HDTF (MuseTalk training data) | CC BY 4.0 | Unclear | Distributed as links to online videos. The rights of the people shown are not addressed. |
| sd-vae-ft-mse (live) | MIT | Yes | Trained partly on LAION subsets. |
| whisper-tiny (live, MuseTalk audio features) | Apache-2.0 (HF card) / MIT (GitHub) | Yes | Permissive either way; keep both notices. |
| faster-whisper base.en (live STT) | MIT (card); upstream card Apache-2.0 | Yes | Whisper caution: do not transcribe people without consent. |
| Kokoro-82M v1.0 + kokoro-onnx, voice af_heart (live TTS) | Apache-2.0 weights, MIT code | Yes, with conditions | Training data includes synthetic audio from closed TTS providers, plus CC BY data that needs attribution. No voice-specific terms. |
| DWPose (prep only, offline) | Apache-2.0 | Yes (as stated) | No training-data description. |
| face-parse BiSeNet 79999_iter (prep only, offline) | Code MIT; checkpoint unstated | **Unclear, likely restricted** | Trained on CelebAMask-HQ: "non-commercial research purposes only… any portion of… derived data". |
| S3FD (prep only) / torchvision resnet18 (prep only) | BSD-3 code; weights unstated | Unclear | torchvision: weights "may have their own licenses… derived from the dataset". |
| InfiniteTalk + Wan2.1-I2V-14B-480P (generated the base video) | Apache-2.0 | Yes, with conditions | "We claim no rights over… generated contents". Acceptable-use limits apply (no harm, no misinformation). |
| chinese-wav2vec2-base (InfiniteTalk) | MIT | Yes (as stated) | WenetSpeech terms not checked. |

## Before a commercial launch (most important first)
1. **MuseTalk training data:** get legal clearance on HDTF and the undisclosed private dataset, or obtain a
   commercial assurance from the licensor. This blocks a commercial launch.
2. **The face-parse checkpoint:**
   - The live avatar's blend masks were made with it (one offline step).
   - Either get a legal view on "derived data", or re-prepare the masks with a commercially licensed parser.
   - The masks are small and can be redone offline, with no GPU.
3. **Weights with no stated licence:** confirm the terms for S3FD and resnet18, or replace them in the prep step.
4. **Kokoro:**
   - Meet the attribution duties: Koniwa (CC BY 3.0) and SIWIS (CC BY 4.0).
   - Review the risk from the closed-provider synthetic audio in its training data.
5. **Unchecked upstream terms:** WenetSpeech, LAION and the DWPose training data.
6. **Consent:** Nancy's documented consent must cover the generated base video and live use.
7. **Notices:** ship one third-party NOTICE file with every MIT, Apache and BSD notice.
