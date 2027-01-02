/**
 * The texts of the teacher page in the language that the school pages chose (their key in localStorage): English, Hebrew and Arabic.
 * Not translated yet: the words on the smart board, the lesson's own sentences, and labels that the service sends in English (shown in <bdi>).
 */
const TEXTS = {
  en: {
    // the talk as on a call
    talk: "Talk with him", end: "End the talk", again: "Try again", group: "Talk as on a video call",
    about: "Just speak: he hears by himself when you begin and when you have finished, and you may interrupt him. In a class, use “{hold}”.",
    opening: "The microphone opens…", open: "He listens. Speak when you like.", listening: "He listens to you.", thinking: "He thinks about it.",
    speaking: "He speaks. You may interrupt him.", waiting: "Your turn. He listens.", ended: "The talk has ended.", heard: "He heard:", heardYou: "He heard you.",
    level: "Loudness of your microphone",
    line: "The line to the service is down: he cannot hear you now. Try again in a moment.",
    microphone: "The microphone is not free or not allowed. Allow it in the browser, or type your question below.",
    practice: "Practice:", voice_own: "his own voice", voice_kokoro: "a stand-in voice and ear, not his own", voice_windows: "the voice and ear of Windows, not his own",
    written: "Only in writing: there is no voice for this language here.",
    voice_none: "no voice and no ear on this device",
    door_school: "answers from the knowledge base of the school", door_local: "answers from the language model of this PC, only about the sample lesson",
    "door_stand-in": "answers from a stand-in that knows only the sample lesson, not from the school's books",
    door_unknown: "answers from a knowledge source that has not said what it is",
    // the page
    ai: "an AI teacher, not a real person", avatar: "an avatar", aiTag: "AI teacher", avatarTag: "AI avatar", loading: "The lesson is loading.", practiceStill: "still pictures", practiceVoice: "a stand-in voice",
    and: "and", faceOnly: "Practice face: only the mouth moves, with the loudness of the voice",
    movements: "{n} of {all} movements are ready. Where one is missing, he waits, writes or stands still.", teaches: "{name} teaches at the smart board",
    lessonGroup: "The lesson", play: "Play", pause: "Pause", goOn: "Go on", back: "One step back", view: "View", auto: "As the lesson says", close: "Close-up",
    board: "Board", pages: "Pages of the board", page: "Page {n}", full: "Full screen", whileSpeaks: "While he speaks", body: "Face on the body",
    closeBoard: "Close-up; the board view only to write and point",
    // asking with the button
    askGroup: "Ask a question", hold: "Hold to ask", holdOpens: "The microphone opens…", holdOpen: "Speak now, then let go", orType: "or type it", ask: "Ask",
    askThinking: "He thinks about your question.", askListening: "He listens.", askAnswering: "He answers.", yourQuestion: "Your question:", sideNote: "Side note:",
    clearQ: "Is it clear now?", clearYes: "Yes, it is clear", clearNo: "Not yet",
    askLine: "The line to the service is down. Try again in a moment.", askMicrophone: "The microphone is not free or not allowed. Type your question, please.",
    askHold: "Hold the button while you speak.", askLost: "The line was lost during the answer. Please ask again.",
  },
  he: {
    talk: "לדבר איתו", end: "לסיים את השיחה", again: "לנסות שוב", group: "שיחה כמו בשיחת וידאו",
    about: "פשוט לדבר: הוא שומע לבד מתי מתחילים ומתי מסיימים, ומותר לקטוע אותו. בכיתה, השתמשו ב„{hold}”.",
    opening: "המיקרופון נפתח…", open: "הוא מקשיב. דברו מתי שתרצו.", listening: "הוא מקשיב לך.", thinking: "הוא חושב על זה.",
    speaking: "הוא מדבר. מותר לקטוע אותו.", waiting: "תורך. הוא מקשיב.", ended: "השיחה הסתיימה.", heard: "הוא שמע:", heardYou: "הוא שמע אותך.",
    level: "עוצמת המיקרופון שלך",
    line: "החיבור לשירות נפל: הוא לא שומע אותך עכשיו. נסו שוב בעוד רגע.",
    microphone: "המיקרופון תפוס או שאין הרשאה. אפשרו אותו בדפדפן, או הקלידו את השאלה למטה.",
    practice: "תרגול:", voice_own: "הקול שלו", voice_kokoro: "קול ואוזן חלופיים, לא שלו", voice_windows: "הקול והאוזן של Windows, לא שלו",
    written: "רק בכתב: אין כאן קול לשפה הזאת.",
    voice_none: "אין במכשיר הזה קול ואין אוזן",
    door_school: "התשובות ממאגר הידע של בית הספר", door_local: "התשובות ממודל השפה של המחשב הזה, רק על שיעור הדוגמה",
    "door_stand-in": "התשובות ממקור חלופי שמכיר רק את שיעור הדוגמה, לא מהספרים של בית הספר",
    door_unknown: "התשובות ממקור ידע שלא אמר מהו",
    ai: "מורה בינה מלאכותית, לא אדם אמיתי", avatar: "אווטאר", aiTag: "מורה בינה מלאכותית", avatarTag: "אווטאר בינה מלאכותית", loading: "השיעור נטען.", practiceStill: "תמונות סטילס", practiceVoice: "קול חלופי",
    and: "ו", faceOnly: "פנים לתרגול: רק הפה זז, לפי עוצמת הקול",
    movements: "{n} מתוך {all} תנועות מוכנות. כשתנועה חסרה, הוא מחכה, כותב או עומד במקום.", teaches: "{name} מלמד ליד הלוח החכם",
    lessonGroup: "השיעור", play: "הפעלה", pause: "השהיה", goOn: "המשך", back: "צעד אחד אחורה", view: "תצוגה", auto: "כמו שהשיעור קובע", close: "תקריב",
    board: "לוח", pages: "דפי הלוח", page: "דף {n}", full: "מסך מלא", whileSpeaks: "כשהוא מדבר", body: "פנים על הגוף",
    closeBoard: "תקריב; תצוגת הלוח רק כדי לכתוב ולהצביע",
    askGroup: "לשאול שאלה", hold: "להחזיק כדי לשאול", holdOpens: "המיקרופון נפתח…", holdOpen: "דברו עכשיו, ואז שחררו", orType: "או להקליד", ask: "לשאול",
    askThinking: "הוא חושב על השאלה שלך.", askListening: "הוא מקשיב.", askAnswering: "הוא עונה.", yourQuestion: "השאלה שלך:", sideNote: "הערה:",
    clearQ: "זה ברור עכשיו?", clearYes: "כן, ברור", clearNo: "עוד לא",
    askLine: "החיבור לשירות נפל. נסו שוב בעוד רגע.", askMicrophone: "המיקרופון תפוס או שאין הרשאה. הקלידו את השאלה, בבקשה.",
    askHold: "החזיקו את הכפתור בזמן שאתם מדברים.", askLost: "החיבור נפל בזמן התשובה. שאלו שוב, בבקשה.",
  },
  ar: {
    talk: "تحدّث معه", end: "إنهاء الحديث", again: "حاول مرة أخرى", group: "حديث كما في مكالمة فيديو",
    about: "تكلّم فقط: هو يسمع وحده متى تبدأ ومتى تنتهي، ويمكنك أن تقاطعه. في الصف، استخدم «{hold}».",
    opening: "الميكروفون يُفتح…", open: "هو يستمع. تكلّم متى شئت.", listening: "هو يستمع إليك.", thinking: "هو يفكّر في ذلك.",
    speaking: "هو يتكلّم. يمكنك أن تقاطعه.", waiting: "دورك. هو يستمع.", ended: "انتهى الحديث.", heard: "سمع:", heardYou: "سمعك.",
    level: "علوّ صوت الميكروفون",
    line: "انقطع الاتصال بالخدمة: لا يسمعك الآن. حاول مرة أخرى بعد قليل.",
    microphone: "الميكروفون مشغول أو غير مسموح به. اسمح به في المتصفح، أو اكتب سؤالك في الأسفل.",
    practice: "تدريب:", voice_own: "صوته هو", voice_kokoro: "صوت وأذن بديلان، ليسا له", voice_windows: "صوت Windows وأذنه، ليسا له",
    written: "كتابةً فقط: لا يوجد هنا صوت لهذه اللغة.",
    voice_none: "لا صوت ولا أذن على هذا الجهاز",
    door_school: "الإجابات من قاعدة معرفة المدرسة", door_local: "الإجابات من نموذج اللغة على هذا الحاسوب، عن درس المثال فقط",
    "door_stand-in": "الإجابات من مصدر بديل لا يعرف إلا درس المثال، لا من كتب المدرسة",
    door_unknown: "الإجابات من مصدر معرفة لم يقل ما هو",
    ai: "معلّم ذكاء اصطناعي، ليس شخصًا حقيقيًا", avatar: "أفاتار", aiTag: "معلّم ذكاء اصطناعي", avatarTag: "أفاتار ذكاء اصطناعي", loading: "الدرس قيد التحميل.", practiceStill: "صور ثابتة", practiceVoice: "صوت بديل",
    and: "و", faceOnly: "وجه للتدريب: يتحرّك الفم فقط، مع علوّ الصوت",
    movements: "{n} من {all} حركة جاهزة. حين تنقص حركة، ينتظر أو يكتب أو يقف ساكنًا.", teaches: "{name} يعلّم عند السبورة الذكية",
    lessonGroup: "الدرس", play: "تشغيل", pause: "إيقاف مؤقت", goOn: "متابعة", back: "خطوة إلى الوراء", view: "العرض", auto: "كما يقول الدرس", close: "لقطة قريبة",
    board: "السبورة", pages: "صفحات السبورة", page: "صفحة {n}", full: "ملء الشاشة", whileSpeaks: "حين يتكلّم", body: "الوجه على الجسم",
    closeBoard: "لقطة قريبة؛ عرض السبورة فقط للكتابة والإشارة",
    askGroup: "اطرح سؤالًا", hold: "اضغط مطوّلًا لتسأل", holdOpens: "الميكروفون يُفتح…", holdOpen: "تكلّم الآن، ثم اترك الزر", orType: "أو اكتبه", ask: "اسأل",
    askThinking: "هو يفكّر في سؤالك.", askListening: "هو يستمع.", askAnswering: "هو يجيب.", yourQuestion: "سؤالك:", sideNote: "ملاحظة:",
    clearQ: "هل صار واضحًا الآن؟", clearYes: "نعم، واضح", clearNo: "ليس بعد",
    askLine: "انقطع الاتصال بالخدمة. حاول مرة أخرى بعد قليل.", askMicrophone: "الميكروفون مشغول أو غير مسموح به. اكتب سؤالك، من فضلك.",
    askHold: "اضغط على الزر وأنت تتكلّم.", askLost: "انقطع الاتصال أثناء الإجابة. اسأل مرة أخرى، من فضلك.",
  },
} as const;

