// Has the person finished, or is he only thinking? By the words alone. The same rules as backend/uav_backend/patience.py, and the endings of Hindi and Hinglish sentences beside them.
// One thing is different here: the browser's recognition writes no full stop and no question mark, so a whole question counts as whole without one.
//   WHOLE  nothing more is to come: she answers as soon as ever
//   MAYBE  it could stand like this, and often goes on: "I have a question", "we have thirty students"
//   OPEN   it stops in the air: "I want to know about", "order mil gaya lekin"
export const WHOLE = 0, MAYBE = 950, OPEN = 2400;      // so many ms of silence in all

const DO = '(?:do|does|did|can|could|will|would|should|shall|may|might|must)', BE = '(?:is|are|was|were|am)', WH = '(?:what|which|who|whom|whose|where|when|why|how)';
const ONE = '(?:i|you|we|they|it|he|she|this|that|these|those|there|one)', THE = '(?:the|a|an|your|my|our|their|its|his|her|this|that|these|those|any|some)', r = (s) => new RegExp(s);
const SMALL = r('^(?:(?:and|so|but|well|ok|okay|yes|yeah|no|hello|hi|hey|please|now|then|sorry|actually|right|oh|alright|sofia|sophia|sir|madam|aur|toh|haan|accha|acha|arre|ji|namaste)\\b ?)+');
const FILLER = r('(?:\\b(?:u+m+|u+h+|e+r+m*|h+m+|hum|you know|i mean|let me (?:see|think)|let us see|how (?:do|should|can) i (?:say|put) (?:it|this)|basically|actually|for example|such as|like|maybe|perhaps|also|well|wait|matlab|yaani|woh kya hai|kya bolte hain|kaise boloon|jaise(?: ki)?))$');
const HANGS = r(`\\b(?:and|but|or|so|because|cause|if|when|while|than|as|the|a|an|my|your|our|their|its|whose|every|each|between|into|onto|without|during|per|very|too|please|cannot|not|i am|i'm|we are|${BE}|${DO}|have you|has|to)$`);
const LINK = r('\\b(?:of|for|with|about|in|on|at|from|by)$');
const STRANDED = r(`^${WH}\\b.*\\b(?:${ONE}|made|used|work|works|working|talk|speak|come|comes|good|meant|intended|called|looking|waiting|based|founded|sold|packed|stored) (?:of|for|with|about|in|on|at|from|by|to)$`);
const ENDS_ON_ONE = r(`\\b(?:${ONE}) (?:${BE}|${DO}|have|has)$`), ASKS_WITH_DO = r(`^${WH}\\b.*\\b${DO} .+ (?:do|have)$`);
const LEAD = r("(?:(?:can|could|would|will) you(?: please)?(?: (?:tell|explain|say|show|give|help|repeat|describe)(?: (?:me|us|to me|to us))?)?|(?:please )?(?:tell|explain to|show|give) (?:me|us)|(?:maybe |perhaps )(?:you|i|we)(?: can| could| need)?|"
  + "(?:i|we)(?: just| only| also| really)* (?:want(?:ed)?|would like|'d like|need(?:ed)?|have|wish|was going|am going|were going)(?: to(?: (?:know|ask|say|tell|talk|see|buy|order|speak|compare))?(?: (?:you|about|with you))?)?|i(?:'d| would) like(?: to \\w+)?|(?:i|we) (?:was|were|am|are) (?:just )?(?:wondering|thinking|asking|looking|calling|trying)|(?:i|we) (?:think|guess|believe|suppose|heard|saw|mean|see)(?: that)?|"
  + '(?:is it|would it be) possible|do you know|do you think|(?:the|my|our|a|one|another|first|next|other|second) (?:\\w+ )?(?:question|thing|problem|reason|point|idea)|the (?:first|second|next|last|other)(?: one)?|what happens|what about|how about|is there|are there|one more|in that case|there is|for my|it is(?: about)?)$');
