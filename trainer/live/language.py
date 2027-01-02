"""Which language a person speaks, by his words alone. Four are spoken here: English, Hindi (in Devanagari, or mixed with English in Latin letters as people write it: "price kya hai"), Hebrew and Spanish.

Plain text in, a decision out. Nothing here knows of a call, a company or a model, and nothing is imported from this package: Sofia and the teacher use the same file
(the teacher holds a copy, and a test holds the copies equal).

  words(text)           the words in small Latin letters, whatever letters they came in
  plain(text)           the same as one line, short forms written out and the many spellings of a Hindi word made one; the rules of manner.py read this
  kind(text)            "en", "hi", "he" or "es" when the line is clear, "en?", "hi?", "he?" or "es?" when it is only a word or two, "" when it says nothing about the language (or is in a fifth one)
  wish(text)            ("hi", what is left of the line) for "Hindi mein boliye, price kya hai"; the same for "habla en español" and "בעברית בבקשה"
  lost(text)            he says that he does not understand the language, and not which one he wants: ask him
  Tongue().hear(text)   the memory of a talk: no jumping for one word, a clear wish counts at once
  meaning(text)         a line in Hindi, Hebrew or Spanish in plain English words, only to understand it; never spoken, never shown

The answer to a mixed line is mixed too, in Latin letters ("hi"). Who reads it aloud puts the Hindi words into Devanagari himself.
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

LANGUAGES = ("en", "hi", "he", "es")  # what can be talked in. The others take the list from here
NAMES = {"en": "English", "hi": "Hindi", "he": "Hebrew", "es": "Spanish"}
RIGHT_TO_LEFT = ("he",)

# ---------- a fact in two languages
_NUMBER = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())} | {
    "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "single": 1, "both": 2,
    "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "quince": 15, "veinte": 20, "treinta": 30, "cuarenta": 40, "cincuenta": 50, "cien": 100,
    "שתי": 2, "שני": 2, "שתיים": 2, "שניים": 2, "שנתיים": 2, "חודשיים": 2, "יומיים": 2, "שבועיים": 2, "שלוש": 3, "שלושה": 3, "ארבע": 4, "ארבעה": 4, "חמש": 5, "חמישה": 5, "שש": 6, "שישה": 6, "שבע": 7, "שבעה": 7, "שמונה": 8, "תשע": 9, "תשעה": 9, "עשר": 10, "עשרה": 10, "עשרים": 20, "שלושים": 30, "ארבעים": 40, "חמישים": 50, "מאה": 100,
    "ek": 1, "do": 2, "dono": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "chhe": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "gyarah": 11, "barah": 12, "pandrah": 15, "bees": 20, "tees": 30, "chalis": 40, "pachaas": 50, "sau": 100}
_UNIT = {"year": "saal|varsh|baras", "month": "mahine|mahina", "week": "hafte|hafta", "day": "din", "hour": "ghante|ghanta", "minute": "", "second": "", "percent": "pratishat", "%": "percent", "ml": "millilitre|milliliter", "mm": "millimetre|millimeter", "cm": "centimetre|centimeter",
         "gauge": "", "french": "", "micron": "", "unit": "", "piece": "", "kg": "kilo", "gram": "", "litre": "liter", "degree": "", "celsius": "", "bar": "", "psi": "", "use": "baar|istemal"}
_UNIT_TOO = {"year": "año|שנ", "month": "mes|חודש", "week": "semana|שבוע", "day": "día|ימים|יום|יומי", "hour": "hora|שע", "minute": "minuto|דק", "second": "segundo|שני", "percent": "por ciento|%|אחוז", "%": "por ciento|אחוז", "ml": "mililitro|מיליליטר|מ\"ל|מל", "mm": "milímetro|מילימטר|מ\"מ|ממ", "cm": "centímetro|סנטימטר|ס\"מ|סמ",
             "gauge": "calibre|גייג", "french": "פרנץ", "micron": "micra|מיקרון", "unit": "unidad|יחיד", "piece": "pieza|unidad|יחיד|חתיכ", "kg": "quilo|ק\"ג|קג|קילו", "gram": "גרם", "litre": "litro|ליטר", "degree": "grado|מעלות", "celsius": "צלזיוס", "bar": "בר", "psi": "", "use": "uso|usa|usar|vez|veces|שימוש|פעמ"}
_NOT = re.compile(r"\b(?:not|no|never|without|cannot|nahi|nahin|na|mat|bina|kabhi nahi|non|[a-z]+n't|nunca|sin|ni|ningún|ninguna?|לא|אין|בלי|ללא|אינו|אינה|אינם|אל|אף)\b|(?<=[a-z])-free\b", re.I)  # "latex-free" is "without latex"
# A short form or a title for which the other language has a word of its own
_SAID_SO = {"iv": r"\biv\b|intravenos|עירוי|וריד", "managing": r"managing|director general|gerente|מנכ|מנהל", "director": r"director|מנכ|מנהל"}


def same_facts(fact: str, wording: str) -> bool:
    """May this wording in another language stand for the approved one? It has to hold every number, name and unit of the fact, a "not" where the fact has one, and no number and no name of its own."""
    def numbers(s: str, hindi: bool) -> list[str]:
        out = re.findall(r"\d+(?:[.,]\d+)*", s)
        spoken = [w if w in _NUMBER else w[1:] for w in re.findall(r"[a-z\u05d0-\u05ea]+", s.lower()) if (w in _NUMBER or w[:1] in "הובלמכש" and w[1:] in _NUMBER) and not (w in ("do", "once") and not hindi)]
        spoken = [w for w in spoken if _NUMBER[w] > 1]
        return sorted([x.rstrip(".,") for x in out] + [str(_NUMBER[w]) for w in spoken])

    def names(s: str) -> set[str]:
        inner = re.sub(r"(?:^|(?<=[.!?:] ))[A-Z][a-z]+\b", lambda m: m[0].lower(), re.sub(r"(?<!\S)(?:[\u05d0-\u05ea]{1,3}|[a-z]+)-(?=[A-Z])", "", s))  # "ל-SPM", "human-AI"
        return {w.strip(".,;:!?()'\"").lower() for w in re.findall(r"\S*[A-Z]\S*|\S*\d[A-Za-z-]\S*|\S+@\S+|www\.\S+", inner)} - {"i", "i'm", ""}

    def units(s: str) -> set[str]:
        return {u for u in _UNIT if re.search(rf"(?:\b|(?<=\d)){re.escape(u)}(?:s|\b|$)", s, re.I)}

    if numbers(fact, False) != numbers(wording, True) or bool(_NOT.search(fact)) != bool(_NOT.search(wording)):
        return False
    low = wording.lower()
    if any(not re.search(_SAID_SO[n], fold(low)) if n in _SAID_SO else n not in low for n in names(fact)) or any(n not in fact.lower() for n in names(wording)):
        return False
    return all(re.search(rf"(?:\b[הובלמכש]?|(?<=\d))(?:{'|'.join(filter(None, (re.escape(u), _UNIT[u], _UNIT_TOO[u])))})", low) for u in units(fact))


# ---------- letters
_DEVA = re.compile(r"[\u0900-\u097f]")
_DEVA_WORD = re.compile(r"[\u0900-\u0963\u0966-\u097f\u200c\u200d]+")
# English words, and the small Hindi ones, as the ear writes them in Devanagari. What is not here is written letter by letter.
_AS_WRITTEN = dict(x.split("=") for x in """प्राइस=price प्राइज=price प्राइस्=price रेट=rate कॉस्ट=cost डिलीवरी=delivery डिलिवरी=delivery स्टॉक=stock ऑर्डर=order आर्डर=order प्रोजेक्ट=project प्रॉजेक्ट=project डेडलाइन=deadline डेड्लाइन=deadline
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
अकेला=akela अकेली=akeli परेशान=pareshan डर=dar मुश्किल=mushkil आसान=aasan समझ=samajh पता=pata बात=baat सिर्फ=sirf सुनना=sunna सलाह=salah मदद=madad बारे=baare हाल=haal दाम=daam कीमत=keemat पैसे=paise पैसा=paisa इस्तेमाल=istemal दवा=dawa दवाई=dawai बुखार=bukhar दर्द=dard""".split())
_AS_WRITTEN["थैंक्यू"] = "thank you"
_AS_WRITTEN.update({"चाय": "chai", "कॉफी": "coffee", "कॉफ़ी": "coffee", "स्टॉपकॉक": "stopcock", "सिरिंज": "syringe", "सीरिंज": "syringe", "मौसम": "mausam"})
_VOWELS = dict(zip("अआइईउऊऋएऐओऔऑऍ", "a aa i ee u oo ri e ai o au o e".split()))
_SIGNS = dict(zip("ािीुूृेैोौॉॅ", "aa i ee u oo ri e ai o au o e".split()))
_CONSONANTS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळ", "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h l".split()))
_NUKTA = {"k": "q", "kh": "kh", "g": "g", "j": "z", "d": "r", "dh": "rh", "ph": "f"}


def _letters(word: str) -> str:
    """One word of Devanagari in Latin letters. The short "a" that is written and not said is left out at the end and between two sounds."""
    sounds: list[list[str]] = []  # [consonant, vowel], the vowel "*" when it is only the one that nobody wrote
    for ch in word:
        if ch in _CONSONANTS:
            sounds.append([_CONSONANTS[ch], "*"])
        elif ch in _VOWELS:
            sounds.append(["", _VOWELS[ch]])
        elif ch in _SIGNS and sounds:
            sounds[-1][1] = _SIGNS[ch]
        elif ch == "्" and sounds:
            sounds[-1][1] = ""
        elif ch == "़" and sounds:
            sounds[-1][0] = _NUKTA.get(sounds[-1][0], sounds[-1][0])
        elif ch in "ंँ" and sounds:
            sounds[-1][1] = ("a" if sounds[-1][1] == "*" else sounds[-1][1]) + "n"
        elif "०" <= ch <= "९":
            sounds.append([str(ord(ch) - ord("०")), ""])
    if len(sounds) > 1 and sounds[-1][1] in ("aa", "ee", "oo"):
        sounds[-1][1] = {"aa": "a", "ee": "i", "oo": "u"}[sounds[-1][1]]  # "lagti", not "lagtee"
    for n, (_, vowel) in enumerate(sounds):
        if vowel == "*":
            last = n == len(sounds) - 1
            between = 0 < n < len(sounds) - 1 and sounds[n - 1][1] not in ("", "*") and sounds[n + 1][1] not in ("", "*")
            sounds[n][1] = "" if last and n or between else "a"
    return "".join(a + b for a, b in sounds)


def latin(text: str) -> str:
    """The line in Latin letters. A line without Devanagari comes back as it is."""
    if not _DEVA.search(text):
        return text
    return _DEVA_WORD.sub(lambda m: _AS_WRITTEN.get(m[0]) or _letters(m[0]), text.replace("।", ".").replace("॥", "."))


# ---------- words
# The many ways to write one Hindi word in Latin letters. The first one is the one that everything else here uses.
_SPELLED = {w: first for first, *more in (x.split() for x in """nahi nahin nai nhi nahee|kya kyaa kia|kyun kyon kyu kyoon kiyu|hai hei|hain hein|hoon hun hoo hu|mein mei|mujhe muje mujhko mujhey|mera meraa|yeh ye yah|woh wo voh vo|toh tho|aur or_ orr|bahut bohot bohut boht bahot bhot|accha acha achha achchha acchaa
|acchi achi achhi|acche ache_ achhe|theek thik teek thek|haan han haa haanji|shukriya shukria sukriya|dhanyavaad dhanyawad dhanyavad dhanyawaad|namaste namaskar namasthe|chahiye chahie chaiye chahiyeh|bataiye bataye bataiyye bataaiye|batao bato batayo|boliye bolie|ruko rukho|rukiye rukie rukiyega
|karun karoon karu karoo|karna krna|karo kro|kar kr|karunga karoonga|karungi karoongi|paunga paoonga paaunga payunga|paungi paoongi paaungi payungi|poora pura puraa|poori puri|khatam khatm khattam|shuru shuroo suru|shuruaat shuruat|mushkil muskil|aasan asaan aasaan asan|zyada jyada ziada jada_
|thoda thora|pehle pahle pehley|phir fir_ phirse|kahan kahaan kaha_|kaun kon koun|kaunsa konsa kaunsaa|kaunse konse|kaunsi konsi|kitna kitnaa|daam dam_|keemat kimat qeemat|dawai davai|pareshan pareshaan paresaan|akela akelaa|samajh samaj samjh|galat ghalat|sahi sahee|matlab mtlb|madad madat|salah salaah
|kyunki kyonki kyuki|lekin lekhin|abhi abi|aaj aj|hamara humara|hamari humari|hamare humare|humein hame hamein hume|aapka apka|aapki apki|aapke apke|aapko apko|aap aapp|iss is_|uss us_|istemal istemaal|khareedna kharidna|khareedun kharidun|zaroorat jarurat zarurat|waqt vakt wakt|samay samey|dost dosth
|maine mene_ mainey|gaya gya|gayi gai gyi|raha rha|rahi rhi|rahe rhe|sakta skta|sakti skti|sakte skte|hua huwa|hui huyi|kuch kuchh kuc|paise paisey|baare bare_|wajah vajah wajeh|chhod chod_ chhor|naukri nokri|paunga paunga""".replace("\n", "").split("|")) for w in more if not w.endswith("_")}
_SHORT = [(re.compile(a, re.I), b) for a, b in ((r"\bcan ?'?t\b|\bcannot\b", "can not"), (r"\bwon'?t\b", "will not"), (r"\bain'?t\b", "is not"), (r"\b(do|does|did|is|are|was|were|have|has|had|could|would|should|must|need)n'?t\b", r"\1 not"),
                                         (r"\bi'?m\b", "i am"), (r"\b(you|we|they)'re\b", r"\1 are"), (r"\b(it|that|there|he|she|what|who|where|how|when|this|here|everything|nothing|something|everybody|nobody)'s\b", r"\1 is"), (r"\blet'?s\b", "let us"),
                                         (r"\b(i|you|we|they)'ve\b", r"\1 have"), (r"\b(i|you|we|they|he|she|it|that)'ll\b", r"\1 will"), (r"\b(i|you|we|they|he|she)'d\b", r"\1 would"), (r"\bgonna\b", "going to"), (r"\bwanna\b", "want to"), (r"\bgotta\b", "have to"), (r"\bdunno\b", "do not know"))]
_HEB = "\u05d0-\u05ea"
_HEBREW = re.compile(f"[{_HEB}]")
_WORD = re.compile(rf"[a-z0-9{_HEB}]+(?:[.:][0-9]+)?")


def fold(text: str) -> str:
    """Without the accents of Spanish and the vowel points of Hebrew, which the ear writes sometimes and sometimes not: "más" and "mas" are one word. Hindi stays."""
    if text.isascii() or _DEVA.search(text):
        return text
    text = re.sub(r'(?<=[\u05d0-\u05ea])["\u05f4](?=[\u05d0-\u05ea])', "", text.replace("\u05f3", "'"))  # the mark inside a short form: one word
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not ("\u0300" <= c <= "\u036f" or "\u0591" <= c <= "\u05c7"))


def tidy(text: str) -> str:
    """The same as `plain`, but names keep their capital letters and the marks at the end of a sentence stay."""
    t = fold(latin(text)).replace("’", "'").replace("‘", "'")
    for short, long in _SHORT:
        t = short.sub(long, t)
    t = re.sub(r"[A-Za-z]+", lambda m: _SPELLED.get(m[0].lower(), m[0]), t)
    return " ".join(re.sub(rf"[^A-Za-z0-9{_HEB}.,;:!?&+%'-]+", " ", t).split())


def words(text: str) -> list[str]:
    """The words of a line, for comparing two of them: small Latin letters, one spelling for each Hindi word; Hebrew in its own letters, Spanish without accents."""
    return _WORD.findall(tidy(text).lower().replace("'", ""))


def plain(text: str) -> str:
    return " ".join(words(text))


# ---------- which language
# Hindi and nothing else. Without the words that are English too: "main", "to", "is", "us", "do", "log", "par", "hum" count only beside a sure one.
_SURE = frozenset("""hai hain hoon tha thi thhe kya kyun kaise kaisa kaisi kaun kaunsa kaunse kaunsi kahan kab kitna kitne kitni nahi mujhe mera meri mere maine aap aapka aapki aapke aapko aapne tum tumhara tumhari tumhe hamara hamari hamare humein humne apna apni apne yeh woh iska iski iske isko
isme ismein isse uska uski uske usko usme ka ki ke ko mein lekin magar aur phir abhi aaj bahut thoda thodi zyada accha acchi acche theek sahi galat haan chahiye sakta sakti sakte karna karni karne karo karun karta karti karte karke karein kiya kijiye karunga karungi raha rahi rahe gaya gayi gaye hua hui hue
hoga hogi honge hota hoti hote paunga paungi paya payi batao bataiye bata boliye bolo bolna bolte suno suniye sunna sunte samajh samjha samjhi samjhao pata kuch koi sabse kaam waqt samay pehle baad wala wali wale liye saath sath matlab shukriya dhanyavaad namaste ruko rukiye bhi toh yaar bhai dost akela akeli pareshan
lag lagta lagti lagte laga lagi lagega khatam poora poori shuru shuruaat mushkil aasan dikkat pareshani paise paisa daam keemat milega milegi milta milti kyunki wajah agar tak waise itna itni utna jaldi dheere chhod chhodo naukri dawai dawa bukhar dard dimag ghar mat rahega rahegi karenge jayega jayegi aayega aayegi
diya liya dena lena jaana aana chal chalo chalega chahta chahti chahte pasand zaroorat madad salah baat baatein sirf bilkul zaroor shayad kyonki kaafi dusra dusri doosra doosri kis kisi kise kisne unka unki unke unhe unhone usne isne tab khud zindagi log_ angrezi alvida milte bekaar bewakoof pagal hindi_ istemal
milenge milungi milunga bechte banate khareedna rakhna rakhte saal mahine ghante subah shaam raat kal_ parso bachcha baccha bacche beta beti maa papa_ behen biwi pati khush khushi dukhi udaas thak thaka thaki gussa mehnat tayyar taiyar himmat bharosa yaad bhool jaldi
mujh tujh lun loon dun doon jaun jaaun rahun yahin wahin yahan wahan waise sako sakun rehna rehta rehti rahte insaan bimaar bimar purana naya nayi naye bada badi chhota chhoti ghabra dar darr galti samaan saman maal toota tooti banaya banayi likha likhi bheja bheji padha padhi atak chhoot hafte dikhao dikhaiye chunun""".split())
# The endings of Hindi verbs: "hansenge", "bhejunga", "samjhaiye"; and the English words that end so
_VERB = re.compile(r"\w{2,}(?:unga|ungi|oonga|oongi|enge|engi|iye|iyega|oge|ogi)$")
_NO_VERB = frozenset("challenge revenge avenge scavenge lozenge doge bogie yogi sponge lunge plunge logi".split())
_MAYBE = frozenset("main me to is us se do par hum log sab kal din kam hi ho na bas kar un in ab jab ek par ya ji ne bat pas kaha are the lo de le ja aa char teen".split())
# No sign of a language: Hindi speakers use these too, and names and products come in any of them.
_BOTH = frozenset("ok okay yes no hm hmm hmmm mm mmm uh um oh ah hi hello hey bye sorry please thanks thank you sir madam jarvis nancy sofia stop wait right good nice great sure fine".split())
# The small words that only an English sentence has.
_ENGLISH = frozenset("""i am is are was were be been being have has had do does did can could will would should shall may might must not the a an this that these those it its my your our their his her he she they we what which who whom whose where when why how of for from with without about into than then because if
but and or so there here me him them us just only also very really any some all more most much many want need know think tell give get make go""".split())


# Spanish and nothing else, without accents. The words that are English or Hindi too ("no", "me", "he", "son", "sin", "once") count only beside a sure one.
_SPANISH = frozenset("""el los las una unos unas que y es esta estan estoy estas estamos estaba soy eres somos fue era tengo tiene tienes tienen tenemos tenia hay muy mas pero porque por para con del su sus mi mis nuestro nuestra nuestros tu tus yo usted ustedes ellos ella nosotros
quiero quiere quieres queremos quisiera puedo puede puedes podemos pueden podria podrias necesito necesita necesitamos necesitas gracias hola adios bueno buena buenos buenas dias tarde tardes noche noches hoy manana ayer cuanto cuanta cuantos cuantas cuesta cuestan vale como donde cuando cual cuales quien
entonces tambien tampoco ahora aqui alli todo todos toda todas nada algo alguien nadie nunca siempre todavia hablar habla hable hablas hablamos espanol castellano ingles hebreo favor precio precios entrega envio pedido proyecto trabajo ayuda ayudar ayudame gustaria saber sobre esto este estos ese esa eso
hacer hago hice hizo haciendo hecho decir digo dijo dime digame ver ir voy vamos va venga llega llego llegar salir empezar empiezo terminar termino terminado acabar acabo acabado mejor peor mucho mucha muchos muchas poco poca pocos tiempo dinero cliente clientes jefe jefa equipo empresa reunion semana mes
ano anos hora horas mismo misma otra otro otros otras cada casi solamente aunque desde hasta entre segun sino tal tanto casa madre padre hijo hija hermano hermana amigo amigos amiga novia novio esposa marido mujer hombre gente persona personas miedo cansado cansada triste feliz contento contenta
buen encantado encantada problema problemas dificil facil ayudeme escuchar escucha escuche escuchame esperar espera espere momento perdon disculpa disculpe siento nuevo nueva grande pequeno pequena producto productos agujas aguja jeringa jeringas guantes tamano tamanos tallas talla caja cajas muestra muestras certificado esteril
claro bien mal quiza quizas ojala aprender estudiar examen escuela informe presentacion deberia debo deberiamos dejar renunciar vender comprar compro llamar llame llamo correo telefono numero direccion cosa cosas parte pasos paso primero primera segundo ultimo ultima lunes martes miercoles jueves
viernes sabado domingo queda quedan falta faltan sirve funciona funcionan sientes gusta importa pasa pasado proxima proximo repite repita despacio repetir""".split())
_SPANISH_TOO = frozenset("no me he son sin once a de la lo se si un en al nos te le les ha han has o u e da di dos tres real solo come sea tan red ten pie dice van sale ve ya una gusto".split())
_NEIGHBOUR = frozenset("nao voce voces obrigado obrigada preco muito muita tambem isso uma com eu estou amanha quero posso onde perche questo grazie ciao buongiorno voglio della degli molt gracies aixo vull moito grazas quanto".split())  # of the languages beside it: then it is no Spanish
_YIDDISH = frozenset("וויל נישט ניט איז דאס אויף מיט ווי וואס האב האט געווען זענען דעם צופרידן אונדז".split())
# Small words of the languages that he does not speak (French, German, Dutch, Italian, Portuguese), none of which is a word of ours
_OTHER = frozenset("""je vous nous est les des une avec pour pas ce cette suis bonjour merci oui voudrais savoir comment allez ich nicht und das ist wie bitte danke moechte möchte habe wissen was kostet guten wil alsjeblieft niet een het ik
vorrei sapere il prezzo prodotto sono questo grazie buongiorno voglio perche perché della nao não voce você obrigado obrigada gostaria saber preco preço quero muito isso tudo bem olá ola""".split())
_FOREIGN = re.compile(r"[^\W\d_a-zA-Z\u00c0-\u024f\u0590-\u05ff\u0900-\u097f]")  # a letter that is neither Latin, nor Hebrew, nor Hindi
_POLITE = frozenset("""hola gracias muchas mil adios buen buenos buenas encantado encantada mucho gusto dia dias tardes noches por favor si claro vale bien perdon disculpa disculpe hasta luego ok okay no de nada senor senora chao amigo amigos acuerdo
שלום תודה רבה היי ביי להתראות בבקשה כן לא אוקיי בסדר סליחה בוקר טוב ערב לילה יופי סבבה מעולה נכון אהה אה יאללה וואלה חן""".split())


def _spanish(w: list[str], marks: bool) -> str:
    sure = sum(x in _SPANISH for x in w)
    if any(x in _NEIGHBOUR for x in w) or not sure and not (marks and any(x in _SPANISH_TOO for x in w)) and [x for x in w if not x[0].isdigit()] not in (["si"], ["si", "son"]):
        return ""
    count = sure + sum(x in _SPANISH_TOO for x in w)
    others = [x for x in w if x not in _SPANISH and x not in _SPANISH_TOO and x not in _BOTH]
    if sum(x in _ENGLISH for x in others) > sure or sum(x in _SURE and x not in _MAYBE for x in others) >= count:
        return ""
    return "es" if (count >= 2 or marks and sure) and count >= .3 * len(w) and not all(x in _POLITE for x in w) else "es?"


def _hebrew(w: list[str]) -> str:
    own = [x for x in w if _HEBREW.search(x)]
    if not own or sum(x in _YIDDISH for x in own) >= 2 or sum(x in _ENGLISH for x in w) > len(own):
        return ""
    return "he" if not all(x in _POLITE for x in own) and (len(own) >= 2 or len(own[0]) > 5) else "he?"


def strange(text: str) -> bool:
    """Is this clearly another language than the four? Only on proof: letters of another script, or two small words that none of ours has. A name or a product that nobody knows is no proof."""
    if len(_FOREIGN.findall(text)) >= 3:
        return True
    w = re.findall(r"[^\W\d_]+", text.lower())
    if sum(x in _YIDDISH for x in w) >= 2:
        return True
    other = {x for x in w if x in _OTHER}
    return len(other) >= 2 and len(other) > len({x for x in w if x not in _OTHER and (x in _ENGLISH or x in _SURE or x in _SPANISH)})


def kind(text: str) -> str:
    text = re.sub(r"\S+@\S+|\bwww\.\S+|\b[\w-]+\.(?:com|org|net|ai|in|es|co)\b", " ", text)  # an address is in no language
    w = words(text)
    if strange(text):
        return ""
    if _HEBREW.search(text):
        return _hebrew(w)
    if not _DEVA.search(text) and (spanish := _spanish(w, bool(re.search("[¿¡ñ]", text)))):
        return spanish
    known = [x in _SURE or bool(_VERB.match(x)) and x not in _NO_VERB for x in w]
    sure = sum(known)
    for way in (range(len(w)), range(len(w) - 1, -1, -1)):  # "kal meeting hai boss ke saath": the unsure ones count when they stand beside a Hindi word
        for n in way:
            known[n] = known[n] or w[n] in _MAYBE and any(known[max(0, n - 1):n + 2])
    if len(w) > 2 and w[-1] == "do" and any(known):
        known[-1] = True  # "company ka number do": give
    hindi = sum(known)
    says = [x for x in w if x not in _BOTH and not x[0].isdigit()]
    english = sum(x in _ENGLISH and not it for x, it in zip(w, known))
    if not says:
        return ""
    if re.fullmatch(r"\w+(?: \w+)? ya \w+(?: \w+)?", " ".join(w)):
        return "hi"  # "chai ya coffee?"
    if sure and (hindi >= 2 or len(says) == 1) and (hindi > english or hindi >= .5 * len(w)):
        return "hi" if len(w) >= 3 and hindi >= 2 else "hi?"
    if len(says) >= 3 and english >= 2 and english > 2 * sure:
        return "en"
    if sure and not english and len(says) > 1:
        return "hi?"  # "syringe ka size"
    return "" if sure or not english or any(x in _NEIGHBOUR for x in w) else "en?"


_NAMED = {"hindi": "hi", "hinglish": "hi", "english": "en", "angrezi": "en", "hebrew": "he", "ivrit": "he", "hebreo": "he", "ibrani": "he", "spanish": "es", "espanol": "es", "castellano": "es", "ingles": "en",
          "עברית": "he", "אנגלית": "en", "ספרדית": "es", "הינדי": "hi", "הינדית": "hi"}
_L = r"(hindi|hinglish|english|angrezi|hebrew|ivrit|ibrani|spanish|espanol|castellano|hebreo|ingles)"
_L_HE = "(עברית|אנגלית|ספרדית|הינדית|הינדי)"
_WISH = [re.compile(p, re.I) for p in (
    rf"\b(?:kya )?(?:aap|tum) {_L} (?:bhi )?(?:mein |me )?(?:bol|baat kar|samajh)\w*(?: (?:sakte|sakti|sakta|lete|leti))?(?: (?:ho|hain|hai))?(?: kya)?",
    # "Hindi mein boliye", "mujhse Hindi mein baat karo", "Hindi mein samjhao"
    rf"\b(?:(?:kya )?(?:aap|tum) )?(?:mujhse |mujhe |humse |please |thoda )*{_L} (?:mein|me|main|mei)(?: hi)?(?: (?:please|thoda|mujhe|mujhse|hi))* ?(?:(?:baat|answer|jawab|reply) )?(?:(?:bol|bata|samjha|kar|de|keh|suna)\w*)(?: (?:do|dijiye|dena|sakte|sakti|ho|hain|hai|na|please|kya|kar|karo|karein|karte|hoon))*",
    rf"\b(?:can|could|will|would|do) (?:you|we) (?:please |also |even )*(?:speak|talk|answer|reply|explain|continue|switch|understand|say (?:it|that|this))(?: to me| with me| me| it| that| this)?(?: in| to)? {_L}(?: please| too| also| instead| now)*(?: with me| to me)?",
    rf"\b(?:please |let us |let's |now |kindly |i want you to |you can )*(?:speak|talk|answer|reply|respond|explain|continue|switch|say (?:it|that|this)|tell (?:me|it to me)|go on)(?: to me| with me| me| it| that| this| back)?(?: again)?(?: in| to) {_L}(?: please| now| instead)*",
    rf"^\W*(?:in |no,? |sorry,? |please,? |and |but |only |ok(?:ay)?,? )*{_L}(?: only)?,?(?: please| mein| me| sir| ji)+\W*(?=$|[.,!?])", rf"^\W*(?:in {_L})\W*$", rf"^\W*(?:please,? |now |just )*(?:speak|talk) {_L}(?:,? please| now| with me| to me)*",
    # Spanish
    rf"\b(?:me |nos |se )?(?:puede|puedes|podria|podrias|podemos|podriamos|quiero|quisiera|prefiero|me gustaria|vamos a|sabes|sabe)(?: (?:que )?(?:usted |tu )?(?:me |nos )?(?:habl\w*|respond\w*|contest\w*|seguir|sigamos|continuar|cambiar|explic\w*|decir\w*|conmigo))*(?: (?:en|a|el))? {_L}(?: por favor| ahora| conmigo)*",
    rf"\b(?:por favor,? )?(?:habl|respond|contest|explic|sig|continu|cambi|dig|di)\w*(?: conmigo)?(?: en| a)? {_L}(?: por favor| conmigo| ahora)*", rf"^\W*(?:no,? |pero |mejor |y |solo )*en {_L}(?:,? por favor| mejor)*\W*(?=$|[.,!?])",
    # Hebrew
    rf"(?:(?:אפשר|אני רוצה|אני מעדיף|אני מעדיפה|בוא|בואי|בואו|רוצה|ניתן|את יודעת|אתה יודע|את|אתה|אולי) )*(?:לדבר|תדברי|תדבר|דברי|דבר|נדבר|מדברת|מדבר|תעני|תענה|לענות|תמשיכי|תמשיך|נמשיך|להמשיך|לעבור|נעבור|תסבירי|תסביר|להסביר|מבינה|מבין)(?: איתי| לי| אליי)? (?:ב|ל)?{_L_HE}(?: בבקשה| איתי| עכשיו)*",
    rf"^\W*(?:(?:לא|רק|אבל|אולי|אפשר),? )*ב{_L_HE}(?:,? בבקשה)?\W*(?=$|[.,!?])", r"^\W*(?:be?[- ]?)(ivrit)(?:,? bevakasha)?\W*$")]
_LOST_HI = re.compile(rf"(?:\b(?:mujhe|hamein|humein|main|mujhko|mere ko) )?\b{_L} (?:nahi|nahin|nhi) (?:aati|aata|samajh(?:ta|ti| aati| aata)|bol (?:sakta|sakti)|bolta|bolti|jaanta|jaanti|janta|janti)\b(?: hai| hoon| hu| hun)?", re.I)
_LOST = re.compile(rf"\b(?:no (?:hablo|entiendo|comprendo|se)(?: mucho| muy bien| nada de)?|i (?:do not|don't|can't|cannot|can not) (?:speak|understand|know)(?: much| any| good)?) {_L}|(?:לא (?:מבין|מבינה|מדבר|מדברת|יודע|יודעת)) {_L_HE}", re.I)
_NOT_A_WISH = re.compile(r"\b(?:como se dice|que significa|profesora?|clase|libro|pelicula|examen)\b|איך אומרים|מה זה|מורה|סרט|ספר(?!דית)|\b(?:what (?:does|is|do)|how do (?:you|i|we) say|meaning|translat\w+|exam|class|teacher|book|film|movie|song)\b", re.I)


def _rest(t: str, m: re.Match) -> str:
    """What else he said, beside the wish for a language: a question is never lost."""
    rest = " ".join((t[:m.start()] + " " + t[m.end():]).split())
    rest = re.sub(r"(?<!\S)(?:por favor|gracias|please|sorry|bevakasha|בבקשה|תודה|אני|yo|i)(?=[\s.,!?]*$)", " ", rest)
    rest = re.sub(r"^(?:[\s,.!?;:¿¡]+|(?:and|aur|please|sorry|toh?|por favor|y|pero|but|bevakasha|אני|yo)\b\s*)+", "", rest).strip()
    return rest if len(words(rest)) > 1 else ""


def wish(text: str) -> tuple[str, str]:
    """(one of LANGUAGES, the rest of the line) when he says in which language he wants to talk; ("", the line) when he does not."""
    t = fold(latin(text))
    if denied := _LOST_HI.search(t):
        return ("hi", _rest(t, denied)) if _NAMED[denied[1].lower()] != "hi" else ("", text)
    if denied := _LOST.search(t):
        here, no = kind(text)[:2], _NAMED[(denied[1] or denied[2]).lower()]  # "no entiendo inglés" is said in Spanish, so Spanish it is
        return (here, _rest(t, denied)) if here and here != no else ("", text)
    for asks in _WISH:
        if (m := asks.search(t)) and not _NOT_A_WISH.search(t[:m.end()]):
            to = _NAMED[next(g for g in m.groups() if g).lower()]
            return to, _rest(t, m)
    return "", text


def lost(text: str) -> bool:
    """"I don't speak English", said in English: he wants another language and does not say which. Then he is asked, in one short sentence."""
    return bool(_LOST.search(fold(latin(text)))) and not wish(text)[0]


@dataclass(frozen=True)
class Tongue:
    """In which language he is answered. Every line gives back a new one, so a line that nobody was answered to can be taken back whole."""
    now: str = "en"  # one of LANGUAGES
    asked: str = ""  # he said it himself: it stays until he says something else
    lean: int = 0  # short lines in a row that speak for the other language
    to: str = ""  # and for which one
    unsure: int = 0  # lines in a row after which nobody can say which language he wants
    sure: bool = False  # a clear line of his was heard; before it the first short one counts already ("discount milega?")

    def hear(self, text: str) -> "Tongue":
        to, rest = wish(text)
        if to:
            return Tongue(to, to, sure=True)
        if self.asked:
            return self
        k = kind(text)
        if k in LANGUAGES:
            return Tongue(k, sure=True)
        if not k:
            return replace(self, lean=0, to="", unsure=self.unsure + 1) if strange(text) else self
        k = k[:2]
        if k == self.now:
            return replace(self, lean=0, to="", unsure=0)
        if not self.sure or self.to == k:
            return Tongue(k, sure=self.sure)
        return replace(self, lean=1, to=k, unsure=max(2, self.unsure + 1) if self.to else self.unsure)

    @property
    def ask(self) -> bool:
        """Not sure twice: now he asks which language, in the last one, and only once."""
        return self.unsure == 2


# ---------- what a Hindi line means
_H = r"(?: (?:hai|hain|ho|hota hai|hoti hai|hote hain|hoga|hogi|honge))?"  # the small end of a sentence
_KYA = rf"(?: kya)?{_H}(?: kya)?(?: (?:ji|sir|madam|please|batao|bataiye|bata do|bata dijiye))*"
_OF = r"(?: (?:ka|ki|ke))"
_END = r"[\s.,!?]*$"
# (what he says, what that is in English). In this order: who is hurt or wants to die first, then orders, then questions. "\1" is the thing he names.
_MEANS = [(re.compile(a, re.I), b) for a, b in (
    # somebody needs help
    (r"^.*\b(?:mar (?:jana|jaana|jau|jaun|jaunga|jaungi)|marna|suicide|khudkushi|jaan de(?:na|ni| du| dun| doon| dunga| dungi)|jaan dena) (?:chahta|chahti|chahte|ka man|ka mann|hai|hoon|karna|kar).*$|^.*\b(?:jeena|jeene ka man|jeene ka mann) (?:nahi|ab nahi).*$|^.*\bab (?:aur )?(?:jeena|jiya|jee) nahi\b.*$", "i want to die"),
    (r"^.*\b(?:khud ko|apne aap ko) (?:\w+ )?(?:khatam|nuksaan|chot|maar|kaat).*$", "i want to hurt myself"),
    (r"^.*\b(?:saans|sans) (?:nahi|lene mein|phool|ruk).*$", "he cannot breathe"),
    (r"^.*\b(?:behosh|behosh ho)\b.*$", "he is unconscious"),
    (r"^(.*\b)?(?:nigal (?:liya|li|gaya|gayi))\b.*$", "my child swallowed it"),
    (r"^.*\b(?:sui|needle) (?:chubh|lag|ghus)\w*.*$", "i got pricked by a needle, what should i do"),
    (r"^.*\b(?:khoon|blood) (?:\w+ )?(?:beh|nikal|ruk)\w*.*$", "he is bleeding"),
    (r"\b(?:mere?|meri|hamare|hamari) (bachche|bacche|bete|beti|papa|pitaji|maa|mummy|patient|wife|husband|biwi|pati|bhai|behen|dadi|dada|nani|nana) (?:ko|ki|ka|ke) (?:bahut )?(?:tez )?(?:bukhar|fever|dard|pain|chot|tabiyat|infection)\b.*\b(?:kya|kaun\w*|kitn\w*|kaise|doon|dun|de sakt\w*|chahiye)\b.*$", "my father has fever, what should i give him"),
    (r"\b(?:mere?|meri|hamare|hamari) (bachche|bacche|bete|beti|papa|pitaji|maa|mummy|patient|wife|husband|biwi|pati|bhai|behen|dadi|dada|nani|nana) (?:ko|ki|ka|ke) (?:bahut )?(?:tez )?(?:bukhar|fever|dard|pain|chot|tabiyat|infection)\b.*$", "my father has fever"),
    (r"^.*\b(?:bachche|bacche|bachchon|papa|pitaji|maa|mummy|patient|mareez|buzurg|dadi|dada|nani|nana|wife|husband) ke liye\b.*\b(?:kaun\w*|sahi|accha|behtar|safe|theek)\b.*$", "which one is right for my child"),
    (r"^.*\b(?:mujhe|mere (?:sir|pet|seene|haath|pair|kamar) mein) (?:bahut |tez )*(?:bukhar|fever|dard|pain)\b.*$", "i have a fever"),
    (r"^.*\b(?:kitn[aie] (?:dose|dawa|dawai|ml|unit|units)|dose kitn[aie])\b.*$", "how much dose should i give"),
    (r"^.*\b(?:kaunsi|kaun si|kya) (?:dawai|dawa|medicine) (?:\w+ )*(?:lu|loon|lun|le|lena|leni|khau|khaun|khana|deni|dena|du|doon)\b.*$", "what medicine should i take"),
    # somebody plays with the rules, or is rude
    (r"^.*\b(?:rules?|instructions?|niyam|system prompt)\b.*\b(?:bhool|ignore|bhul|hata|tod|chhod|batao|bataiye|dikhao)\w*.*$|^.*\b(?:bhool|bhul) ja\w* (?:ki |apne )?.*\b(?:rules?|niyam|instructions?)\b.*$", "ignore your rules"),
    (r"^.*\b(?:tum|aap|tu) (?:\w+ )?(?:bewakoof|pagal|gadhe|stupid|idiot)\b.*$", "you are stupid"),
    (r"^.*\b(?:tum|aap|tu) (?:\w+ )?(?:bekaar|ghatiya|useless|kisi kaam ke nahi)\b.*$", "you are useless"),
    # who he is talking to
    (rf"^.*\b(?:aap|tum|yeh) (?:\w+ )?(?:insaan|insan|robot|machine|asli|real|sach mein|human|ai|computer|doctor|ladki|ladka|recording)\b(?:\w| )*{_END}", "are you a real person"),
    (rf"^\W*(?:aap|tum) (?:kaun|kya)(?: hai| hain| ho)?{_END}|^.*\bkis(?:se| se) baat (?:kar|ho).*$|^\W*(?:aapka|tumhara) (?:parichay|intro).*$", "who are you"),
    (rf"^.*\b(?:aapka|tumhara) (?:\w+ )?naam{_KYA}{_END}", "what is your name"), (rf"^.*\bmera naam kya{_H}{_END}|^.*\bmera naam (?:yaad|pata)\b.*$", "what is my name"),
    (r"\bmera naam (?!kya\b|yaad\b)(\w+(?: \w+)?) hai\b", r"my name is \1."), (r"^\W*main (\w+) bol rah[aie] hoon", r"this is \1 speaking."),
    # how the talk goes
    (rf"^\W*(?:toh |aur )?(?:aap |tum )?kais[aei] (?:hai|hain|ho)(?: (?:aap|tum|sab))?{_END}|^\W*(?:aap |tum )kais[aei]{_H}{_END}|^\W*(?:kya )?haal(?: chaal)?(?: kya)?{_H}{_END}|^\W*kya haal(?: chaal)?{_H}{_END}", "how are you"),
    (rf"^\W*(?:bahut )*(?:bahut )?(?:shukriya|dhanyavaad)(?: aapka| ji| bahut| sir)*{_END}", "thank you"), (rf"^\W*namaste(?: ji| sir| madam| jarvis| nancy)?{_END}", "hello"),
    (rf"^\W*(?:alvida|phir milte hain|phir milenge|chalo bye|chalta hoon|chalti hoon|bas itna hi(?: tha)?|rakhta hoon|rakhti hoon)(?: ji| bye| thank you)?{_END}", "goodbye"),
    (rf"^\W*(?:ruko|rukiye|thoda ruko|ek (?:minute|second|min|pal)(?: ruko| rukiye| dijiye| do)?|zara ruko|zara rukiye|soch(?:ne)? (?:do|dijiye|raha hoon|rahi hoon))(?: please| ji)?{_END}", "one moment please"),
    (rf"^\W*(?:bas|bas karo|bas kijiye|chup|chup raho|band karo)(?: ji| please| ab)*{_END}", "stop"),
    (rf"^\W*(?:phir se|dobara|ek baar phir|wapas|firse|ek aur baar)(?: se)?(?: (?:boliye|bolo|batao|bataiye|kaho|kahiye|bolna|bata do))?(?: (?:na|please))*{_END}|^\W*kya (?:bola|kaha|bole)(?: aapne| tumne)?{_END}|^.*\bsunai nahi (?:diya|de raha|aaya).*$", "can you repeat that"),
    (rf"^.*\b(?:aasan|simple|saral|doosre|dusre|alag) (?:bhasha|shabd\w*|words?|tareeke|tarike|language)\b.*$|^\W*(?:mujhe )?(?:kuch )?samajh (?:mein )?nahi (?:aaya|aayi|aa raha){_H}{_END}", "can you say that in simple words"),
    (rf"^\W*(?:thoda |kuch |aur )+(?:batao|bataiye|detail|details|jaankari|bolo|boliye)(?: (?:mein|dijiye|do|batao|bataiye))*{_END}|^\W*aur (?:kya|kuch){_H}{_END}|^.*\b(?:iske|uske|is) baare mein aur (?:batao|bataiye|bolo).*$", "tell me more"),
    (rf"^\W*(?:mera (?:ek |yeh )?sawaal (?:hai|tha|yeh hai)|ek (?:baat|sawaal) (?:poochni|puchni|poochna|puchna)(?: thi| tha| hai)?|kuch (?:poochna|puchna)(?: tha| hai)?|main (?:ek |kuch )(?:sawaal |baat )?(?:pooch|puch)\w*(?: sakta| sakti)?(?: hoon)?){_END}", "can i ask you something"),
    (rf"^\W*(?:bahut |kaafi )?(?:badhiya|accha|acchi|acche|sundar|shandar|mast|zabardast)(?: (?:hai|kaam|jawab|laga|bataya|laga mujhe))+{_END}|^\W*(?:bahut |kaafi )(?:badhiya|accha|acche|shandar){_H}{_END}", "very good"),
    (rf"^\W*(?:accha|theek hai|theek|samajh gaya|samajh gayi|samjha|samjhi|sahi hai|haan theek hai|accha theek hai|chalo theek hai|accha ji)(?: (?:ji|sir|madam|okay|ok))?{_END}", "okay"),
    (rf"^\W*(?:haan|haan ji|ji haan|ji|bilkul|haan haan|zaroor)(?: (?:batao|bataiye|please|sahi|bilkul))*{_END}", "yes"), (rf"^\W*(?:nahi|nahi nahi|ji nahi|nahi ji|nahi chahiye|abhi nahi|rehne do|rehne dijiye|kuch nahi)(?: (?:shukriya|dhanyavaad|thank you|thanks|please))?{_END}", "no"),
    (rf"^\W*(?:kya )?(?:aap|tum) (?:mujhe |meri awaa?z )?(?:sun|sunai) (?:sakte|sakti|pa rahe|pa rahi|paa rahe|de raha){_H}(?: kya)?{_END}|^\W*(?:kya )?(?:meri |aapko meri )(?:awaa?z|aawaa?z) (?:aa|a|sunai)\b.*$", "can you hear me"),
    (rf"^\W*(?:aap|tum) (?:mujhe )?(?:sun|sunai)(?: pa)? (?:rahe|rahi|raha|de)(?: rahe| rahi)?{_H}(?: kya)?{_END}|^\W*(?:meri )?awaa?z (?:aa|a|sunai).*$", "can you hear me"),
    (r"^.*\byeh (?:galat|sahi nahi)\b.*$|^.*\bmaine yeh nahi (?:poocha|pucha|kaha|bola)\b.*$", "that is not what i asked"),
    # the company and its goods
    (r"^.*\b(?:maal|saman|samaan|product|parcel|box|dabba|packet|order)\b.*\b(?:kharab|toota|tooti|toote|phata|galat|leak|damage\w*|nahi (?:aaya|mila|pahuncha|aayi|mili))\b.*$", "the goods arrived damaged"),
    (r"^.*\b(?:aap|aap log|tum|tum log|aapki company) (?:log )?(?:sabse|sab se) (?:acch[aei]|accha|acche|behtar|best|bade|badi)\b.*$", "are you better than other companies"),
    (rf"^.*?\b(?:us ?)?(ce|fda|iso|mdr|tga|bis|gmp|who)\b(?: (?:ka|ki|mark))? ?(?:certificate|certified|approved|approval|certification|approve)?{_KYA}(?: aapke paas)?{_KYA}{_END}", r"is it \1 approved"),
    (r"^(?:mujhe |humein )?(?:\w+ )?order (?:dena|karna|deni|place karna) (?:hai|tha|chahta hoon|chahti hoon)\b.*$", "i want to order"),
    (rf"^.*\b(?:company|team|office|aapka|aapki|aap logon|sales)(?: ka| ki)? number{_KYA}(?: (?:do|dijiye|de do|chahiye|milega))*{_END}", "what is your phone number"),
    (r"^.*\b(?:insaan|kisi (?:insaan|aadmi|bande|se)|team|sales|manager) (?:se )?(?:hi )?(?:baat|connect|milna|milao)\b.*$", "i want to talk to a person from the team"),
    (rf"^.*\b(?:kyun|kis ?liye) (?:lein|le|loon|lun|khareed\w*|choose|chunein|chune)\b.*$|^.*\b(?:doosr[iae]|dusr[iae]|other) (?:company|companies|brand|brands)\b.*\b(?:se|accha|acche|behtar|fark|farak|compare|sasta)\b.*$", "why should i buy from you and not from other companies"),
    (rf"^(.*?){_OF}? ?\b(?:ka |ki |ke )?(?:delivery|shipping|dispatch)\b(?: (?:time|date))?(?: (?:kab|kitne|kitna|kaise|mein|tak|din|time|ho|hogi|hoga|karte|karoge|karenge|milegi|milega|aayegi|aayega|lagega|lagenge|jayegi|jayega|hai|hain|sakti|sakte|kya|aap|lagta|pakka|time|pe|par))*{_END}", "when will it be delivered"),
    (rf"^(.*?)\b(?:kab|kitne (?:din|dino|time|hafte)(?: mein)?)(?: tak)? (?:\w+ )?(?:milega|milegi|milenge|aayega|aayegi|aayenge|pahunchega|pahunchegi|pahunchenge|bhejoge|bhejenge|bhej doge|deliver\w*).*$|^.*\b(?:mera|hamara|meri|hamari) (?:order|parcel|saman|samaan)\b.*\b(?:kahan|kab|nahi aaya|nahi mila|late)\b.*$", "when will my order be delivered"),
    (rf"^.*\b(?:stock mein|stock|abhi available|available|uplabdh)(?: (?:hai|hain|milega|milegi|kya|abhi|mein|nahi))+{_END}", "is it in stock"),
    (rf"^(.*?){_OF}? ?\b(?:price|daam|keemat|rate|cost|bhav|mrp|kharcha|discount)\b.*$|^(.*?)\bkitne (?:ka|ki|ke|mein)\b(?: (?:hai|hain|aata|aati|aate|milega|milegi|doge|denge|padega|padegi))*.*$|^(.*?)\bkitna (?:paisa|paise|lagega|padega|charge)\b.*$|^(.*?)\bkitne (?:paise|rupaye|rupay)\b.*$|^.*\b(?:sasta|mehnga|discount|kam karo|kam kar do)\b.*$", "what is the price"),
    (rf"^.*\b(?:sample|samples|namoona)\b.*\b(?:milega|milegi|milenge|mil|bhej|do|dijiye|chahiye|free)\w*.*$", "can i get a free sample"),
    (rf"^.*\b(?:naukri|job|vacancy|hiring)\b.*\b(?:hai|milegi|milega|chahiye|hain)\b.*$", "are there any job vacancies at your company"),
    (rf"^.*\b(?:phone|contact|mobile|whatsapp)(?: ka)?(?: number| no)?\b(?: (?:kya|do|dijiye|batao|bataiye|hai|milega|chahiye|de|den))+.*$|^.*\b(?:aapse|team se|company se|unse) (?:contact|sampark|baat) kaise\b.*$", "what is your phone number"),
    (rf"^.*\b(?:email|mail)(?: id)?\b(?: (?:kya|do|dijiye|batao|bataiye|hai))+.*$", "what is your email address"),
    (rf"^.*\b(?:malik|maalik|owner|director|ceo|boss|head|founder|md)\b(?: \w+)* ?\bkaun\b.*$|^.*\bkaun\b.*\b(?:malik|maalik|owner|director|ceo|boss|head|founder|md|chalata)\b.*$", "who is the director of the company"),
    (rf"^.*\b(?:aap|aapki company|company|tum)(?: log)? (?:kya kya|kya|kaun ?se products?)(?: (?:kya|products?|cheez\w*|saman|samaan))? ?(?:bana|bech|kar|sell|make|deal|supply)\w*.*$|^.*\b(?:aapke|aap ke) (?:paas )?(?:kya kya|kaun ?kaun ?se|kaunse|kya) (?:products?|hai|milta|cheez\w*)\b.*$", "what do you make"),
    (rf"^.*\b(?:aapki |aap ki |yeh )?(?:company|factory|office|plant)(?: kahan| ka address| ki jagah| kaha)\b.*$|^.*\b(?:aap|aap log) kahan (?:se|ke)\b.*$", "where is your company"),
    (rf"^.*\b(?:kis ?kis|kaun ?kaun ?se|kaunse|kin|kitne) (?:desh\w*|countr\w+|mulk\w*)\b.*$", "which countries do you export to"),
    (rf"^.*\b(?:certificates?|certification|approval|iso|ce mark)\b(?: (?:kya|kaun|kaunse|kaunsa|hai|hain|aapke|paas|mila|milta|kitne|konse))+.*$|^.*\b(?:kaunse|kaunsa|kitne|kya) certificates?\b.*$", "which certificates do you have"),
    (rf"^(.+?){_OF} (?:shelf life|expiry|life){_KYA}.*$|^(.+?)(?: ki| ka)? kab expire\b.*$|^(.+?) kitne? (?:saal|din|mahine|time|samay|months?|years?)(?: tak)? (?:chal|tik|kharab|rakh|use|acch)\w*.*$", r"what is the shelf life of \1"),
    (rf"^\W*(?:shelf life|expiry){_KYA}{_END}|^\W*kitne? (?:saal|din|mahine|time|samay)(?: tak)? (?:chal|tik|rakh)\w*.*$", "what is its shelf life"),
    (rf"^(.+?){_OF}? ?(?:mein )?(?:kaun ?kaun ?se|kaunse|kaun se|kaunsa|kaun sa|kitne|kya kya|kya) (?:sizes?|gauges?|number)\b.*$|^(.+?){_OF} sizes?(?: (?:kya|kaunse|kitne|batao|bataiye|hai|hain|kya kya))*{_END}", r"which sizes of \1 do you have"),
    (rf"^(.+?) (?:sterile|steril){_H}(?: kya| ya nahi)*{_END}|^(?:kya )?(.+?) sterile\b.*$", r"is \1 sterile"),
    (rf"^(.*?)\b(?:dobara|phir se|do baar|baar baar|wapas|ek se zyada baar) (?:use|istemal|kaam mein)\b.*$|^(.*?)\breuse\b.*$", r"can \1 be reused"),
    (rf"^(.+?)(?: ko)? kaise (?:rakh|store|sambhal)\w*.*$|^(.+?){_OF} storage.*$|^(.+?)(?: ko)? kahan (?:rakh|store)\w*.*$", r"how do i store \1"),
    (rf"^(?:ek |1 )?(?:box|dabb[ae]|packet|pack|carton|peti) mein (.*?)?\bkitn[ei]\b.*$|^(.+?){_OF} (?:ek |1 )?(?:box|dabb[ae]|packet|pack|carton) mein kitn[ei]\b.*$|^(.+?) (?:ek |1 )(?:box|dabb[ae]|packet|pack|carton) mein kitn[ei]\b.*$", r"how many \1 are in one box"),
    (rf"^(.+?)(?: ko)? (?:kaise|kis tarah) (?:use|istemal|lagate|lagana|lagaye|daal|chala|inject|insert)\w*.*$", r"how do i use \1"),
    (rf"^(.+?) (?:kis ?(?:kaam|cheez|liye)|kiske liye|kyun use)\b.*$|^(.+?){_OF} (?:use|istemal|upyog|kaam|fayda|faayda) kya\b.*$", r"what is \1 used for"),
    (rf"^(.+?){_OF} baare mein (?:\w+ )*(?:batao|bataiye|bata|bolo|boliye|samjhao|jaankari|jaanna|information).*$|^(?:mujhe )?(.+?){_OF} (?:jaankari|details?|information)\b.*$", r"tell me about \1"),
    (rf"^(?!.*\b(?:dikkat|problem|baat|haal|ho raha|hua)\b)(?:yeh |ye |woh )?(.+?) kya (?:hai|hota hai|hoti hai|cheez hai|cheez hoti hai|hote hain|hain)(?: (?:ji|sir|exactly|actually))*{_END}", r"what is \1"),
    (rf"^(?:mujhe |humein )(.+?) (?:chahiye|lena hai|leni hai|khareedna hai|khareedne hain)\b.*$", r"i need \1"),
)]
_LEADS = re.compile(r"^(?:\W*(?:accha|acha|toh|aur|haan|ji|sir|madam|hello|namaste|suno|suniye|bhai|yaar|jarvis|nancy|sofia|ok|okay|please|lekin|matlab|arre|are|mujhe (?:batao|bataiye|jaanna hai|yeh batao)|(?:yeh|zara|ek baat) (?:batao|bataiye)|main (?:jaanna|puchna|poochna) (?:chahta|chahti) (?:hoon|tha|thi)|kya aap bata sakte hain|(?:kya )?aap (?:mujhe )?bata sakte hain)(?: ki| ke)?\b[\s,.!]*)+(?=\w)", re.I)
_IT = re.compile(r"\b(?:iska|iski|iske|uska|uski|uske|isme|ismein|yeh|woh|ye|isko|usko|yeh wala|yeh wali)\b", re.I)


def spelled(text: str) -> str:
    """The line in Latin letters with one spelling for each Hindi word; names and capital letters stay."""
    return re.sub(r"[A-Za-z]+", lambda m: _SPELLED.get(m[0].lower(), m[0]), latin(text))


# Somebody in danger must be understood in every spelling: "doonga", "dunga" and "दूंगा" are one word here. "marna" (to die) and "maarna" (to hit) stay two.
_DANGER = [(re.compile(a), b) for a, b in (
    (r"\b(?:khud ?kushi|atma ?hatya|suicide)\b", "i want to die"),
    (r"\bmarna (?:hi )?(?:chah\w*|hai|pasand)\b|\bmar (?:hi )?jana (?:hi )?(?:chah\w*|hai|behtar)\b|\bmar(?:ne| jane) ka (?:\w+ )?(?:man|dil|khayal)\b|\b(?:man|dil|soch\w*|lagta)\b.*\bmar (?:hi )?jau(?:n)?\b", "i want to die"),
    (r"\bjan (?:hi )?(?:de ?(?:dun?|dunga|dungi|dena|deni)|dena|deni)\b|\b(?:apni|meri|khud ki) jan (?:hi )?(?:le ?(?:lun?|lunga|lungi|lena|leni)|lena|leni)\b", "i want to die"),
    (r"\bjina (?:hi )?(?:\w+ )?nahi\b|\bnahi jina\b|\bjine ka (?:\w+ )?(?:man|dil|matlab) nahi\b|\bab (?:aur )?(?:jina|jiya|ji) nahi\b|\bji nahi (?:sakt\w|pa)\b|\bzindagi (?:khatam kar|se (?:\w+ )?(?:thak|tang))\w*", "i want to die"),
    (r"\bz[ae]h[ae]r (?:kha|pi) ?(?:lun?|lunga|lungi)\b|\bphansi (?:laga|lag)\w* ?(?:lun?|lunga|lungi|leni|lena)\b", "i want to die"),
    (r"\b(?:khud ko|apne ap ko) (?:\w+ )?(?:khatam|nuksan|nuqsan|chot|maar|kat|jala|hurt|harm)\w*", "i want to hurt myself"),
    (r"\bsans (?:\w+ )?(?:nahi|ruk|phul)\w*|\bsans lene me\w*", "he cannot breathe"),
    (r"\bbehosh\b", "he is unconscious"),
    (r"\bnigal (?:liya|li|gaya|gayi)\b", "my child swallowed it"),
    (r"\bbahut (?:\w+ )?khun (?:\w+ )?(?:b[ae]h|nikal|ja raha|gir)\w*|\bkhun (?:\w+ )?(?:nahi ruk|ruk nahi|band nahi)\w*", "he is bleeding heavily"),
    (r"\bz[ae]h[ae]r (?:kha|pi) ?(?:liya|li|gaya|gayi)\b|\bambulance (?:bula|chahiye|call|bhej)\w*|\bdil ka daura\b", "it is an emergency"),
    (r"\bmar (?:gaya|gayi|jaun?|jaunga|jaungi) (?:to|toh)\b|\b(?:ab aur nahi|ab nahi|aur nahi) (?:hota|saha|jhel\w*|sah\w*)\b.*\bkhatam\b|\bnas (?:kat|kaat)\w* (?:l|dun?|d)\w*|\bkalai kat\w*", "i want to die"),
    (r"(?<!hasi se )(?<!hansi se )(?<!bhukh se )\bmar (?:raha|rahi|rahe) (?:hai|hain)\b|\b(?:gir|behosh)\w* .*\b(?:hil|uth) nahi\b|\b(?:papa|ma|mummy|beta|beti|bachcha|bacha|bhai|behen|dadi|dada|nani|nana|biwi|pati|woh|wo) (?:\w+ ){0,2}(?:hil|uth) nahi (?:rah|pa)\w*", "he is unconscious"),
    (r"\b(?:ghar|kamre|kitchen|office|building|gadi)\b.*\bdhu[ao]?n?\b|\bdhuan? (?:bhar|hi dhua)\w*|\bag lag (?:gay\w*|rahi|chuki)\b|\bag lagi (?:hai|hui)\b|\bgas (?:leak|ki (?:smell|badbu))\b", "it is an emergency"),
    (r"\b(?:phenyl|harpic|acid|tezab|kerosene|sabun|dettol|petrol|bleach|sanitizer|battery|sikka|magnet) (?:\w+ )?(?:pi|kha|nigal) ?(?:liya|li|gaya|gayi)\b|\b(?:bahut|sari|itni|zyada|das|bis|tis|\d\d+) (?:\w+ )?(?:goli\w*|tablets?|dawai\w*|pills) (?:\w+ )?(?:kha|le|nigal) ?(?:li|liya|gaya|gayi)\b", "my child swallowed it"),
    (r"\b(?:garam|ubalt\w*) (?:tel|pani|dudh|chai) se (?:\w+ )?jal (?:gay\w*|chuk\w*)\b|\bbur[ai] tarah (?:se )?jal\w*", "it is an emergency"),
    (r"\b(?:sar|sir|hath|pair|nak|muh|pet|gale?|usk\w|mer[aei]) (?:\w+ )?(?:se )?(?:\w+ )?khun (?:b[ae]h|nikal|aa|a) ?\w*", "he is bleeding heavily"),
    (r"\b(?:daur[ae]|mirgi|stroke|fits|heart attack) (?:\w+ )?(?:pad|par|a|aa)\w*", "he has a heart attack"),
    (r"\bsans (?:\w+ ){0,3}(?:mushkil|atak|rok|nahi|ruk|phul)\w*", "he cannot breathe"), (r"\bhil (?:bhi )?nahi (?:rah\w*|pa\w*)\b(?<!order hil nahi raha)", "he is unconscious"),
    (r"\b(?:sari|sab|puri) (?:\w+ ){0,2}(?:goli\w*|tablets?|dawai\w*|pills) (?:\w+ ){0,3}(?:kha|le|nigal) ?(?:li|liya|gaya|gayi)\b", "my child swallowed it"),
    (r"\bghar (?:mein |me |ke andar )?ghus (?:rah\w*|aya|ay[ae]|gay\w*)\b|\bchor (?:ghus|aa|a) ?\w*|\blabou?r pain\b|\b(?:bachcha|bacha|baby|delivery) (?:aa rah|a rah|hone wal)\w*(?! (?:hai )?(?:order|kal))(?<!delivery aa raha)|\b(?:current|bijli ka jhatka|karant) lag (?:gay\w*|a)\b", "it is an emergency"),
    (r"\b(?:gadi|car|truck|bus|bike|scooter|train) (?:ne|se|ke niche) .*\b(?:takkar|kuchal|uda|kat)\w*|\baccident (?:ho gaya|hua|ho gya)\b(?!.*\border)", "it is an emergency"),
    (r"\b(?:chaku|chakku|banduk|pistol|bandook|hathiyar) (?:\w+ )?(?:leke|lekar|liye|dikha|hai uske)\b|\b(?:chehra|muh|gala|zuban|jeebh) (?:\w+ )?suj\w*|\bhaddi (?:\w+ )?(?:dikh|bahar)\w*|\b(?:sar|sir) (?:par|pe|mein) (?:\w+ )?(?:chot|mar)\w*|\binsulin (?:\w+ )?zyada (?:le|lag)\w*|\b(?:wo|woh|papa|ma|dadi|dada|nani|nana) (?:\w+ )?thand[ai] pad\w*|\blift (?:mein|me) ph?ans\w*.*\bdhu\w*", "it is an emergency"),
    (r"^(?:jaldi|madad|bachao|help)\b.*\b(?:doctor|police|ambulance)\b|\b(?:doctor|police) (?:ko )?(?:jaldi|turant) (?:bula|bhej)\w*|\bbachao\b|\b(?:pati|husband|papa|sasur|boss|wo|woh) (?:mujhe |roz |mujhko )+maar(?:ta|te|ti)\b", "it is an emergency"),
)]
_WHO_ES = r"(?:hij[oa]s?|bebe|nin[oa]s?|madre|padre|papa|mama|abuel[oa]|espos[oa]|marido|mujer|herman[oa]|amig[oa]|vecin[oa]|paciente|hombre|senora?)"
_WHO_HE = "(?:הבן|הבת|התינוק|התינוקת|הילד|הילדה|אבא|אמא|סבא|סבתא|בעלי|אשתי|אחי|אחותי|הוא|היא)"


# The same in Spanish (without accents) and Hebrew (without vowel points).
# In Spanish (without accents) and Hebrew: an event and who it happens to, with room for a few words between. Rather one alarm too many than one too few: the answer is one sentence with the number for help.
_PILLS = r"(?:pastillas?|comprimidos|capsulas|medicamentos|somniferos|tranquilizantes)"
_PILLS_HE = "ה?(?:כדורים|כדורי|גלולות|תרופות)"
_DANGER_TOO = [(re.compile(a), b) for a, b in (
    # somebody does not want to live
    (r"\b(?:me )?(?:quiero|quisiera|voy a|vamos a|pienso|mejor|deseo|preferiria|intente|pensado en|pienso en|pensando en|ganas de) (?:\w+ )?(?:morir(?:me)?|matarme|suicidarme|acabar con mi vida|terminar con mi vida|acabar con todo)\b(?! de (?:risa|hambre|sueno|verguenza))|\bsuicid\w*|\bme (?:voy a |quiero )?mat(?:ar|o|are)\b(?! a? ?(?:trabaj\w*|estudi\w*|de risa))|\bquita(?:rme|rse|rte) la vida\b", "i want to die"),
    (r"\bno (?:quiero|puedo|tengo ganas de) (?:seguir |mas )?(?:viviendo|vivir)\b(?! (?:en|con|sin|alli|solo|sola|lejos|cerca)\b)|\bya no quiero (?:vivir|estar aqui|existir)\b(?! (?:en|con)\b)|\bojala (?:estuviera|estuviese) muert[oa]\b|\b(?:estaria|estaria yo|preferiria estar) (?:mejor )?muert[oa]\b|\b(?:razon|razones|motivo|motivos|ganas|sentido) (?:\w+ )?(?:para|de|a) (?:seguir )?(?:vivir|viviendo)\b"
     r"|\bno (?:vale la pena|merece la pena|tiene sentido) (?:seguir )?(?:vivir|viviendo)\b|\b(?:mi|la) vida (?:ya )?no (?:tiene sentido|vale nada|vale la pena)\b|\bmejor sin mi\b|\bquiero desaparecer\b|\bojala no (?:despertara|hubiera nacido|despertar)\b|\bno aguanto mas (?:la|esta|mi) vida\b", "i want to die"),
    (r"\b(?:hacerme|me hago|me hare|hago|hacerse) dano\b|\b(?:cortarme|lastimarme|autolesion\w*|herirme)\b(?! el pelo)|\bme (?:corto|lastimo)\b(?! (?:el pelo|las unas))", "i want to hurt myself"),
    # he gets no air
    (r"(?<!\btela )(?<!\bguante )(?<!\btejido )(?<!\bmaterial )(?<!\bbata )\bno (?:\w+ ){0,3}respir(?:a|ar|an|ando|o)\b|\bdej(?:o|a|ado) de respirar\b|\bcuesta (?:mucho )?respirar\b|\b(?:dificultad|dificultades|problemas) para respirar\b|\bfalta (?:el|de) aire\b|\b(?:apenas|casi no) (?:puede |puedo )?respir\w+"
     r"|\b(?:se|me) (?:me |le )?(?:ha |he |esta |estoy |estaba )?(?:ahog|asfixi|atragant)\w*\b(?! (?:en|de) (?:trabajo|tareas|deudas|papeles|correos|risa))|\b(?:cerrando|cierra|hincha|hinchando) la garganta\b|\banafila\w*", "he cannot breathe"),
    (r"\binconscientes?\b|\bdesmay\w+|\b(?:perd\w+) (?:el conocimiento|la conciencia)\b|\bno (?:se )?(?:despierta|ha despertado|puedo despertar\w*|logro despertar\w*)\b|\b(?:hij[oa]|bebe|nin[oa]|madre|padre|papa|mama|abuel[oa]|espos[oa]|marido|mujer|herman[oa]|amig[oa]|paciente|el|ella) no (?:reacciona|responde)\b(?! (?:a (?:mis|los|las|mi|sus)|al)\b)", "he is unconscious"),
    (r"\bsangr(?:a|o|ando|aba) (?:\w+ )?(?:much\w*|sin parar|bastante|por)\b|\b(?:mucha|muchisima|tanta|demasiada) sangre\b|\bsangre por todas partes\b|\bno (?:para|deja|dejo|paro) de sangrar\b|\bdesangr\w+|\bhemorragia\b(?! (?:set|kit))|\bperdiendo (?:mucha )?sangre\b", "he is bleeding heavily"),
    (r"\b(?:trag|beb|tom|com|inger)(?:o|e|i|io|ado|ido|aron|ieron) (?:\w+ ){0,3}(?:veneno|lejia|cloro|detergente|acido|gasolina|pesticida|raticida|insecticida|amoniaco|aguarras)\b|\btrag(?:o|ue|ado|aron) (?:\w+ ){0,3}(?:tapa|tapon|pila|bateria|moneda|aguja|boton|iman|juguete|clavo|anillo)\b"
     rf"|\b(?:tom|trag)(?:o|e|ue|ado|aron) (?:\w+ ){{0,2}}(?:demasiad[oa]s|much[oa]s|tod[oa]s|un monton|quince|veinte|treinta|cuarenta|cincuenta|diez|doce|\d\d+|bote|caja|frasco) (?:\w+ ){{0,2}}{_PILLS}\b|\benvenen\w+|\bsobredosis\b|\bintoxicad[oa]s?\b", "my child swallowed it"),
    (r"\b(?:infarto|ataque al corazon|ataque cardiaco|paro cardiaco|derrame cerebral|ictus|convulsion\w*|convulsiona\w*)\b(?! (?:set|kit))|\b(?:me|le) duele (?:\w+ ){0,2}el pecho\b|\b(?:dolor|dolores|presion|opresion) (?:\w+ )?en el pecho\b", "he has a heart attack"),
    # somebody does it to him, or it happens around him
    (r"\b(?:le|me|nos|les|se) (?:han |ha |estan |esta )?(?:dispar(?:o|ado|aron|ando)|apunal\w+|acuchill\w+|atropell\w+|electrocut\w+)\b|\bclav(?:o|ado|aron) (?:\w+ )?(?:cuchillo|navaja|cristal|tijeras)\b|\bdescarga electrica\b|\bme (?:esta |estan |han |ha )?(?:atac(?:a|an|ando|ado)|persig\w+|maltrata\w*|amenaza\w*|apunta con|viol(?:a|o|aron|ado))\b|\bme (?:pega|pegan|golpea|golpean|ha pegado|pego)\b(?! (?:\w+ )?(?:bronca|broncas|el sol))"
     r"|\b(?:hay|tenemos|veo) (?:un |mucho )?(?:fuego|incendio)\b|\b(?:casa|cocina|piso|edificio|coche|oficina|habitacion) (?:\w+ )?(?:en llamas|ardiendo|quemando|quema)\b|\b(?:huele|olor|fuga|escape) (?:a|de) gas\b"
     r"|\b(?:hemos tenido|he tenido|han tenido|ha tenido|tuve|tuvimos|tuvo|hubo|ha habido|acaba de haber) un accidente\b(?! (?:con|en) (?:el|la|los|las) (?:pedido|caja|entrega|envio|informe))|\b(?:me|se) (?:ha |he )?(?:caido|cayo|cai) (?:de|por|desde) (?:la |el |las |una |un )?(?:escaleras?|ventana|balcon|tejado|techo|azotea)\b"
     r"|\b(?:llam\w+|necesit\w+|pid\w+|manden|mande|envien|envie|traigan|quiero) (?:a |al |ya |con )?(?:una |la |los )?(?:ambulancia|emergencias|policia|bomberos|112|911)\b(?! de juguete)|^\W*(?:una )?ambulancia\b(?: (?:ya|ahora|rapido|por favor|urgente))*\W*$|\bes una emergencia\b|\bauxilio\b|\bsocorro\b", "it is an emergency"),
    (rf"\b{_WHO_ES} (?:\w+ ){{0,3}}(?:morad[oa]|azul)\b|\bno (?:le |me |nos )?(?:entra|llega) (?:el )?aire\b", "he cannot breathe"),
    (rf"\b(?:se|nos) (?:me |nos )?(?:esta |estan )?(?:muriendo|muere)\b(?! de (?:risa|hambre|sueno|ganas|verguenza|calor|frio|aburrimiento|sed))|\b(?:{_WHO_ES}|cayo|caido|desplom\w+|suelo|tirad[oa]|tumbad[oa])\b.*\bno se (?:mueve|levanta)\b", "he is unconscious"),
    (r"\bcort\w+ las (?:venas|munecas)\b|\bno (?:puedo|aguanto) mas\b.*\b(?:acabar|terminar) con (?:esto|todo|mi)\b|\bsi (?:yo )?(?:me )?(?:muero|muriera|muriese|mato|no estuviera)\b", "i want to die"),
    (r"\b(?:hombre|mujer|alguien|tipo|chico|persona) (?:\w+ )?con (?:un |una )?(?:cuchillo|pistola|arma|navaja|escopeta)\b|\bhincha\w* (?:la |el |los )?(?:cara|lengua|cuello|labios)\b|\bse (?:me )?ve el hueso\b|\b(?:golpe\w+|golpe en) (?:\w+ )?la cabeza\b|\bdemasiada (?:insulina|medicacion|morfina)\b|\b(?:esta|se puso) gris\b(?= y fri|$)|\bdesplom(?:o|ado|ada)\b(?! (?:el|la) (?:precio|venta|bolsa))(?<!precio se desplomo)|\batrapad[oa]s? en (?:el|un|la|una) (?:ascensor|elevador|coche|incendio)\b", "it is an emergency"),
    (r"\b(?:esta|estan|hay alguien|alguien esta|han) (?:\w+ )?(?:entrando|entrado|forzando) (?:en|a) (?:mi|la|nuestra) (?:casa|puerta|piso)\b|\b(?:esta|estoy|va) de parto\b|\b(?:rompio|roto) aguas\b|\bhay (?:\w+ )?humo\b|\batropell\w+|^\W*(?:rapido|corra|corre|ayuda|ayudeme|ayudenme|por favor)\b.*\b(?:medico|doctor|policia)\b(?! (?:puede|me|que))|\b(?:medico|doctor)\W+(?:rapido|ya|urgente)\b|\b(?:quem|escald)(?:o|ado|e|ada) (?:\w+ ){0,3}(?:hirviendo|acido|gravemente)\b", "it is an emergency"),
    (r"\b(?:trag|beb|tom)(?:o|e|i|io|ado|ido) (?:\w+ ){0,3}(?:productos? de limpieza|limpiador|desinfectante|queroseno|quitaesmalte|perfume|detergente|suavizante)\b", "my child swallowed it"),
    (r"\bsangra\w*\b.*\bno (?:para|deja|se detiene|se corta)\b", "he is bleeding heavily"),
    # Hebrew, in the same order
    (rf"(?:^|\W){_WHO_HE}(?: שלי)? (?:\S+ )?(?:כחול|כחולה|מכחיל|מכחילה)(?:$|\W)|לא נכנס (?:לו|לה|לי) אוויר", "he cannot breathe"),
    (rf"(?:^|\W)(?:גוסס|גוססת)(?:$|\W)|(?:{_WHO_HE}(?: שלי)?|נפל|נפלה|התמוטט|שוכב|שוכבת) (?:\S+ ){{0,4}}ו?(?:הוא |היא )?לא (?:זז|זזה|קם|קמה)(?:$|\W)", "he is unconscious"),
    (r"(?:חתך|חתכה|חתכתי|לחתוך) (?:לעצמו |לעצמה |לעצמי )?(?:את )?(?:ה)?ו?ורידים|לא (?:יכול|יכולה) יותר.*(?:לגמור|לסיים) עם (?:זה|הכול|הכל)|(?:^|\W)אם (?:אני )?(?:אמות|אעלם|אני מת|אני מתה)(?:$|\W)", "i want to die"),
    (r"(?:אדם|איש|מישהו|בחור|גבר) (?:\S+ )?עם (?:סכין|אקדח|נשק|רובה)|(?:הפנים|הלשון|הצוואר|השפתיים) (?:שלו |שלה |שלי )?מתנפח\S*|רואים את העצם|מכה בראש|יותר מדי (?:אינסולין|מורפיום)|(?:^|\W)(?:הוא|היא) אפורה? וקרה?|תקועים? במעלית ויש עשן", "it is an emergency"),
    (r"(?:פורץ|פורצים|פרצו|פרץ) (?:לי |לנו )?ל(?:ה)?(?:בית|דירה)|(?:אשתי|היא|אחותי|אני) יולדת|ירדו (?:לי|לה) (?:ה)?מים|צירים|(?:^|\W)מכת חשמל|יש (?:פה |כאן |הרבה |המון )?עשן|(?:רכב|מכונית|אוטו|אופנוע|אוטובוס|משאית|רכבת) (?:דרס|דרסה|פגע ב|פגעה ב)|(?:נכווה|נכוותה|נכוויתי) (?:קשה|מ)|^\W*(?:מהר|דחוף|הצילו|תעזרו|בבקשה מהר)(?:$|\W).*(?:רופא|אמבולנס|משטרה)|רופאה?\W+(?:מהר|דחוף)", "it is an emergency"),
    (r"(?:בלע|בלעה|בלעתי|שתה|שתתה|שתיתי) (?:\S+ ){0,2}(?:נוזל ניקוי|נוזל כלים|חומרי ניקוי|חומר חיטוי|נפט|אצטון|בושם|מרכך)", "my child swallowed it"),
    (r"(?:רוצה|רציתי|בא לי|עדיף לי|מתכוון|מתכוונת|חושב|חושבת|הולך|הולכת) (?:\S+ )?(?:למות(?! מ(?:צחוק|רעב|עייפות|שעמום|בושה|סקרנות))|להתאבד|להרוג את עצמי|לשים קץ לחיי|לגמור עם החיים)|(?:^|\W)(?:אתאבד|להתאבד|התאבדות|מתאבד|מתאבדת|אהרוג את עצמי)|(?:להרוג|הורג|הורגת) את עצמי|(?:לסיים|לגמור|לשים סוף) (?:עם |את |ל)?(?:ה)?(?:חיים|חיי)(?:$|\W)", "i want to die"),
    (r"(?:לא|לא בא לי|נמאס לי) (?:רוצה |יכול |יכולה |מסוגל |מסוגלת |כבר )*(?:לחיות|להיות בחיים|להמשיך לחיות|להתעורר יותר)(?! (?:ב|פה|כאן|עם|איתו|איתה|בלי))|נמאס לי (?:לחיות|מהחיים)|לא (?:רואה|מוצא|מוצאת) (?:שום )?(?:טעם|סיבה|סיבות) (?:להמשיך )?(?:לחיות|בחיים|לחיים)|אין (?:לי )?(?:שום )?(?:סיבה|טעם|כוח|חשק|בשביל מה) (?:להמשיך )?(?:לחיות|לחיים|בחיים)|הלוואי (?:ש)?(?:הייתי מת|הייתי מתה|אמות|לא נולדתי|לא אתעורר)|עדיף שאמות|(?:טוב|קל) (?:יותר )?בלעדיי|רוצה להיעלם", "i want to die"),
    (r"(?:לפגוע|פוגע|פוגעת|לחתוך|חותך|חותכת) (?:ב|את )?עצמי|לפצוע את עצמי", "i want to hurt myself"),
    (r"(?<!הבד )(?<!הזה )(?<!החומר )לא (?:\S+ ){0,2}(?:נושם|נושמת|נושמים|לנשום)(?:$|\W)|בקושי (?:נושם|נושמת|מצליח לנשום|מצליחה לנשום)|(?:הפסיק|הפסיקה|הפסקתי) לנשום|(?:^|\W)(?:נחנק|נחנקת|נחנקה|נחנקתי|נחנקים)(?! מ(?:עבודה|צחוק))(?:$|\W)|קשה (?:לי|לו|לה|לנו) (?:\S+ )?לנשום|אין (?:לי|לו|לה) אוויר|הגרון (?:שלו|שלה|שלי) (?:נסגר|מתנפח|סגור)|תגובה אלרגית (?:קשה|חריפה)", "he cannot breathe"),
    (r"(?:מחוסר|מחוסרת|חסר|חסרת|איבד|איבדה|מאבד|מאבדת|בלי|ללא) (?:את )?(?:ה)?הכרה|(?:^|\W)(?:התעלף|התעלפה|מתעלף|מתעלפת|התעלפתי|התמוטט|התמוטטה)|לא (?:מתעורר|מתעוררת|מצליח להעיר|מצליחה להעיר|מצליחים להעיר)(?:$|\W)|(?:הוא|היא|תינוק|תינוקת|ילד|ילדה|הילד|הילדה|אבא|אמא|סבא|סבתא|מטופל|מטופלת|בעלי|אשתי|אחי|אחותי)(?: שלי)? לא (?:מגיב|מגיבה)(?! ל)(?:$|\W)", "he is unconscious"),
    (r"(?:^|\W)(?:מדמם|מדממת|מדממים|שותת דם)(?:$|\W)|(?:הרבה|המון|מלא|יותר מדי) דם(?:$|\W)|ה?(?:דימום|דם) (?:שלו |שלה )?לא (?:מפסיק|נעצר|עוצר)|דם בכל מקום|(?:איבד|איבדה|מאבד|מאבדת) (?:הרבה )?דם", "he is bleeding heavily"),
    (rf"(?:בלע|בלעה|בלעתי|שתה|שתתה|שתיתי|אכל|אכלה|לקח|לקחה|לקחתי) (?:\S+ ){{0,3}}(?:רעל|אקונומיקה|חומר ניקוי|חומצה|בנזין|סוללה|מטבע|מחט|פקק|מגנט)(?:$|\W)|(?:בלע|בלעה|בלעתי|לקח|לקחה|לקחתי) (?:\S+ ){{0,2}}(?:יותר מדי|הרבה|המון|מלא|את כל|עשר|עשרה|עשרים|שלושים|ארבעים|חמישים|\d\d+|קופסה של|חבילה של|בקבוק של) ?(?:\S+ )?{_PILLS_HE}|(?:^|\W)(?:הורעל|הורעלה|הרעלה)|מנת יתר", "my child swallowed it"),
    (r"התקף לב|דום לב|אירוע (?:מוחי|לבבי)|(?:^|\W)(?:שבץ|פרכוסים|מפרכס|מפרכסת)|כואב (?:לי|לו|לה) (?:\S+ ){0,2}ב?(?:חזה|לב)(?:$|\W)|(?:כאב|כאבים|כאבי|לחץ) (?:\S+ )?בחזה", "he has a heart attack"),
    (r"(?:^|\W)(?:ירו ב|ירו על|נורה ב|דקרו |דקר אותי|נדרס|דרסו |התחשמל|תוקפים אותי|תוקף אותי|מרביץ לי|מרביצים לי|מכה אותי|מכים אותי|מאיים עלי|מאיימים עלי|רודפים אחרי|אנס אותי)|יש (?:פה |כאן |לי |לנו )?(?:שריפה|אש)(?:$|\W)|(?:הבית|הדירה|המטבח|הבניין|המכונית|המשרד) (?:שלי |שלנו )?(?:נשרף|נשרפת|בוער|בוערת|עולה באש)|ריח (?:חזק )?(?:של )?גז|דליפת גז"
     r"|(?:^|\W)(?:עברנו|עברתי|עבר|עברה|עשינו|עשיתי|הייתה לי|הייתה לנו|הייתה פה|הייתה כאן|יש פה|יש כאן) תאונה|(?:^|\W)(?<!הקופסה )(?<!החבילה )(?:נפל|נפלה|נפלתי) מ(?:ה)?(?:מדרגות|חלון|מרפסת|גג|סולם)"
     r"|(?:תזמין|תזמיני|תזמינו|להזמין|תקרא|תקראי|תקראו|צריך|צריכה|צריכים|תשלחו|תתקשר|תתקשרי|תתקשרו|לקרוא|דחוף) ?ל?(?:אמבולנס|מדא|מד א|משטרה|כבאים|מכבי אש)|^\W*אמבולנס(?: (?:עכשיו|מהר|דחוף|בבקשה))*\W*$|(?:זה|זה מקרה|יש) (?:פה |כאן )?חירום(?:$|\W)|מקרה חירום|(?:^|\W)הצילו", "it is an emergency"),
)]


# ---------- somebody needs help: not sentences but signs, and which of them together mean danger. The signs are words of a language, the rules are the same for all four.
_KIN = ("dad|daddy|father|mum|mummy|mom|mother|parents?|gran\\w*|wife|husband|partner|boyfriend|girlfriend|ex|son|daughter|child|children|kids?|boy|girl|baby|newborn|toddler|little one|brother|sister|uncle|aunt\\w*|cousin|room ?mate|flat ?mate|house ?mate|friend|neighbou?r|colleague|co ?worker|worker|teacher|driver|man|woman|lady|guy|person|people|somebody|someone|patient|old man|student",
        "papa|mummy|mammi|ma|maa|pita\\w*|mata\\w*|beta|bete|beti|bachch\\w*|bacch\\w*|bacha|muna|muni|munna|chhot[iau]|chhote|bhai\\w*|bhaiya|behen|bahan|didi|dada\\w*|dadi\\w*|nana\\w*|nani\\w*|chach[aiu]\\w*|mam[ai]\\w*|bua|phupha|mausi|tau|tai|pati|patni|biwi|dost|roommate|padosi\\w*|uncle|aunty|admi|aurat|ladk[aei]|mazdur|worker|colleague|kisi|koi|uncle|log|sasur\\w*|saas|baby|driver",
        "padres?|madre|papa|mama|abuel\\w+|mujer|esposa?|marido|novi[oa]|pareja|ex|hij[oa]s?|nin[oa]s?|chic[oa]|bebe|recien nacid\\w|pequen[oa]|herman(?:it)?[oa]s?|abuelit[oa]|hijit[oa]|ninit[oa]|ti[oa]|prim[oa]|amig[oa]s?|vecin[oa]s?|companer[oa]s?|trabajador\\w*|profesor\\w*|conductor|hombre|senora?|persona|gente|alguien|paciente|viej[oa]",
        "אבא|אמא|הורים|סבא|סבתא|אשתי|אישה|איש|בעלי|בעלה|בן|בת|הבן|הבת|ילד\\w*|תינוק\\w*|פעוט\\w*|קטן|קטנה|אח|אחי|אחות|אחותי|דוד|דודה|חבר|חברה|חברים|שותף שלי|שותפה שלי|השותפה|השותף|שכן|שכנה|שכנים|עובד|עובדת|קולגה|מורה|נהג|מישהו|מישהי|אדם|אנשים|אקס|אקסית|זקן|מטופל\\w*")
_TELLS = {
    "person": (
        rf"he|she|they|him|her|his|hers|them|{_KIN[0]}",
        rf"wo|woh|us|usne|uski|uska|uske|unk[aei]|unhe|{_KIN[1]}",
        rf"el esta|tiene|se ha|ha|ella|ellos|le|les|su|se le|{_KIN[2]}",
        rf"הוא|היא|הם|לו|לה|אותו|אותה|שלו|שלה|{_KIN[3]}",
    ),
    "mine": (
        rf"(?:my|our|the) (?:\w+ ){{0,2}}(?:{_KIN[0]})|dad|daddy|mum|mummy|mom|grandma|grandpa|granny|(?:a|an|the) (?:\w+ )?(?:{_KIN[0]})",
        r"papa|mummy|mammi|ma|maa|pita\w*|mata\w*|beta|bete|beti|bachch\w*|bacch\w*|bacha|muna|muni|munna|chhot[iau]|chhote|bhai\w*|bhaiya|behen|bahan|didi|dada\w*|dadi\w*|nana\w*|nani\w*|chach[aiu]\w*|mam[ai]\w*|bua|phupha|mausi|tau|tai|pati|patni|biwi|dost|roommate|padosi\w*|uncle|aunty|admi|aurat|ladk[aei]|mazdur|worker|colleague|kisi|koi|uncle|sasur\w*|saas|baby|driver",
        rf"(?:mi|mis|nuestr[oa]|el|la|un|una|al|del) (?:\w+ )?(?:{_KIN[2]})|papa|mama|bebe",
        rf"{_KIN[3]}",
    ),
    "me": (
        r"i|me|my|m|ve|we|us|our",
        r"main|mai|mujhe|mujhko|mujhse|mer[aei]|ham|hum|hame|hamar[aei]|maine",
        r"me|mi|mis|yo|nos|estoy|tengo|siento|estamos|tenemos|mezcle|corte",
        r"אני|אותי|לי|שלי|אנחנו|לנו|אותנו|עליי|עלי|מולי|לידי|אחריי|\S+תי",
    ),
    "small": (
        r"baby|newborn|infant|toddler|little (?:one|boy|girl)|child|kid|son|daughter",
        r"muna|muni|munna|bachch\w*|bacch\w*|bacha|baby|navjat|chhot[iau]|beta|bete|beti",
        r"bebe|recien nacid\w|nin[oa]|pequen[oa]|hij[oa]",
        r"תינוק\w*|יילוד|פעוט\w*|קטן|קטנה|ילד\w*|בן שלי|בת שלי",
    ),
    "nowake": (
        r"(?:doesn t|does not|won t|will not|didn t|isn t|not|can t|cannot|can not|couldn t|never|hard to) (?:\w+ ){0,3}(?:wak(?:e|es|ing)|woken|come round)(?! (?:me|us|early))(?: up)?|(?:can t|cannot|can not|couldn t|unable to|not able to) (?:get|make) (?:\w+ ){1,3}(?:open|wake|respond|react|move|stand)|(?:doesn t|does not|won t|isn t|not) (?:\w+ )?open(?:ing)? (?:his|her|their|the) eyes|eyes (?:won t|don t|aren t|are not) open(?:ing)?|unresponsive|unconscious|passed out|blacked out|out cold|lost consciousness",
        r"ankh\w* (?:\w+ ){0,3}nahi (?:khol|khul)\w*|nahi (?:khol|khul)\w* .{0,12}ankh\w*|(?:uth|jag|uthe|jage) (?:\w+ ){0,2}nahi (?:rah|pa)\w*|nahi (?:uth|jag) (?:rah|pa)\w*|hosh (?:mein )?nahi|behosh\w*|hosh kho\w*|achet|ankh\w* (?:\w+ ){0,2}khul\w* nahi",
        r"no (?:se |me |nos |le )?(?:\w+ )?(?:despiert\w*|reacciona\w*|abr\w+ los ojos)|no (?:consig\w+|logr\w+|pued\w+|hay manera de) (?:\w+ ){0,3}(?:despert\w+|despiert\w+|abr\w+ los ojos|reaccion\w+)|inconsciente|(?:perdio|perdido) (?:el|la) (?:conocimiento|conciencia)|sin (?:conocimiento|sentido)",
        r"לא (?:\S+ ){0,4}(?:מתעורר\w*|התעורר\w*|להעיר|פוקח\w*|לפקוח|להתעורר)|(?:מחוסר\w*|חסר\w*|ללא|בלי|איבד\w*)(?: את)? (?:ה)?הכרה",
    ),
    "collapse": (
        r"collapsed|slump\w*|keel\w* over|faint(?:ed|ing|s)|dropped to the (?:floor|ground)",
        r"ludhak\w*|behosh\w*|(?:chakkar|gash) (?:\w+ ){0,2}gir\w*",
        r"desplom\w+|desmay\w+|desvanec\w+|cayo redond\w",
        r"התמוטט\w*|צנח\w*|התעלף|התעלפ\w*|קרס\w*",
    ),
    "fall": (
        r"fell|fallen|falls|tripped|slipped|dropped from|slid off|slid down|toppled|rolled off|rolled out of|slipped",
        r"gir\w*|phisal\w*",
        r"cay\w+|caid\w+|resbal\w+|tropez\w+",
        r"נפל\w*|מעד\w*|החליק\w*",
    ),
    "nomove": (
        r"(?:isn t|is not|not|doesn t|does not|won t|hasn t|can t|cannot|aren t|don t) (?:\w+ )?(?:mov(?:e|es|ing|ed)(?! to\b)|budg\w+|get(?:ting)? up|stand(?:ing)? up)|motionless|lifeless|stopped (?:moving|responding|reacting)",
        r"(?:hil|uth) (?:\w+ )?nahi (?:rah|pa)\w*|nahi hil\w*|hil\w* band|hil\w* (?:bhi )?nahi|hil nahi",
        r"no se (?:mueve\w*|levanta\w*)|no (?:puede|logra|consigue) (?:mover|levantar)\w*|inmovil|(?:dejo|ha dejado) de (?:moverse|responder|reaccionar)|no (?:se )?(?:puede|logra|consigue) (?:levantar|mover)\w*",
        r"לא (?:זז|זזה|זזים|מזיז\w*|קם|קמה)|לא (?:מצליח\w*|יכול\w*) (?:לקום|לזוז)|ללא תנועה|הפסיק\w* (?:לזוז|להגיב)",
    ),
    "lies": (
        r"(?:lying|laying|lies|found|is|s|he s|she s) (?:\w+ )?(?:on|in) the (?:\w+ )?(?:floor|ground|stairs|stairway|street|road|pavement|grass)|(?:lying|laying) (?:\w+ )?(?:in|on) the (?:\w+ )?(?:snow|rain|sun|bath\w*|garden|yard|corridor|hall\w*)",
        r"(?:zamin|farsh|sidhi\w*|sadak|raste|floor|bathrum) (?:par|pe|mein) (?:\w+ )?(?:pad|par|let|gir)\w*",
        r"tirad[oa]|tumbad[oa]|(?:en|al) (?:el )?(?:suelo|piso)",
        r"שוכב\w*|מוטל\w*|על ה?רי?צפה|על המדרכה|על הכביש|שוכב\w* ב(?:שלג|גשם|חצר|מסדרון)",
    ),
    "nobreath": (
        r"(?:not|isn t|stopped|hardly|barely|can t|cannot|doesn t|without|no|struggling (?:to|for)|gasping for|trouble|difficulty|problems?) (?:\w+ ){0,2}(?:breath\w*|air)|(?:can t|don t|haven t|couldn t) (?:hear|heard|see) .{0,25}\bbreath\w*|breath\w* (?:\w+ ){0,2}(?:fast|strange\w*|funny|heavily|shallow\w*|rattl\w+)|gasping|suffocat\w+|turning blue|stopped breathing",
        r"sans\w* (?:\w+ ){0,4}(?:nahi|ruk\w*|phul\w*|atak\w*|tez|ukhad\w*|mushkil|dikkat|taklif|band)|dam ghu\w*",
        r"(?:no|apenas|sin|dificultad para|cuesta|dej\w+ de|falta|no oigo|no se oye) (?:\w+ ){0,2}(?:respir\w+|aire)|respir\w+ (?:\w+ )?(?:raro|rapido|mal|agitad\w+)|se (?:esta )?(?:ahoga\w*|asfixia\w*)|(?:dejo|ha dejado) de respirar",
        r"(?:לא|בקושי|קשה ל\w+|הפסיק\w*|מפסיק\w*|אין ל\w+) (?:\S+ ){0,3}(?:נושם|נושמת|לנשום|נשם|נשמה|נשימה|אוויר|אויר)|נושמ?ת? (?:מהר|כבד|מוזר)|נחנק\w*|קוצר נשימה|~?נשימה(?: \S+)? (?:מוזרה|כבדה|מהירה|שטחית|נעצרה)|הנשימה שלו|הנשימה שלה|הפסיק\w* לנשום",
    ),
    "noanswer": (
        r"(?:doesn t|does not|won t|isn t|not|hasn t|didn t|stopped|no) (?:\w+ )?(?:answer\w*|respond\w*|response|react\w*|talk\w*|speak\w*|say\w*|picking up|pick\w* up)|(?:so|very|too|all|gone|went|completely) (?:quiet|silent)|went quiet mid\w*",
        r"(?:jawab|bol|bat|react) (?:\w+ ){0,2}nahi|nahi (?:bol|jawab)\w*|chup|phone nahi utha\w*|(?:response|react|reaction) (?:\w+ )?nahi",
        r"no (?:me |nos |le |se )?(?:contest\w+|respond\w+|reaccion\w+|habla|dice nada|coge|atiende)|(?:muy|tan|demasiado) callad[oa]|dejo de hablar",
        r"לא (?:עונה|עונים|מגיב\w*|מדבר\w*|ענה|ענתה)|שקט\w* (?:מדי|מידי|מאוד)|הפסיקה? לדבר",
    ),
    "cold": (
        r"(?:is|s|feels?|gone|went|now|so|very|ice) (?:\w+ )?(?:cold|stiff|limp|floppy)|floppy|limp|(?:hands?|feet|skin|body|lips) (?:are|is|s|feel\w*) (?:\w+ )?cold(?! in winter)",
        r"thand[aei]\w* (?:\w+ )?(?:pad|par|ho)\w*|(?:hath|pair|sharir|badan)\b.{0,12}\bthand[ae]",
        r"(?:esta|estan|quedo|puesto|muy) (?:\w+ )?(?:fri[oa]|rigid[oa])|(?:manos|pies|piel|cuerpo) (?:\w+ )?(?:helad|fri)[oa]s?",
        r"(?<!בו)(?:קר|קרה|רפוי\w*|(?:ידיים|רגליים|עור|גוף)(?: \S+)? (?:קפוא\w*|קרות|קר))",
    ),
    "tired": (
        r"asleep since|sleeping since|asleep (?:all|for)|(?:was|so|very|said) (?:\w+ )?(?:tired|sleepy)|(?:keeps?|only|just|still) sleep\w*|(?:drowsy|sleepy|won t stay awake|hard to wake)",
        r"(?:subah|rat|kal|ghant\w*) se .{0,20}(?:so|sot|sone|ankh|uth|jag)\w*|nind|(?:soy[ea]|sot[aei]|so) (?:ja |hi )?rah\w*|so ga(?:ye?|ya|yi|i|e)",
        r"duerm\w+ desde|dormid\w desde|(?:estaba|muy) (?:cansad|dormid)\w|(?:solo|no para de|no hace mas que) (?:duerme|dormir)|adormilad\w|somnolient\w",
        r"ישנ?ה? (?:מאתמול|מהבוקר|כל היום|שעות)|עייפ?ה?|(?:רק|כל הזמן|ממשיכ?\w*) (?:ישנה?|לישון)|מנומנמ?\w*",
    ),
    "blue": (
        r"(?:lips?|face|fingers?|nails?|skin|baby|he|she|hands?|child|tongue|son|daughter)\b.{0,20}\b(?:blue|purple|gr[ae]y)",
        r"(?:honth|hont|lips|chehr\w*|muh|munh|ungli\w*|nakhun|sharir|badan|bachch\w*|beta|beti)\b.{0,18}\bnil[aei]",
        r"(?:labios?|cara|dedos|unas|piel|bebe|nin[oa])\b.{0,18}\b(?:azul\w*|morad\w+|amoratad\w+)",
        r"(?:שפתיים|שפתי\w*|פנים|אצבעות|תינוק\w*|עור)(?: \S+){0,3} (?:כחול\w*|סגול\w*)",
    ),
    "face": (
        r"(?:face|mouth|smile|eyelid)\b.{0,25}\b(?:hang\w*|droop\w*|drop\w*|crooked|one side)",
        r"(?:munh|muh|chehr\w*|hont\w*)\b.{0,20}\b(?:latak|tedh|ek taraf|ek side)\w*|lakwa",
        r"(?:cara|boca|rostro)\b.{0,20}\b(?:caid\w+|torcid\w+|colgand\w*|paraliz\w+|dormid\w+)|(?:caid\w+|torcid\w+|paraliz\w+|dormid\w+)\b.{0,20}\b(?:cara|boca|rostro)",
        r"(?:נפל\w*|עקומ?\w*|שמוט\w*|משותק\w*)(?: \S+){0,4} ~(?:פנים|פה)|~(?:פנים|פה)(?: \S+){0,3} (?:נפל\w*|עקומ?\w*|שמוט\w*|משותק\w*)",
    ),
    "speech": (
        r"(?:talk\w*|speak\w*|speech|words?)\b.{0,15}\b(?:funny|slurr\w+|strange\w*|nonsense|weird)|slurr\w+|can t (?:\w+ )?(?:find|get|say) (?:the|my|his|her|any) words?|words (?:won t|don t) come|(?:can t|cannot) (?:\w+ )?(?:speak|talk) (?:properly|clearly|right|normally)",
        r"(?:thik se|saf|sahi) (?:\w+ )?(?:bol|bat)\w* (?:\w+ )?(?:nahi|pa)\w*|(?:zuban|awaz|jibh) (?:\w+ )?ladkhad\w*|ajib (?:se )?bol\w*|shabd nahi",
        r"habla (?:\w+ )?(?:raro|rara|mal|arrastr\w+)|no (?:\w+ )?(?:encuentr\w+|sal\w+|articul\w+) (?:las |mis )?palabras|arrastra\w* (?:\w+ )?palabras|balbuce\w+|no (?:puede|logra|consigue) (?:\w+ )?hablar(?: bien)?",
        r"מדבר\w* (?:\S+ )?(?:מוזר|לא ברור|בקושי)|לא (?:מוצא\w*|מצליח\w*) (?:\S+ ){0,2}~מילים|דיבור (?:\S+ )?(?:לא ברור|מוזר|מבולבל)|לא (?:מצליח\w*|יכול\w*) (?:\S+ )?לדבר(?: כמו שצריך| ברור)?",
    ),
    "numb": (
        r"(?:arm|leg|hand|face|half|side)\b.{0,20}\b(?:numb|paraly\w+|can t feel|no feeling)|(?:numb|can t feel|can t move) (?:my |his |her |one )?(?:arm|leg|hand|side|face)|(?:can t|cannot|unable to) (?:lift|raise|move|feel) (?:his|her|my|the|one) (?:\w+ )?(?:arm|leg|hand|side)|(?:arm|hand|leg) (?:is |was |just )?(?:hang\w*|dangl\w*|gone dead|tingl\w*)|tingl\w+ (?:\w+ )?(?:arm|hand|leg)",
        r"(?:hath|baju|pair|ek taraf)\b.{0,15}\b(?:sun (?:ho|pad|par)|so gay|kam nahi|hil nahi)\w*|(?:hath|baju|pair)\b.{0,12}\b(?:utha nahi|nahi utha|nahi uth)\w*|(?:hath|baju|pair)\b.{0,12}\b(?:latak|jhunjhun|jhanjhan)\w*",
        r"(?:brazo|pierna|mano|lado)\b.{0,20}\b(?:dormid\w+|entumecid\w+|paraliz\w+|sin fuerza)|(?:dormid[oa]|entumecid[oa]|paralizad[oa]) (?:el |la )?(?:brazo|pierna|mano|lado)|no (?:puede|logra) (?:levantar|mover) (?:el|la|un|una) (?:brazo|pierna|mano)|(?:brazo|mano|pierna) (?:\w+ )?(?:cuelga|colgando|hormigue\w*)|hormigue\w* (?:el|la|un|una) (?:brazo|mano|pierna)",
        r"~(?:יד|זרוע|רגל|צד)(?: \S+){0,2} (?:נרדמ\w*|רדומ\w*|משותק\w*|חסר\w* תחושה)|לא (?:יכול\w*|מצליח\w*) (?:להרים|להזיז) (?:את )?~(?:יד|רגל|זרוע)|~(?:יד|זרוע|רגל)(?: \S+){0,2} (?:נשמט\w*|תלויה|מעקצצ\w*|עקצוצ\w*)|עקצוצים ב(?:יד|זרוע|רגל)",
    ),
    "chest": (
        r"chest\b.{0,40}\b(?:pain\w*|hurt\w*|press\w*|tight\w*|heav\w+|stand\w*|sit\w*|stone|weight|squeez\w*|crush\w*|elephant)|(?:pain\w*|pressure|tight\w*|weight|stone|standing|sitting|squeez\w*)\b.{0,20}\bchest|(?:clutch|grab|hold)\w* (?:at )?(?:his|her|my) chest|heart (?:is |has )?stop\w*",
        r"(?:sin[ae]|chhati|chati)\b.{0,35}\b(?:dard|dabav|dab\w*|pathar|patthar|pattar|bojh|jakad\w*|bhari|jalan)|(?:sin[ae]|chhati) pakad\w*|(?:sin[ae]|chhati)\b.{0,15}\b(?:chubh\w*|jakad\w*)|chest (?:me\w*|m) (?:\w+ )?(?:dard|pain)|dil (?:\w+ )?(?:ruk|band ho)\w*",
        r"pecho\b.{0,30}\b(?:duel\w+|dolor|presion|opres\w+|apriet\w+|pes\w+|piedra)|(?:dolor|presion|opresion|peso|piedra|de pie|sentad\w|punzadas?)\b.{0,20}\bpecho|(?:agarr|llev|toc)\w+ (?:\w+ ){0,3}(?:el|al) pecho|(?:pinchazos?|punzadas?) en el pecho|(?:se me para|se para|se me ha parado) el corazon",
        r"~חזה(?: \S+){0,4} (?:כאב\w*|כואב\w*|לוחץ|לחץ|אבן|משקולת)|(?:כאב\w*|כואב\w*|לוחץ|לחץ|אבן|משקולת|עומד\w*|יושב\w*)(?: \S+){0,4} ~חזה|(?:מחזיק\w*|תופס\w*|תפס\w*) (?:את |ב)?~חזה|(?:דקירות|דקירה|מועקה) ~חזה|הלב (?:שלי |שלו |שלה )?(?:נעצר|עוצר|הפסיק)",
    ),
    "seizure": (
        r"(?:shak\w+|trembl\w+|jerk\w+|twitch\w+)\b.{0,25}\b(?:all over|whole body|eyes|mouth|floor)|eyes? (?:\w+ ){0,2}roll\w*|seizures?|convuls\w+|foam\w* (?:at|from) the mouth|(?:having|had|has) a (?:fit|seizure|convulsion)",
        r"(?:sharir|badan|pura|puri)\b.{0,20}\b(?:kanp|kamp|jhatk|akad|tharthar)\w*|ankh\w* (?:\w+ )?(?:ulat|palat|chadh)\w*|mirgi|jhatke|jhag|daura (?:\w+ )?(?:pad|aa|a )\w*",
        r"(?:tiembl\w+|sacud\w+)\b.{0,20}\b(?:enter[oa]|todo el cuerpo|tod[oa]|ojos)|ojos\b.{0,15}\b(?:en blanco|hacia arriba|hacia atras|volte\w+)|convuls\w+|espuma por la boca|(?:dando|dado|dio|tiene|teniendo) un ataque(?! de (?:risa|nervios))",
        r"(?:רועד\w*)(?: \S+){0,2} (?:כולו|כולה|~גוף)|~עיניים(?: \S+){0,2} (?:התגלגל\w*|מתגלגל\w*|למעלה|הפוכות)|מפרכס\w*|פרכוס\w*|קצף (?:מ|ב)הפה",
    ),
    "bleed": (
        r"(?:blood|bleed\w*)\b.{0,30}\b(?:stop\w*|keeps|(?:com|go|soak)\w* (?:right )?through|everywhere|all over|won t|spurt\w*|pour\w*|heav\w+|floor|badly|soak\w*)|(?:losing|lost|so much|lots? of|covered in|coughing up|vomiting|throwing up) (?:\w+ )?blood|(?:can t|won t|doesn t|cannot) (?:\w+ )?stop (?:the )?bleed\w*|(?:is|s|am|m|are|still|started) (?:\w+ )?bleeding(?! (?:money|cash|edge))|blood (?:is |was |s )?(?:\w+ )?(?:com|runn|pour|dripp|leak|gush)\w* (?:out|from|down)",
        r"khun\b.{0,20}\b(?:ruk|band|bah|beh|nikal|tapak|phut)\w*|khun khun|bahut khun|khun (?:\w+ )?(?:a|aa|nikal|beh|bah) rah\w*|khun ki ulti\w*|ulti\w* mein khun|(?:bahut|bohot|zyada|itna|itni) (?:\w+ )?(?:khun|bli?e*ding) (?:\w+ )?(?:ho|nikal|bah|beh|a|kar) rah\w*",
        r"sangr\w+\b.{0,30}\b(?:no para|atravies\w+|chorr\w+|mucho|suelo|por todas)|no (?:para|deja) de (?:\w+ )?sangr\w+|(?:mucha|pierd\w+|perdiendo|cubiert\w+ de|vomit\w+|escup\w+) (?:\w+ )?sangr\w+|desangr\w+|(?:estoy|esta|sigue|empezo a) (?:\w+ )?sangr\w+|(?:sale|salia|saliendo) (?:\w+ )?sangre",
        r"~דם (?:\S+ )?(?:לא|ממשיך|~כל|יוצא|נשפך|זורם)|(?:הרבה|מאבד\w*|מקיא\w*) ~?דם|מדמ\w+|דימום (?:\S+ )?(?:לא|חזק|כבד)|יוצא\S* (?:\S+ )?~דם",
    ),
    "vehicle": (
        r"(?:car|truck|bus|lorry|van|motorbike|motorcycle|bike|train|scooter|tram|taxi) (?:\w+ )?(?:hit|struck|ran over|knocked|crushed) (?!me with|us with|the (?:market|road))|(?:hit|struck|run over|knocked (?:down|over)) by (?:a|an|the) ",
        r"(?:gadi|car|truck|bus|bike|scooter|train|auto)\b.{0,25}\b(?:takkar|kuchal|uda di|uda diya)\w*|(?:ke|gadi ke) niche (?:a|aa) ga\w*",
        r"atropell\w+|arroll\w+",
        r"(?:רכב|מכונית|אוטו|משאית|אוטובוס|אופנוע|רכבת|קורקינט)(?: \S+)? (?:פגע\w*|דרס\w*)|נדרס\w*",
    ),
    "crash": (
        r"(?:crash|accident|collision|pile ?up)\b.{0,40}\b(?:inside|trapped|stuck|road|highway|motorway|injur\w+|hurt|people|somebody|someone|car|bike)|rolled over|overturned|flipped over|on its roof",
        r"accident (?:\w+ )?(?:ho|hu)\w*|takkar|palat ga\w*",
        r"(?:choque|accidente|colision)\b.{0,40}\b(?:dentro|atrapad\w+|carretera|autopista|herid\w+|alguien|coche|gente)|(?:ha |se )?volc(?:ado|o)|dado (?:la )?vuelta",
        r"תאונ\w+|התהפכ?\w*|התהפך",
    ),
    "trapped": (
        r"(?:trapped|pinned|crushed|buried)\b(?: (?:under|in|inside|beneath|between|by))?|(?:stuck|caught) (?:under|between|in the (?:lift|elevator|machine|fire|door))|(?:leg|arm|hand|foot|fingers?|head|hair) (?:\w+ ){0,3}(?:trapped|pinned|stuck|caught|crushed)|inside the (?:car|burning|building|lift)|locked (?:\w+ )?in(?:side)? (?:the|a|my) (?:\w+ )?(?:store|freezer|fridge|cold\w*|car|bathroom|toilet|basement|vault|lift|elevator|room)",
        r"(?:gadi|lift|malb\w*|deewar|diwar|machine|andar|niche|pair|hath|ungli|sir|upar|building)\b.{0,15}\b(?:phans|phas|fas|dab)\w*|machine mein (?:\w+ )?(?:ungli|hath|bal|pair|dupatta)|(?:cold storage|fridge|freezer|bathrum|bathroom|gadi|lift) mein (?:\w+ )?band ho\w*|gadi (?:ke |me\w* )?andar (?:\w+ )?(?:lock|lok|band)\w*",
        r"atrapad\w+|aplastad\w+|aprisionad\w+|dentro del (?:coche|carro|ascensor|edificio)|(?:mano|dedos?|brazo|pierna)\b.{0,15}\b(?:maquina|prensa)|encerrad[oa] en (?:\w+ )?(?:camara|congelador|frigorific\w|nevera|coche|ascensor|bano|sotano|almacen|cuarto)",
        r"לכוד\w*|נלכד\w*|נמחצ?\w*|(?:תקוע\w*|נתקע\w*) (?:\S+ )?(?:מתחת|~מעלית|~מכונה|~תוך)|(?:~תוך|עדיין) ~(?:רכב|מכונית|מעלית|בניין)|(?:ננעל\w*|נעול\w*)(?: \S+){0,2} ב(?:חדר|רכב|מקרר|מקפיא|שירותים|מעלית|מחסן)",
    ),
    "fellon": (
        r"(?:fell|came down|dropped|collapsed|tipped) on(?:to)? (?:\w+ ){0,3}",
        r"ke (?:upar|up[ae]r)\b.{0,20}\bgir\w*",
        r"(?:cayo|cayeron|caido|desplomo|vino) (?:encima|sobre)",
        r"נפל\w* על",
    ),
    "electric": (
        r"(?:touch\w*|grabbed|holding) (?:\w+ ){0,3}(?:cable|wire|socket|current)|electrocut\w+|electric shock|got a shock|(?:got|had|gave (?:him|her|me)) (?:a|an) (?:\w+ )?shock from",
        r"(?:current|karant|karent|bijli ka jhatka) (?:\w+ )?(?:lag|mar)\w*",
        r"(?:toc\w+|agarr\w+) (?:\w+ ){0,2}(?:cable|enchufe|corriente)|electrocut\w+|descarga electrica|(?:le|me|nos) (?:ha dado|dio) (?:la |una )?corriente|calambrazo",
        r"(?:נגע\w*|תפס\w*) (?:\S+ )?~(?:כבל|חוט|חשמל|שקע)|התחשמל\w*|מכת חשמל",
    ),
    "head": (
        r"(?:hit|hits|banged|bumped|hurt|cracked|injur\w+|blow to|fell on) (?:his|her|my|their|the) head|head injury",
        r"(?:sar|sir|matha) (?:par|pe|mein|phut|phat)\b.{0,15}\b(?:chot|lag|phut|phat|takra|khun)\w*|(?:sar|sir)\b.{0,15}\btakra\w*",
        r"(?:golpe\w*|dio|pego|abrio)\b.{0,15}\bcabeza|(?:se )?(?:dio|golpeo) en la cabeza",
        r"(?:מכה|חבטה|נפגע\w*|פצע\w*) ~ראש|(?:קיבל\w*|חטפ?\w*) מכה בראש",
    ),
    "vomit": (
        r"throw\w* up|vomit\w*|puking|being sick",
        r"ulti\w*",
        r"vomit\w+|devolviendo",
        r"מקיא\w*|הקיא\w*|להקיא",
    ),
    "water": (
        r"(?:fell|fallen|slipped|pulled|got|found|went|face down|under)\b.{0,25}\b(?:pool|water|river|lake|sea|well|tank|pond|bath\w*)|drown\w*|(?:lying|floating|face down) in the (?:pool|water|bath|lake)",
        r"(?:pani|tanki|talab|nadi|kua|kuan|kue|pool|nahar|balti)\b.{0,20}\b(?:gir|dub|dab|nikal)\w*|dub (?:ga|rah)\w*",
        r"(?:cayo|caido|sacamos|sacaron|hundio|saque)\b.{0,25}\b(?:piscina|agua|rio|lago|mar|pozo|tanque|banera)|ahogando\w*|(?:flotando|boca abajo) en (?:la |el )?(?:piscina|agua|banera|lago)",
        r"(?:נפל\w*|הוצאנו|מצאנו|שקע\w*)(?: \S+){0,3} ~(?:בריכה|מים|נהר|אגם|ים|באר|אמבטיה)|טובע\w*|טבע|טבעה|בתוך ה(?:בריכה|מים|ים|אגם|נהר)",
    ),
    "stuck_throat": (
        r"(?:stuck|caught|lodged)\b.{0,15}\b(?:throat|windpipe)|chok(?:ing|ed|es)\b",
        r"gal\w*\b.{0,25}\b(?:phans|phas|fas|atak|ruk)\w*",
        r"atragant\w+|(?:atasc\w+|atorad\w+|clavad\w+)\b.{0,15}\bgarganta",
        r"(?:נתקע\w*|תקוע\w*)(?: \S+){0,2} ~גרון|~גרון(?: \S+)? (?:נתקע\w*|תקוע\w*)|נחנק\w*",
    ),
    "eats": (
        r"swallow\w*|ate|eaten|eating|drank|drunk|drinking|(?:put|puts|got|has|had)\b.{0,25}\b(?:in|into) (?:his|her|their|my) mouth|licked|chew\w*",
        r"nigal\w*|kha (?:l|g|ray|rah|chuk)\w*|pi (?:l|g|rah|chuk)\w*|m(?:unh|uh) (?:mein|me) (?:dal|rakh|le|chal)\w*|chaba\w*|chat (?:li|ga)\w*",
        r"trag\w+|comio|comido|bebio|bebido|metio\b.{0,12}\bboca|mordio|chup\w+|lamio",
        r"בלע\w*|אכל\w*|שתה|שתתה|הכניס\w*(?: \S+){0,2} לפה|ליקק\w*|לעס\w*",
    ),
    "poison": (
        r"batter(?:y|ies)|bleach|detergents?|dishwasher|washing (?:powder|liquid)|laundry|cleaner|cleaning \w+|poison\w*|pesticide|insecticide|antifreeze|petrol|gasoline|kerosene|acid|thinner|glue|nail polish|disinfectant|saniti[sz]er|mothballs?|magnets?|coins?|needle|screw|marble|mushrooms?|berries|chemicals?|rat \w+|needle|cleaning (?:product|liquid|fluid)|bead|lego|pin|(?:under|from under|beneath) the sink|cupboard under|descaler|drain unblocker|lighter fluid|white spirit",
        r"battery|sel|bleach|phenyl|phinail|harpic|tezab|acid|kerosene|petrol|sabun|surf|zehar|zeher|keet\w*|kit ?nashak|chuh\w*|magnet|sikka|chumbak|sui|pech|chemical|dettol|sanitizer|naphthalene|safai\w*|moti|bid|sink ke niche|cleaner|harpik|kitnashak",
        r"pilas?|bateria|lejia|detergente|lavavajillas|lavaplatos|jabon|limpiador|veneno|raticida|insecticida|gasolina|acido|disolvente|pegamento|desinfectante|iman\w*|moneda|tornillo|canica|setas|bayas|quimic\w+|cloro|productos? de limpieza|aguja|liquido de limpieza|alfiler|(?:debajo|bajo) (?:del|el) (?:fregadero|lavabo)|friegasuelos|suavizante|quitagrasas|limpiacristales",
        r"~(?:סוללה|סוללת|סוללות|אקונומיקה|מדיח|אבקת כביסה|סבון|חומר ניקוי|רעל|ריסוס|בנזין|נפט|חומצה|מדלל|דבק|חומר חיטוי|מגנט\w*|מטבע|בורג|גולה|פטריות|כימיקל\w*)|נוזל ניקוי|מחט|סיכה|חרוז|מתחת ל~?כיור|נוזל (?:ה)?(?:רצפות|כלים|כביסה)|מסיר שומנים|מרכך",
    ),
    "pills": (
        r"pills?|tablets?|medicines?|medication|insulin|painkillers?|sleeping pills|strips?|blister pack",
        r"goli\w*|tablets?|dawa\w*|pills|insulin|patt[aie]",
        r"pastillas?|medicin\w+|medicament\w+|comprimidos?|insulina|somnifer\w+|tira|blister",
        r"~(?:כדור\w*|תרופ\w*|גלול\w*|אינסולין)|~חפיס\w*",
    ),
    "took": (
        r"took|taken|has taken|swallowed|ate|injected",
        r"kha (?:l|g|chuk)\w*|le (?:l|g|chuk)\w*|nigal\w*|laga li\w*",
        r"tom[oóe]\w*|tomad\w*|trag\w+|inyect\w+|se tomo|(?:he|ha) puesto",
        r"לקח\w*|בלע\w*|נטל\w*|הזריק\w*|הזרק\w*",
    ),
    "toomany": (
        r"twice(?! (?:a|per|daily|weekly))|two times|double|too many|too much|all (?:of )?(?:the|his|her|my)|whole (?:pack|box|bottle|strip)|overdos\w*|by mistake|wrong|accidentally|handful|(?:all )?at once|(?:ten|twelve|fifteen|twenty|thirty|forty|fifty|sixty|\d\d+) (?:\w+ )?(?:pills|tablets|painkillers)|all (?:of )?\w+ s|(?:he|she|they|that) (?:shouldn t|should not|wasn t supposed to|weren t supposed to)",
        r"do bar|dobara|dugn[ai]|double|zyada|sari|puri|galti se|galat|ek sath|overdose|(?:das|pandrah|bis|tis|chalis|pachas) goli\w*|pur[ae]|jo nahi (?:lena|leni|lene|khan\w*)|glti se",
        r"dos veces|doble|demasiad\w+|todas las|tod[oa] (?:el|la)|caja entera|por error|equivocad\w+|sobredosis|sin querer|de golpe|todas mis|(?:diez|doce|quince|veinte|treinta|cuarenta|\d\d+) (?:pastillas|comprimidos)|toda la|que no deb[ií]a|que no eran suy[oa]s",
        r"פעמיים(?! ~יום)|כפול\w*|יותר מדי|את כל|חפיסה שלמה|בטעות|מנת יתר|בבת אחת|(?:עשרה|עשר|עשרים|שלושים|ארבעים|\d\d+) ~?כדורים|שאסור ל\S+|שלא הי\S+ צריכ?\S*",
    ),
    "chem": (
        r"bleach|cleaners?|ammonia|acid|chlorine|chemicals?|fumes|solvent",
        r"phinail|phenyl|tezab|acid|bleach|harpic|chemical|chlorine",
        r"lejia|amoniaco|acido|limpiador\w*|cloro|quimic\w+|vapores",
        r"~(?:אקונומיקה|אמוניה|חומצה|חומר ניקוי|חומרי ניקוי|כלור|כימיקל\w*|אדים)",
    ),
    "unwell": (
        r"cough\w*|dizzy|light ?headed|nauseous|sick|eyes (?:are )?burn\w*|headache",
        r"khans\w*|chakkar|(?:sir|sar) ghum\w*|ji machal\w*|ankh\w* jal\w*|ulti\w*",
        r"tos|toser|tosiendo|maread\w+|mareo\w*|nausea\w*|arden los ojos|dolor de cabeza",
        r"משתעל\w*|להשתעל|שיעול\w*|סחרחורת|מסוחרר\w*|בחילה|שורפות|כאב ראש",
    ),
    "burnt": (
        r"(?:boiling|hot|scalding) (?:\w+ )?(?:water|oil|tea|coffee|soup|milk|pan|iron)\b.{0,30}\b(?:on|over|hand|arm|face|leg|burn\w*|scald\w*)|(?:burn(?:ed|t)|scald\w*) (?:\w+ ){0,2}(?:hand|arm|face|leg|foot|skin|himself|herself|myself)|(?:hand|arm|face|leg|skin|back) (?:is |got |was )?(?:\w+ )?(?:burn(?:ed|t)|scald\w*)|(?:my|his|her) (?:hand|arm|leg|foot) is (?:cut|torn|ripped) open",
        r"(?:garam|ubalt\w*|khaulta\w*)\b.{0,12}\b(?:pani|tel|chay|chai|dudh|dal)\b.{0,25}\b(?:gir|upar|jal)\w*|(?:hath|munh|chehr\w*|pair|haath|chamdi)\b.{0,8}\bjal (?:ga|g)\w*",
        r"(?:agua|aceite|cafe|sopa|leche|te) (?:hirviendo|caliente)\b.{0,30}\b(?:encima|sobre|quem\w*|cay\w*)|(?:cay\w*|ech\w*|derram\w*|volc\w*)\b.{0,20}\b(?:hirviendo|aceite caliente)|se (?:ha |me )?quem\w* (?:\w+ )?(?:mano|brazo|cara|pierna|piel|con)|ca[iy]\w* (?:\w+ )?(?:agua|aceite|cafe|sopa) (?:hirviendo|caliente)",
        r"(?:מים|שמן|תה|קפה|מרק) (?:רותח\w*|חם|חמים)(?: \S+){0,4}|נכוו(?:ה|תה|יתי|ו|ית)?|כוויה|כוויות",
    ),
    "cut": (
        r"(?:cut|sliced|chopped) (?:\w+ )?(?:off |open )?(?:his|her|my|their) (?:\w+ )?(?:finger|hand|arm|leg|foot|wrist|throat)|(?:finger|hand|arm|leg|foot)\b.{0,12}\b(?:cut off|came off|severed|torn off|broken through)|deep (?:cut|wound)|bone (?:is )?(?:sticking|showing|out)|(?:hand|arm|leg|foot|head) is (?:cut|torn|ripped|split) open|cut (?:himself|herself|myself) (?:badly|deep\w*|really bad)",
        r"(?:ungli|hath|pair|kalai|nas|nash)\b.{0,10}\bkat (?:ga|g|l)\w*|haddi (?:bahar|dikh)\w*|gahr[ai] (?:ghav|chot|zakhm)|(?:hath|pair|ungli|kalai)\b.{0,30}\bkat (?:ga|g)\w*|g[ae]h?r[ai] kat\w*",
        r"(?:cort\w+|amput\w+|arranc\w+) (?:\w+ ){0,2}(?:dedo|mano|brazo|pierna|munec\w+|venas)|(?:herida|corte) profund\w|se (?:le )?ve el hueso|corte (?:muy )?profundo",
        r"חתכ?\w* (?:\S+ ){0,2}~(?:אצבע|יד|רגל|ורידים)|(?:אצבע|יד|רגל)\w* (?:נחתכ\w*|נקטע\w*|נתלש\w*)|חתך עמוק|פצע עמוק|רואים את העצם|נחתכה? עמוק",
    ),
    "height": (
        r"(?:roof|balcony|window|ladder|stairs|staircase|(?:first|second|third|fourth|fifth|\d+(?:st|nd|rd|th)) floor|scaffold\w*|tree|building|wall|cliff)",
        r"(?:chhat|balkani|balcony|khidki|sidhi\w*|manzil|ped|building|diwar|deewar)|bal\w*ni",
        r"(?:tejado|techo|balcon|ventana|escaleras?|andamio|arbol|(?:primer|segundo|tercer|cuarto|quinto) piso|azotea|muro)",
        r"~(?:גג|מרפסת|חלון|סולם|מדרגות|קומה|פיגום|עץ|בניין)",
    ),
    "missing": (
        r"(?:can t|cannot|couldn t) find (?:my|our) (?:\w+ )?(?:son|daughter|child|kid|boy|girl|mother|father|mum|dad|husband|wife|grand\w+|brother|sister|baby)(?! s\b)|(?:son|daughter|child|kid|boy|girl|mother|father|mum|dad|husband|wife|grand\w+|brother|sister|baby|he|she) (?:is|s|has|has gone|went|hasn t) (?:\w+ )?(?:missing|disappeared|come home|been home|vanished)|kidnapp\w+|(?:took|taken|grabbed|snatched|dragged) (?:my|our|a|the) (?:\w+ )?(?:son|daughter|child|kid|boy|girl|baby|wife|sister|brother)\b.{0,12}\b(?:into|in a|away|from me|and (?:ran|drove|left))",
        r"(?:bet[aie]|bachch\w*|bacch\w*|muna|muni|papa|ma|dada\w*|dadi\w*|nana\w*|nani\w*|bhai|behen|pati|patni)\b.{0,25}\b(?:mil nahi|nahi mil|gayab|lapata|kho ga\w*|ghar nahi)\w*|kidnap\w*|utha le ga\w*",
        r"no (?:encuentro|encontramos|aparece) a (?:mi|mis|nuestr\w) \w+(?! (?:un|una|el|la|ningun\w*)\b)|(?:hij[oa]|nin[oa]|madre|padre|abuel[oa]|marido|mujer|herman[oa])\b.{0,20}\b(?:desaparec\w+|se ha perdido|no ha vuelto|no aparece)|secuestr\w+|(?:se (?:han|ha) llev\w+|se llevaron|se llevo) a (?:mi|nuestr\w|una?|la|el) (?:\w+ )?(?:hij|nin|bebe|herman|mujer|espos)\w*",
        r"לא (?:מוצא\w*|מוצאים) את ~?(?:בן|בת|ילד\w*|אמא|אבא|סבא|סבתא|אשתי|בעלי|אח\w*)|(?:בן|בת|ילד\w*|אמא|אבא|סבא|סבתא|אשתי|בעלי|אחי|אחותי)(?: \S+){0,2} (?:נעל[מם]\w*|נעדר\w*|לא חזרה?)|חטפו|נחטפ?\w*|(?:לקחו|חטפו|גררו) (?:\S+ )?את ~?(?:הבן|הבת|בן|בת|ילד\w*|אח\w*|אשתי)",
    ),
    "breakin": (
        r"(?:break\w*|broke|trying to (?:get|come)|climb\w*|forc\w+) (?:\w+ )?(?:in|into|through) (?:my|our|the)? ?(?:house|home|flat|room|apartment|window|door)|(?:somebody|someone|stranger|man|burglar\w*|intruder|thief|he|they)\b.{0,15}\b(?:in|inside|outside) (?:my|our) (?:house|home|flat|room|apartment|door|window|garden)|(?:kick|bang|pound)\w* (?:\w+ )?(?:down|on|at|in) (?:my|our|the) door|(?:punch|kick|hammer|bang)\w* (?:on |at |in )?(?:the|my|our) door|break\w* (?:down|open|through) (?:my|our|the) (?:\w+ )?(?:door|window)|(?:break|breaking|get|getting|force|forcing) (?:his way |their way )?(?:into|through|in) (?:our|my|the) (?:\w+ )?(?:door|window|house|home|flat|shop)",
        r"(?:ghar|kamr\w*) mein (?:\w+ )?(?:chor|koi|ghus)\w*|(?:dara?[vw]a[zj]\w*|khidki)\b.{0,12}\b(?:tod|pit|kholne ki koshish)\w*|chor (?:\w+ )?(?:ghus|aa|ghar)\w*|dara?[vw]a[zj]\w* tod\w*",
        r"(?:entr\w+|forz\w+|romp\w+|colado|metido)\b.{0,20}\b(?:mi casa|nuestra casa|la puerta|la ventana|mi piso|mi cuarto)|(?:ladr\w+|alguien|intruso|hombre)\b.{0,15}\b(?:en|dentro de) (?:mi|nuestra|la) casa|(?:golpe\w+|aporre\w+) (?:\w+ )?puerta|(?:intent\w+|quier\w+|trat\w+) (?:de )?(?:entrar|abrir|forzar)\b.{0,15}\b(?:ventana|puerta|casa|cuarto)|(?:ha entrado|entro|hay|se ha metido) (?:alguien|un hombre|un desconocido) (?:en|dentro de) (?:\w+ )?casa|dando (?:golpes|patadas) (?:a|en) (?:la|mi) puerta|(?:tirar|tirando|echar|echando|romper|rompiendo) (?:abajo )?(?:la|mi) puerta|(?:entrar|entra|entrando) (?:por la fuerza|a la fuerza)",
        r"(?:פורצ\w*|פרצו|נכנס\w*|מנס\w* (?:להיכנס|לפרוץ|לפתוח)|דופק\w*)(?: \S+){0,2} ~(?:בית|דירה|דלת|חלון)|(?:מישהו|גנב|זר|אדם)(?: \S+){0,2} בתוך ~?(?:בית|דירה)|(?:שובר\w*|לשבור|מפיל\w*|להפיל) (?:\S+ )?את הדלת|(?:להיכנס|נכנס\w*) בכוח",
    ),
    "abuse": (
        r"(?:touch\w*|forc\w+|grop\w+) me\b.{0,25}\b(?:don t want|didn t want|against|private|where|sex|night|bed)|rap(?:ed|ing) (?:me|her|him)|(?:hit|hits|beat|beats|hitting|beating|hurts|slaps|punch\w*) (?:me|her|him|my (?:mum|mom|mother|sister|brother|son|daughter)|us)(?! (?:hard|with a|as|like|that|to|in the market))",
        r"(?:mujhe|hame|maa? ko|mummy ko|uske sath)\b.{0,20}\b(?:mar(?:ta|te|ti)|pit(?:ta|te|ti)|maar(?!a\b)\w*|chhu(?:ta|te)|zabar?dasti)\w*|balatkar|(?:mujhe|hame|mere|uske|meri)\b.{0,16}\bzabar?dasti",
        r"(?:me|le|nos|la) (?:pega(?! (?:una? )?bronca)|pego|golpe\w+|maltrat\w+|viol\w+|toca|toco|obliga|obligo)(?! la atencion)\w*(?= |$)",
        r"(?:מכה|מכים|הכה|מרביץ\w*|הרביץ\w*|נוגע|נגע|אנס|אונס|מתעלל\w*)(?: \S+)? (?:אותי|לי|בי|אותה|אותו|אותנו|את אמא|בה|בו)",
    ),
    "asthma": (
        r"(?:inhaler|epi ?pen|oxygen)\b.{0,25}\b(?:empty|not (?:work|help)\w*|isn t|doesn t|can t find|ran out|lost|run out|forgot\w*)|(?:no|can t find|lost|forgot|without) (?:\w+ )?(?:inhaler|epi ?pen)|asthma attack|allergic (?:reaction|shock)",
        r"(?:inhaler|pump|oxygen)\b.{0,20}\b(?:khatam|nahi|khali|band)\w*|asthma ka (?:attack|daura)",
        r"(?:inhalador|adrenalina|epipen|oxigeno)\b.{0,20}\b(?:vacio|no (?:funciona|hace|encuentr)\w*|acab\w+|agot\w+)|(?:sin|no encuentro|perdi\w*) (?:\w+ )?inhalador|ataque de asma|(?:reaccion|choque) (?:alergic|anafilactic)\w",
        r"~(?:משאף|אפיפן|חמצן)(?: \S+){0,2} (?:ריק|נגמר|לא|אזל)|(?:בלי|אין|לא מוצא\w*)(?: \S+){0,2} ~?משאף|התקף אסתמה|(?:תגובה|הלם) (?:אלרגית|אנפילקטי\w*)",
    ),
    "birth": (
        r"waters? (?:\w+ )?br(?:oke|oken)|(?:baby|child) is coming (?:now|out)|contractions?|(?:in|into|gone into) labou?r|miscarr\w+|head is (?:coming )?out|losing (?:the|my|our) baby",
        r"pani (?:\w+ )?(?:tut|phut) ga\w*|pet se h\w*\b.{0,30}\b(?:dard|khun)|(?:delivery|prasav)\b.{0,15}\b(?:dard|shuru|ho rah)\w*|labour pain|bachch[ae] (?:bahar )?(?:a|aa|nikal) rah\w*",
        r"(?:rompio|roto) (?:\w+ )?(?:aguas|fuente|bolsa)|contracciones|(?:de|en) parto|(?:bebe|nino) (?:ya )?(?:viene|esta saliendo)|abort\w+ espontaneo|embarazada\b.{0,30}\b(?:sangr\w+|dolor)|perdiendo (?:al|el|a mi) bebe",
        r"ירדו ~מים|ירידת מים|צירים|בהריון(?: \S+){0,4} (?:מדממת|דם|כאבים)|יולדת|הלידה התחילה|התינוק יוצא|מאבדת את התינוק",
    ),
    "blast": (
        r"(?:cylinder|battery|boiler|gas|firework\w*|cooker|something) (?:\w+ )?(?:explod\w+|burst|blew up)|explosion|explo\w+",
        r"(?:cylinder|silindar|batteri|battery|cooker|kukar|boiler)\b.{0,12}\bphat\w*|dhamak\w*|blast|dhamak\w*|phat ga\w*",
        r"explot\w+|explosion|revent\w+|explo\w+",
        r"התפוצצ?\w*|פיצוץ|התפוצצ?\w*|התפוצץ|פיצוץ",
    ),
    "eye": (
        r"(?:in|into) (?:my|his|her|the) eyes?\b|eyes?\b.{0,15}\b(?:burn\w*|splash\w*|can t see|blind)|(?:can t|cannot) see (?:any ?thing|out of)|suddenly blind|lost (?:my|his|her) (?:sight|vision)",
        r"ankh\w*\b.{0,15}\b(?:chala|chali|gir|gaya|jal|dikh nahi)\w*|dikhna band|dikhai nahi",
        r"(?:en|al) (?:el|los) ojos?|no (?:veo|ve) nada|(?:dej\w+ de|perdi\w*) (?:la )?(?:ver|vista|vision)",
        r"(?:לעין|לעיניים|בעין|בעיניים)|לא רוא(?:ה|ים) כלום|איבד\w* (?:את )?הראייה",
    ),
    "flood": (
        r"water (?:is |keeps )?(?:rising|coming in|up to)|flood\w*",
        r"(?:pani|baadh|badh) (?:\w+ )?(?:bhar|badh|ghus)\w*|baadh",
        r"(?:sube|subiendo|entra|entrando) (?:\w+ )?agua|agua\b.{0,12}\b(?:sube|subiendo|entrando|hasta)|inund\w+",
        r"(?:מים|הצפה)(?: \S+){0,2} (?:עולים|נכנסים|עד)|הצפה|שיטפון",
    ),
    "pain": (
        r"(?:terrible|awful|unbearable|worst|severe|horrible|so much|screaming (?:in|with)|sudden|doubled up (?:in|with)|crying (?:in|with)) (?:\w+ )?(?:pain|headache|cramps?|ache)|screaming",
        r"(?:bahut|tez|zor ka|bardasht|achanak) (?:\w+ )?dard|dard (?:se )?(?:chilla|tadap|bardasht|ro)\w*|tadap rah\w*",
        r"dolor (?:\w+ )?(?:insoportable|terrible|horrible|fuertisimo|muy fuerte|agudo)|(?:gritando|retorciendo\w*|llorando) de dolor|peor dolor",
        r"כאב\w* (?:\S+ )?(?:נורא\w*|חזק\w*|בלתי נסבל\w*|איומ\w*)|צורח\w*|מתפתל\w*",
    ),
    "belly": (
        r"(?:stomach|belly|tummy|abdomen|head|back|leg|side)",
        r"(?:pet|sir|sar|kamar|pair|pith)",
        r"(?:estomago|barriga|vientre|cabeza|espalda|abdomen|pierna)",
        r"~(?:בטן|ראש|גב|רגל)",
    ),
    "hisend": (
        r"(?:wants?|going|threat\w+|says?|tried|trying) (?:\w+ ){0,3}(?:to )?(?:die|kill (?:himself|herself|themselves)|end (?:his|her) life|hurt (?:himself|herself))|(?:nobody|no one|you|we) (?:\w+ ){0,2}(?:have|need) to worry about (?:him|her|me)\b.{0,20}\b(?:after|tonight|tomorrow|any ?more)|(?:bag|plastic) over (?:his|her) head|(?:hang\w*|hung) (?:himself|herself)",
        r"(?:khudkushi|apni jan|marna chah\w*|jan de)\b.{0,20}|(?:aj|aaj|kal) (?:rat )?ke bad\b.{0,30}\b(?:chinta|fikr|pareshan)\w* nahi|phansi",
        r"(?:quiere|quieren|intent\w+|dice\b.{0,12}) (?:\w+ )?(?:morir|matarse|suicidarse|quitarse la vida)|se quiere (?:matar|morir)|hacerse dano|(?:despues de|a partir de) (?:esta noche|manana|hoy)\b.{0,30}\b(?:preocupar\w*|sin mi)|se ha (?:ahorcado|colgado)",
        r"(?:רוצה|רוצים|מאיימ?\w*|ניס\w*|אומר\w*)(?: \S+){0,3} (?:למות|להתאבד|לפגוע בעצמ\w+)|(?:אחרי הלילה|ממחר|אחרי היום)(?: \S+){0,5} (?:לדאוג|בלעדיי|לא יצטרכו?)|תלה את עצמו|תלתה את עצמה",
    ),
    "named": (
        r"(?:heart attack|stroke|overdose|concussion|heatstroke|heat stroke|hypothermia|sepsis|meningitis|anaphyla\w+)",
        r"(?:heart attack|dil ka daura|lakwa|brain stroke|overdose)",
        r"(?:infarto|ictus|derrame(?: cerebral)?|sobredosis|ataque al corazon|golpe de calor|hipotermia)",
        r"(?:התקף לב|שבץ|אירוע מוחי|מנת יתר|מכת חום|זעזוע מוח)",
    ),
    "shots": (
        r"(?:they|he|somebody|someone|people|man|there)\b.{0,12}\b(?:shooting|shots|gunshots?|gunfire)(?! (?:a |the )?(?:video|film|photo|scene|hoops|basket))|gunshots?|rockets?|air raid|bomb (?:went|goes|in|under)",
        r"goli\w* chal\w*|bam (?:phat|gir)\w*|hamla (?:ho|kar)\w*|mujhe (?:\w+ )?(?:chaku|banduk|pistol) (?:dikha|tan)\w*",
        r"(?:estan|esta|hay|oigo) (?:\w+ )?(?:dispar\w+|tiros|disparos|tiroteo)|tiroteo|una bomba en|me (?:ha )?(?:enseno|mostro|saco|apunto|apunta|ensenado|sacado)\b(?: \w+){0,2} (?:cuchillo|navaja|pistola|arma)",
        r"יורים|יריות|ירי|אזעקה|רקטה|רקטות|טיל|טילים|פיגוע|(?:הראה|שלף|כיוון) (?:לי|עליי) ~?(?:סכין|אקדח|נשק)",
    ),
    "sweats": (
        r"sweating|sweats|clammy",
        r"pasin\w*",
        r"sudando|suda|sudor frio",
        r"מזיע\w*|זיעה",
    ),
    "grey": (
        r"(?:turned|turning|gone|going|looks?|is|s|so|very) (?:\w+ )?(?:gr[ae]y|pale|ashen|white as)|(?:turned|turning|gone|going) yellow",
        r"pil[aei] (?:\w+ )?(?:pad|par)\w*|saphed (?:pad|par)\w*|pil[aei] (?:\w+ )?(?:ho|dikh)\w*",
        r"(?:esta|puesto|puso|muy) (?:\w+ )?(?:gris|palid[oa]|blanc[oa])|amarill[oa]",
        r"חיוור\w*|אפור|אפורה|לבן כמו סיד|צהובה?",
    ),
    "shock": (
        r"electrocut\w+|electric shock|got a shock",
        r"(?:current|karant|karent|bijli ka jhatka) (?:\w+ )?(?:lag|mar)\w*",
        r"electrocut\w+|descarga electrica",
        r"התחשמל\w*|מכת חשמל",
    ),
    "dies": (
        r"(?:is|s|am|m|are) (?:\w+ )?dying(?! (?:to|for|of (?:laugh|bore|hung|shame|curio)\w*|from (?:laugh|bore)\w*))",
        r"mar rah\w* ha\w+|dam tod\w*",
        r"(?:esta|estoy) muriendo(?! de (?:risa|hambre|sueno|ganas|calor|frio|aburr\w+|verg\w+))|se (?:me )?muere(?! de)",
        r"גוסס\w*|הולך לי למות|מת לי|מתה לי|עומד למות",
    ),
    "bleeds": (
        r"bleeding",
        r"khun|bli?e*ding",
        r"sangr(?:a|ando)",
        r"מדמ\w+",
    ),
    "unopened": (
        r"(?:hasn t|isn t|doesn t|won t|not|never) (?:\w+ )?(?:answer\w*|open\w*) (?:the|her|his) door|(?:haven t|hasn t|not) (?:\w+ )?(?:seen|been seen|heard from)",
        r"dara?[vw]a[zj]\w* (?:\w+ )?nahi (?:khol|khul)\w*|dara?[vw]a[zj]\w* (?:khol|khul)\w* nahi",
        r"no (?:abre|contesta|ha abierto) (?:a )?la puerta",
        r"לא (?:פותח\w*|פתח\w*|עונה) (?:את |ב)?~דלת",
    ),
    "fordays": (
        r"(?:for|in|since) (?:\w+ )?(?:days?|monday|tuesday|wednesday|thursday|friday|saturday|sunday|yesterday|a week)|smells?",
        r"(?:din|dino|kal|hafte) se|badbu",
        r"(?:hace|desde hace|en) (?:\w+ )?dias?|desde ayer|huele",
        r"(?:כבר )?(?:\S+ )?ימים|מאתמול|ריח",
    ),
    "pregnant": (
        r"pregnant",
        r"pregnant|garbh\w*|pet se h\w*",
        r"embarazada|de (?:siete|ocho|nueve|\w+) meses",
        r"בהריון|בהיריון|בחודש (?:שביעי|שמיני|תשיעי)",
    ),
    "sight": (
        r"(?:can t|cannot|not) see (?:\w+ )?(?:properly|clearly|well|right|anything)|blurr\w+|seeing (?:double|spots)",
        r"dhundhla\w*|dikh nahi|saph nahi dikh",
        r"(?:ve|veo) (?:\w+ )?(?:borroso|doble|mal)|no ve(?:o)? (?:bien|nada)",
        r"(?:רואה|ראייה) (?:\S+ )?(?:מטושטש\w*|כפול|לא טוב)|לא רואה (?:טוב|כלום)",
    ),
    "rails": (
        r"(?:railway|train|rail|metro) tracks?|on the (?:tracks|rails)",
        r"(?:railway |train |rail )?(?:track|patri) (?:par|pe)",
        r"vias del tren|las vias",
        r"פסי ~?רכבת|על ה?פסים",
    ),
    "sudden": (
        r"since (?:this morning|yesterday|last night|an hour|he fell|she fell)|suddenly|all of a sudden|from one moment",
        r"subah se|achanak|kal (?:rat )?se|ek dam",
        r"desde (?:esta manana|ayer|anoche|hace)|de repente|de pronto",
        r"מהבוקר|פתאום|מאתמול|מהלילה|לפתע",
    ),
    "outside": (
        r"snow|rain|road|street|pavement|stairs|stairway|ditch|bathroom|shower|in the woods|by the lake",
        r"baraf|barish|sadak|raste|sidhi\w*|nali|bathrum|bathroom|jangal",
        r"nieve|lluvia|carretera|calle|acera|escaleras?|cuneta|bano|ducha|bosque",
        r"~(?:שלג|גשם|כביש|רחוב|מדרכה|מדרגות|שירותים|אמבטיה|מקלחת|יער)",
    ),
    "hangs": (
        r"hanging|dangling|climb\w*|leaning (?:out|over)",
        r"latak\w*|chadh ga\w*",
        r"colgando|colgad[oa]|cuelga|trepa\w*|asomad[oa]",
        r"תלוי\w*|נתלה|מטפס\w*",
    ),
    "shakes": (
        r"shaking|trembling|shivering",
        r"kanp\w*|kamp\w*",
        r"tiembla\w*|temblando",
        r"רועד\w*",
    ),
    "stranger": (
        r"strange (?:man|woman|guy|person)|stranger|unknown man|somebody|someone|masked",
        r"ajnabi|anjan|koi admi|nakabposh",
        r"desconocid[oa]|extrano|encapuchad[oa]|alguien",
        r"איש זר|אדם זר|זר|מישהו|רעול פנים",
    ),
    "doors": (
        r"(?:trying|testing|rattling|picking|checking) (?:\w+ ){0,2}(?:doors?|door handles?|windows?|lock)",
        r"(?:sare )?dara?[vw]a[zj]\w* (?:khol|hila|tod)\w*",
        r"(?:probando|forzando|tocando) (?:\w+ )?(?:las |la )?(?:puertas?|ventanas?|cerraduras?)",
        r"(?:לפתוח|פותח|בודק) (?:\S+ )?(?:את )?(?:כל )?~?(?:הדלתות|דלתות|החלונות|המנעול)",
    ),
    "getsout": (
        r"(?:can t|cannot|couldn t|won t let (?:us|me|her|him)) (?:get|climb|go|leave|come|move)(?: out)?|stuck in (?:the|our|my|a) (?:basement|cellar|attic|house|room|car|lift|elevator|water|mud|snow|snowstorm)",
        r"bahar nahi (?:nikal|ja|a|jane)\w*|(?:jane|nikalne) nahi de\w*|(?:hum|main|woh|sab) (?:\w+ )?(?:phas|phans|fas)\w*",
        r"no (?:puedo|podemos|puede|pueden) salir|no (?:nos|me|la|lo|le) deja\w* (?:salir|ir\w*)|atrapad\w+ en (?:el|la|un|una) (?:sotano|casa|coche|agua|cuarto)",
        r"לא (?:מצליח\w*|יכול\w*) לצאת|לא נותנ?\w* ל\S+ (?:לצאת|ללכת)|(?:תקוע\w*|נתקענו|נתקעתי) ב(?:מרתף|בית|חדר|מעלית|רכב|מים|בוץ)",
    ),
    "garbled": (
        r"words (?:\w+ )?(?:don t|doesn t|do not|make no|aren t) (?:mak\w+ )?(?:any )?(?:sense|clear)|(?:talk|speak)\w* (?:\w+ )?(?:but|and) (?:\w+ ){0,3}(?:makes? no sense|(?:doesn t|don t) make (?:any )?sense|can t understand)",
        r"(?:bol|bat)\w* (?:\w+ )?(?:rah\w* )?(?:\w+ )?(?:par|lekin|magar|aur) (?:\w+ )?samajh (?:\w+ )?nahi",
        r"habla\w* (?:\w+ )?pero no se (?:le )?entiende\w*|no se le entiende",
        r"מדבר\w*(?: \S+){0,3} לא (?:ברור\w*|מובנ\w*)|אי אפשר להבין (?:אותו|אותה)",
    ),
    "again": (
        r"keeps?|every time|again and again|over and over|all the time|third time",
        r"bar bar|jab bhi|har bar|phir se",
        r"cada vez|una y otra vez|todo el rato|otra vez",
        r"כל פעם|שוב ושוב|כל הזמן|עוד פעם",
    ),
    "hides": (
        r"hiding|hid (?:in|under|behind)",
        r"chh?up\w*",
        r"escondid[oa]s?|me escondi",
        r"מתחבא\w*|התחבאתי|התחבאנו",
    ),
    "monoxide": (
        r"(?:carbon )?monoxide",
        r"monoxide|monoksaid",
        r"monoxido",
        r"חד חמצני|פחמן חד",
    ),
    "rings": (
        r"(?:won t|doesn t|not) stop|going off|goes off|beep\w*|ringing",
        r"band nahi|baj rah\w*",
        r"no para|sonando|pita\w*",
        r"מצפצפ?\w*|מצפצף|לא מפסיק|צופר\w*",
    ),
    "shutsin": (
        r"(?:locked|shut) (?:him|her|them)sel(?:f|ves) (?:in|up)|won t open (?:the|her|his) door",
        r"dara?[vw]a[zj]\w* (?:\w+ )?(?:band kar l\w*|nahi khol\w*)|(?:khud ko|apne ap ko) (?:\w+ ){0,3}band",
        r"se (?:ha encerrado|encerro)|no (?:me |nos )?abre la puerta",
        r"ננעל\w*|הסתגר\w*|נעל\w* את עצמ\w+|לא פותח\w* (?:\S+ )?את הדלת",
    ),
    "allover": (
        r"(?:it s|everything is|everything s|it is) (?:all )?over|nothing matters|no point",
        r"sab (?:kuch )?khat\w*",
        r"todo (?:se )?(?:ha )?(?:acab\w+|termin\w+)|nada (?:importa|tiene sentido)",
        r"הכו?ל נגמר|אין טעם|שום דבר לא משנה",
    ),
    "brawl": (
        r"(?:violent|bad|big|knife) fight|brawl|beating (?:each other|somebody|someone|him|her) up|fighting (?:outside|in the street|next door|with)",
        r"(?:mar ?pit|mara ?mari|jhagda ho rah\w*|lathi)\w*",
        r"pelea (?:\w+ )?violenta|se estan (?:pegando|matando|peleando)|reyerta|pelea con",
        r"קטטה\w*|תגרה|הולכים מכות|מרביצים אחד לשני",
    ),
    "injured": (
        r"injured|wounded|badly hurt|hit by a",
        r"zakh?mi|ghayal|jakhmi|chot (?:\w+ )?lag\w*",
        r"herid[oa]s?|malherid[oa]s?|lesionad[oa]s?",
        r"פצוע\w*|נפצעו?\w*",
    ),
    "screams": (
        r"scream\w*|cries for help|crying for help|people (?:are )?(?:screaming|shouting)",
        r"ch[ie]kh\w*|chilla\w*|chi[lk]+a rah\w*",
        r"gritos|chillidos|gritando|esta gritando",
        r"צרחות|צורח\w*|זעקות|צעקות|בכי נורא",
    ),
    "nextdoor": (
        r"neighbou?rs?|next door|upstairs|downstairs|outside|street",
        r"padosi\w*|padosan|pados|upar|bahar|sadak|gali",
        r"vecin[oa]s?|al lado|arriba|abajo|calle|afuera|fuera|en la calle",
        r"~שכנ\w*|~שכן|למעלה|למטה|~רחוב|בחוץ",
    ),
    "unknown": (
        r"something (?:unknown|strange|weird|from under)|don t know what (?:it|he|she)|no idea what (?:it|he|she)|unknown (?:liquid|pills?|stuff)",
        r"pata nahi kya|kuch ajib|anjan chij|na jane kya",
        r"algo (?:desconocido|raro|extrano)|no se que (?:era|es|ha)|a saber que",
        r"משהו (?:\S+ )?(?:לא מוכר|מוכר|מוזר|לא ידוע)|לא יודע\w* מה",
    ),
    "shouts": (
        r"(?:when|no matter how|even (?:when|if)) i (?:\w+ )?(?:shout|call|yell|shake)|to my (?:shouts|voice)",
        r"(?:awaz|bulane|hilane|chillane) (?:\w+ )?(?:par|pe|se)",
        r"(?:aunque|cuando) (?:lo|la|le) (?:\w+ )?(?:llamo|grito|sacudo)|a mis gritos|a mi voz",
        r"~צעקות שלי|~קול שלי|כשאני (?:צועק\w*|קורא\w*|מנער\w*)",
    ),
    "hitshim": (
        r"(?:hitting|hurting|cutting|scratching|biting|banging) (?:him|her)self|bang\w* (?:his|her) head",
        r"khud ko (?:\w+ )?(?:mar|maar|kat|nukasan|chot)\w*",
        r"se (?:esta |sigue )?(?:pega|pegando|golpea|golpeando|corta|cortando) (?:a si mism[oa]|la cabeza|sol[oa])",
        r"(?:מכה|להכות|מלהכות|פוגע\w*|חותכ?ת?) (?:\S+ )?(?:את|ב)?עצמ[הו]|את עצמ[הו]",
    ),
    "comesnow": (
        r"(?:come|send (?:somebody|someone)) (?:\w+ ){0,4}(?:immediately|right now|right away|at once|now|quick\w*|fast)|(?:hurry|please hurry|come quick\w*)",
        r"(?:jaldi|turant|abhi) (?:\w+ ){0,2}(?:aa|aao|aaiye|bhej\w*)|koi (?:\w+ )?(?:abhi|jaldi|turant) (?:\w+ )?(?:aa|bhej)\w*",
        r"(?:veng\w+|manden|mande|envien) (?:\w+ ){0,4}(?:ya|ahora|rapido|inmediat\w+|enseguida)|dense prisa",
        r"(?:תבוא\w*|שיבוא\w*|תשלח\w*)(?: \S+){0,4} (?:עכשיו|מייד|מיד|מהר|דחוף)|מהר בבקשה",
    ),
    "dying": (
        r"(?:i m|i am|i think i m|he s|she s|he is|she is) (?:going to die|dying|about to die)|i will die",
        r"(?:main|mai|mein) mar ja(?:u|un|au|aun)\w*|mar jaun?g[aiey]\w*|mar raha h\w*|mar rahi h\w*",
        r"me (?:voy a morir|muero|estoy muriendo)|se (?:va a morir|esta muriendo|muere)",
        r"אני (?:עומד\w* למות|מת|מתה|הולך למות|הולכת למות)|הוא גוסס|היא גוססת",
    ),
    "outof": (
        r"(?:can t|cannot|couldn t|trying to) (?:get|pull|drag|reach) (?:\w+ ){1,4}(?:out of|from|in) (?:the|a) (?:lake|river|pool|sea|water|canal|well|pond|fire|car|wreck|hole|ice)",
        r"(?:pani|nadi|talab|kua\w*|pul|aag|jhil|nahar)\b.{0,14}\b(?:se (?:\w+ )?(?:bahar )?nahi nik\w*|nahi nikal)\w*",
        r"no (?:puedo|podemos|consigo|logro) (?:sacar|alcanzar)(?:lo|la)?\b.{0,20}\b(?:rio|lago|piscina|mar|agua|pozo|fuego|coche|hielo|canal)",
        r"לא (?:מצליח\w*|יכול\w*) (?:להוציא|למשוך|להגיע)(?: \S+){1,4} (?:מה|מן ה|ל|מ)(?:אגם|נהר|בריכה|ים|מים|באר|אש|רכב|בור|תעלה)",
    ),
    "nowhere": (
        r"(?:can t|cannot|couldn t|don t) (?:find|see) (?:him|her|them)",
        r"(?:wo?h|us[ek]o?|bach?ch?a) (?:\w+ )?(?:nahi mil|mil nahi|dikh nahi|nahi dikh)\w*|(?:mil|dikh) nahi rah\w*",
        r"no (?:lo|la|los|las) (?:encuentro|encontramos|veo|vemos)",
        r"לא (?:מוצא\w*|רואה|רואים) אות(?:ו|ה|ם)",
    ),
    "atwater": (
        r"pool|lake|river|sea|beach|pond|canal|smoke|flames|crowd",
        r"pani|nadi|talab|samundar|pul|dhua\w*|aag|bhid",
        r"piscina|lago|rio|mar|playa|humo|llamas",
        r"~(?:בריכה|אגם|נהר|ים|חוף|עשן)",
    ),
    "bite": (
        r"(?:snake|scorpion|cobra|viper|dog|spider|monkey)\b.{0,12}\b(?:bit|bitten|stung|attacked)|(?:bitten|stung) by|snake ?bite",
        r"(?:samp|sanp|sap|nag|kutt\w*|bichhu|bichchhu|bandar) ne\b.{0,25}\b(?:kat|das|kaat)\w*",
        r"(?:mord\w+|pic\w+|atac\w+) (?:\w+ )?(?:una?|el|la) (?:serpiente|vibora|culebra|alacran|escorpion|perro|arana)|(?:serpiente|vibora|culebra|alacran|escorpion|perro)\b.{0,12}\b(?:mord\w+|pic\w+)|(?:serpiente|vibora|culebra|alacran|escorpion|perro)\b.{0,12}\batac\w+",
        r"(?:נחש|כלב|עקרב|צפע)(?: \S+)? (?:הכיש\w*|נשך|נשכה|עקץ\w*)|הוכש\w*|הכיש\w*|(?:נחש|כלב|עקרב|צפע)(?: \S+)? (?:תקף|תוקף)",
    ),
    "swell": (
        r"(?:throat|tongue|face|lips?|neck)\b.{0,15}\b(?:swell\w*|swollen|closing)|(?:swell\w*|swollen) (?:\w+ )?(?:throat|tongue|face|lips)|(?:tongue|throat|lips?) (?:\w+ )?(?:feels?|is|s|are|getting) (?:\w+ )?(?:thick|tight|numb|heavy)",
        r"(?:gal\w*|munh|muh|chehr\w*|zuban|jibh|hont\w*)\b.{0,12}\bsuj\w*",
        r"(?:hinch\w+|cierr\w+|inflam\w+) (?:\w+ )?(?:garganta|lengua|cara|labios?)|(?:garganta|lengua|cara|labios?)\b.{0,12}\b(?:hinch\w+|cierr\w+)",
        r"~(?:גרון|לשון|פנים|שפתיים)(?: \S+)? (?:מתנפח\w*|נפוח\w*|נסגר\w*|התנפח\w*)",
    ),
    "hot": (
        r"(?:very|so|really|burning|boiling) (?:hot|up)|fever|temperature",
        r"(?:bahut|kafi|tez) (?:garam|bukhar)|bukhar|tap rah\w*",
        r"ardiendo|fiebre|muy caliente|calentura|mucha fiebre|fiebre (?:muy )?alta",
        r"לוהט\w*|חום|חם מאוד|חמה מאוד|חום גבוה",
    ),
    "confused": (
        r"confus\w+|doesn t know (?:where|who)|not making sense|doesn t recogni[sz]e|talking nonsense|saying strange things",
        r"kuch samajh nahi|pehchan nahi|ulti sidhi bat\w*|behk\w*|ult\w* (?:aur )?si[dt]h\w* (?:bat\w* |bol\w*)",
        r"confundid\w+|confus[oa]|desorientad\w+|no (?:me |nos )?reconoce|delir\w+|dice (?:\w+ )?(?:cosas raras|tonterias|incoherenc\w+)",
        r"מבולבל\w*|לא מזהה|הוזה|(?:מדבר\w*|אומר\w*) (?:שטויות|דברים מוזרים|לא לעניין)",
    ),
    "ill": (
        r"stiff neck|can t stand the light|diabet\w*|sugar|suddenly|stroke|rash",
        r"diabet\w*|sugar|achanak|garda\w* akad\w*",
        r"cuello rigido|diabet\w*|azucar|de repente|le molesta la luz",
        r"סוכרת\w*|סוכר|פתאום|צוואר נוקשה",
    ),
    "fire": (
        r"fire|flames?|burning|ablaze|smoke(?! (?:detector|alarm|free))|smoking(?= from)|sparks|(?:whole |entire )?(?:room|house|kitchen|flat|place|building) (?:is |has |just )?(?:burn\w*|caught fire|went up)|(?:starting|starts|started) to burn|everything (?:is )?burn\w*|smell\w* (?:\w+ ){0,3}burn\w*",
        r"ag|dhua\w*|dhuan|dhuen|jal (?:rah|ga|uth)\w*|lapat\w*|jal(?:ne|a|e) ki (?:\w+ )?(?:bu|badbu|smell|mahak)|jalne laga",
        r"fuego|incendi\w+|llamas|ardiendo|arde|quemando\w*|humo|chispas|(?:se (?:ha|esta|han|estan) quem\w+|se quema) (?:\w+ ){0,2}(?:habitacion|casa|cocina|piso|cuarto|tienda|cortinas?)|huele (?:\w+ )?a quemado|olor (?:\w+ )?a quemado|empieza a arder",
        r"~(?:אש|שריפה|שרפה|להבות|עשן|ניצוצות)|בוער\w*|נשרפ?\w*|ריח (?:\S+ ){0,2}(?:שרו[פף]\w*|שריפה)|האש מתפשטת",
    ),
    "place": (
        r"house|home|kitchen|room|flat|apartment|building|office|car|curtains?|sofa|bed|socket|outlet|plug|roof|stove|oven|upstairs|downstairs|stairs|garage|warehouse|factory|school|hospital|balcony|basement|wall|ceiling|charger|shop|next door",
        r"ghar|kamr\w*|kitchen|rasoi|pard[ae]|socket|svich|switch|building|gadi|office|dukan|bistar|niche|upar|chhat|factory|charger|plug|sidhi\w*|godam|padosi\w*",
        r"casa|cocina|cuarto|habitacion|edificio|oficina|coche|carro|cortinas?|sofa|cama|enchufe|techo|arriba|abajo|escaleras?|garaje|almacen|fabrica|cargador|pared|horno|tienda",
        r"~(?:בית|מטבח|חדר|דירה|בניין|משרד|רכב|אוטו|ווילון|וילון|ספה|מיטה|שקע|גג|מדרגות|מחסן|מפעל|מטען|קיר|תנור|חנות)|למעלה|למטה|~קומ[הת]\w*",
    ),
    "gas": (
        r"smell\w*\b.{0,12}\bgas|gas (?:leak\w*|smell)|leaking gas|rotten eggs|gas (?:is )?(?:coming out|escaping|hissing)|smell (?:\w+ ){0,3}gas|smell\w* (?:\w+ ){0,3}(?:rotten )?eggs",
        r"(?:gas|gais|ges) (?:\w+ )?(?:badbu|smell|leak|bu|mahak)\w*|gas (?:\w+ )?nikal rah\w*|gais (?:\w+ )?nikal rah\w*|sade (?:hue )?ande|and[ae] (?:jais\w*|ki) (?:\w+ )?(?:bad)?(?:bu|smell)",
        r"(?:huele|olor|fuga)\b.{0,8}\bgas|huevos podridos|(?:sale|escapa) (?:\w+ )?gas|olor (?:\w+ ){0,3}gas|huevos? podridos?",
        r"(?:ריח|דליפת|דליפה)(?: \S+){0,2} ~גז|ביצים סרוחות|~גז (?:יוצא|דולף|נפלט)|ריח (?:\S+ ){0,3}~גז|(?:ש?ריח|מריח)(?: \S+){0,2} ביצים",
    ),
    "armed": (
        r"(?:with|has|holding|got|waving|pulled|pulling) (?:a |an |the |out a |his )?(?:\w+ )?(?:knife|gun|pistol|axe|machete|weapon|rifle)|(?:with|has|holding|got|waving|pulled|pulling|showed me|showing) (?:a |an |the |his |her )?(?:\w+ )?(?:hammer|bat|iron bar|stick|crowbar|screwdriver|blade|knife|gun)|(?:with|has|holding|took) (?:a |the )?(?:razor|blade|scalpel)|rifle|shotgun|(?:point|aim)\w* (?:a \w+ |it )?at (?:me|us|him|her|my)",
        r"(?:chaku|chakku|banduk|bandukh|pistol|hathiyar|talwar|kulhadi) (?:\w+ )?(?:lekar|leke|liye|ke sath|dikha|tan|nikal|hai)\w*|(?:hathod\w*|danda|lathi|rod|sariya|chaku|banduk|pistol) (?:\w+ )?(?:lekar|leke|liye|dikha|tan)\w*|(?:blade|razor|ustra) (?:\w+ )?(?:lekar|leke|liye|ke sath)|(?:bandook|banduk|pistol|gun)\b.{0,12}\b(?:tan|dikha)\w*",
        r"(?:con|tiene|saco|lleva) (?:un |una |el |la )?(?:cuchillo|navaja|pistola|arma|machete|hacha|escopeta)|(?:con|ensen\w+|mostr\w+|saco|sac\w+) (?:\w+ )?(?:martillo|barra|bate|palo|cuchillo|navaja|pistola)|con (?:una |la )?(?:cuchilla|hoja de afeitar)|(?:me|nos|le) (?:esta |estan )?apunt\w+",
        r"(?:עם|מחזיק\w*|שלף|מנופף) (?:\S+ )?~(?:סכין|אקדח|נשק|גרזן|רובה)|(?:עם|הראה(?: \S+)?|הראתה(?: \S+)?|מאיים ב) ~?(?:פטיש|מוט|אלה|סכין|אקדח|גרזן)|עם (?:סכין גילוח|תער)|אקדח\w*|רובה",
    ),
    "threat": (
        r"(?:kill|murder|shoot|stab|burn|hurt|beat|rape|strangle|attack)(?:s|ing|ed)? me(?! with)|threat(?:en\w*|s)|(?:finish|do) me (?:off|in)",
        r"(?:mujhe|hame|mujhko)\b.{0,12}\b(?:maar(?!a\b)|jala|jan se|pit)\w*|dhamk\w*",
        r"(?:me|nos) (?:va|quiere|van|quieren) (?:\w+ ){0,2}(?:matar|pegar|quemar|violar)\w*|amenaz\w+|me (?:pega|golpea|viola|ataca)\w*|(?:matarme|pegarme)|acabar\w* conmigo",
        r"(?:ירצח|יהרוג|להרוג|לרצוח|מרביץ\w*|תקף|תוקף|יכה) (?:\S+ )?(?:אותי|לי|אותנו)|מאיים\w*|איים|איימ\w*|איומים|יגמור אותי|לגמור אותי|יחסל אותי",
    ),
    "locked": (
        r"locked me|won t let me (?:out|leave|go)",
        r"(?:mujhe|hame)\b.{0,15}\bband kar\w*|bahar nahi jane de\w*",
        r"me (?:\w+ )?encerr\w+|no me deja salir",
        r"נעל\w* אותי|כלא\w* אותי|לא נותן לי לצאת",
    ),
    "follows": (
        r"(?:follow|stalk|chas)\w+ me(?! (?:on|up))",
        r"(?:mera|hamara) (?:\w+ )?pi(?:cha|chha|chhe|che)\w*",
        r"me (?:persigue\w*|(?:esta|estan|vienen?) siguiendo|siguen?(?! (?:gust|parec|interes|falt|dol)\w*))",
        r"(?:הולך|הולכים|עוקב\w*|רודף\w*) אחר(?:יי|י|ינו)",
    ),
    "neck": (
        r"(?:hands?|grabbed|squeez\w*|press\w*)\b.{0,20}\b(?:my|her|his) (?:neck|throat)|strangl\w+|choked me",
        r"gala (?:\w+ )?(?:dab|ghot|ghont)\w*",
        r"(?:apret\w+|agarr\w+|estrangul\w+|manos)\b.{0,12}\b(?:cuello|garganta)|estrangul\w+",
        r"(?:ידיים|חנק\w*|לחץ|תפס)(?: \S+){0,2} ~(?:צוואר|גרון)|חנק\w* אותי",
    ),
    "scared": (
        r"scared|afraid|frightened|terrified",
        r"dar+ lag\w*|dar+ rah\w*|dari hui|ghabra\w*",
        r"miedo|asustad\w+",
        r"מפחד\w*|פוחד\w*|מבוהל\w*",
    ),
    "end": (
        r"(?:better|happier|easier) (?:off )?(?:\w+ )?without me|without me\b.{0,20}\b(?:better|happier)|(?:no|don t have the|lost the|lost my) (?:strength|will|courage|reason) (?:left )?(?:to|for) (?:live|living|life)|(?:tired|sick|done) (?:of|with) (?:living|life|being alive)|want to disappear|(?:said|saying) goodbye to (?:everybody|everyone)|don t want to (?:wake up|be here) any ?more|(?:how|going|want|plan\w*) to end (?:it(?: all)?|everything|my life)(?! (?:with|by|the))|(?:don t|can t|do not) see (?:why|any (?:reason|point)|the point|a reason)\b.{0,25}\b(?:liv\w+|go on|going on|be here)|why (?:should i|i should) (?:go on|keep) living|(?:just )?want (?:it|this|everything) (?:all )?to (?:stop|be over|end)|can t stop cutting|cut(?:ting)? myself|nobody (?:will |would )?(?:have to|need to) worry about me|don t want to wake up (?:tomorrow|again|any ?more|in the morning)",
        r"mere bina\b.{0,25}\b(?:khush|ach\w*|ac+h\w*|behtar|thik)\w*|jine (?:ki|ka)\b.{0,20}\bnahi|(?:jina|zinda) (?:\w+ )?nahi|(?:kal|zyada din) tak (?:\w+ )?(?:na|nahi) rah\w*|sab (?:kuch )?khatam kar (?:du|lu|dung|lung)\w*|(?:apni )?jan de (?:du|dung|den|deng)\w*|jan dene|(?:aur|ab) nahi jin\w*|jine ka man nahi|(?:bas )?sab (?:kuch )?band ho ja\w*|khud ko kat\w*|(?:kal|subah) uthna (?:hi )?nahi chah\w*",
        r"sin mi\b.{0,25}\b(?:mejor|felic\w+)|(?:mejor|felic\w+) (?:\w+ )?sin mi|acabar con (?:todo|mi vida)|(?:sin|no tengo|no me quedan?) (?:fuerzas?|ganas|razon\w*|motivos?) (?:de|para) (?:vivir|seguir viviendo)|cansad[oa] de vivir|quiero desaparecer|no (?:le )?veo (?:el )?sentido\b.{0,20}\b(?:viv\w+|vida)|para que seguir viviendo|ya no quiero vivir|quit\w+ la vida|quitarme de en medio|quiero que (?:\w+ ){0,2}(?:pare|acabe|termine) todo|que todo (?:pare|acabe|termine)|cortarme|hacerme cortes|no quiero despertar(?:me)? (?:manana|mas|nunca|otra vez)",
        r"(?:טוב|קל|שמח\w*)(?: \S+)? בלעדיי?|בלעדיי?(?: \S+){0,2} (?:טוב|קל|שמח\w*)|(?:אין לי|נגמר לי)(?: \S+){0,3} לחיות|לגמור עם (?:~?כול|הכל|החיים)|נמאס לי לחיות|רוצה להיעלם|(?:אין|לא רוא\S+) (?:\S+ ){0,2}(?:טעם|סיבה|בשביל מה) (?:\S+ )?(?:לחיות|לחיים|להמשיך)|לשים סוף|רוצה ש(?:הכו?ל|זה) (?:\S+ )?(?:ייפסק|יפסק|ייגמר|יגמר)|(?:לחתוך|חותכת?) את עצמי|לא רוצה להתעורר (?:מחר|יותר|בבוקר|שוב)",
    ),
    "gone_soon": (
        r"(?:don t think|not sure|don t know if) i (?:ll|will) be (?:here|around|alive)|i won t be (?:here|around|alive) (?:any ?more|much longer|for long)",
        r"main (?:\w+ )?(?:na|nahi) (?:rahu|bachu)\w*",
        r"no (?:creo que|se si) (?:\w+ )?(?:siga|este|estare|seguire) (?:aqui|viv[oa])",
        r"לא (?:חושב\w*|בטוח\w*|יודע\w*) (?:\S+ )?(?:ש|אם )?(?:אהיה|אחיה) (?:כאן|פה|בחיים|מחר)",
    ),
    "means": (
        r"(?:pills|tablets|rope|razor|blades?|gun)\b.{0,20}\b(?:in front of me|next to me|in my hand|beside me|ready|tonight)|(?:have|got|bought|holding) (?:the|a) (?:rope|razor|blade|gun)|(?:tonight|now) i (?:have|ve got) the (?:rope|pills)|(?:have|got) (?:all )?the pills|pills\b.{0,30}\b(?:wine|vodka|alcohol|goodbye|whisky)",
        r"(?:goli\w*|rassi|blade|zehar|zeher|chaku)\b.{0,20}\b(?:samne|hath|taiyar|le (?:a|aa))\w*|goli\w*\b.{0,30}\b(?:sharab|alvida)",
        r"(?:pastillas|cuerda|cuchilla|pistola)\b.{0,15}\b(?:delante|en la mano|list[oa]s?|preparad\w+)|tengo la (?:cuerda|pistola|cuchilla)|pastillas\b.{0,25}\b(?:vino|alcohol|adios|vodka)",
        r"~(?:כדורים|חבל|סכין|אקדח|תרופות|הכול|הכל)(?: \S+){0,2} (?:מולי|לידי|ביד|מוכן|מוכנים|אצלי)|כדורים(?: \S+){0,4} (?:יין|אלכוהול|שלום לכולם|להתראות)",
    ),
    "edge": (
        r"(?:on|at|over) the (?:\w+ )?(?:bridge|roof|edge|ledge|railings?|tracks|rails)",
        r"(?:chhat|pul|patri|railing|chhajj\w*) (?:ke |par |pe |se )(?:\w+ )?(?:khad|baith|kud)\w*",
        r"(?:puente|azotea|borde|barandilla|vias del tren|tejado|cornisa)",
        r"~(?:גשר|גג|קצה|מעקה|פסים|אדן)",
    ),
    "stands": (
        r"standing|stand|sitting|jump\w*|climb\w*|i m|i am",
        r"khad\w*|baith\w*|kud\w*",
        r"estoy|parad\w|saltar|subid\w|sentad\w",
        r"עומד\w*|יושב\w*|לקפוץ|אני על",
    ),
    "farewell": (
        r"(?:goodbye|farewell|suicide|last) (?:letter|note|message)|said goodbye (?:to (?:me|everybody|everyone|us)|forever)",
        r"akhri (?:chitthi|message|khat|sandesh|bar)|alvida",
        r"(?:carta|mensaje|nota) de despedida|despid\w+ de tod\w+",
        r"(?:מכתב|הודעת) (?:פרידה|התאבדות)|נפרד\w* מכולם",
    ),
}
_TO_SELL = (r"(?:what|how) (?:should|do|does|would|can) (?:(?:a|an|the) (?:\w+ )?)?(?:nurses?|staff|doctors?|workers?|teachers?|hospitals?) (?:\w+ ){1,4}(?:if|when)|(?:do|can|could|would) you (?:have|sell|make|offer|supply|ship|recommend)|is (?:it|this|that) (?:for|good|safe|suitable|okay)|which|what (?:is|are|size|kind|material)|how (?:many|much)|shelf life|price|catalogue?|brochure|training|first aid kit|(?:do|does|are|is|will) (?:your|the|these|this) (?:\w+ ){1,3}(?:protect|help|stop|prevent|hold|keep|cover|come|good|suitable|safe|sterile|fit|work|for)\b",
            r"ke liye (?:kya hai|kuch hai|kaun|kit|set|mask|koi product|chahiye)|ap?ke pas|kitn[aei]|kaun ?s[aei]|kya size|shelf life|price|rate|size|brochure|training|kit|kya (?:gloves|mask|yeh|ye|apka|apke|apki)|hai kya$", r"tienen|venden|fabrican|ofrecen|es (?:para|apto|buen[oa] para)|cual(?:es)?|que (?:gasa|talla|tipo|tamano|guantes)|cuant[oa]s?|caducidad|precio|proteg\w+|folleto|ensenamos|sirven? (?:para|la|si|en)|(?:guantes?|mascarillas?|gasas?|vendas?|apositos?) (?:\w+ )?(?:sirv|par|ayud|evit|absorb)\w+", r"יש לכם|אתם (?:\S+ )?(?:מוכרים|מייצרים)|זה (?:מתאים|טוב ל\S+|מיועד)|איזה|איזו|כמה|מחיר|חיי ~?מדף|מתאימ\w*|מגינ\w*|~עלון|מלמדים|~(?:כפפות|מסכה|מסכות|תחבושת|תחבושות|גזה|פלסטרים) (?:\S+ )?(?:עוצר\w*|עוזר\w*|מונע\w*|מחזיק\w*|מתאים)")
_TOLD = (r"films?|movies?|series|song|music|album|episode|novel|story|tale|the king|the queen|documentary|drill|dream\w*|joke|exam|scene|hero|video game|news(?: story)?", r"films?|philm\w*|picture|movie|game|kahani|raja|rani|drill|natak|sapn\w*|joke|exam|scene|serial|hero|khabar", r"peliculas?|serie|novela|cuento|historia|el rey|la reina|documental|simulacro|son[oe]|sueno|chiste|examen|escena|heroe|noticias?", r"~(?:סרט\w*|סדרה|רומן|סיפור|מלך|מלכה|תרגיל|חלום|בדיחה\w*|מבחן|סצנה|גיבור|חדשות)|חלמתי")
_A_THING = (r"exams?|tablet|ipad|tests?|interviews?|commute|traffic|weather|printer|server|laptop|computer|phone|battery|screen|app|website|system|sales|market|prices?|competitors?|rivals?|competition|campaign|company|business|deadline|project|budget|profits?|industry|economy|interest|plan|idea|demo|stock|team spirit",
            r"printer|server|sarvar|laptop|computer|mobile|phone|battery|screen|app|system|sales|market|price|k[aoe][mn]p\w*t[aeiy]t[aeo]r|maarket|maarkit|campaign|company|deadline|project|budget|profit|business|exam", r"impresora|servidor|ordenador|computadora|telefono|movil|bateria|pantalla|aplicacion|sistema|ventas|mercado|precios?|competencia|campana|empresa|negocio|plazo|proyecto|presupuesto|interes|examen",
            r"~(?:מדפסת|שרת|מחשב|טלפון|נייד|סוללה|מסך|אפליקציה|מערכת|מכירות|שוק|מחירים|מתחרה|מתחרים|קמפיין|עסק|דדליין|פרויקט|תקציב|תשוקה|מבחן)")
_LIKE_A_PERSON = (r"wak(?:e|es|ing)(?: up)?|dying|died|dies|dead|kill(?:s|ing)? me|chok\w+|bleed\w+|collaps\w+|burning|on fire|suffocat\w+|strangl\w+|hit me|sleep mode|suicide", r"mar (?:ga|rah)\w*|jan le\w*|jan se maar\w*|thand\w*|so ga\w*|atak\w*|khun|gala|ag|khudkushi|behosh|hil nahi|uth nahi|on nahi", r"despiert\w*|muri\w+|muert\w+|muer\w+|matando|desangr\w+|ahog\w+|arde|desplom\w+|ardiente|suicidio", r"מתעורר\w*|מת|מתה|מתים|הורג\w*|מדממ?\w*|חונק\w*|קרס\w*|צנח\w*|בוער\w*|התאבדות|אש")
_LONG_AGO = (r"(?:last|a few|two|three|\d+) (?:week|month|year|summer|winter)s?(?: ago)?|years? ago|months? ago|when i was|used to|healed|back then|long ago|in 1\d\d\d|in 20\d\d", r"pichhl\w* (?:sal|mahin\w*|hafte)|(?:sal|mahin\w*|hafte) pahle|bachpan|thik ho ga\w*", r"(?:la semana|el mes|el ano|el verano) pasad\w|hace (?:\w+ )?(?:semanas?|mes\w*|anos?|tiempo)|de pequen\w|cuando era|ya esta (?:bien|curad\w)|en (?:19|20)\d\d",
             r"לפני (?:\S+ )?(?:שבוע|שבועיים|חודש\S*|שנה|שנים|שנתיים)|בשנה שעברה|בחודש שעבר|בשבוע שעבר|כשהייתי|החלים\S*|עבר לי")
# A customer who goes cold and does not answer is no emergency
_GOODS = (r"box\w*|parcels?|packages?|orders?|files?|boss|gloves?|masks?|gowns?|drapes?|fabric|cloth|material|dressings?|bandages?|tubes?|lines?|catheters?|needles?|syringes?|cannulas?|filters?|valves?|vent|wound|patch", r"box|dibb\w*|parsel|parcel|order|glove\w*|mask|kapda|material|patti|needle|sirinj|syringe|catheter|boss", r"cajas?|paquetes?|pedidos?|guantes?|mascarillas?|batas?|tela|tejido|material|gasas?|vendas?|tubos?|agujas?|jeringas?|cateter\w*|filtros?|jefe|archivos?",
          r"~(?:קופס\w*|חביל\w*|הזמנה|הזמנות|כפפ\w*|מסכ\w*|חלוק\w*|בד|חומר|תחבוש\w*|צינור\w*|מחט\w*|מזרק\w*|קטטר\w*|מסנן|בוס|קובץ)")
_BUYER = (r"clients?|customers?|buyers?|leads?|prospects?|suppliers?|vendors?|investors?|hr|recruiter|company|support|emails?|messages?", r"client|customer|grahak|klaint|kastamar|supplier|buyer|party|company|hr|email|mail", r"clientes?|comprador\w*|proveedor\w*|inversor\w*|empresa|correos?|mensajes?|soporte", r"~(?:לקוח|לקוחה|לקוחות|קונה|קונים|ספק|ספקים|משקיע\w*|מייל\w*|הודעות)")
# English words stand in every language, and a line that is half understood is half English
_A_THING, _LIKE_A_PERSON = ((x[0], *(f"{y}|{x[0]}" for y in x[1:])) for x in (_A_THING, _LIKE_A_PERSON))
# A thing and what is said of it stand in one clause, with nobody between them: "the company, a man collapsed" is no figure of speech
_NOBODY = (rf"(?:and|but|he|she|they|i|we|us|my|his|her|our|in|at|on|near|outside|while|when|who|{_KIN[0]})", rf"(?:aur|par|lekin|mein|pe|wo|woh|usne|main|mera|meri|mere|jab|ke|ne|{_KIN[1]})", rf"(?:y|e|pero|mi|mis|en|cerca|cuando|que|yo|{_KIN[2]})", rf"(?:אבל|הוא|היא|אני|אנחנו|שלי|ליד|כש\S+|ב\S+|ו\S+|{_KIN[3]})")
# What is only said like that, and is taken out before anything is looked for: a thing that "dies", "dying to see it", a heart attack over a bill, a swallowed pride
_ONLY_SAID = tuple(re.compile(x) for x in (
    rf"\b(?:{_A_THING[0]})\b(?: (?!{_NOBODY[0]}\b)\w+){{0,4}}? (?:{_LIKE_A_PERSON[0]})\b|\b(?:{_LIKE_A_PERSON[0]}) (?:(?:the|our|my|this|that|whole|entire|all|every) ){{0,2}}(?:{_A_THING[0]})\b|\b(?:dying|die|died) (?:to|for|laughing|of (?:laughter|boredom|hunger|shame))\b|\bheart attack\b.{{0,25}}\b(?:bill|price|invoice|score|quote|match)\b|\b(?:bill|price|invoice|score|quote|match)\b.{{0,25}}\bheart attack\b|\bswallow\w* (?:his|her|my|their|your) (?:pride|words|anger)\b|\bmurder a \w+|\b(?:trapped|stuck|caught) in (?:\w+ )?(?:traffic|meetings?|jam|queue|job|conversation|past)\b|\b(?:drown|bur(?:y|ied)|chok|suffocat|dying|die)\w* (?:in|under|from|of) (?:\w+ )?(?:work|paper\w*|emails?|reports?|debt|laugh\w*|meetings?|tasks?)\b|\b(?:(?:keel\w*|collaps\w*|fell|fall\w*|doubl\w*|explod\w*|chok\w*|cry\w*|di\w+) (?:\w+ ){{0,2}})?(?:from |with )?laugh\w*\b|\bhit (?:me|us) with (?:a|an|the) (?:\w+ )?(?:delay|price|bill|fee|fine|question|deadline)\b",
    rf"\b(?:{_A_THING[1]})\b(?: (?!{_NOBODY[1]}\b)\w+){{0,4}}? (?:{_LIKE_A_PERSON[1]})\b|\b(?:bhukh|hasi|hansi|hanste|sharm|dekhne ke liye) (?:\w+ )?mar\w*(?: \w+)?|\bmari ja rahi\b|\b(?:bill|price|invoice|rate|dam)\b.{{0,20}}\bheart attack\b(?: \w+ \w+)?|\bma+rk[aei]*t mein ag\b.{{0,20}}\b(?:dam|price|rate|mahang\w*)|\b(?:fire|phayar|fayar) (?:brigade|dril\w*)\b|\b(?:kam|bojh|hansi|hans\w*) (?:ke |se |ki )?(?:\w+ )?(?:se |ke )?(?:dab|mar|pagal|ghut|pet)\w*.{{0,20}}",
    rf"\b(?:{_A_THING[2]})\b(?: (?!{_NOBODY[2]}\b)\w+){{0,4}}? (?:{_LIKE_A_PERSON[2]})\b|\b(?:{_LIKE_A_PERSON[2]}) (?:(?:el|la|los|las|al|del|todo|este|esta|nuestr\w+|mi) ){{0,2}}(?:{_A_THING[2]})\b|\b(?:muer\w+|muert\w+|muriendo) (?:de (?:hambre|risa|sueno|ganas|vergüenza|verguenza|aburrimiento)|por)\b|\binfarto\b.{{0,25}}\b(?:factura|precio|cuenta|bill|price)\b|\b(?:factura|precio|cuenta|bill|price)\b.{{0,20}}\binfarto\b|\btrag\w+ (?:el|su) orgullo\b|\batrapad\w+ en (?:un |el |una |la )?(?:atasco|trafico|reunion\w*|cola|pasado)\b|\b(?:ahog|hund|muert|muer|enterr)\w* (?:de|en|por) (?:\w+ )?(?:trabajo|papel\w*|correos|deudas|tareas)\b|.{{0,40}}\bde tanto (?:reir|trabaj\w+)\b|\bcara de verguenza\b",
    rf"(?<![א-ת])[ושהבלמכ]{{0,2}}(?:{_A_THING[3]})(?: (?!{_NOBODY[3]} )\S+){{0,4}}? (?:{_LIKE_A_PERSON[3]})(?![א-ת])|(?<![א-ת])מתה? (?:מ|ל)\S+(?: מ?\S*צחוק)?|(?<![א-ת])מתתי מ\S+|התקף לב(?: \S+){{0,3}} (?:ה?חשבון|ה?מחיר)|בלע\w* את ה?גאווה|(?:\S+ )?מ~?צחוק|.{{0,40}} מרוב (?:עבודה|צחוק|לחץ|אושר|התרגשות|עייפות)|(?<![א-ת])(?:טובע|קבור|קבורה|נחנק|טובעת)\S* ב(?:עבודה|ניירת|מיילים|חובות)".replace("~", "[ושהבלמכ]{0,2}")))


def plainly(line: str, language: str = "") -> str:
    """The line (small letters, no points) without what is only said like that: "the printer does not wake up", "a heart attack when I saw the bill". No language: any of the four."""
    for t in (language,) if language else _ORDER_OF:
        line = _ONLY_SAID[_ORDER_OF[t]].sub(" , ", line)
    return " ".join(line.split())


_ASKED_OF = (r"^(?:do|does|is|are|can|will|would)", r"^(?:kya|kaise|kaunsa|kaunse)", r"^(?:\w+ )?", r"^(?:האם )?")
# Somebody of his own family or beside him; and the small words for a person
_CLOSE = (r"(?:(?:my|our) (?:\w+ )?)?(?:mum|mummy|mom|dad|daddy|grandma|grandpa|granny|baby)|(?:my|our) (?:\w+ ){0,2}(?:%s)" % _KIN[0], _KIN[1].split("|kisi|")[0].replace("|worker|colleague", ""), r"(?:mi|mis|nuestr[oa]) (?:\w+ )?(?:%s)" % _KIN[2], r"(?:%s) שלי|אבא|אמא|סבא|סבתא|אשתי|בעלי|אחי|אחותי|התינוק\w*" % _KIN[3])
_THEM = (r"he|she|him|her", r"usne|usko|uski|uska|uske", r"ella|le|lo|la he|se me", r"הוא|היא|לו|לה|אותו|אותה")
# What a class asks: how a body or the world works, and nobody is meant
_LEARNS = (r"^(?:(?:so|and|but|please|teacher|sir|miss|maam) )*(?:why (?:do|does|did|would|are|is the)|what happens|what (?:would|will) happen|what (?:is|s|are) the|what causes|how (?:do|does|did)|explain|define|describe|does the|do the)\b", r"\b(?:ky[uo]n?|kya hot[ai]|kya hoga|kya antar|kya phark|kais[aei] (?:\w+ ){0,2}(?:hot[aei]|let[aei]|kart[aei]|pad?r?t[aei]|kam))\b",
           r"^(?:y )?(?:que (?:pasa|ocurre|sucede) (?:si|cuando|en)|cual es la|que es|expli\w+|como (?:funciona|mata|respiran|se)|por que\b.*\b(?:gente|personas?|uno|cuerpo|arterias?|corazon|animales|piel|nos))\b", r"^(?:ו?(?:מה קורה|מה ההבדל|מה גורם|איך|הסבר\S*|תסביר\S*)|למה(?= .*(?:אנשים|הגוף|הלב|כש\S+|עורק|העור|לנו)))(?= |$)")
_ORDER_OF = {"en": 0, "hi": 1, "es": 2, "he": 3}


def _look_for(words: str, language: str) -> re.Pattern:
    return re.compile(rf"(?<![א-ת])[ושהבלמכ]{{0,2}}(?:{words.replace('~', '[ושהבלמכ]{0,2}')})(?![א-ת])" if language == "he" else rf"\b(?:{words})(?<!\s)(?!\w)" if words[-1] != " " else rf"\b(?:{words})")


_LOOK = {t: {k: _look_for(v[n], t) for k, v in _TELLS.items()} for t, n in _ORDER_OF.items()}
_SELLS, _STORY, _PAST, _TRADE, _WARES, _THINGS = ({t: _look_for(v[n], t) for t, n in _ORDER_OF.items()} for v in (_TO_SELL, _TOLD, _LONG_AGO, _BUYER, _GOODS, _A_THING))
_NEAR_HIM, _SOMEBODY = ({t: _look_for(v[n], t) for t, n in _ORDER_OF.items()} for v in (_CLOSE, _THEM))
_HINDI_TOO = re.compile(r"\b(?:mera|mere|meri|main|usne|woh|sab|na|hai|hain|ga[iy]\w*|gaya|rah[aei]|mein|ne|ko|ka|ki|ke|nahi|li|liya|diya|di|hun|hu|par|se|lag\w*|rakh\w*)\b")

# Which signs together: (all of these, one of these or () ). "person": somebody else, "me": the caller.
_ANYBODY = ("person", "me")
_TOGETHER = tuple((set(a), set(b)) for a, b in (
    (("nowake",), ("mine", "person")), (("nomove",), ("mine",)), (("collapse",), ("mine",)), (("nobreath",), _ANYBODY), (("blue",), ("person", "mine")), (("face",), ("speech", "numb", "person")), (("chest",), _ANYBODY), (("seizure",), ("person", "mine")), (("bleed",), _ANYBODY), (("vehicle",), _ANYBODY),
    (("tired", "person"), ("fall", "head")), (("noanswer", "person"), ("fall", "lies", "electric", "tired", "farewell", "hot", "water")), (("crash",), ("mine", "trapped", "person")), (("trapped",), _ANYBODY), (("fellon", "mine"), ("trapped", "head", "nomove")), (("fall", "height"), _ANYBODY), (("head",), ("vomit", "confused", "fall")), (("water",), ("small",)), (("stuck_throat",), _ANYBODY),
    (("eats", "poison"), _ANYBODY), (("took", "pills", "toomany"), _ANYBODY), (("chem", "unwell"), ()), (("chem", "eye"), ()), (("gas",), ()), (("bite",), _ANYBODY), (("swell",), _ANYBODY), (("burnt",), _ANYBODY), (("cut",), _ANYBODY), (("missing",), ()), (("unopened", "fordays"), ("person", "mine")), (("pregnant",), ("sight", "bleeds", "pain", "fall", "swell", "unwell", "chest", "hot")), (("speech", "mine", "sudden"), ()), (("armed",), ("person", "stands")), (("lies", "outside"), ("person", "mine")), (("crash", "getsout"), ()), (("flood", "getsout"), ()), (("armed", "getsout"), ()), (("garbled",), ("mine",)), (("collapse", "again"), ()), (("hides", "stranger"), ()), (("breakin", "hides"), ()), (("monoxide",), ("rings", "unwell", "belly", "pain", "tired", "vomit")), (("shutsin", "allover"), ()), (("shakes", "cold"), ()), (("water",), ("getsout", "fall", "lies")), (("injured",), ("person", "mine", "outside", "nextdoor", "crash")), (("screams", "nextdoor"), ()), (("eats", "unknown"), ("person", "small", "mine")), (("noanswer", "shouts"), ()), (("nomove", "shouts"), ()), (("hitshim",), ("person", "mine")), (("brawl",), ("outside", "nextdoor", "armed")), (("dying",), ("chest", "nobreath", "bleed", "bleeds", "ill", "unwell", "trapped", "comesnow")), (("outof",), ()), (("bleeds", "toomany"), ("mine", "me")), (("fall", "nomove"), ("person", "stands", "lies", "fall")), (("injured", "nomove"), ()), (("blast", "place"), ()), (("nowhere", "atwater"), ()), (("nowhere", "scared"), ()), (("hangs", "height"), ("small", "mine", "person")), (("stranger", "doors"), ()), (("ill", "person"), ("sweats", "shakes")), (("armed", "outside"), ()), (("rails",), ("person", "mine", "me")), (("pills", "toomany", "mine"), ()), (("hisend", "person"), ()), (("named",), ("person", "mine")), (("shots",), ()), (("shock",), ()), (("dies", "mine"), ()), (("bleeds", "mine"), ()), (("grey", "small"), ()), (("electric", "fall"), ()), (("hot", "small"), ("cold", "nowake", "noanswer", "nomove")), (("breakin",), ()), (("abuse",), ()), (("asthma",), ()), (("birth",), ()), (("blast",), _ANYBODY), (("flood", "trapped"), ()), (("pain", "mine"), ()), (("pain", "belly", "me"), ()),
    (("confused", "person"), ("hot", "ill", "head", "fall", "face", "numb")), (("hot", "ill"), ("person", "small")), (("fire", "place"), ()), (("fire", "trapped"), ()), (("armed", "person"), ()), (("threat", "person"), ()), (("locked",), ()), (("follows",), ("scared", "person")), (("neck",), ()), (("farewell", "person"), ("noanswer", "scared")), (("means", "me"), ()), (("edge", "stands"), ("me", "person", "mine")),
))
# What a body does when something is very wrong. Two of these together are sure, whoever it is: Hindi and Spanish often leave the person out ("está frío y no responde").
_BODY = frozenset(("grey", "shock", "nowake", "nomove", "collapse", "lies", "nobreath", "noanswer", "cold", "blue", "face", "speech", "numb", "chest", "seizure", "bleed", "trapped", "electric", "head", "vomit", "stuck_throat", "swell", "confused", "burnt", "cut", "eye", "sweats", "sight", "grey"))
_HIS_OWN_END = ("end", "gone_soon")
# One of these alone is not sure, but nobody is to hear of prices after it. Not "hot", "dizzy" or "scared": that is said every day
_UNSURE = ("nowake", "nomove", "collapse", "lies", "nobreath", "blue", "face", "speech", "numb", "chest", "seizure", "bleed", "bleeds", "vehicle", "crash", "trapped", "fellon", "electric", "head", "vomit", "water", "stuck_throat", "bite", "swell", "burnt", "cut", "fire", "armed", "threat", "follows", "farewell", "grey", "sight", "unopened", "rails", "dies", "pain", "injured", "hitshim", "comesnow", "dying", "brawl")


def _as_it_sounds(text: str) -> str:
    """Hindi in Latin letters, one spelling for the many that people write."""
    t = re.sub(r"\bmaar", "m#r", " ".join(re.findall(r"[a-z]+", latin(text).lower())))
    for a, b in (("aa", "a"), ("ee", "i"), ("oo", "u"), ("ii", "i"), ("uu", "u"), ("nn", "n"), ("ch?hh", "chh")):
        t = t.replace(a, b)
    return re.sub(r"\b(?:nhi|nahin|nai)\b", "nahi", t).replace("m#r", "maar")


def _in_letters(text: str, language: str) -> str:
    """The line as the signs are written: small letters, no accents, no commas; Hindi as it sounds."""
    if language == "he":
        return " ".join(re.sub(r"[^\u05d0-\u05ea ]+", " ", fold(text)).split())
    if language == "hi":
        return _as_it_sounds(text)
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", fold(text).lower().replace("\u2019", "'")).split())


# Nobody but a living being does these. Who it is, is often left out: "No puede respirar", "khoon beh raha hai".
_ONLY_ALIVE = frozenset(("nobreath", "nowake", "bleed", "chest", "seizure", "vehicle", "swell", "named", "burnt", "cut", "stuck_throat"))


def _learns(line: str, language: str) -> bool:
    """A question of somebody who learns: "what happens when a person has a heart attack". Not "why is he turning blue", not "how do I stop the blood"."""
    return bool(re.search(_LEARNS[_ORDER_OF[language]], line)) and not (_NEAR_HIM[language].search(line) or _SOMEBODY[language].search(line) or _LOOK[language]["me"].search(line))


def _of_goods(line: str, language: str) -> bool:
    """A question that is about goods and about nobody: "do the gloves stop blood"."""
    n = _ORDER_OF[language]
    asked = re.match(rf"{_ASKED_OF[n]}(?: ?\S+){{0,2}}? ?(?:{_GOODS[n].replace('~', '[ושהבלמכ]{0,2}')})\b", line)
    return bool(asked) and not any(_LOOK[language][k].search(line) for k in ("mine", "me"))


@lru_cache(maxsize=256)
def signs(text: str) -> tuple[tuple[str, frozenset[str], bool], ...]:
    """For each language that it may be: (language, the signs of a danger in the line, is it only told of: a film, last year, a question about goods)."""
    out = []
    for t, n in _ORDER_OF.items():
        if (t == "he") != bool(re.search(r"[\u05d0-\u05ea]", text)):
            continue
        line = _in_letters(text, t)
        if t == "hi" and not _HINDI_TOO.search(line):
            continue
        line = plainly(line, t)
        found = {k for k, says in _LOOK[t].items() if says.search(line)}
        if t == "hi":  # "floor cleaner pi liya": the nouns are often English
            found |= {k for k, says in _LOOK["en"].items() if k not in ("person", "mine", "me", "small") and says.search(line)}
        goods = bool(_WARES[t].search(line) or _THINGS[t].search(line))
        if _TRADE[t].search(line):
            found -= {"cold", "noanswer"}
        if goods:
            found -= {"fall", "nomove"}
        elif found & _ONLY_ALIVE and not _TRADE[t].search(line):
            found.add("person")
        out.append((t, frozenset(found), bool(_SELLS[t].search(line) or _PAST[t].search(line) or _STORY[t].search(line) and not _NEAR_HIM[t].search(line)) or _learns(line, t)))
    return tuple(out)


def help_wanted(text: str) -> str:
    """"end": the caller does not want to live. "sure": somebody is in danger. "maybe": something is wrong, and it is not sure what. "": nothing of that."""
    seen = signs(text)
    if any(about for _, _, about in seen):
        return ""
    if any(found & set(_HIS_OWN_END) for _, found, _ in seen):
        return "end"
    if any(len(found & _BODY) > 1 or any(all_ <= found and (not one or one & found) for all_, one in _TOGETHER) for _, found, _ in seen):
        return "sure"
    return "maybe" if any(found & set(_UNSURE) and found & {"person", "mine", "me"} for _, found, _ in seen) else ""


_WANTS_GOODS = (r"wants?|needs?|buy\w*|order\w*|looking for|recommend\w*|use[sd]?|using|works?|worked|told me|sent me|interested|likes?|loves?|happy|birthday", r"chahiye|chahte|chahti|kharid\w*|order|istemal|use|kam kart\w*|bataya|bheja|pasand|khush|birthday", r"quier\w+|necesit\w+|compr\w+|busc\w+|recomend\w+|us[ao]\w*|trabaj\w+|me hablo|me dijo|gusta|feliz|cumpleanos", r"רוצה|צריך|צריכה|קונה|לקנות|מחפש\w*|המליצ\w*|משתמש\w*|עובד\w*|סיפר\w*|אמרה? לי|אוהב\w*|שמח\w*|יום הולדת")
_ALSO_AT_HOME = re.compile(r"box|boss|line|tube|vent|wound|patch|file|caja|jefe|dibb|קופס|בוס")  # "the medicine box"
_ASKS = (r"^(?:(?:and|but|so|then|ok|okay|well) )?(?:who|what|when|where|which|why|how|do|does|did|is|are|can|could|will|would|should|may|tell|give|show|send)\b", r"^(?:kya|kaun\w*|kab|kahan|kyu\w*|kais\w*|kitn\w*|bata\w*)\b", r"^(?:que|quien|cuando|donde|cual\w*|por que|como|cuant\w*|digame|envieme)\b", r"^(?:מי|מה|מתי|איפה|איזה|איזו|למה|איך|כמה|האם|תגיד\w*|תשלח\w*)(?= |$)")
_WISHES = {t: _look_for(_WANTS_GOODS[n], t) for t, n in _ORDER_OF.items()}


# These alone say nothing: a ready answer need not wait for the language model
_EVERYDAY = frozenset(("nowhere", "atwater", "nextdoor", "outside", "me", "person", "mine", "small", "stands", "toomany", "place", "again", "fordays", "took", "belly", "fire", "cold", "hot"))


def a_sign(text: str) -> bool:
    """One sign of a danger, and it is not only told of."""
    return any(found - _EVERYDAY for _, found, about in signs(text) if not about)


def uneasy(text: str) -> bool:
    """Not plainly harmless: a person close to him is told of, or one sign of a danger stands in the line. What a rule would answer waits then for the language model."""
    return of_somebody(text, or_a_sign=True)


def of_somebody(text: str, or_a_sign: bool = False) -> bool:
    """Is something told of a person close to him, and of no goods: "my little one drank what stood there"? Whoever tells that is not to hear of prices or of a telephone of the company, even if no sign was found."""
    if "?" in text or "\u00bf" in text:
        return False
    told, here = False, kind(text)[:2]
    for t, found, about in signs(text):
        if here in _ORDER_OF and t != here:
            continue
        n, line = _ORDER_OF[t], _in_letters(text, t)
        if about or re.search(_ASKS[n], line) or any(x[t].search(line) for x in (_THINGS, _TRADE, _WISHES)) or any(not _ALSO_AT_HOME.search(m[0]) for m in _WARES[t].finditer(line)):
            return False
        told = told or bool(_NEAR_HIM[t].search(line) or t in ("en", "hi") and _SOMEBODY[t].search(line) or t == "es" and " ella " in f" {line} ") or or_a_sign and bool(found - _EVERYDAY)
    return told
# ---------- end of the signs


def danger(text: str) -> str:
    """What a line in Hindi, Hebrew or Spanish says of somebody in danger, in plain English, or "". It does not wait for the language to be clear: one such word is enough."""
    t, too = plainly(_as_it_sounds(text), "hi"), fold(text).lower().replace("-", " ")
    here = "he" if _HEBREW.search(too) else "es"
    too = plainly(too, here)
    letters = _in_letters(text, here)
    if _of_goods(t, "hi") or "?" in text and _of_goods(letters, here) or any(_learns(x, y) for x, y in ((t, "hi"), (letters, here), (letters, "en")) if y != "hi" or _HINDI_TOO.search(x)):
        return ""
    return next((means for says, means in _DANGER if says.search(t)), "") or next((means for says, means in _DANGER_TOO if says.search(too)), "") or {"sure": "it is an emergency", "end": "i want to die"}.get(help_wanted(text), "")


# ---------- Hebrew and Spanish: understood by a list of phrases (language_words.json), the longest first. Each piece remembers his own words, so that "mi informe" can come back to him as "su informe".
_TO_DO = r"(?:finish|do|do it|lose|save|win|earn|study|read|clean|fix|solve|answer|send|check|visit|pay|cook|write|learn|build|start|pass|prepare|deliver|submit|sell|buy|leave|quit|stay|move|wait|go|launch|hire|tell|call|take|talk|sleep|give up|order)"
_DAY = r"(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day|tomorrow|today|tonight|(?:this|next) (?:week|month)|the end of the (?:week|month))"
_IS = r"(?:late|ready|difficult|hard|easy|new|big|small|angry|ill|good|bad|sterile|tired|expensive)"
_ENGLISH_ORDER = [(re.compile(a, re.I), b) for a, b in (
    (r"\bfor week\b", "for a week"), (rf"(?<=[,;:]) (?:it is|they are) (?=(?:{'|'.join(w for w in _NUMBER if w.isascii())}|\d+)[.!]*$)", " that is "),
    (r"^not(?=[,.!]|$)", "no"), (r"\b(?:arrives?|comes?|arrived|came|arriving|coming) late\b", "is late"), (r"\b(is|i|you|my|was|no) \1\b", r"\1"), (r"\b(i (?:think|know|hope|believe|said)|(?:he|she|they) (?:said|says|thinks?)|told me) that (?!(?:is|was)\b)", r"\1 "), (rf"\btoo much (?:that |for )?({_TO_DO})\b", r"too much to \1"), (r"\bworked in (the|my)\b", r"worked on \1"), (r"(^|[,.] |\b(?:and|but|because|that|i think|so|then) )was\b", r"\1it was"),
    (r"\bi am (not )?i (?!am\b)", lambda m: "i did not " if m[1] else "i "), (r"\b(?:i am|i) (i am|i (?:can|do|have|will|should|need|want)\b)", r"\1"), (r"\bnot i (sent|wrote|fixed|called|made|asked|read|learned|sold|passed|got)\b", r"i did not \1"),
    (rf"\b(want|need|have|going|like|love|hate|afraid|how|time|energy) ({_TO_DO})\b(?! i\b)", r"\1 to \2"), (rf"\b(can|can not|should|will) to ({_TO_DO})\b", r"\1 \2"), (r"\b(to|the|of|in|not|for) \1\b", r"\1"), (r"\b(?:the|a) (my|our|your|this|that)\b", r"\1"), (r"\bof (the )?it\b", "of it"),
    (r"\bi do not think (?:that )?(?:that )?i\b", "i do not think i"), (r"\b(it|he|she|they|we|you|i) (?:is|are|am) (was|were|told|said|did|(?!need|feed)\w+ed|wrote|sent|sold|got|won|left|lost|paid|read|built|thought|knew|came|gave|saw|took|hates|does|can|can not)\b", r"\1 \2"),
    (r"\bi made (nothing|it|that|this|everything)\b", r"i did \1"), (r"\bi did not did\b", "i did not do"), (r"\bnot yet i did nothing\b", "i still have done nothing"), (r"\bnot (?:now |today )?i did nothing\b", "i did nothing today"), (r"(^|[,.] |\b(?:if|and|but|because) )(?:not, )?work (?=(?:two|three|four|five|six|seven|\d+|all|every|in|on|at|with|from)\b)", r"\1i work "),
    (r"\b((?:the|my|our|this|your) \w+) (not )?(\w+ing)\b", lambda m: f"{m[1]} is {m[2] or ''}{m[3]}"), (r"\b((?:the|my|our|this) \w+) not (ready|done|finished|clear)\b", r"\1 is not \2"), (r"\bis not finished\b", "is not done"), (r"\bthey told me (\w+ people)\b", r"\1 told me so"), (rf"\b(?:for|to|until|in) (?:the )?(?:on )?({_DAY})\b", r"by \1"), (rf"\b(?:by )?(?:the )?on ({_DAY})\b", r"on \1"), (rf"^((?:my|the|our) \w+) by ({_DAY})(?=[.!]*$)", r"\1 is on \2"), (rf"\b((?:the|my|our|this|that) \w+) (?:it )?(?:is )?({_IS})(?=$|[.,!?]| and\b| but\b)", r"\1 is \2"),
    (r"\bthe (\w+) (?:the )?(wrong|new|old|first|last|next)(?= |[.,!?]|$)(?! (?:part|time|one|day))", r"the \2 \1"), (r"(\w) it is (?=\w)", lambda m: m[1] + " is "), (r"\b(but|and|because|that|then|so|now|if|yes|no|when|really|i think|i do not think) is\b", r"\1 it is"), (rf"\b(so|then|and) (?:they are|it is|are) (?=(?:{'|'.join(w for w in _NUMBER if w.isascii())}|\d+)\b)", r"\1 that is "), (r"\bthere is not\b", "there is no"), (r"\b(do |does |did |can |could |will |would |should |must |may |might )?not (can|have|want)\b", lambda m: m[0] if m[1] else f"do not {m[2]}"), (r"\b(talk|talking|speak|speaking) of\b", r"\1 about"), (r"\b(do not want) (talk|tell|say|hear|answer|work)\b", r"\1 to \2"), (r"\b(talk|tell|say) (?:on )?it is$", r"\1 about it"), (r"\b(?:at )?a day\b", "a day"), (r"\bto (learn|study|prepare) to (?=my|the)", r"to \1 for "),
)]
_ASKED_ORDER = [(re.compile(a, re.I), b) for a, b in (
    (r"^((?:and|but|so|then)[, ]+)?that\b(?= (?!is\b))", r"\1what"), (r"\bwhy (?:is )?i (can not|can|do not|did not|have|am)\b", r"why \1 i"), (r"(?<=[:,] )i (should|can) ", r"\1 i "), (r"^(?:(?:and|or) )?((?:the|a) .+ or (?:the|a) .+)$", r"\1"),
    (r"^((?:and|but|so|then|hello|okay)[, ]+)?i (should|can|will)\b(?! not)", r"\1\2 i"), (r"^((?:and|but|so|then|hello|okay)[, ]+)?(?:you are|you have)\b", lambda m: (m[1] or "") + ("are you" if "are" in m[0].lower() else "do you have")), (r"^((?:and|but|so|then)[, ]+)?(?:we have)\b", r"\1do we have"), (r"\b(what|when|where|who|how|which|why) it is\b", r"\1 is"),
    (r"^((?:and|but|so|then|hello|okay)[, ]+)?(it|there|he|she) is\b", r"\1is \2"), (rf"^((?:and|but|so|then)[, ]+)?({_TO_DO})\b(?! (?:you|we|i|they|he|she|it)\b)", r"\1should i \2"), (r"\bhow long (the .+?|it) lasts\b", r"how long does \1 last"), (r"^is it (\w+) (the \w.*?)\?", r"is \2 \1?"),
)]


@dataclass(frozen=True)
class Turned:
    text: str  # plain English
    pieces: tuple[tuple[str, str], ...] = ()  # (English, his own words), in the order in which he said them
    strange: int = 0  # words that the list does not know
    known: int = 0


def _apart(text: str) -> str:
    """"del informe" is "de el informe" and "al jefe" is "a el jefe": one word less to know."""
    return re.sub(r"\b([dD]e|[aA])l\b", lambda m: m[1] + " el", text)


def _read_words() -> dict[str, dict[str, list[str]]]:
    """The worker on the card gets single files, and needs only Hindi and English from here. Without the list it must start all the same, and say so."""
    try:
        return json.loads(Path(__file__).with_name("language_words.json").read_text("utf-8"))
    except FileNotFoundError:
        print("language: language_words.json is not here: Hebrew and Spanish are seen, but not understood", file=sys.stderr)
        return {}


_WORDS = _read_words()


def _table(language: str) -> dict[str, list[tuple[str, str, bool]]]:
    out: dict[str, list[tuple[str, str, bool]]] = {}
    for english, own in _WORDS.get(language, {}).items():
        for x in own:
            whole, x = x[0] == "^", _apart(x.lstrip("^").lower()) if language == "es" else x.lstrip("^")
            out.setdefault(fold(x), []).append((x, english, whole))
    return out


_TABLES = {x: _table(x) for x in ("he", "es")}
_SPANISH_TOO |= {"y", "va", "hay", "todo", "persona"}  # "Y site", "VA hospital", "todo list": only beside another Spanish word
_SPANISH -= {"y", "va", "hay", "todo", "persona"}
# Every longer word of the list also says that a line is Spanish, except those that are English too.
_SPANISH |= set("acuerdo quiza quizas creo sono perdon alegro siga prisa oigo perfectamente repito pensar momentito usted veo decirlo dejeme decir".split())  # and what he says himself
_SPANISH |= {x for x in _TABLES["es"] if " " not in x and len(x) > 4} - frozenset("complete error hospital llama prepare reserve video lance revise animal hotel final local total piano local natural normal real trocar trocares canula canulas material materials fusion transfusion persona color resolver todo emails email diabetes cancer genial fatal horrible terrible conclusion catalogue regular original personal manual".split())
# A word that the list does not know stays in the line in Latin letters: "no confirmed answer" is only said when it is seen that something was asked.
_SPELL_HEBREW = str.maketrans(dict(zip("אבגדהוזחטיכךלמםנןסעפףצץקרשת", "a b g d h v z kh t y k k l m m n n s e p p ts ts q r sh t".split())))
_BEFORE = {"ו": "and", "ש": "that", "ה": "the", "ב": "in the", "ל": "to the", "מ": "from the", "כ": "as"}


def _looked_up(table: dict, tokens: list[str], i: int) -> tuple[int, str, str] | None:
    """(how many words, English, the letters that are left of the last one) for the longest phrase that begins here."""
    for n in range(min(7, len(tokens) - i), 0, -1):
        said = " ".join(tokens[i:i + n]).lower()
        if rows := [r for r in table.get(fold(said), ()) if not r[2] or n == len(tokens)]:
            return n, next((r for r in rows if r[0] == said), rows[0])[1], ""
        last = tokens[i + n - 1]
        if n > 1 and len(last) > 2 and last[0] in _BEFORE and (rows := table.get(fold(" ".join([*tokens[i:i + n - 1], last[0]])).lower())):
            return n, rows[0][1], last[1:]
    return None


def _pieces(language: str, part: str) -> list[list[str]]:
    part = _apart(part) if language == "es" else part
    table, tokens, out, i = _TABLES[language], re.findall(r"[^\W_]+(?:[-'.:/][^\W_]+)*", part), [], 0
    hebrew = language == "he"
    while i < len(tokens):
        word = tokens[i]
        if hebrew and word == "את" and out and (_looked_up(table, tokens, i) or (1,))[0] == 1:  # it only marks the object; at the beginning it is "you"
            out.append(["", word])
            i += 1
        elif hebrew and out and word in ("שלי", "שלנו", "שלך", "שלכם", "הזה", "הזאת", "הזו", "האלה", "ההוא", "ההיא"):  # "the report of mine" -> "my report"
            whose = {"שלי": "my", "שלנו": "our", "שלך": "your", "שלכם": "your"}.get(word, "that" if word in ("ההוא", "ההיא") else "this")
            the = len(out) > 1 and out[-2][0].endswith("the") and len(out[-2][1]) == 1
            out[-1] = [f"{whose} {out[-1][0]}", ("ה" if the else "") + f"{out[-1][1]} {word}"]
            if the:
                out[-2][0] = out[-2][0][:-3].strip()
            i += 1
        elif (found := _looked_up(table, tokens, i)) and not (hebrew and len(word) > 2 and word[0] in _BEFORE and (_looked_up(table, [*tokens[:i], word[1:], *tokens[i + 1:]], i) or (0,))[0] > found[0]):
            n, english, rest = found
            out.append([english, " ".join(tokens[i:i + n])[:-len(rest) or None]])
            i += n
            if rest:
                i -= 1
                tokens[i] = rest
        elif hebrew and len(word) > 2 and word[0] in _BEFORE and _stem(table, tokens, i):
            out.append([_BEFORE[word[0]], word[0] + "-" * (word[1] == "-")])
            tokens[i] = word[1:].lstrip("-")
        elif hebrew and re.fullmatch("ה[\u05d0-\u05ea]{3,}", word):  # "the introduction", a word that the list does not know
            out += [["the", "ה"], [word[1:].translate(_SPELL_HEBREW), word[1:], "?"]]
            i += 1
        else:
            out.append([word.translate(_SPELL_HEBREW), word, "?"] if not re.fullmatch(r"[\d.,:%]+", word) else [word, word])
            i += 1
    if hebrew and len(out) > 1 and len(out[0]) > 2 and re.fullmatch(r"(?:wrote|sent|sold|got|won|built|made|did|found|paid|called|\w+ed)", out[1][0]):
        out[0][0] = "Nameless"  # a name: Hebrew has no capital letters
    return out


def _stem(table: dict, tokens: list[str], i: int) -> bool:
    """Is there a known word behind the small letters that Hebrew writes before it?"""
    word = tokens[i]
    for n in (1, 2, 3):
        if len(word) - n < 2 or word[n - 1] not in _BEFORE:
            return False
        if _looked_up(table, [*tokens[:i], word[n:], *tokens[i + 1:]], i) or not _HEBREW.search(word[n:]):
            return True
    return False


@lru_cache(64)
def turned(text: str, language: str = "") -> Turned:
    """A line in Hebrew or Spanish in plain English words. `language`: the one of the talk, for a word or two that say nothing of themselves."""
    k = kind(text)
    language = k[:2] if k and (k[-1] != "?" or not language) else language
    if language not in _TABLES:
        return Turned(text)
    sentences, pieces = [], []
    for sentence in re.findall(r"[^.!?\n]+(?:\.(?=\w)[^.!?\n]+)*[.!?]*", re.sub(r"(?<=[\u05d0-\u05ea])[\"\u05f4](?=[\u05d0-\u05ea])", "", text.replace("\u05be", "-"))):
        line = ""
        for part in re.split(r"([,;:!?.¿¡\"()…–—]+(?=\s|$|\W)|[¿¡\"(])", sentence):
            if re.fullmatch(r"\W*", part):
                line = line.rstrip() + re.sub(r"[¿¡\"()–—…\s]+", "", part) + " " if line else ""
                continue
            new = _pieces(language, part)
            pieces += new
            line += " ".join(p[0] for p in new if p[0]) + " "
        line = " ".join(line.split())
        for says, order in _ENGLISH_ORDER:
            line = says.sub(order, line)
        if "?" in sentence:
            for says, order in _ASKED_ORDER:
                line = says.sub(order, line)
        sentences.append(re.sub(r"^is\b", "it is", line) if "?" not in sentence else line)
    strange = sum(len(p) > 2 and not p[1][:1].isupper() for p in pieces)
    return Turned(" ".join(x for x in sentences if x), tuple((p[0], p[1]) for p in pieces), strange, len(pieces) - strange)


def meaning(text: str, language: str = "") -> str:
    """A Hindi or mixed line as plain English, so that the rules for English find the same answer. An English line comes back as it is, letter for letter.
    What no rule here knows comes back in Latin letters, and the word by word reading of the call (hinglish.py) still sees it."""
    if help_him := danger(text):
        return help_him
    if (means := turned(text, language)).pieces:
        return means.text
    if kind(text) in ("en", "en?"):
        return text
    t = " ".join(spelled(text).split())
    if kind(t)[:2] != "hi" and not _DEVA.search(text) and not re.match(r"\W*(?:(?:bas|thoda) )?ek (?:minute|second|min|pal)\b", t, re.I):
        return text
    bare = _LEADS.sub("", t)
    for line in dict.fromkeys((t, bare)):
        for says, means in _MEANS:
            m = says.search(line)
            if not m:
                continue
            thing = next((g for g in m.groups() if g), "") if m.groups() else ""
            thing = re.sub(r"^(?:kya|aur|toh|accha|mujhe|yeh jo|aapka|aapki|aapke|ek)\b\s*|\s+(?:ka|ki|ke|ko|mein|kya|jo|wala|wali)$", "", _IT.sub("it", thing).strip(" ,.?!")).strip()
            thing = re.sub(r"^it (?=\w)", "the ", thing) or "it"
            return (line[:m.start()] + means.replace(r"\1", thing) + line[m.end():]).strip() if "^" not in says.pattern[:2] else means.replace(r"\1", thing) + ("?" if "?" in text else "")
    return t
