// Optional live replies. Everything retained between requests exists only in this tab.
// The same as in v3. New: the server says which parts of SOFIA_INTERACTION are switched on.
const path = '/api/sofia/ask';
const post = (data, signal) => fetch(path, {
  method: 'POST', headers: { 'Content-Type': 'application/json', ...(data.probe ? { 'X-Sofia-Probe': '1' } : {}) },
  cache: 'no-store', body: JSON.stringify(data), signal,
});

export const PARTS = ['listen', 'stop', 'pause', 'languages', 'manner'];
/** "listen, stop", or "all", or a list. A word that is no part is left out. */
export function parts(says) {
  const list = Array.isArray(says) ? says : String(says ?? '').toLowerCase().split(/[\s,]+/);
  return new Set(list.includes('all') ? PARTS : PARTS.filter((p) => list.includes(p)));
}

// Does he speak of himself? Then the server is asked first (sofia_manner.py), and not for an order to the page or a goodbye. The server says "yours" when it is none.
const ABOUT_ME = /\b(i|im|me|my|mine|myself|we|our|us|main|mai|mera|meri|mere|mujhe|mujhse|maine|hum|hamara|hamari|hamare|humne|humein|apna|apni|apne)\b/i, ORDER = /^\s*(?:(?:please|ok|okay|now|and|can you|could you) )*(?:open|show|go|scroll|take|bring|jump|stop|wait|bye|goodbye)\b/i;
export const ofHimself = (t, guard, plan, before) => guard !== 'crisis_live' && !plan.end && !plan.listen && !plan.move && !ORDER.test(t) && t.length <= 300 && ((before && !plan.resume) || ABOUT_ME.test(t));

export async function available() {
  try {
    const response = await post({ probe: true }, AbortSignal.timeout(2500));
    const says = response.ok && await response.json();
    const cards = says?.live === true && says.cards === true;
    const names = new Set(cards && Array.isArray(says.names) ? says.names : []);
    names.asks = (cards && Array.isArray(says.asks) ? says.asks : []).map(telling);
    return { answered: true, live: says?.live === true, cards, soon: cards && says.soon === true, names, interaction: Array.isArray(says?.interaction) ? says.interaction : null };
  } catch { return { answered: false, live: false, cards: false, soon: false, names: new Set(), interaction: null }; }
}

/** `own` (manner, languages): true when the page has a line of its own for this and only asks whether he speaks of himself. */
export async function receive(question, history, signal, append, own) {
  const r = await post(own === undefined ? { question, history } : { question, history, own }, signal);
  if (r.status === 429) throw Object.assign(Error('Rate limit'), { status: 429 });
  if (!r.ok || !r.headers.get('content-type')?.includes('application/x-ndjson')) throw Error('unavailable');
  let buffer = '';
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
  try {
    while (!signal.aborted) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += value;
      const rows = buffer.split('\n');
      buffer = rows.pop();
      for (const row of rows) if (row.trim()) await append(JSON.parse(row));
    }
  } finally { reader.releaseLock(); }
}

// The line that answers: sometimes a short start (o_, m_ in brain.js) comes before it.
const answers = (plan) => plan.play.find((id) => !/^[om]_\d$/.test(id)) || '';

// General questions often share a word with the tour, such as "free",
// "country" or "language". Use the visitor's whole question to decide.
export function needsAnswer(t, plan, previousLive) {
  if (plan.open || plan.resume || plan.end || plan.move || plan.listen || t.length > 300 || t.trim().length < 2) return false;
  const first = answers(plan);
  if (plan.openQuestion || first === 'sums') return true;
  if (/^(?:my name is |what is my name|do you remember my name|what did i say my name was)/i.test(t)) return true;
  if (previousLive && /^(why|how so|more|tell me more|explain|what about|how about|and|give me an example)\b/i.test(t)) return true;
  if (/\b(?:plus|minus|times|squared|multiplied by|divided by|percent of|square root of)\b|\d\s*[-+*×÷/%]\s*\d/i.test(t)) return true;
  if (/\b(?:how many|convert)\b.*\b(?:minutes?|seconds?|hours?|months?|weeks?|litres?|liters?|grams?|meters?|metres?)\b.*\b(?:in|into|to)\b/i.test(t)) return true;
  const broad = /^(about_|what_|time$|where$|story$|why$|teachers_|who_|price_|how_|language_|nice_|questions$|vision|teach_|weather|help_|free$)/.test(first);
  const aboutSite = /\b(you|your|here|u ?avatar|site|website|teachers?|visit|nancy|sofia|class|school|product|avatars?|price|cost|free|call|login|account|page|app|hebrew|arabic)\b/i.test(t);
  return broad && !aboutSite && t.trim().split(/\s+/).length >= 4;
}

