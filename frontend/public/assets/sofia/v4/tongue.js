// Hindi, English, and both in one sentence, Hebrew and Spanish: what the browser's recognition writes, made readable for her, and which language it should listen in.
// The recognition of a browser knows one language at a time. "en-IN" writes Hindi words in Latin letters, as well as it can; "hi-IN" writes everything in Devanagari, also the English words.
// So she begins as ever, changes to Hindi when the words show it, and back when they no longer do. Changing takes a moment, so it happens only while the person is silent.

import { L, rule } from './language.js';
const CODE = { hi: 'hi-IN', he: 'he-IL', es: 'es-ES' };

// The same table and letters as latin() in backend/uav_backend/language.py: whoever changes one changes both.
const WRITTEN = new Map(`प्राइस=price प्राइज=price प्राइस्=price रेट=rate कॉस्ट=cost डिलीवरी=delivery डिलिवरी=delivery स्टॉक=stock ऑर्डर=order आर्डर=order प्रोजेक्ट=project प्रॉजेक्ट=project डेडलाइन=deadline डेड्लाइन=deadline
वर्कलोड=workload टीम=team बॉस=boss मैनेजर=manager रिपोर्ट=report प्रेजेंटेशन=presentation प्रेज़ेंटेशन=presentation मीटिंग=meeting क्लाइंट=client कस्टमर=customer कंपनी=company कम्पनी=company प्रोडक्ट=product प्रॉडक्ट=product प्रोडक्ट्स=products
सिरिंज=syringe सीरिंज=syringe कैनुला=cannula कैथेटर=catheter ग्लव्स=gloves नीडल=needle साइज़=size साइज=size शेल्फ=shelf लाइफ=life बॉक्स=box पैक=pack पीस=piece सैंपल=sample सैम्पल=sample फोन=phone नंबर=number नम्बर=number ईमेल=email वेबसाइट=website ऑफिस=office
सर्टिफिकेट=certificate एक्सपोर्ट=export इंपोर्ट=import डॉक्टर=doctor नर्स=nurse पेशेंट=patient हॉस्पिटल=hospital जॉब=job एग्जाम=exam एग्ज़ाम=exam कोर्स=course स्कूल=school टीचर=teacher क्लास=class टेस्ट=test स्टार्ट=start फिनिश=finish कंप्लीट=complete कम्पलीट=complete
प्रॉब्लम=problem प्रोब्लम=problem इशू=issue हेल्प=help प्लान=plan टाइम=time मिनट=minute डे=day वीक=week मंडे=monday फ्राइडे=friday सॉफ्टवेयर=software ऐप=app कोड=code डेमो=demo ट्रायल=trial हिंदी=hindi हिन्दी=hindi इंग्लिश=english अंग्रेजी=english अंग्रेज़ी=english
ओके=okay प्लीज=please प्लीज़=please थैंक=thank यू=you थैंक्यू=thank_you सॉरी=sorry हेलो=hello हैलो=hello हाय=hi बाय=bye सर=sir मैडम=madam यस=yes नो=no स्टॉप=stop वेट=wait रोबोट=robot एआई=ai रियल=real
है=hai हैं=hain हूँ=hoon हूं=hoon हो=ho था=tha थी=thi थे=thhe क्या=kya क्यों=kyun कैसे=kaise कैसा=kaisa कैसी=kaisi कौन=kaun कौनसा=kaunsa कौनसे=kaunse कहाँ=kahan कहां=kahan कब=kab कितना=kitna कितने=kitne कितनी=kitni नहीं=nahi नही=nahi न=na ना=na मत=mat
मैं=main मैंने=maine मुझे=mujhe मुझको=mujhe मेरा=mera मेरी=meri मेरे=mere हम=hum हमें=humein हमारा=hamara हमारी=hamari हमारे=hamare आप=aap आपका=aapka आपकी=aapki आपके=aapke आपको=aapko तुम=tum तुम्हारा=tumhara यह=yeh ये=yeh वह=woh वो=woh इसका=iska इसकी=iski इसके=iske उसका=uska
इस=iss उस=uss का=ka की=ki के=ke को=ko से=se में=mein पर=par तक=tak और=aur या=ya भी=bhi तो=toh ही=hi लेकिन=lekin मगर=magar क्योंकि=kyunki कि=ki अगर=agar अब=ab अभी=abhi आज=aaj कल=kal फिर=phir पहले=pehle बाद=baad बहुत=bahut थोड़ा=thoda ज़्यादा=zyada ज्यादा=zyada कम=kam
अच्छा=accha अच्छी=acchi ठीक=theek सही=sahi गलत=galat ग़लत=galat हाँ=haan हां=haan जी=ji बस=bas कुछ=kuch कोई=koi सब=sab एक=ek दो=do तीन=teen चार=char पाँच=paanch पांच=paanch बताओ=batao बताइए=bataiye बताइये=bataiye बोलिए=boliye बोलिये=boliye बोलो=bolo सुनो=suno सुनिए=suniye
रुको=ruko रुकिए=rukiye करना=karna करो=karo कर=kar करूँ=karun करूं=karun करता=karta करती=karti करते=karte किया=kiya सकता=sakta सकती=sakti सकते=sakte पाऊँगा=paunga पाऊंगा=paunga पाऊँगी=paungi पाऊंगी=paungi रहा=raha रही=rahi रहे=rahe गया=gaya गई=gayi गयी=gayi गए=gaye
हुआ=hua हुई=hui होगा=hoga होगी=hogi लगता=lagta लगेगा=lagega चाहिए=chahiye चाहिये=chahiye शुरू=shuru शुरुआत=shuruaat खत्म=khatam ख़त्म=khatam पूरा=poora पूरी=poori काम=kaam समय=samay वजह=wajah मतलब=matlab शुक्रिया=shukriya धन्यवाद=dhanyavaad नमस्ते=namaste दोस्त=dost
अकेला=akela अकेली=akeli परेशान=pareshan डर=dar मुश्किल=mushkil आसान=aasan समझ=samajh पता=pata बात=baat सिर्फ=sirf सुनना=sunna सलाह=salah मदद=madad बारे=baare हाल=haal दाम=daam कीमत=keemat पैसे=paise पैसा=paisa इस्तेमाल=istemal दवा=dawa दवाई=dawai बुखार=bukhar दर्द=dard`.split(/\s+/).map((x) => x.split('=')));
// Names and words of this site.
for (const x of 'क्लासरूम=classroom क्लासरुम=classroom नैन्सी=nancy नैंसी=nancy नेन्सी=nancy नैनसी=nancy सोफिया=sofia सोफ़िया=sofia जार्विस=jarvis अवतार=avatar कॉल=call वीडियो=video विडियो=video पेज=page ओपन=open फ्री=free स्टूडेंट=student स्टूडेंट्स=students टीचर्स=teachers लेसन=lesson बोर्ड=board कैमरा=camera'.split(' ')) WRITTEN.set(...x.split('='));
const pairs = (a, b) => new Map([...a].map((c, i) => [c, b.split(' ')[i]]));
const VOWELS = pairs('अआइईउऊऋएऐओऔऑऍ', 'a aa i ee u oo ri e ai o au o e'), SIGNS = pairs('ािीुूृेैोौॉॅ', 'aa i ee u oo ri e ai o au o e');
const CONSONANTS = pairs('कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळ', 'k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h l'), DOT = { k: 'q', kh: 'kh', g: 'g', j: 'z', d: 'r', dh: 'rh', ph: 'f' };

