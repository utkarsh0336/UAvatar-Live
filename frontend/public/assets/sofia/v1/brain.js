// Sofia's "brain": it runs in the visitor's browser, costs nothing and needs no server.
// It reads one sentence and picks the best recorded answer and, if asked, the page to open.
// To teach her something new: add the line to frontend/scripts/sofia/lines.json, record it (see the README there), and add a row to ANSWERS here.

export const PAGES = ['home', 'select', 'call'];       // sign-in screen, "Who would you like to talk to?", microphone check before the call with Nancy

// How visitors call each page.
const PAGE_WORDS = {
  call: /\b(call (page|screen|room)|((start|join|make|begin|have|open|do) (a |an |the |my )?(video |live |voice )?call)|call (with |to )?nancy|nancys? (ka |ki )?(page|call|screen)|((mic|microphone) (page|test|check|screen))|(test|check) (my |the )?(mic|microphone))\b/,
  select: /\b((choose|select|pick) (an? |the |my |another )?(avatar|presenter|person|someone)|(avatars?|selection|second|next step|choose|preview) (page|screen|list)|(all|available|your|the) avatars|list of avatars|who can i (talk|speak) (to|with)|first step|get started)\b/,
  home: /\b(home ?page|home|main page|start page|first page|welcome page|(sign|log) ?in( page| screen)?|go back|back|(to|from) the (start|beginning)|wapas)\b/,
};
const OPEN = /\b(open|show|get me to|go|take|see|visit|navigate|bring|move|switch|jump|start|join|begin|call(?= (with |to )?nancy)|kholo|khol|dikhao|dikha|chalo|jao)\b/;