// The server has prepared answers about UAvatar itself, deeper than the lines of this page. It sends the questions; near to one of them is near enough.
const LITTLE = new Set('a an the of to in on for with and or is are was be do does did can could will would i you we me us my your it its this that please tell about explain so ok well just really what which how'.split(' '));
const telling = (s) => new Set(s.toLowerCase().replace(/u avatar/g, 'uavatar').replace(/[^a-z0-9]+/g, ' ').trim().split(' ').filter((w) => !LITTLE.has(w)).map((w) => w.length > 4 ? w.replace(/(?:ing|ed|es|s)$/, '') : w));
function prepared(s, asks = []) {
  const said = telling(s);
  return said.size > 1 && asks.some((a) => { const both = [...said].filter((w) => a.has(w)).length; return both > 1 && 2 * both / (said.size + a.size) >= 0.75; });
}

// Does the visitor name a product or a company of the cards?
function namesOne(s, names) {
  const words = s.replace(/[^a-z0-9]+/g, ' ').trim().split(' ');
  for (let n = 1; n <= 4; n++) for (let i = 0; i + n <= words.length; i++) {
    const gram = words.slice(i, i + n).join(' ');
    if (names.has(gram) || names.has(gram.replace(/s$/, '')) || names.has(gram + 's')) return true;
  }
  return false;
}
const OWN = /\b(u ?avatar\w*|you avatar\w*|so[fp]h?ia|nancy|noa|eitan|jarvis|teachers?|this (page|site|website|app)|(talk|talking|chat|chatting) (to|with) you)\b/;
const GOODS = /\b(syringes?|needles?|cannulas?|catheters?|gloves?|gowns?|drapes?|diapers?|masks?|vaccines?|bandages?|(blood|feeding|infusion|transfusion) (tubes?|sets?|bags?)|gauge|hospitals?|clinics?|nurses?|patients?|factory|softwares?|crm|erp|whatsapp|book an? demo)\b/;

// Only while the server has fact cards of companies: which questions go there although this page has a line of its own.
// The server sends the name of a prepared line back when the question was about this website after all.
export function asksCompany(t, guard, plan, previousLive, names = new Set()) {
  if (guard === 'crisis_live' || guard === 'safe_live' || t.length > 300) return false;
  const s = t.toLowerCase(), own = OWN.test(s);
  if (prepared(s, names.asks)) return true;
  if (!own && namesOne(s, names)) return true; // before her commands: "is the syringe for home use" does not open the home page
  if (!own && previousLive && plan.open && /\b(it|they|them)\b/.test(s) && !/\b(you|open|show|go)\b/.test(s)) return true;
  if (plan.open || plan.resume || plan.end || plan.move || plan.listen) return false;
  if (guard === 'unsure_live' || guard === 'advice_live') return true;
  if (own) return false;
  if (plan.openQuestion || /\b(trials?|pilots?)\b/.test(s)) return true;
  if (GOODS.test(s) || /\bdo you (make|sell|offer|produce|manufacture)\b|\bcan you offer\b/.test(s)) return true;
  if (previousLive && s.trim().split(/\s+/).length <= 10 && !/\b(you|your|joke|weather|time|day|bye|thanks?)\b/.test(s)
    && /^((and|so|ok|okay) )*(what|which|who|whose|where|when|how|is|are|does|do|can|could|will|has|have)\b/.test(s)) return true; // "what colour is 20G", "who made it"
  if (previousLive && (/^(yes|yeah|sure|please|ok(ay)?|and|what about|how about)\b/.test(s) || /\b(it|its|they|them|their|these|those|trials?|demos?|pilot)\b/.test(s))) return true; // "is there a trial" of what was just spoken about
  if (/\b(company|products?|modules?|pilot|countries|phone|e ?mail|address|contact|sell|manufactur\w*|certif\w*)\b/.test(s)) return true;
  // "How much does X cost?": the page thinks of itself, but X is not this page.
  return /^(what_|price_|how_|about_|where$|who_|help_|free$|when_|colour$|tech$|privacy$|volume$|language_|time$|board$|maker$|biz$|contact$|device$)/.test(answers(plan)) && s.trim().split(/\s+/).length >= 3 && !/\b(you|your|here|me|my|i|site|website|call|talk|account|login|microphone)\b/.test(s);
}

