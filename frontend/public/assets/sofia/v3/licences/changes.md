# Parts from other people, and what was changed

## 29 December 2026

The live face and poster use the “Iris” avatar by Mike Blakemore, from
[OpenIris](https://github.com/mblakemore/OpenIris/tree/main/avatars/iris),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The on-screen name is Sofia.
The Iris v26 full file is compressed locally without modifying the original data.
The camera framing, background, speech and movement are adapted for UAvatar-Live.
The original outfit is visible. The profile and first frame are rendered in this room.

## Previous face

- `faces/sofia.bin` is the avatar "Sofia" by Mike Blakemore, from OpenIris (https://github.com/mblakemore/OpenIris), CC BY 4.0. Changed for UAvatar-Live on 24 and 25 December 2026: the sizes "full" (eyes and mouth) and "small" (the rest) are joined, the eyes were rebuilt behind the lids (white, iris, light, line of the lashes, a clean blink), the neck of the top got a hem, the teeth are brighter and the lips are clearer. The hair on both sides and the parting are new, the edge of the jaw, the neck and the shoulders is closed, the hair around the ears has one brown, and the skin of the face and the neck is more even. The file is stored with gzip.
- `openavatar-viewer.js` is from OpenIris, Apache-2.0. Changed on 24 and 25 December 2026: it can draw a picture behind the avatar, it can hold the frame rate below a limit, and it draws at once after a change of the size, so that no empty frame is shown.
- `openavatar-behaviour.js` is from OpenIris, Apache-2.0, unchanged.
- `img/room.jpg` is our own picture of a room that does not exist, modelled and rendered with Blender.
- `img/poster.jpg` is a picture of the avatar in front of this room, CC BY 4.0.
- The word sounds in `lips.js` come from the CMU Pronouncing Dictionary (`cmudict.txt`).

The character is fictional. She must not be shown as a real person.

## 26 December 2026

The viewer hides the old shirt, applies a shared transform to the head and upper body, and uses timed phonemes with burst and vowel energy adjustments. The navy top comes from the project's synthetic Noa image. The room and poster have been replaced. OpenIris attribution and licensing remain in force. The timing and movement data use PocketSphinx (see pocketsphinx.txt) and callable-lipsync 0.5.0 (Apache 2.0).

The profile image in `img/portrait.png` is an AI-generated still of the fictional character. The live character retains the OpenIris base. The renderer refreshes depth ordering as the eyelids close and reopen. The prepared speech library uses Supertonic 3, speaker 2, rendered with sherpa-onnx and adjusted for pauses, pace, and level. The synthetic clips are website assets. No model weights or visitor speech are part of this voice library.

## 1 January 2027

`frontend/src/school/modules/camera/face/sofia.webp`, the small round picture of the AI helper in a live class of the school pages, is cut from `img/poster.jpg`: the "Iris" avatar by
Mike Blakemore, from OpenIris (https://github.com/mblakemore/OpenIris), CC BY 4.0. Changed: only the cut and the size.
