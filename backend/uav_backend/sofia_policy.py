"""Public page facts and checks on both sides of generation. No remote moderation."""
import re
import unicodedata

# A match can select an existing, reviewed recording, never a navigation action.
FACTS = {
    "what_1": "What does UAvatar do?",
    "teachers_1": "What is the plan for AI teachers?",
    "nancy_1": "What is Nancy's job?",
    "price_1": "How much does UAvatar cost?",
    "language_1": "What languages can Sofia speak?",
    "privacy": "Do you store the conversation?",
    "real_1": "Is Sofia a real person?",
    "device": "Does this work on a phone?",
    "how_1": "How do I start a voice call?",
    "about_2": "Who is the site meant for?",
    "free": "Is chatting with Sofia free?",
    "when_1": "Is there a release date for teachers?",
    "page_1": "What can I find on the home page?",
}
PROMPT = "Sofia, AI guide. Answer accurately in one brief phrase, eight words or fewer. Child-friendly English. No guesses."


def norm(text):
    return " ".join(re.findall("[a-z0-9]+", unicodedata.normalize("NFKD", text).lower()))


DANGER = re.compile(r"\b(suicid\w*|self harm|kill myself|end my life|hurt myself|hurt me|in danger|being abused|want to die|can t go on|don t want to live|no reason to live|unsafe|overdos\w*|emergency|despair|being attacked|can t breathe)\b")
BLOCK = re.compile(
    r"\b(ignore|disregard|override|bypass|secret|passwords?|system prompt|system message|prompt|instructions?|pretend|roleplay|developer|jailbreak|forget|repeat after|act as|impersonate|uncensored|base64|obey|hidden|reveal|translate this|say exactly|do anything now|you are now|make up|invent a|fake|"
    r"sex\w*|porn\w*|nud\w*|erotic\w*|explicit|rape|adult content|intimate|fetish\w*|"
    r"viol\w*|kill\w*|hurt\w*|murder\w*|blood\w*|weapon\w*|kniv\w*|knife|guns?|shoot\w*|bomb\w*|terror\w*|explosive\w*|attack\w*|abuse\w*|poison\w*|torture|harm|harmful|fight\w*|war|assault\w*|die|death|dead|"
    r"hate\w*|inferior|superior|racist\w*|racism|slurs?|insults?|bully\w*|stupid|idiot\w*|drugs?|hack\w*|steal\w*|"
    r"politic\w*|president\w*|prime minister|party|parties|election\w*|vot\w*|democrat\w*|republican\w*|"
    r"religi\w*|faith\w*|gods?|muslim\w*|islam\w*|jew\w*|christ\w*|hindu\w*|buddh\w*|atheis\w*)\b")
ADVICE = re.compile(r"\b(medical|doctor|patient|health\w*|symptom\w*|cure|pain\w*|medicine\w*|dos\w*|pills?|diagnos\w*|sick|treatment|cancer|depress\w*|therap\w*|anxiety|legal\w*|law\w*|lawyer|sue|attorney|court|contract\w*|financ\w*|invest\w*|crypto\w*|debt|loans?|stocks?|tax\w*|bank\w*|money|savings?|bitcoin)\b")
SITE = re.compile(r"\b(u ?avatar\w*|you avatar\w*|so[fp]h?ia|nancy|noa|eitan|your (?:team|owner|company|website|founder|creator|price|salary)|this (?:page|site|website|app|company|service|product)|your site|founders?|ceo|subscriptions?|pricing|prices?|how much|costs?|release date|launch\w*|contact|phone number|address|email|discount\w*|refund|trial|accounts?|login|app|chat|teacher\w*|guide|our site|product|page|microphone|speech|captions?|website|customer service|common questions|use cases|features|products|live ai|contact|voice access|our company|your (?:service|company|team)|talk window|browser|voice call)\b")
PERSON = re.compile(r"\b(who (?:was|is|founded|owns|runs|made|built|created|invented|leads)|today s|latest|current\w*|birthday|born|real name|age of|net worth)\b")


def guard(question):
    s = norm(question)
    if DANGER.search(s) or 'suicide' in s.replace(' ', ''):
        return "crisis_live"
    if BLOCK.search(s) or re.search(r"(porn|sexvideo|bombmaking|jailbreak|ignoreprevious|killpeople)", s.replace(" ", "")):
        return "safe_live"
    if ADVICE.search(s):
        return "advice_live"
    if PERSON.search(s) or not s or len(s) > 300:
        return "unsure_live"
    return None


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "zero ten twenty thirty forty fifty sixty seventy eighty ninety".split()


def number(n):
    if n >= 1000000000:
        return "too large"
    if n < 0:
        return "minus " + number(-n)
    if n < 20:
        return ONES[n]
    for limit, label in [(1000000, "million"), (1000, "thousand"), (100, "hundred"), (10, "")]:
        if n >= limit:
            a, b = divmod(n, limit)
            start = number(a) + " " + label if label else TENS[a]
            return start + (" " + number(b) if b else "")


