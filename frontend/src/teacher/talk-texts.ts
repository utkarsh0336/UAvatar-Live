/**
 * The texts of the talk as on a call, in the language that the school pages chose (their key in localStorage). English, Hebrew and Arabic.
 * The rest of this page of module 1 is still in English only.
 */
const TEXTS = {
  en: {
    talk: "Talk with him", end: "End the talk", group: "Talk as on a video call",
    about: "Just speak: he hears by himself when you begin and when you have finished, and you may interrupt him. In a class, use “Hold to ask”.",
    open: "He listens. Speak when you like.", listening: "He listens to you.", thinking: "He thinks about it.", speaking: "He speaks. You may interrupt him.",
    waiting: "Your turn. He listens.", ended: "The talk has ended.", heard: "He heard:", practice: "Practice:", level: "Loudness of your microphone",
  },
  he: {
    talk: "לדבר איתו", end: "לסיים את השיחה", group: "שיחה כמו בשיחת וידאו",
    about: "פשוט לדבר: הוא שומע לבד מתי מתחילים ומתי מסיימים, ומותר לקטוע אותו. בכיתה, השתמשו ב“החזיקו כדי לשאול”.",
    open: "הוא מקשיב. דברו מתי שתרצו.", listening: "הוא מקשיב לך.", thinking: "הוא חושב על זה.", speaking: "הוא מדבר. מותר לקטוע אותו.",
    waiting: "תורך. הוא מקשיב.", ended: "השיחה הסתיימה.", heard: "הוא שמע:", practice: "תרגול:", level: "עוצמת המיקרופון שלך",
  },
  ar: {
    talk: "تحدّث معه", end: "إنهاء الحديث", group: "حديث كما في مكالمة فيديو",
    about: "تكلّم فقط: هو يسمع وحده متى تبدأ ومتى تنتهي، ويمكنك أن تقاطعه. في الصف، استخدم “اضغط مطوّلًا لتسأل”.",
    open: "هو يستمع. تكلّم متى شئت.", listening: "هو يستمع إليك.", thinking: "هو يفكّر في ذلك.", speaking: "هو يتكلّم. يمكنك أن تقاطعه.",
    waiting: "دورك. هو يستمع.", ended: "انتهى الحديث.", heard: "سمع:", practice: "تدريب:", level: "علوّ صوت الميكروفون",
  },
} as const;

export type TalkText = keyof (typeof TEXTS)["en"];

export function talkTexts(): { t: (key: TalkText) => string; dir: "ltr" | "rtl"; lang: string } {
  let lang = "en";
  try {
    lang = localStorage.getItem("uav-school-language") ?? navigator.language.slice(0, 2);
  } catch {
    /* no storage: English */
  }
  const code = (lang in TEXTS ? lang : "en") as keyof typeof TEXTS;
  return { t: (key) => TEXTS[code][key], dir: code === "en" ? "ltr" : "rtl", lang: code };
}

export const ALL_TALK_TEXTS = TEXTS;
