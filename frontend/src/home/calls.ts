import { createContext } from "react";

/** What the server says in /api/access while every visitor may call (PUBLIC_CALLS). */
export interface OpenCalls {
  avatars: { id: string; name: string }[];
  video: boolean;
  callS: number;
  /** With live video the voice is also processed on a rented computer (the server says so). */
  rented?: boolean;
}

const list = (names: string[], word: string) => (names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} ${word} ${names[names.length - 1]}`);
const NUMBERS = ["No one", "One", "Two", "Three", "Four", "Five", "Six"];

/**
 * Every sentence of the page that depends on who can be called, and how. Without `calls` it is the page as it always was: Nancy, by voice, on a private
 * copy with a code. With `calls` it follows the server: these avatars, by video or by voice, so many seconds, no code.
 */
export function callTexts(calls?: OpenCalls) {
  if (!calls?.avatars.length) {
    return {
      kind: "Voice call",
      waysText: "Talk to Sofia on this page, call Nancy by voice, or ask about the teachers we are building.",
      wayName: "Nancy",
      wayPrice: "Live voice call",
      wayPriceText: "with your microphone",
      wayText: "Nancy presents products and answers your questions. You test your microphone first, and then she is on the line.",
      teachersText: "Noa and Eitan will join a live video call, explain on a smart board and take questions from the class.",
      avatarsText: "Two of them can talk to you today, and more are on the way. Each one tells you openly that it is an AI.",
      panelText: "On the avatar page you choose who to talk to. Before every call you test your microphone, so nothing goes wrong once she is on the line.",
      callsEyebrow: "Live voice calls",
      callsText: "Choose Nancy, check your microphone and talk as you would on the phone. You see her picture, and she listens, answers aloud and stops when you start to speak.",
      callsTicks: ["Microphone check first", "Interrupt her whenever you like", "Captions you can switch off", "Camera optional, only for you", "Mute with one click", "End the call at any moment"],
      salesText: "Nancy talks visitors through products and answers what they ask, in the order they ask it.",
      salesTick: "Available today, in a live voice call",
      lastText: "Sofia answers right here, for free. And Nancy is only a microphone check away.",
      footText: "Talk live with AI avatars: Sofia right on this page, and Nancy in a voice call.",
      menuName: "Nancy",
      menuText: "Live voice calls about products",
      menuTeachers: "Noa and Eitan",
      menuTeachersText: "AI teachers, in the making",
      faqWho: "Two avatars. Sofia is the guide on this page. Nancy is a product and sales presenter, and you reach her with a live voice call.",
      faqHowTitle: "How do I call Nancy?",
      faqHow: "Press “Start a call”, choose Nancy and test your microphone. Then join. It is a live voice call: you see her picture, and she listens and answers aloud. A camera is optional and only shows you yourself. On a private copy of this site, the call also asks for an access code.",
      faqCost: "Talking to Sofia is free, without an account and without a time limit. The prices for everything else are not set yet.",
      faqInterrupt: "Yes, at any time. Just start to speak: she stops, listens and answers. With Sofia you can also say “go on”, and she continues where she was.",
      faqVoice: "In a call with Nancy, your voice goes to the UAvatar server, because it has to understand you to answer.",
      faqTeachers: "There is no date yet. The first two, Noa and Eitan, are still being built. They start with schools in Israel, first in English, then in Hebrew and Arabic.",
      about: (description: string) => description,
    };
  }
  const names = calls.avatars.map((a) => a.name);
  const and = list(names, "and"), or = list(names, "or"), one = names.length === 1;
  const kind = calls.video ? "video call" : "voice call";
  const long = calls.callS < 60 ? `${calls.callS} seconds` : calls.callS < 90 ? "1 minute" : `${Math.round(calls.callS / 60)} minutes`;
  const see = calls.video ? "see" : "see a picture of";
  const noa = calls.avatars.some((a) => a.id === "eitan"); // his face belongs to Jarvis now: only Noa is left of the teachers
  return {
    kind: calls.video ? "Video call" : "Voice call",
    waysText: `Talk to Sofia on this page, call ${or}, or ask about the teachers we are building.`,
    wayName: and,
    wayPrice: `Live ${kind}`,
    wayPriceText: `of ${long}, with your microphone`,
    wayText: `${and} ${one ? "answers" : "answer"} your questions about products. You test your microphone first, and then the call begins.`,
    teachersText: `${noa ? "Noa" : "Noa and Eitan"} will join a live video call, explain on a smart board and take questions from the class.`,
    avatarsText: `${NUMBERS[names.length + 1] ?? names.length + 1} of them can talk to you today, and more are on the way. Each one tells you openly that it is an AI.`,
    panelText: "On the avatar page you choose who to talk to. Before every call you test your microphone, so nothing goes wrong once the call begins.",
    callsEyebrow: `Live ${kind}s`,
    callsText: `Choose ${or}, check your microphone and talk as you would on the phone. You ${see} the avatar, who listens, answers aloud and stops when you start to speak.`,
    callsTicks: ["Microphone check first", "Interrupt whenever you like", "Captions you can switch off", `${long[0].toUpperCase()}${long.slice(1)} for each call`, "Mute with one click", "End the call at any moment"],
    salesText: `${and} ${one ? "talks" : "talk"} visitors through products and ${one ? "answers" : "answer"} what they ask, in the order they ask it.`,
    salesTick: `Available today, in a live ${kind}`,
    lastText: `Sofia answers right here, for free. And ${and} ${one ? "is" : "are"} only a microphone check away.`,
    footText: `Talk live with AI avatars: Sofia right on this page, and ${and} in a ${kind}.`,
    menuName: and,
    menuText: `Live ${kind}s about products`,
    menuTeachers: noa ? "Noa" : "Noa and Eitan",
    menuTeachersText: noa ? "AI teacher, in the making" : "AI teachers, in the making",
    faqWho: `${NUMBERS[names.length + 1] ?? names.length + 1} avatars. Sofia is the guide on this page. ${and} ${one ? "answers" : "answer"} questions about products, and you reach ${one ? "the avatar" : "them"} with a live ${kind}.`,
    faqHowTitle: `How do I call ${or}?`,
    faqHow: `Press “Start a call”, choose ${or} and test your microphone. Then join. It is a live ${kind} of ${long}: you ${see} the avatar, who listens and answers aloud. You need no account and no code. You can make 3 calls a day. When every line is busy, you see your number in the queue.`,
    faqCost: `Talking to Sofia is free, without an account and without a time limit. A call with ${or} is free too: ${long}, up to 3 calls a day. The prices for everything else are not set yet.`,
    faqInterrupt: "Yes, at any time. Just start to speak: the avatar stops, listens and answers. With Sofia you can also say “go on”, and she continues where she was.",
    faqVoice: `In a call with ${or}, your voice goes to our server${calls.rented ? ", and in a video call also to a computer that we rent," : ","} because it has to understand you to answer. It is not kept. Your words are sent as text to a language service. To count the calls of a day we use one cookie and a scrambled form of your network address.`,
    faqTeachers: `There is no date yet. ${noa ? "The first one, Noa, is still being built. She starts" : "The first two, Noa and Eitan, are still being built. They start"} with schools in Israel, first in English, then in Hebrew and Arabic.`,
    about: (description: string) => description.replace("voice call", kind),
  };
}

export type CallTexts = ReturnType<typeof callTexts>;
/** Given once in App.tsx, for every page with the header. */
export const Calls = createContext<CallTexts>(callTexts());