const ASKS_LATER = r('\\b(?:i|we) (?:still |also |just )?(?:have|had|got) (?:(?:a|an|one|another|some|two|a few)(?: \\w+)? )(?:questions?|things?|doubts?)$|\\bquestions? (?:for you|about (?:it|that|this))$|\\bi (?:want|wanted|would like) to ask(?: you)?(?: something| one thing| a question)?$|\\b(?:first|one more|another|next) (?:thing|question)$|\\b(?:ek|mera ek|mera) (?:sawaal|sawal|question)(?: hai| tha)?$');
const ONLY_WHO = r(`^(?:${DO} (?:${ONE}|${THE} \\w+)(?: have| use| make| sell| need| get)?|${BE} (?:${ONE}|${THE}(?: \\w+)?))$`);
const WHICH_THING = r(`^(?:how many|(?:which|what|whose|how many|how much|how long|what kind of) (?!(?:${BE}|${DO})\\b)\\w+(?: \\w+)?)(?: ${DO} ${ONE}| ${BE})?$`);
const WHOLE_SHORT = r(`^(?:what|who|where|when|why|how|which one|how much|how long|how come|what else|who else|where else|what for|since when|${BE} (?:you|they|there|it)|who ${BE} you|${WH}(?: \\w+)? ${BE} ${ONE})$`);
const YES_IT_IS = r(`^(?:yes|yeah|yep|no|nope)\\b.*\\b${ONE} (?:${BE}|${DO}|have|has)(?: not)?$`);
const ASKS = r(`^(?:${WH}|${DO}|${BE}|has|have|tell|give|show|explain|describe|repeat|say|name|call|connect|compare|open|go|take|start|scroll|close|send|speak|talk)\\b|\\b(?:tell|show|explain|give) (?:me|us)\\b \\w+|\\b(?:do|does|can|could|is|are) (?:you|it|they|there)\\b|\\b(?:right|correct)$`);
const SAID_ALL = r('^(?:(?:thanks|thank you)\\b.*|.*\\b(?:thanks|thank you|please|bye|goodbye)|yes|yeah|yep|no|nope|ok|okay|sure|right|correct|exactly|hello|hi|hey|good (?:morning|afternoon|evening)|stop|enough|nothing|really|oh really|is that so|that is (?:all|it)|(?:very |really )?(?:good|great|nice|perfect|fine)|all right|alright|sorry|pardon|again|repeat|tell me more|more|go on|continue|go ahead|wait|hold on|(?:just )?(?:a|one|ek) (?:second|minute|moment)|ruko|bas|shukriya|dhanyavaad|theek hai|haan|nahi|aage bolo)$');
// Hindi puts the word that joins at the end: "order mil gaya lekin", "mujhe classroom ke baare mein". After the verb it is whole: "mujhe price batao", "kitna lagega".
const HINDI_OPEN = r('\\b(?:lekin|magar|par|aur|ya|ki|kyunki|kyonki|agar|jab|toh|phir|isliye|taaki|ka|ke|ko|se|mein|tak|liye|baare|baare mein|ke baare|wala|wali|mera|meri|mere|hamara|hamari|hamare|aapka|aapki|aapke|mujhe|humein|main|hum|aap|yeh|woh|ek|matlab)$');
const HINDI_VERB = r('\\b(?:batao|bataiye|bataiyega|bata do|dikhao|dikhaiye|samjhao|samjhaiye|boliye|bolo|kholo|karo|kijiye|do|dijiye|chahiye|lagega|lagta hai|milega|milegi|sakte ho|sakte hain|sakta hoon|sakti hoon|hai|hain|tha|thi|hoga|hogi|gaya|gayi|hua)(?: kya| na)?$');
const HINDI_ASKS = r('\\b(?:kya|kyun|kaise|kaisa|kaisi|kaun|kaunsa|kaunsi|kaunse|kahan|kab|kitna|kitne|kitni|batao|bataiye|dikhao|samjhao)\\b'), HINDI = r('\\b(?:hai|hain|tha|thi|mujhe|humein|kya|batao|bataiye|chahiye|gaya|gayi|raha|rahi|rahe|hoon|nahi|mera|meri|hamara|hamare|lekin|magar|aur|toh|ke|ka|ki|ko|mein|yeh|woh|aap|kaise|kaun|kitna|bolte|karta|karte|kaam)\\b');