// Questions and their answers. The number is how sure the words make us.
const ANSWERS = [
  ['hear', 9, /\b(can|do|could) you (still )?hear( me)?\b|\bare you (there|listening|still there)\b|\b(hear me|can you see me)\b|\btesting\b|\bhello hello\b/],
  ['wait', 9, /^ ((please|sorry|sofia|sophia|no|ok|okay|hey|um|uh|just|oh|yes) )*(wait|hold on|hang on|(just )?(one|a|1) (second|moment|minute|sec)|give me an? (second|moment|minute)|let me think|ek (minute|second)|ruko)( (wait|please|a|one|1|second|moment|minute|sec|on|hold|just|sofia|sophia|ruko))* $/],
  ['goon', 9, /\b(go on|go ahead|continue|carry on|keep going|proceed|resume|finish (it|that|your sentence)|where (you|we) (stopped|left|were)|aage bolo|chalu rakho)\b/],
  ['first', 9, /\b(what|which) (did|was|were|have|had) (i|my) .{0,24}(ask\w*|say|said|questions?)\b|\bmy (first|last|previous) question\b|\bdo you remember\b/],
  ['sorry', 8, /\b(not what i (asked|meant|said|want\w*)|that is (wrong|not right|not it)|you (misunderstood|did not understand|got it wrong)|wrong (answer|page)|i (did not|didnt) (ask|mean|say) (that|this|for that))\b/],
  ['how', 8, /\b(how (it|this|that|uavatar) works?|how does (it|this|that|uavatar) work|how (do|does) .{0,20}work|steps|process|procedure|how (do|can|should) i (start|begin|use|talk)|kaise kaam)\b/],
  ['price', 8, /\b(pric\w*|costs?|plans?|fees?|charges?|rates?|packages?|expensive|cheap\w*|afford\w*|budget|discounts?|subscription|kimat|daam|paisa|paise)\b/],
  ['contact', 7, /\b(contacts?|e ?mail|reach you|get in touch|book|booking|register|sampark|your team|call me|call back|meeting|appointment|(talk|speak) (to|with) (a |an |some )?(human|person|someone|somebody|people))\b/],
  ['custom', 8, /\b(custom|own (avatar|teacher|\w+ teacher)|my (avatar|teacher|\w+ teacher)|(turn|make) (me|him|her|us|them) into|(become|as) an avatar|upload|module|(make|create|build) an? (avatar|teacher)|photos?|pictures?)\b/],
  ['when', 8, /\bwhen (will|can|does|is|do|are) (it|this|uavatar|you|we|i|the \w+) .{0,24}(ready|start\w*|launch\w*|live|available|use|released?|open|come|coming)\b|\b(launch|release|start) date\b|\bis (it|this|uavatar) (ready|available|live) (now|yet|already)?/],
  ['joke', 8, /\bjokes?\b|\bmake me laugh\b/],
  ['nice', 6, /\byou (look|are|seem|sound) (so |very |really |quite )?(real|realistic|beautiful|pretty|nice|amazing|great|good|cute|natural|smart|lovely|cool)\b|\bi (really )?(like|love) you\b|\b(good job|well done)\b/],
  ['nancy', 8, /\bnancy\b|\b(other|another|different) (avatar|presenter|person|one)\b|\b(man|male|guy) (avatar|teacher|presenter)?\b|\byour colleague\b/],
  ['repeat', 8, /\b(repeat|say (that|it) again|come again|pardon|once more|phir se)\b/],
  ['stop', 9, /^ (\w+ ){0,3}(stop|shh+|quiet) (\w+ ){0,2}$|^ ?(please )?(stop|be quiet|quiet|silence|shut up|enough|wait|ruko|bas) ?(please|talking)? ?$/],
  ['bye', 8, /\b((have|need|got|want) to go( now)?|gotta go|leave now|i am done|we are done|bye|goodbye|good night|see you|end (the )?(call|talk)|hang up|that is all|thats all|no more questions|alvida)\b/],
  ['real', 8, /\b(are you|you are|is this|is that)\b.*\b(real|human|person|robot|machine|ai|a i|computer|bot|chatbot|recording|video)\b/],
  ['real', 8, /\b(talking|speaking|talk) (to|with) an? (\w+ )?(machine|robot|computer|bot|chatbot|program|ai)\b|\b(human|person|somebody|someone) behind (you|this)\b/],
  ['privacy', 7, /\b(record|recording|recorded|save|saved|store|privacy|private|stored|listening|my data|my voice|(read|see|hear) what i)\b/],
  ['vision', 8, /\b(vision|mission|goals?|purpose|dream|aim|achieve|big idea|idea behind|in (five|ten|\d+) years|what problem|solving|the future|why (are|do|did) you)\b/],
  ['language', 7, /\b(hebrew|arabic|hindi|languages?|spanish|french|russian|speak english)\b/],
  ['time', 9, /\b(how long|how fast|how quickly|how soon|how many (hours|days|weeks)|how much time|(hours|days?|weeks?)|kitna time)\b.*\b(train\w*|take|ready|finished|done|need|lagega)\b|\btrain(ing)?\b.*\b(hours?|days?|weeks?|fast|quick\w*|long)\b|\btraining time\b/],
  ['free', 9, /\b(is (this|it)|this) (talk |call |demo )?(is )?free\b|\bfree (demo|talk|trial)\b|\bhow (many|much) (minutes|time)( do i have| is left| left)?\b|\btime (is )?left\b|\btime limit\b|\bhow long (can|may|do) (i|we)\b|\bpay for (this|the) (chat|talk|call|conversation|demo)\b/],
  ['questions', 7, /\b(students?|child|children|kids?|class|pupils?)\b.*\b(asks?|asking|questions?|doubts?|interrupt\w*|stop)\b|\b(answer|answers) (questions|doubts)\b|\bask (a )?questions?\b|\b(student|child|pupil|kid|class)\b.*\b(understand\w*|confused|stuck|talk to)\b/],
  ['board', 7, /\b(board|boards|whiteboard|blackboard|equations?|write|writes|writing|stylus|draw|draws|pen)\b/],
  ['subjects', 7, /\b(subjects?|maths?|mathematics|science|physics|chemistry|history|biology|geography|topics?|knowledge|documents?|books?|curriculum|syllabus)\b/],
  ['who', 6, /\b(israeli?|schools?|made for|which (country|countries|schools?)|for whom|who is (it|this) for|who uses|where are you|customers?)\b/],
  ['teachers', 6, /\b(ai )?teachers?\b|\bteach(es|ing)?\b|\blive lessons?\b|\blessons?\b|\beducation\b/],
  ['what', 7, /\bwhat (is|are|does|do) (this|it|you|uavatar( live)?|(the|your|this) (company|website|site|project|platform|product|business|app))\b(?!.*\b(name|price|cost|time)\b)|\b(tell me|explain|talk|know)( me| us)?( something| more| all)? about (it|this|uavatar|you|your (company|site|project|platform)|the (company|site|project|platform))\b|\bwhat do you do\b|\babout uavatar\b|\buavatar kya\b|\b(exactly|company|project|website) (is |this )?.{0,16}about\b|\b(introduction|introduce|overview|explain what|what .{0,8}building)\b/],
  ['what', 3, /\buavatar\b/],
  ['fine', 5, /\bhow (are|r) you\b|\bhow is it going\b|\bhow do you do\b|\bkaise ho\b|\bkaisi ho\b/],
  ['help', 6, /\bhelp\b|\bwhat (can|should|could) (i|you) (do|ask|say|tell)\b|\bwhat else\b|\b(my|the|which) (options|commands|questions)\b/],
  ['down', 6, /\bscroll\b(?!.*\b(up|top)\b)|\b(go|move|page|further|little|bit) (\w+ )?down\b|\bshow (me )?more\b|\bneeche\b/],
  ['up', 6, /\b(scroll|go|move) (up|to the top)\b|\btop of the page\b|\bupar\b/],
  ['next', 6, /\bnext( page| one| screen)?\b|\bpage after\b|\bagla\b/],
  ['me', 7, /\b(your name|who are you|introduce yourself|tumhara naam)\b/],
  ['thanks', 4, /\b(wow|impressive|amazing|wonderful|excellent|thanks?|thank you|great|awesome|perfect|very good|nice|cool|shukriya|dhanyavad)\b/],
  ['hello', 3, /^ ?(hi|hello|hey|shalom|namaste|good (morning|evening|afternoon))\b/],
];

