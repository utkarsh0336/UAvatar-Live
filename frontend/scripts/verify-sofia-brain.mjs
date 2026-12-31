// Checks what Sofia understands and whether she repeats herself. No browser, no microphone, no network: about a second.
// Usage: node scripts/verify-sofia-brain.mjs [--all]    (--all prints every sentence with the meaning she found)
import { existsSync, readFileSync } from "node:fs";
import { createMind, sense, think, SECTIONS, LIVE_CUES } from "../public/assets/sofia/v3/brain.js";
import { LINES } from "../public/assets/sofia/v3/lines.js";

let failed = 0;
const check = (name, ok, detail = "") => {
  if (!ok) failed++;
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? `  (${detail})` : ""}`);
};

// 1. What visitors say, in many ways. Left: the meaning in brain.js; ">" marks a page or a part of the page that must open.
const SAID = {
  about_1: ["what is UAvatar all about"],
  about_2: ["who are you building this for"],
  today_1: ["what works today"],
  isnt_2: ["is UAvatar an app"],
  page_1: ["what can I find on this page"],
  nancy_me: ["what is the difference between you and Nancy"],
  hello: ["hi", "hello", "hey Sofia", "good morning", "namaste", "hello there"],
  back: ["I'm back", "it's me again"],
  fine: ["how are you", "how are you doing today", "how's it going", "and you?", "what about you", "kaisi ho", "how do you feel", "I'm good, how are you?"],
  hear: ["can you hear me", "are you there", "do you hear me", "are you listening", "hello hello", "Sofia, are you still there?"],
  volume: ["I can't hear you", "speak louder please", "your volume is low"],
  slow: ["can you speak slower", "you talk too fast", "please slow down"],
  mic: ["my microphone is not working", "I have a problem with my mic"],
  see: ["can you see me", "do you see me right now", "how do I look"],
  wait: ["wait", "one second please", "hold on a second", "just a moment", "ruko"],
  goon: ["go on", "please continue", "keep going", "you were saying"],
  repeat: ["can you repeat that", "say that again", "what did you say", "pardon", "come again", "sorry, what?"],
  no: ["sorry", "oh sorry about that", "my mistake"],
  first: ["what did I ask first", "what was my first question", "do you remember my last question"],
  sorry: ["that's not what I asked", "that is wrong", "you misunderstood me", "wrong answer"],
  stop: ["stop", "be quiet", "shut up", "stop talking"],
  end_how: ["how do I end this", "how can I stop the call"],
  bye: ["bye", "goodbye Sofia", "I have to go now", "see you later", "that's all", "ok bye", "thanks, bye"],
  tour: ["show me around", "give me a tour", "can you walk me through the page", "what is on this page"],
  interrupt: ["can I interrupt you", "what happens if I interrupt you"],
  more: ["tell me more", "more details please", "can you tell me a bit more", "why", "explain that", "go deeper"],
  help: ["help", "what can I ask you", "what can you do", "what should I say", "what do you know"],
  nudge: ["I don't know", "I don't know what to ask", "not sure"],
  test: ["I am just testing you", "this is a test", "testing"],
  look: ["I'm just looking around", "just browsing"],
  love: ["I love you", "will you marry me", "do you have a boyfriend", "are you single"],
  myname: ["what does your name mean", "you have a nice name"],
  nice: ["you look great", "you are beautiful", "I like you", "you sound so real", "nice voice", "you are very smart", "good job", "you're so funny"],
  rude: ["you are stupid", "this is useless", "you are boring"],
  doing: ["what are you doing"],
  fun: ["what are your hobbies", "what do you do in your free time"],
  friends: ["do you have friends", "do you have a family"],
  age: ["how old are you", "when were you born", "what is your age"],
  where: ["where are you from", "where do you live", "where are you", "where are you right now"],
  feel: ["do you sleep", "do you have feelings", "are you tired", "are you happy", "do you ever get bored"],
  colour: ["what is your favourite color", "which colour do you like"],
  fav: ["what's your favourite food", "do you like pizza", "what is your favorite movie", "do you like cricket"],
  weather: ["how is the weather", "is it raining", "what's the weather like today"],
  clock: ["what time is it", "what's the time", "what day is it today", "what is the date"],
  sums: ["what is 2 plus 2", "what's five times seven", "can you calculate something"],
  bored: ["I'm bored", "tell me something funny", "surprise me", "tell me something interesting"],
  sing: ["can you sing", "sing me a song"],
  story: ["tell me a story", "what is your story"],
  joke: ["tell me a joke", "do you know a joke", "another joke please", "make me laugh"],
  name: ["my name is Alex", "call me Sam"],
  wish: ["Merry Christmas", "have a nice day", "happy new year"],
  sad: ["I'm not feeling good", "I am sad", "I had a bad day", "I'm so tired"],
  glad: ["I'm fine", "I am good thanks", "I'm doing well"],
  me: ["who are you", "what's your name", "introduce yourself", "tell me about yourself", "who is Sofia", "what are you", "aap kaun ho", "tell me something about you"],
  real: ["are you real", "are you a real person", "are you human", "are you a robot", "are you an AI", "is this a recording", "am I talking to a machine", "are you alive"],
  brain: ["are you ChatGPT", "which AI model are you", "how smart are you", "how do you know the answers", "do you understand me", "are your answers recorded", "is this GPT"],
  face: ["how does your face work", "how do your lips move", "how do you speak", "how do you work", "how were you made", "how is this possible", "how are you animated"],
  tech: ["what technology do you use", "is it open source", "what software is this", "which voice do you use"],
  maker: ["who made you", "who created this", "who built this website", "who is your boss", "who is behind this"],
  how: ["how does it work", "how does this work", "how do I start", "how can I use it", "do I need to install anything", "do I need an account", "how does UAvatar work", "how do I talk to an avatar"],
  device: ["does it work on my phone", "which browser do I need", "does this work on an iPhone", "is there an app"],
  price: ["how much does it cost", "what is the price", "is it expensive", "what are your plans", "kitna paisa lagega", "how much is it", "pricing"],
  free: ["is this free", "is it free", "do I have to pay", "is there a time limit", "how long can I talk", "are you free of charge"],
  contact: ["how can I contact you", "what is your email", "I want to speak to a human", "can I book a meeting", "can someone call me back"],
  custom: ["can I have my own avatar", "can you make an avatar of me", "can I upload my photo", "how do I create an avatar", "turn me into an avatar", "can I get a custom avatar"],
  time: ["how long does the training take", "how many hours for training", "how long does it take to train an avatar"],
  when: ["when will it be ready", "when does it launch", "is it available now", "what is the launch date", "when are the teachers coming", "when can I use it"],
  nancy: ["who is Nancy", "tell me about Nancy", "what does Nancy do", "what can Nancy do", "Nancy"],
  nancy_call: ["is the call with Nancy a video call", "can I see Nancy in the call", "is it a voice call or a video call", "will I see Nancy's face", "can I talk to Nancy face to face", "I want a video call with Nancy", "is it only voice", "video call hai kya"],
  nancy_real: ["is Nancy real", "is Nancy a real person", "is Nancy an AI too"],
  whocan: ["who can I talk to", "which avatars do you have", "how many avatars are there", "who else is here", "what avatars are available"],
  avatar: ["what is an avatar", "what's an AI avatar"],
  privacy: ["do you record me", "is this conversation saved", "is my data safe", "do you store my voice", "is it private"],
  vision: ["what is your vision", "what is the goal", "why did you build this", "what problem are you solving"],
  why: ["why should I use this", "what are the benefits", "what is special about it", "why would I need this"],
  biz: ["can I use it for my business", "can I put it on my website", "is it good for my company", "can I use this in my shop"],
  demo: ["can I see a demo", "do you have a demo"],
  language: ["do you speak Hindi", "which languages do you speak", "can you speak Spanish", "is it available in Hebrew", "hindi me baat karo"],
  questions: ["what happens when a student asks a question", "can the students ask questions", "what if a child does not understand"],
  board: ["tell me about the smart board", "can the teacher write on a board", "do they use a whiteboard"],
  subjects: ["which subjects can it teach", "can it teach maths", "does the teacher know physics", "can I use my own documents"],
  who: ["who is this for", "who is it made for", "which schools use it", "which country is this for", "who are your customers"],
  planned: ["who is Riya", "who is Daniel", "tell me about Meera", "can Kabir talk"],
  noa: ["who is Noa", "tell me about Noa", "is Noah a teacher", "is Noa real"],
  eitan: ["who is Eitan", "who is Ethan", "tell me about Eitan"],
  teachers: ["tell me about the AI teachers", "what is the AI teacher", "can you teach me something", "do you have tutors", "what about education"],
  what: ["what is UAvatar", "what is this", "what is this website", "what do you offer", "tell me about UAvatar", "what is this website about", "explain what this is", "what does this company do", "what does it do", "tell me about this project", "yeh kya hai"],
  down: ["scroll down", "go down a bit"],
  next: ["next page", "go to the next step"],
  up: ["scroll up", "go to the top of the page"],
  wow: ["wow", "that's amazing", "this is so cool", "interesting", "great", "nice", "haha", "really?"],
  thanks: ["thank you", "thanks a lot", "thanks Sofia"],
  unknown: ["what is the capital of France", "who won the match yesterday", "can you recommend a restaurant", "tell me about black holes", "how tall is Mount Everest"],
  ">create": ["I want my own avatar", "create my own avatar", "open the create avatar page", "I want to create an avatar", "take me to the training module", "let's make a new avatar", "train my own teacher", "open the page for my own avatar"],
  ">select": ["open the avatar page", "show me the avatar page", "take me to the avatar selection", "I want to choose an avatar", "let's get started"],
  ">call": ["start a call with Nancy", "call Nancy", "I want to talk to Nancy", "open the call page", "start the call", "can I speak with Nancy", "connect me to Nancy", "test my microphone"],
  ">home": ["go back", "open the home page", "take me to the first page", "go home", "back to the start"],
  ">sec_avatars": ["show me the avatars", "scroll to the avatars"],
  ">sec_features": ["show me the features", "go to features"],
  ">sec_how": ["show me how it works", "show me some examples"],
  ">sec_use": ["show me the use cases"],
  ">sec_faq": ["open the FAQ", "show me the common questions"],
};
let right = 0, all = 0;
const wrong = [];
for (const [want, list] of Object.entries(SAID))
  for (const text of list) {
    const r = think(text), got = r.open ? `>${r.open}` : r.section ? `>${r.section}` : r.say;
    all++;
    if (got === want) right++;
    else wrong.push(`"${text}": ${got} instead of ${want}`);
    if (process.argv.includes("--all")) console.log(`${got === want ? "  " : "! "}${got.padEnd(14)} ${text}`);
  }
wrong.forEach((w) => console.log(`      ${w}`));
check("she understands what visitors say", wrong.length === 0, `${right} of ${all} sentences`);

// 2. A long talk: the same line may not come twice, until everything about it has been said.
const spoken = (mind, text) => {
  const p = mind.reply(text);
  p.play.forEach((id) => mind.begins(id));
  return p;
};
const talk = (list, seed = 1) => {
  let n = seed;
  const mind = createMind({ random: () => ((n = (n * 16807) % 2147483647) - 1) / 2147483646, hour: () => 10 });
  const said = [...mind.greet().play];
  said.forEach((id) => mind.begins(id));
  const plans = list.map((t) => {
    const p = spoken(mind, t);
    said.push(...p.play);
    return p;
  });
  return { said, plans, mind };
};
const LONG = ["hi", "how are you", "I'm fine", "what is UAvatar", "yes", "who is Nancy", "no thanks", "is she real", "how much does it cost", "ok", "what is the capital of France", "who won the match", "tell me a joke", "another joke", "one more joke", "are you real", "how does your face work", "tell me more", "what about teachers", "yes", "tell me more", "tell me more", "thank you", "how old are you", "do you like pizza", "pasta", "is this talk saved", "can I have my own avatar", "yes", "who is it for", "when will it be ready", "what is UAvatar", "how do I start", "what can you do", "where are you from", "great", "thanks"];
let twice = [];
for (let seed = 1; seed <= 40; seed++) {
  // "We had that one already, but gladly." (m_4) may come before a line that is told again.
  const { said } = talk(LONG, seed), again = said.filter((id, i) => said.indexOf(id) !== i && said[i - 1] !== "m_4");
  twice.push(...again.map((id) => `${id} (talk ${seed})`));
}
check(`${LONG.length} questions in a row, 40 different talks: no line comes twice`, twice.length === 0, twice.slice(0, 5).join(", "));
const six = talk(["what is the capital of france", "how tall is mount everest", "who won the cricket match", "can you recommend a good movie", "what should i cook tonight", "tell me about black holes"]);
check("six questions she cannot answer: six different replies", new Set(six.plans.map((p) => p.play[0])).size === 6, six.plans.map((p) => p.play.join("+")).join(" | "));
const asked = talk(LONG, 3).said.filter((id) => id.startsWith("q_"));
check("she asks something herself now and then, never the same twice", asked.length >= 3 && new Set(asked).size === asked.length, asked.join(", "));

// 3. Short dialogues: what a "yes", a "no" or "go on" means depends on what she said before.
const last = (list, seed) => talk(list, seed).plans.at(-1);
const has = (p, re) => p.play.some((id) => re.test(id));
{
  const { plans } = talk(["who is Nancy", "yes"]);
  check('"yes" after "Shall I take you to her page?" starts the call with Nancy', has(plans[0], /^q_call/) && plans[1].open === "call", `${plans[0].play} -> ${plans[1].play} ${plans[1].open}`);
}
check('"yes" after "Shall I open the page for it?" opens the page for an own avatar', last(["can I have my own avatar", "yes"]).open === "create", last(["can I have my own avatar", "yes"]).play.join());
check('"no" is accepted without another question', /^no_/.test(last(["who is Nancy", "no"]).play.join()), last(["who is Nancy", "no"]).play.join());
check('"tell me more" goes deeper into the same topic', has(last(["tell me about the AI teachers", "tell me more"]), /^(teachers_2|board)$/), last(["tell me about the AI teachers", "tell me more"]).play.join());
check("the same question again gets other words", !talk(["what is UAvatar", "how old are you", "what is UAvatar"]).plans.at(-1).play.includes(talk(["what is UAvatar"]).plans[0].play.find((id) => /^what_/.test(id))));
check('"how are you" - "fine" - she is glad', has(last(["how are you", "I'm fine"]), /^glad_/));
check('"how are you" - "not so good" - she is sorry', has(last(["how are you", "not so good"]), /^sad_/));
check('"what did I ask first"', has(last(["what is UAvatar", "are you real", "what did I ask first"]), /^f_what$/));
check('"another one" after a joke is a joke', has(last(["tell me a joke", "haha", "another one"]), /^joke_/) && has(last(["tell me a joke", "one more"]), /^joke_/));
check('"hmm, okay" is understood', !has(last(["what is UAvatar", "hmm okay"]), /^again_/));
check("a page order opens the page", last(["open the avatar page"]).open === "select" && last(["start a call with Nancy"]).open === "call");
check('"stop. How much does it cost?": the question counts', has(last(["stop, how much does it cost"]), /^price_1/));
{
  const farewell = createMind({ random: () => 0 });
  spoken(farewell, "what is your favorite book");
  const goodbye = spoken(farewell, "goodbye");
  check("goodbye after a favourite still ends the talk", goodbye.end && goodbye.play[0].startsWith("bye_"), goodbye.play.join());
  const m = createMind({ random: () => 0 });
  spoken(m, "how much");
  m.interrupted({ id: "price_1", at: 1, rest: [] });
  m.undo();
  const p = spoken(m, "how much does it cost for a school with twenty teachers");
  check("half a sentence is forgotten when the visitor goes on speaking", p.play.includes("price_1"), p.play.join());
}
check("first guess and final words of one sentence have the same sense", sense("what does it cost") === sense("What does it cost?") && sense("what is you avatar") === sense("What is UAvatar?"));

// 4. Everything she can choose has a text and a recording.
const reserved = [LIVE_CUES.explanation, ...LIVE_CUES.thinking];
check("all six thinking clips and the server explanation have distinct recordings",
  new Set(reserved).size === 7 && reserved.every(id => LINES[id]));
check("the prepared guide never promises live generation", Object.values(SAID).flat().every(t =>
  !talk([t]).said.some(id => reserved.includes(id))));
const own = JSON.parse(readFileSync(new URL("./sofia/lines.json", import.meta.url), "utf8")), ids = Object.keys(own);
const source = readFileSync(new URL("../public/assets/sofia/v3/brain.js", import.meta.url), "utf8");
const missing = ids.filter((id) => !LINES[id] || !existsSync(new URL(`../public/assets/sofia/v3/v/${id}.mp3`, import.meta.url)));
check("every line has a text and a recording", missing.length === 0, missing.join(" ") || `${ids.length} lines`);
const used = new Set([...source.matchAll(/'([a-z]+(?:_[a-z0-9]+)*)'/g)].map((m) => m[1]));
const reach = new Set([...used, ...[...source.matchAll(/\b([a-z]+_[a-z0-9]+)\b/g)].map((m) => m[1])]);
const lonely = ids.filter((id) => !reach.has(id) && !/^(f_|hi_)/.test(id) && id !== "still" && id !== "locked" && id !== "nudge");
check("no recorded line is forgotten", lonely.length === 0, lonely.join(" "));
let unsaid = new Set();
for (const list of Object.values(SAID)) for (const t of list) for (let seed = 1; seed < 4; seed++) talk([t, t, t], seed).said.forEach((id) => LINES[id] || unsaid.add(id));
check("she never chooses a line that does not exist", unsaid.size === 0, [...unsaid].join(" "));
check("the parts of the page she can show", Object.keys(SECTIONS).every((id) => ids.includes(id)));

// 5. What the home page shows about her: the example talks are her real lines, and the number of lines is right.
const plain = (text) => text.replace(/\[\w+\]\s*/g, "").trim(), texts = Object.values(own).map(plain);
const old = ids.filter((id) => LINES[id] !== plain(own[id]));
check("lines.js has the texts of lines.json (if not: node scripts/sofia/lips.mjs)", old.length === 0, old.join(" "));
const home = readFileSync(new URL("../src/screens/Home.tsx", import.meta.url), "utf8");
const shown = [...home.matchAll(/\["Sofia", "([^"]+)"\]/g)].map((m) => m[1]), untrue = shown.filter((t) => !texts.some((x) => x.includes(t.replace(/ …$/, ""))));
check("the example talks on the page are what she really says", shown.length > 5 && untrue.length === 0, untrue.join(" | ") || `${shown.length} sentences`);
check("the number of lines on the page", Number(home.match(/const LINES = (\d+)/)?.[1]) === ids.length, `${ids.length} lines`);

console.log(failed ? `${failed} check(s) failed` : "All checks passed");
process.exit(failed ? 1 : 0);