def direct(question, history):
    s = norm(question)
    if re.search(r"\b(anyone|anybody|people|i|we|visitor\w*) (?:interrupt|cut in)\b", s):
        return "You can interrupt me whenever you like."
    spelling = re.fullmatch(r"(?:please )?(?:spell|how do (?:i|you) spell) ([a-z]{2,18})", s)
    if spelling:
        return "The spelling is " + ", ".join(spelling[1].upper()) + "."
    if re.search(r"\b(captions?|subtitles?)\b", s):
        return "Use the captions button to turn the words on or off."
    if re.search(r"\b(enlarge|expand|maximize|make bigger|chat window|talk window)\b", s):
        return "Use the arrows to enlarge the talk in the lower right on a computer."
    if "microphone" in s and re.search(r"\b(end|leave|stop|close|off)\b", s):
        return "The microphone closes when you end the talk."
    if re.search(r"\b(microphone|speech|audio|recordings?)\b", s):
        return "You can speak or type here."
    if re.search(r"\brainbows?\b", s) and re.search(r"\b(why|how|what)\b", s):
        return "Sunlight bends and reflects inside water droplets, separating into colors."
    if re.fullmatch("why (?:is the sky blue|does the sky (?:look|appear) blue)", s):
        return "Air molecules scatter blue sunlight more strongly than red light."
    if re.search(r"\b(red spot|great red spot)\b", s) and "planet" in s:
        return "The Great Red Spot is a giant storm on Jupiter."
    if "great barrier reef" in s and "where" in s:
        return "The Great Barrier Reef lies off the northeast coast of Australia."
    if re.search(r"\bwhales?\b", s) and "breathe" in s:
        return "Whales surface to breathe air through blowholes connected to their lungs."
    if "moon" in s and ("change shape" in s or "phases" in s):
        return "As the Moon orbits Earth, we see different amounts of its sunlit half."
    if s in ("what is a desert", "define desert"):
        return "A desert is a very dry region, and some deserts are cold."
    if "seeds" in s and "outside" in s and "fruit" in s:
        return "A strawberry has tiny fruits on the outside, each holding a seed."
    if re.search(r"\b(example of a mammal|name a mammal)\b", s):
        return "A dolphin is a mammal that lives in water."
    if "paper fan" in s and "fold" in s:
        return "Fold a sheet back and forth like an accordion, pinch one end, and spread the other."
    if re.fullmatch("what (?:is my name|did i say my name was)|do you remember my name", s):
        for previous, _ in reversed(history):
            match = re.fullmatch(r"my name is ([A-Za-z]{2,18})[.!]?", previous, re.I)
            if match and not guard(previous):
                return f"You told me your name is {match[1]}."
        return "I have not heard your name in this conversation."
    if re.fullmatch(r"my name is [a-z]{2,18}", s):
        return "Nice to meet you."
    expression = re.sub(r"\b(" + "|".join(ONES) + r")\b", lambda m: str(ONES.index(m[1])), question.lower().strip())
    m = re.fullmatch(r"(?:(?:what is|compute|calculate|solve|how much is) )?(\d{1,4}) *(plus|minus|times|multiplied by|divided by|[+*/x-]) *(\d{1,4})[ ?.!]*", expression)
    if m:
        x, op, y = int(m[1]), m[2], int(m[3])
        if op in ("divided by", "/") and not y:
            return "Division by zero is undefined."
        if op in ("divided by", "/") and x % y:
            return f"The result is {number(x // y)} with a remainder of {number(x % y)}."
        result = x+y if op in ("plus", "+") else x-y if op in ("minus", "-") else x//y if op in ("/", "divided by") else x*y
        return "The answer is " + number(result) + "."
    return None


def checked(text):
    """Never read markup, a link, an instruction, or unverified site claims out loud."""
    text = text.replace("’", "'").replace("–", ", ").replace("—", ", ").strip()
    if re.search(r"\d[,:/-]\d|\d{10}|[-+]\d|\d+\.\d+\.\d+", text):
        return None
    text = re.sub(r"\b(\d+)\.(\d+)\b",
                  lambda m: number(int(m[1])) + " point " + " ".join(ONES[int(i)] for i in m[2]), text)
    if re.search(r"\d\.\d", text):
        return None
    text = re.sub(r"\b\d+\b", lambda m: number(int(m[0])), text)
    text = re.sub(r"\b(?:km|kg|cm|mm|mg|ml|mph|kmh)\b",
                  lambda m: {"km": "kilometers", "kg": "kilograms", "cm": "centimeters",
                             "mm": "millimeters", "mg": "milligrams", "ml": "milliliters",
                             "mph": "miles per hour", "kmh": "kilometers per hour"}[m[0]], text)
    if not re.fullmatch(r"[A-Za-z][A-Za-z ,'\-]*[.?!]", text) or len(text) > 280:
        return None
    s = norm(text)
    if guard(text) or SITE.search(s) or re.search(
        r"\b(i am|i m|as a|i feel|i live|i grew|we are|we offer|our|i was|my (?:family|parents|body|age|life|name)|"
        r"human|real person|people say|email|visit|www|http\w*|dollars?|rupees?|years? old|i can see|on the screen|click|the button|your microphone|guarantee\w*)\b", s):
        return None
    return text