export type TalkText = keyof (typeof TEXTS)["en"];

/** The English messages of asking.ts, so that the page can show them in its language. */
const ASKING: Record<string, TalkText> = {
  "The line to the service is down. Try again in a moment.": "askLine",
  "The microphone is not free or not allowed. Type your question, please.": "askMicrophone",
  "Hold the button while you speak.": "askHold",
  "The line was lost during the answer. Please ask again.": "askLost",
};

export type Texts = {
  t: (key: TalkText, fill?: Record<string, string | number>) => string;
  /** A message of asking.ts in the language of the page; one that it does not know comes as it is. */
  known: (english: string) => string | null;
  dir: "ltr" | "rtl";
  lang: string;
};

export function talkTexts(): Texts {
  let lang = "en";
  try {
    lang = localStorage.getItem("uav-school-language") ?? navigator.language.slice(0, 2);
  } catch {
    /* no storage: English */
  }
  const code = (lang in TEXTS ? lang : "en") as keyof typeof TEXTS;
  const t = (key: TalkText, fill: Record<string, string | number> = {}) =>
    (TEXTS[code][key] as string).replace(/\{(\w+)\}/g, (_, k: string) => String(k === "hold" && !(k in fill) ? TEXTS[code].hold : fill[k] ?? ""));
  return { t, known: (english) => (ASKING[english] ? t(ASKING[english]) : null), dir: code === "en" ? "ltr" : "rtl", lang: code };
}

export const ALL_TALK_TEXTS = TEXTS;