/** `text` in Latin letters (latin() of tongue.js). */
export function patience(text) {
  const t = text.toLowerCase().replace(/[’‘]/g, "'").replace(/-/g, ' ').replace(/[^a-z0-9' ]/g, ' ').split(/\s+/).filter(Boolean).join(' ');
  if (!t) return WHOLE;
  if (/(?:\.\.\.|…|,)\s*$/.test(text)) return OPEN;
  if (FILLER.test(t) && !STRANDED.test(t) && !/^(?:(?:please|no|ok|okay|sofia|just|hey|oh) )*wait$/.test(t)) return OPEN;
  const core = t.replace(SMALL, '').trim();
  if (!core) return /\b(?:and|so|but|well|actually|now|then|aur|toh)$/.test(t) ? OPEN : WHOLE;
  if (YES_IT_IS.test(t)) return WHOLE;
  // JavaScript's "^" in LEAD: the whole of it has to match from the start, as Python's match() does.
  const lead = (s) => LEAD.exec(s)?.index === 0; if (lead(core) || lead(core.split(' but ').at(-1))) return OPEN;
  if (SAID_ALL.test(core) || SAID_ALL.test(t)) return WHOLE;
  if (ASKS_LATER.test(core)) return MAYBE;
  const hindi = (core.match(new RegExp(HINDI, 'g')) ?? []).length >= 2 || /\b(?:lekin|magar|kyunki|aur|mujhe|baare)$/.test(core) || /\b(?:batao|bataiye|chahiye|dikhao|lagega)$/.test(core);
  if (hindi) return HINDI_OPEN.test(core) && !/\b(?:kaun|kaise|kitne|kitna) (?:ka|ke|ki)$/.test(core) ? OPEN : HINDI_VERB.test(core) && HINDI_ASKS.test(core) ? WHOLE : HINDI_VERB.test(core) ? MAYBE : HINDI_ASKS.test(core) ? WHOLE : MAYBE;
  if (WHOLE_SHORT.test(core) || STRANDED.test(core) || ASKS_WITH_DO.test(core)) return WHOLE;
  if ((HANGS.test(core) && !ENDS_ON_ONE.test(core)) || LINK.test(core)) return OPEN;
  if (new RegExp(`\\b${DO} (?:i|you|we|they|it|he|she)$`).test(core) || ONLY_WHO.test(core)) return OPEN;
  if (WHICH_THING.test(core) || new RegExp(`^how ${BE} ${THE} \\w+$`).test(core)) return MAYBE;
  if (core.startsWith('if ') && core.split(' ').length < 9 && !ASKS.test(core.slice(3))) return OPEN;
  return ASKS.test(core) ? WHOLE : MAYBE;             // he tells something: often there is more, or a question after it
}

/** Where a person pauses long and then goes on, she learns to wait a little longer for this person. Only for this talk. */
// Hebrew and Spanish: what clauses.js knows of a line. The recognition writes no question mark, so a word of asking makes it a question.
const ASKS_TOO = /^(?:y |pero |entonces |hola )?(?:que|quien|cual|como|cuando|cuanto|cuanta|cuantos|donde|por que|puede|puedes|hay|es|son|tiene)\b|^(?:אז |אבל |שלום )?(?:מה|מי|איך|איפה|מתי|כמה|למה|האם|אפשר|יש|איזה|אילו)(?= |$)/;
export function patienceIn(t, is) { return is.has('open') ? OPEN : is.has('whole') || is.has('bye') || is.has('only_stop') || is.has('listening') || ASKS_TOO.test(t) ? WHOLE : MAYBE; }

export class Patience {
  constructor() { this.longest = 0; }
  /** He went on after `ms` of silence. */
  wentOn(ms) { if (ms > 250 && ms < 2500) this.longest = Math.max(this.longest, ms); }
  /** So long he may be silent before she answers; WHOLE: as ever. */
  wait(text, is) { const p = is ? patienceIn(text, is) : patience(text); return p === MAYBE ? Math.min(1600, Math.max(MAYBE, this.longest + 250)) : p === OPEN ? Math.min(3200, Math.max(OPEN, this.longest + 600)) : WHOLE; }
}