function letters(word) {
  const s = [];                                        // [consonant, vowel]; "*": the short "a" that nobody writes
  for (const ch of word) {
    const last = s.at(-1);
    if (CONSONANTS.has(ch)) s.push([CONSONANTS.get(ch), '*']);
    else if (VOWELS.has(ch)) s.push(['', VOWELS.get(ch)]);
    else if (SIGNS.has(ch) && last) last[1] = SIGNS.get(ch);
    else if (ch === '\u094d' && last) last[1] = '';
    else if (ch === '\u093c' && last) last[0] = DOT[last[0]] ?? last[0];
    else if ((ch === '\u0902' || ch === '\u0901') && last) last[1] = (last[1] === '*' ? 'a' : last[1]) + 'n';
    else if (ch >= '\u0966' && ch <= '\u096f') s.push([String(ch.charCodeAt(0) - 0x966), '']);
  }
  const end = s.at(-1); if (s.length > 1 && end) end[1] = { aa: 'a', ee: 'i', oo: 'u' }[end[1]] ?? end[1];       // "lagti", not "lagtee"
  const spoken = (v) => v !== '' && v !== '*';
  s.forEach((x, n) => {
    if (x[1] !== '*') return;
    const between = n > 0 && n < s.length - 1 && spoken(s[n - 1][1]) && spoken(s[n + 1][1]);
    x[1] = (n === s.length - 1 && n > 0) || between ? '' : 'a';
  });
  return s.map(([a, b]) => a + b).join('');
}
/** The line in Latin letters. Without Devanagari it comes back as it is. */
export function latin(text) {
  if (!/[\u0900-\u097f]/.test(text)) return text;
  return text.replace(/[\u0964\u0965]/g, '.').replace(/[\u0900-\u0963\u0966-\u097f\u200c\u200d]+/g, (w) => WRITTEN.get(w) ?? WRITTEN.get(w.normalize('NFC')) ?? letters(w));
}

