/**
 * What the pages of the school may take from module 1: the strokes of a pen on the smart board and his moving hand, as they are in its own player.
 * Everything else of this folder belongs to module 1 alone.
 */
export { along } from "./board/board.ts";
export { drawGlow, drawStroke } from "./board/ink.ts";
export { canWrite, circle, find, stroke, timed, underline, write, type Box, type Ink, type Point, type Stroke } from "./board/strokes.ts";
export { Print, type Arm } from "./player/arm.ts";
export { Clip as Moving, type Teacher as Moved } from "./player/layers.ts";
/** His live face: the pictures of a sentence with their times, and how they are laid on the head of his body. */
export { LiveFace, type Head, type Seen as Face } from "./player/face.ts";
export { OnBody } from "./player/onbody.ts";
