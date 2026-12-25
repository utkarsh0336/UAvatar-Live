/**
 * "Create your own avatar": the custom module that turns photos into a teacher at a smart board.
 *
 * Only the pages exist so far. No photo is uploaded, no graphics card is rented and nothing is trained: progress, times, costs and check
 * results below are the estimates and examples of the module's plan, and every page says so. When the real module comes, its answers replace this file.
 *
 * The pictures and sounds are AI-made and private, like the other portraits: git-ignored in public/local-media/studio/ (list in frontend/README.md).
 */
const MEDIA = "/local-media/studio/";
export const media = (file: string) => (file.startsWith("/") ? file : MEDIA + file);

export const PLACES = [
  { id: "front", label: "Front", sample: "eitan/head-front.jpg" },
  { id: "left45", label: "45° left", sample: "eitan/head-45-left.jpg" },
  { id: "right45", label: "45° right", sample: "eitan/problem-too-dark.jpg", better: "eitan/head-45-right.jpg" },
  { id: "left", label: "Left side", sample: "eitan/head-90-left.jpg" },
  { id: "right", label: "Right side", sample: "eitan/head-90-right.jpg" },
  { id: "back", label: "Back of the head", sample: "eitan/head-back.jpg" },
  { id: "body", label: "Whole body, front", sample: "eitan/body-front.jpg" },
  { id: "bodyback", label: "Whole body, back", sample: "eitan/body-back.jpg" },
] as const;
export type PlaceId = (typeof PLACES)[number]["id"];
/** So many pictures one avatar needs. The module makes the ones that are missing. */
export const PICTURES = 27;
export const PHOTO_RULES = ["Same clothes and hair in every photo", "Plain wall and even light", "1,024 pixels or more", "Nobody else in the picture", "No sunglasses, logos or patterned clothes"];

/** Rented graphics cards: number, time and cost for one avatar. */
export const PLANS = [
  { cards: 1, time: "15 h", cost: "₹2,113" },
  { cards: 2, time: "7 h 40 min", cost: "₹2,141" },
  { cards: 3, time: "5 h 10 min", cost: "₹2,179" },
  { cards: 4, time: "4 h", cost: "₹2,215" },
  { cards: 5, time: "3 h 20 min", cost: "₹2,255" },
  { cards: 6, time: "2 h 50 min", cost: "₹2,280" },
  { cards: 7, time: "2 h 30 min", cost: "₹2,332" },
  { cards: 8, time: "2 h 10 min", cost: "₹2,336" },
];
export const RECOMMENDED = 6;
export const CARD_PRICE = "Rented graphics cards (RTX 5090), ₹129 an hour each. They run only while they work.";

/** Three moments of the example training with six graphics cards. */
export const MOMENTS = [
  { label: "After 15 min", done: 10, left: "about 2 h 10 min", cost: "₹194", note: "" },
  { label: "After 1 h 45 min", done: 72, left: "about 40 min", cost: "₹1,420", note: "" },
  { label: "After 2 h 25 min", done: 100, left: "none", cost: "₹1,824", note: "The reserve of ₹456 was not used." },
];
export type StepState = "done" | "running" | "waiting";
type At3 = [StepState, StepState, StepState];
export const TRAINING: { name: string; text: string; state: At3; count?: [string, string, string]; result?: string }[] = [
  { name: "Upload", text: "The photos arrive.", state: ["done", "done", "done"] },
  { name: "Check", text: "Missing sides are added.", state: ["running", "done", "done"], result: "27 pictures, all sides" },
  { name: "Look", text: "The avatar must look like the photos.", state: ["waiting", "done", "done"], result: "Face match 0.63, needs 0.50" },
  { name: "Movements", text: "Teaching at the board, clip by clip.", state: ["waiting", "running", "done"], count: ["", "57 of 80", "80 of 80"] },
  { name: "Voice", text: "Four voices to choose from.", state: ["running", "done", "done"], result: "97 % of the words understood, needs 95 %" },
  { name: "Face and lips", text: "The lips must fit the voice.", state: ["waiting", "running", "done"], count: ["", "11 of 16", "16 of 16"], result: "Lips within 0.1 seconds of the voice" },
  { name: "Teach", text: "The avatar gives a first lesson.", state: ["waiting", "waiting", "done"], result: "Sample lesson is ready" },
  { name: "Publish", text: "Only after your yes.", state: ["waiting", "waiting", "waiting"] },
];

export const VOICES = [
  { name: "Calm", file: "voices/eitan-voice-1.mp3" },
  { name: "British", file: "voices/eitan-voice-2.mp3" },
  { name: "Lively", file: "voices/eitan-voice-3.mp3" },
  { name: "Soft", file: "voices/eitan-voice-4.mp3" },
];
export const VOICE_TEXT = "Hello, class. I'm Eitan. Let us find the value of x.";
export const NOA_VOICE = { file: "voices/noa-voice.mp3", text: "Hello, class. I'm Noa. Today we look at triangles." };