// Hindi and nothing else, as it is written in Latin letters. Words that are English too ("main", "to", "is", "do") are not here.
const SURE = new Set(`hai hain hoon tha thi kya kyun kyon kaise kaisa kaisi kaun kaunsa kahan kab kitna kitne kitni nahi nahin mujhe mera meri mere aap aapka aapki aapke tum hamara hamari hamare humein apna apni yeh woh iska iski uska ka ki ke ko mein lekin magar aur phir abhi aaj
bahut thoda zyada accha acha achha theek sahi galat haan chahiye sakta sakti sakte karna karo kar raha rahi rahe gaya gayi hua hui hoga hogi batao bataiye bolo boliye suno suniye samajh pata kuch koi kaam pehle baad wala wali liye saath matlab shukriya dhanyavaad namaste ruko rukiye bhi toh lagega milega paisa paise daam keemat kyunki agar baat madad zaroor bilkul bachche bachchon padhna padhai`.split(/\s+/));
const set = (s) => new Set(s.split(' ')), SPANISH = set(L.spanish), SPANISH_TOO = set(L.spanish_too), BESIDE = set(L.beside), POLITE = set(L.polite), BOTH = set(L.both), ENGLISH = set(L.english), YIDDISH = set(L.yiddish), HEBREW = /[\u05d0-\u05ea]/;
/** Without the accents of Spanish and the points of Hebrew: "qué" and "que" are one word. Hindi comes in Latin letters. */
export function fold(text) {
  const t = latin(text).replace(/(?<=[\u05d0-\u05ea])["\u05f4](?=[\u05d0-\u05ea])/g, '').replace(/\u05f3/g, "'");
  return t.normalize('NFKD').replace(/[\u0300-\u036f\u0591-\u05c7]/g, '');
}
const wordsOf = (text) => fold(text).toLowerCase().replace(/[’']/g, '').match(/[\p{L}\p{N}]+/gu) ?? [];
// As _spanish() and _hebrew() in language.py. With "?": too little to be sure.
function spanish(w, marks) {
  const sure = w.filter((x) => SPANISH.has(x)).length; if (w.some((x) => BESIDE.has(x)) || (!sure && !(marks && w.some((x) => SPANISH_TOO.has(x))) && w.join() !== 'si')) return '';
  const count = sure + w.filter((x) => SPANISH_TOO.has(x)).length, others = w.filter((x) => !SPANISH.has(x) && !SPANISH_TOO.has(x) && !BOTH.has(x));
  if (others.filter((x) => ENGLISH.has(x)).length > sure || others.filter((x) => SURE.has(x)).length >= count) return '';
  return (count >= 2 || (marks && sure)) && count >= .3 * w.length && !w.every((x) => POLITE.has(x)) ? 'es' : 'es?';
}
function hebrew(w) {
  const own = w.filter((x) => HEBREW.test(x)); if (!own.length || own.filter((x) => YIDDISH.has(x)).length >= 2 || w.filter((x) => ENGLISH.has(x)).length > own.length) return '';
  return !own.every((x) => POLITE.has(x)) && (own.length >= 2 || own[0].length > 5) ? 'he' : 'he?';
}
/** One of en, hi, he, es; "he?" and "es?": it looks like it; "": too little to say. */
export function kind(text) {
  const w = wordsOf(text); if (HEBREW.test(text)) return hebrew(w); const es = /[\u0900-\u097f]/.test(text) ? '' : spanish(w, /[¿¡ñ]/.test(text)); if (es) return es;
  const sure = w.filter((x) => SURE.has(x)).length; return sure >= 2 || (sure === 1 && w.length <= 2) ? 'hi' : sure || w.some((x) => BESIDE.has(x)) ? '' : w.length >= 3 ? 'en' : '';
}
const rules = (list) => list.map(rule), WISHES = rules(L.wish), [LOST, NO_WISH] = rules([L.lost, L.no_wish]);
/** Which language he asks for in words: "habla en español", "in Hindi please". "": none. As wish() in language.py. */
export function wish(text) {
  const t = fold(text).replace(/thank_you/g, 'thank you'), no = LOST.exec(t); if (no) { const here = kind(text).slice(0, 2); return here && here !== L.named[(no[1] ?? no[2]).toLowerCase()] ? here : ''; }
  for (const x of WISHES) { const m = x.exec(t); if (m && !NO_WISH.test(t.slice(0, m.index + m[0].length))) return L.named[m.slice(1).find(Boolean).toLowerCase()]; }
  return '';
}
// Somebody is in danger: her line with the help comes at once, in every language (protect() of live.js knows the English ones). The rules of danger() in language.py, and English ones that protect() does not have.
const DANGER = rules(L.danger), DANGER_TOO = rules(L.danger_too), IN_ENGLISH = [
  /\b(?:call|need|get|send) (?:me |us |him |her )?(?:an |the )?ambulance\b|\b(?:he|she|it|somebody|i|child|son|daughter|baby) (?:cannot|canot|can not) breathe\b|\b(?:took|drank|swallowed|ate|drunk|taken) (?:\w+ ){0,2}(?:poison|bleach|detergent|acid|petrol|pesticide|too many pills)\b/i];
/** The browser builds a rule when it is used for the first time, for Latin letters and for others. All at once that is a tenth of a second and more in which her picture stands still: so one after the other, while she greets. */
export async function warm() { for (const r of [...DANGER, ...DANGER_TOO, ...WISHES, LOST, NO_WISH]) for (const t of ['i want to', '\u05d0\u05e0\u05d9 \u05dc\u05d0']) { r.test(t); await new Promise((go) => setTimeout(go, 4)); } }
export function danger(text) {
  let t = (latin(text).toLowerCase().match(/[a-z]+/g) ?? []).join(' '); const said = t; t = t.replace(/\bmaar/g, 'm#r');             // "maarna" is to hit, "marna" to die
  t = t.replace(/aa/g, 'a').replace(/ee/g, 'i').replace(/oo/g, 'u').replace(/ii/g, 'i').replace(/uu/g, 'u').replace(/nn/g, 'n').replace(/\b(?:nhi|nahin|nai)\b/g, 'nahi').replace(/m#r/g, 'maar');
  const f = fold(text).toLowerCase().replace(/-/g, ' '); return DANGER.some((x) => x.test(t)) || IN_ENGLISH.some((x) => x.test(said)) || DANGER_TOO.some((x) => x.test(f));
}

/** In which language she answers (`now`), and in which one the recognition should listen (`lang`), line after line. */
export class Tongue {
  constructor(home) { this.home = home; this.lang = home; this.now = 'en'; this.plain = this.lean = 0; this.asked = ''; }
  /** He chose it, with the button or in words: it stays until he chooses another. */
  choose(to) { this.asked = to; return this.turn(to); }
  turn(to) { this.now = to; this.plain = this.lean = 0; this.lang = CODE[to] ?? this.home; return this.lang; }
  hear(text) {
    const to = wish(text), k = kind(text), its = k.slice(0, 2); if (to) return this.choose(to);
    if (this.asked || !k) return this.lang;
    // She answers in the language of a clear sentence at once. The recognition for Hindi writes English too, so it stays for one English sentence in between: the next one is mostly Hindi again.
    if (k === 'en' && this.lang === CODE.hi && this.home !== CODE.hi) { this.now = 'en'; this.lean = 0; return ++this.plain >= 2 ? this.turn('en') : this.lang; }
    if (its === this.now) { this.plain = this.lean = 0; return this.lang; }
    if (k === 'en') return this.turn('en');                // and a short word of another language ("gracias") has to come twice
    return k.endsWith('?') && !this.lean++ ? this.lang : this.turn(its);
  }
}