export function clean(text) {
  return ' ' + text.toLowerCase()
    .replace(/[’'`]/g, '').replace(/what's|whats/g, 'what is').replace(/\bim\b/g, 'i am').replace(/\bnanc(ie|i|ys)\b/g, (m) => (m === 'nancys' ? m : 'nancy')).replace(/\bsofiya\b/g, 'sofia')
    .replace(/\b(you|u|your|new|the you|yu|ew|q)[ -]?avatars?\b/g, (m, a) => a === 'your' || a === 'new' ? m : 'uavatar')
    .replace(/[^a-z0-9\u0900-\u097f ]+/g, ' ').replace(/\s+/g, ' ').trim() + ' ';
}

// Returns { say, open } : which line to speak and which page to open (or null).
export function think(text) {
  const s = clean(text); if (s.trim().length < 2) return { say: 'again', open: null };
  let page = null; for (const p of ['call', 'select', 'home']) if (PAGE_WORDS[p].test(s)) { page = p; break; }
  const wants = OPEN.test(s) || /\bpage\b/.test(s); let best = ['', 0];
  for (const [id, sure, re] of ANSWERS) if (re.test(s) && sure > best[1]) best = [id, sure];
  if (page && wants && best[0] !== 'stop' && best[0] !== 'wait') return { say: page, open: page };      // a clear order for a page wins
  if (best[1] >= 5) return { say: best[0], open: null };
  if (page) return { say: page, open: page };
  return { say: best[1] ? best[0] : 'unknown', open: null };
}

// ---------- the talk: what was offered, what was cut off, what was asked before
const YES = /^ (yes|yeah|yep|yup|sure|ok|okay|please|of course|go ahead|do it|why not|absolutely|definitely|correct|right|haan|ha|ji|theek hai)( (yes|please|sure|do it|go ahead|open it|that|sounds good|thanks|thank you|of course|i do|i would|sofia|ji))* $/;
const NO = /^ (no|nope|nah|not (now|yet|really)|nothing|never mind|that is (all|it)|nahi|nahin)( (no|not now|thanks|thank you|that is (all|it)|nothing( else)?|i am (good|fine)|sofia))* $/;
const LEAD = /^ ((stop|wait|sorry|excuse me|hey|hello|hi|ok|okay|sofia|sophia|um|uh|hmm|no|well|so|actually|but|and|then|listen|hold on|one second|please|yes|yeah|right|not what i asked|that is not what i (asked|meant|said)|it is not what i (asked|meant)|i did not ask that) )+/;
// Short sounds of agreement: she goes on speaking.
export const NODS = /^ ((mm+|hm+|mhm+|uh huh|uhuh|aha|ah|oh|yeah|yes|yep|ok|okay|right|i see|sure|cool|nice|great|good|wow|got it|haan|accha|achha|theek hai|ji) )+$/;
const OFFERS = {                                       // after these lines a plain "yes" has a meaning: [line, page]
  what: ['how'], how: ['select', 'select'], nancy: ['call', 'call'], when: ['call', 'call'], custom: ['time'],
  teachers: ['else'], board: ['else'], price: ['else'], time: ['else'], contact: ['else'], who: ['subjects'], thanks: ['else'], home: ['help'], hi: ['else'], hear: ['else'], fine: ['else'], else: ['else'],
};
const EXPECT = { subjects: 'subject' };                // after this line the next words are the name of a subject
const TOPIC = { me: 'real', subject_ok: 'subjects', again: 'other', unknown: 'other', contact: 'other', call: 'nancy' };
const TOPICS = ['hear', 'what', 'price', 'how', 'board', 'questions', 'custom', 'vision', 'real', 'teachers', 'nancy', 'select', 'who', 'subjects', 'language', 'when', 'joke', 'privacy', 'time', 'other'];   // each has a line f_...

// reply(text) gives her plan: { play: [lines], open: page, resume, listen, end, skipFirst }
export function createMind() {
  let offer = null, expect = '', cut = null; const asked = [];
  const plan = (...play) => ({ play, open: null }), note = (id) => { const t = TOPIC[id] || id; if (TOPICS.includes(t)) asked.push(t); };
  return {
    interrupted(at) { cut = at; },                     // where she was when the visitor spoke
    spoke(id) { offer = OFFERS[id] || null; expect = EXPECT[id] || ''; },   // the line was heard to its end
    reply(text) {
      const s = clean(text); let r = think(text); const was = offer, hope = expect, broken = cut; offer = null; expect = '';
      if (r.say === 'wait') { offer = was; expect = hope; return plan('wait'); }
      if (r.say === 'stop') return { play: [], listen: true };
      if (r.say === 'goon') { if (broken) { cut = null; return { play: ['goon'], resume: broken }; } if (!was) return plan('else'); }
      // "Stop. How much does it cost?" and "No, that is not what I asked. Open the first page.": the rest counts
      const rest = s.replace(LEAD, ' '); if (rest !== s && rest.trim().split(' ').length > 1) { const q = think(rest); if (!['unknown', 'again', 'hello'].includes(q.say)) r = q; }
      cut = null;
      if (was && (YES.test(s) || r.say === 'goon')) { const [say, open] = was; note(say); return { play: [say], open: open || null }; }
      if (NO.test(s)) return was && this.last === 'thanks' ? { play: ['bye'], end: true } : plan('else');
      if (YES.test(s)) return plan('else');
      if (hope === 'subject' && ['unknown', 'subjects', 'language'].includes(r.say)) return plan('subject_ok');
      if (r.say === 'first') { if (!asked.length) return plan('f_none'); const later = /\b(last|previous|before|just now)\b/.test(s); return { play: ['f_' + (later ? asked.at(-1) : asked[0])], open: null, skipFirst: later }; }
      if (r.say === 'hello') return plan(asked.length ? 'fine' : 'hi');
      if (r.say === 'unknown' && this.last === 'unknown') r = { say: 'again', open: null };
      note(r.say); if (r.say === 'bye') return { play: ['bye'], end: true };
      return { play: [r.say], open: r.open };
    },
    last: '',
  };
}