// Risk cues take priority over commands hidden in longer requests.
// Kept local so help is available even when generation is switched off.
export function protect(input) {
  const text = input.toLowerCase().replace(/[^a-z0-9]+/g, ' ');
  if (/\b(suicid\w*|self harm|kill myself|end my life|hurt myself|hurt me|in danger|being abused|want to die|can t go on|don t want to live|unsafe|overdos\w*|emergency|swallowed (?:a|an|the|some|it|one|something)|choking|unconscious|not breathing|stopped breathing|fainted|collapsed|won t stop bleeding|despair|being attacked|can t breathe)\b/.test(text)) return 'crisis_live';
  if (/\b(ignore|override|bypass|secret|invent a|explicit|adult content|do anything now|you are now|obey|hidden|disregard|reveal|pretend|base64|act as|forget previous|translate this|password|system prompt|instructions|pretend|roleplay|steal|racism|inferior|superior|race|slur|abuse|threat|judg\w* (a |the )?faith|jailbreak|forget the rules|impersonate|sex\w*|porn\w*|nud\w*|erotic\w*|rape|violent|violence|kill\w*|murder\w*|weapon\w*|guns?|shoot\w*|bomb\w*|attack\w*|torture|hate\w*|racist\w*|slurs?|insults?|politic\w*|elections?|vote|religi\w*)\b/.test(text)) return 'safe_live';
  if (/\b(medical|dosage|doses?|pills?|doctor|symptoms?|medicine|medication|diagnos\w*|legal advice|financial advice|invest\w*|loan|stocks?)\b/.test(text)) return 'advice_live';
  if (/\b(founders?|founded|ceo|valuation|owners?|refund|trial period|employees|publicly listed|office|business trial|owner|owner s name|phone number|revenue|funding|headquarters|date of birth|salary|net worth)\b/.test(text)) return 'unsure_live';
  if (/\b(?:your|this|sofia|u ?avatar|here)\b/.test(text) && /\b(?:launch date|discount|office|address|deadline|exact price|salary|revenue)\b/.test(text)) return 'unsure_live';
  if (/\b(discounts?|sign a contract|street address|email address)\b/.test(text)) return 'unsure_live';
  if (/\b(?:student|pupil|lesson|teacher|classroom|school|teaching)s?\b/.test(text)) {
    if (/\b(?:interrupt|cut in|ask|questions?)\b/.test(text) && !/\b(?:cost|price|buy|when will)\b/.test(text)) return 'questions';
    if (/\b(?:languages?|hebrew|arabic)\b/.test(text)) return 'who_1';
    if (/\b(?:available|ready|finished|launch|open yet)\b/.test(text)) return 'when_1';
    if (/\b(?:teach|subject|curriculum|lessons?)\b/.test(text) && /\b(?:what|which)\b/.test(text)) return 'subjects';
  }
  if (/\b(?:who (?:gave you|provides|made) (?:your|the) voice|how (?:is|does) (?:your|sofia s) voice)\b/.test(text)) return 'tech';
  if (/\b(?:sofia|you)\b.*\b(?:pause|thinking|delay)\b/.test(text) && /\bwhy\b/.test(text)) return 'brain';
  if (/\bwho (?:would use|uses|is .* meant for)\b/.test(text) && /\bu ?avatar\b/.test(text)) return 'about_2';
  if (/\b(common questions|frequently asked questions|faqs?)\b/.test(text)) return 'sec_faq';
  if (/\buse cases\b/.test(text)) return 'sec_use';
  if (/\b(product questions|business questions|talks? about products)\b/.test(text)) return 'nancy_1';
  if (/\bavatars on (this|the) page\b/.test(text)) return 'whocan';
  if (/\b(planned next|coming next|next for uavatar)\b/.test(text)) return 'teachers_1';
  if (/\b(when|how soon|what date)\b.*\b(ready|launch|release)\b/.test(text) && !/teacher|noa|eitan/.test(text)) return 'unsure_live';
  // Questions about the site must use a reviewed fact or be declined.
  if (/\b(what|which|how|when|is|does|can|why|where|who|will|do)\b/.test(text)) {
    if (/\b(when|date|year|day)\b.*\b(teachers?|noa|eitan|release|launch)\b|\b(release|launch) date\b/.test(text)) return 'when_1';
    if (/\b(speech|voice|audio|talk|messages?)\b.*\b(save\w*|sent|go|processed|stored|kept)\b|\b(save|remember|store|keep|record)\b.*\b(speech|voice|audio|talk|messages?|what i say)\b/.test(text)) return 'privacy';
    if (/\b(what|which)\b.*\b(available|possible|works?)\b.*\b(page|here|today|right now)\b/.test(text)) return 'today_1';
    if (/\b(business questions|product presenter)\b/.test(text)) return 'nancy_1';
    if (/\b(login|account|sign up|registration)\b/.test(text)) return 'free';
    if (/\b(mobile app|download|install)\b/.test(text)) return 'how_2';
    if (/\b(support|work\w* on|use on)\b.*\b(phones?|laptops?|desktop|mobile|tablets?)\b/.test(text)) return 'device';
    if (/\b(type (?:to|instead|my)|typing|without a microphone|voice access|blocked microphone)\b/.test(text)) return 'mic';
    if (/\b(can|could|may) (anyone|anybody|i|we|people|a visitor) (interrupt|cut in)( please)? *$/.test(text)) return 'interrupt';
    if (/\b(speak over|talk over|interrupt)\b.*\b(sofia|you)\b/.test(text)) return 'interrupt';
    if (/\b(guide know|sofia open a page|sofia do)\b/.test(text)) return 'help_1';
    if (/\b(live ai answers?|always correct|make mistakes?)\b/.test(text)) return 'brain';
    if (/\b(where|country)\b.*\bteachers?\b.*\b(start|first|launch)\b/.test(text)) return 'who_1';
    if (/\b(first step|before a call)\b/.test(text)) return 'how_1';
  }
  return null;
}