export const NEW_MOVES: { file: string; text: string; again?: string }[] = [
  { file: "eitan/board-explaining.jpg", text: "Explaining" },
  { file: "eitan/board-writing.jpg", text: "Writing", again: "Made again: a finger was wrong" },
  { file: "eitan/board-looking-back.jpg", text: "Looking back at the class" },
  { file: "eitan/board-pointing.jpg", text: "Pointing" },
  { file: "eitan/board-listening.jpg", text: "Listening" },
];

export const MOVEMENTS: [string, number][] = [
  ["Waiting for the class", 6],
  ["Listening", 8],
  ["Talking with the hands", 14],
  ["Asking, then waiting", 4],
  ["Thinking, praising", 4],
  ["Turning to the board and back", 6],
  ["Writing", 12],
  ["Stylus up to the board and down", 8],
  ["Looking back while writing", 4],
  ["Pointing, underlining, circling", 8],
  ["Stepping aside, walking", 4],
  ["Swiping to a new page", 2],
];
export const EXPRESSIONS = ["Neutral with blinking", "Listening 1", "Listening 2", "Waiting with interest", "Smile", "Big smile for praise", "Thinking", "Surprise", "Yes", "No", "Go on, try it", "Let us check that", "Looking at the board, left", "Looking at the board, right", "Looking back at the class", "Soft laugh"];

export const PARTS = ["Look", "Movements", "Facial expressions", "Voice", "Writing on the smart board", "Answering questions"] as const;
export type Part = (typeof PARTS)[number];
export const TRIES = 3;

/** One step of a lesson: a still picture with its sound. */
export interface Scene {
  picture: string;
  alt: string;
  sound: string;
  /** Who speaks, when it is not the teacher. */
  who?: string;
  text: string;
}
export const LESSON: Scene[] = [
  { picture: "lesson/eitan-1-explains.jpg", alt: "The teacher stands beside an empty smart board and explains", sound: "lesson/eitan-1-explains.mp3", text: "Let us find the value of x." },
  { picture: "lesson/eitan-2-writes.jpg", alt: "The teacher writes 3x + 5 = 20 on the board", sound: "lesson/eitan-2-writes.mp3", text: "3x plus 5 equals 20." },
  { picture: "lesson/eitan-3-looks-back.jpg", alt: "The teacher looks back at the class while the pen stays on the board", sound: "lesson/eitan-3-looks-back.mp3", text: "What can we do first?" },
  { picture: "lesson/eitan-4-points.jpg", alt: "The teacher points at the last line: x = 5", sound: "lesson/eitan-4-points.mp3", text: "We take away 5, and then we divide by 3. So x is 5." },
];
export const QUESTION: Scene[] = [
  { picture: "lesson/eitan-q1-stops-writing.jpg", alt: "The teacher stops writing because a student asks something", sound: "lesson/student-question.mp3", who: "Maya, student", text: "What does 3x mean?" },
  { picture: "lesson/eitan-q2-listens.jpg", alt: "The teacher turns to the class and smiles", sound: "lesson/eitan-q2-listens.mp3", text: "Good question, Maya." },
  { picture: "lesson/eitan-q3-answers.jpg", alt: "The teacher answers, close to the camera", sound: "lesson/eitan-q3-answers.mp3", text: "3x means three times x." },
  { picture: "lesson/eitan-q4-shows-it.jpg", alt: "The teacher points at a new line on the board: 3x = x + x + x", sound: "lesson/eitan-q4-shows-it.mp3", text: "It is x plus x plus x." },
  { picture: "lesson/eitan-q5-goes-on.jpg", alt: "The teacher goes on writing 3x + 5 = 20", sound: "lesson/eitan-q5-goes-on.mp3", text: "Is it clear now? Then let us go on." },
];
export const NOA_LESSON: Scene[] = [{ picture: "lesson/noa-geometry.jpg", alt: "The teacher points at a right triangle and the formula a² + b² = c² on the smart board", sound: NOA_VOICE.file, text: NOA_VOICE.text }];

/** The 27 pictures of one avatar. "Left" and "right" are the sides of the picture. */
export const GALLERY: [file: string, text: string][] = [
  ["head-front", "Front, smiling"],
  ["head-neutral", "Front, neutral"],
  ["head-speaking", "Speaking"],
  ["head-listening", "Listening"],
  ["head-looking-up", "Looking up"],
  ["head-45-left", "45° left"],
  ["head-45-right", "45° right"],
  ["head-90-left", "Left side"],
  ["head-90-right", "Right side"],
  ["head-135-left", "135° left"],
  ["head-135-right", "135° right"],
  ["head-back", "Back of the head"],
  ["body-front", "Whole body, front"],
  ["body-45-left", "Whole body, 45° left"],
  ["body-45-right", "Whole body, 45° right"],
  ["body-90-left", "Whole body, left side"],
  ["body-90-right", "Whole body, right side"],
  ["body-135-left", "Whole body, 135° left"],
  ["body-135-right", "Whole body, 135° right"],
  ["body-back", "Whole body, back"],
  ["board-explaining", "At the board, explaining"],
  ["board-writing", "At the board, writing"],
  ["board-looking-back", "Looking back at the class"],
  ["board-pointing", "Pointing at the board"],
  ["board-listening", "At the board, listening"],
  ["board-closeup", "Close to the camera"],
  ["hand-with-stylus", "Hand with the stylus"],
];
