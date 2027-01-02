"""Hinglish for the voice: the caption "Order mil gaya, lekin delivery 3 din late hai" becomes "Order मिल गया, लेकिन delivery तीन दिन late है". Kokoro and VoxCPM2 read Hindi only in its own
letters; in Latin letters they read it as English ("main" as in "main road"). The caption stays as it is.

    speakable(text)        Hindi words in Devanagari, English words in Latin letters; numbers, prices, units and times of a Hindi sentence in Hindi words. A sentence without a Hindi word comes
                           back unchanged, byte for byte. A word that nobody knows stays in Latin letters
    figures(text, "es")    a Spanish or Hebrew ("he") sentence: numbers, units, prices, times, telephone numbers, codes in words of that language. speakable does it by itself for such a line
    is_hindi_word(word)    True only for a word that is nothing else ("nahi", not "main" or "ho")
    for_kokoro(text, k)    what speakable gave, as sounds for Kokoro, each word read in its own language

First brain.spoken (codes, telephone numbers, brand names), then this. No import from the other files: the worker on the card and the tests can take it alone.
"""
from __future__ import annotations

import re

# One line: the word in its own letters, then the ways in which people write it in Latin letters. Spelling to be looked over by a person who reads both (docs/REAL_CALL.md)
_TABLE = """
है hai|हैं hain|हूँ hoon hun hu|हो ho|था tha|थी thi|थे thhe|होगा hoga|होगी hogi|होंगे honge|हुआ hua|हुई hui|हुए hue huye|होता hota|होती hoti|होते hote|होना hona|होने hone|हो ho
मैंने maine mainne|मुझे mujhe muje|मुझको mujhko|मुझसे mujhse|मेरा mera|मेरी meri|मेरे mere|हमें hume humein hamein hame|हमने humne hamne|हमारा hamara humara|हमारी hamari humari|हमारे hamare humare
आप aap|आपका aapka apka|आपकी aapki apki|आपके aapke apke|आपको aapko apko|आपने aapne apne|आपसे aapse apse|तुम tum|तुम्हारा tumhara|तुम्हारी tumhari|तुम्हें tumhe tumhein|तू tu
यह yeh|ये ye|वह woh vo|वो wo|इस iss|उस uss|इसका iska|इसकी iski|इसके iske|इसको isko|इसमें ismein isme|इससे isse|इसे ise|इसने isne|इसलिए isliye islie|उसका uska|उसकी uski|उसके uske|उसको usko|उसमें usmein usme|उससे usse|उसे usse|उसने usne
इनका inka|इनकी inki|इनके inke|उनका unka|उनकी unki|उनके unke|उनको unko|उन्हें unhe unhein|उन्होंने unhone|इन्हें inhe inhein|अपना apna|अपनी apni|खुद khud|दोनों dono donon
क्या kya kyaa|क्यों kyon kyun kyu|कब kab|कहाँ kahan kahaan|कौन kaun kon|कौनसा kaunsa konsa|कौनसी kaunsi konsi|कौनसे kaunse konse|कैसे kaise kese|कैसा kaisa|कैसी kaisi|कितना kitna|कितनी kitni|कितने kitne|किस kis|किसका kiska|किसको kisko|किसने kisne|किसी kisi|किधर kidhar
में mein mei|से se|को ko|का ka|की ki|के ke|ने ne|पे pe|तक tak|लिए liye lie|साथ saath sath|बाद baad|पहले pehle pahle|पहला pehla pahla|पहली pehli pahli|बीच beech|बारे baare|तरफ taraf|अंदर andar|बाहर bahar baahar|ऊपर upar oopar|नीचे neeche niche|आगे aage|पीछे peeche piche|सामने saamne samne|पास paas|दूर door_|बिना bina
और aur|या ya|लेकिन lekin|मगर magar|क्योंकि kyonki kyunki|ताकि taaki|अगर agar|जब jab_|जैसे jaise jese|जैसा jaisa|वैसे waise vaise|ऐसे aise ese|ऐसा aisa esa|ऐसी aisi|कि ki_|फिर phir fir|भी bhi|ही hee|सिर्फ sirf|बस bas|शायद shayad shaayad|बल्कि balki
नहीं nahi nahin nhi|ना naa|मत mat_|हाँ haan haa han|जी ji jee|ठीक theek thik|अच्छा achha accha acha|अच्छी achhi acchi achi|अच्छे achhe acche ache|बिल्कुल bilkul|ज़रूर zaroor zarur jaroor jarur|ज़रूरी zaroori zaruri jaroori|ज़रूरत zaroorat zarurat jarurat|सही sahi|गलत galat|सच sach|शुक्रिया shukriya|धन्यवाद dhanyavaad dhanyavad dhanyawad|नमस्ते namaste|माफ़ maaf|माफ़ी maafi|कृपया kripya|बधाई badhai badhaai|मुबारक mubarak|शाबाश shabash shaabaash|वाह waah wah
कुछ kuch kuchh|कोई koi|सबसे sabse|सबको sabko|सभी sabhi|सारा saara|सारी saari|सारे saare|हर har_|बहुत bahut bohot bahot|ज़्यादा zyada jyada zyaada|थोड़ा thoda thora|थोड़ी thodi|थोड़े thode|इतना itna|इतनी itni|इतने itne|उतना utna|काफ़ी kaafi kafi|पूरा poora pura|पूरी poori puri|पूरे poore pure_|आधा aadha adha|सिर्फ़ sirf
अब abhi_|अभी abhi|आज aaj|कल kal|परसों parson|रोज़ roz|सुबह subah|शाम shaam sham_|रात raat|दोपहर dopahar|बजे baje|दिन din|हफ़्ता hafta|हफ़्ते hafte|महीना mahina|महीने mahine|साल saal|समय samay|वक़्त waqt|जल्दी jaldi|देर der|कभी kabhi|हमेशा hamesha|तुरंत turant|फ़िलहाल filhaal filhal|घंटा ghanta|घंटे ghante|मिनट minat|यहाँ yahan yahaan|वहाँ wahan wahaan vahan|इधर idhar|उधर udhar|कहीं kahin kahi
काम kaam|बात baat|बातें baatein baaten|बातों baaton|चीज़ cheez cheej chiz|चीज़ें cheezein|लोग log_|लोगों logon|घर ghar|पैसा paisa|पैसे paise|रुपये rupaye rupay rupaiye|कीमत keemat kimat|दाम daam|मदद madad|सवाल sawaal sawal|जवाब jawaab jawab|मतलब matlab|वजह wajah vajah|तरीका tareeka tarika|तरीके tareeke tarike|कदम kadam|मुश्किल mushkil|आसान aasaan aasan asaan|परेशानी pareshani|परेशान pareshan|चिंता chinta|कोशिश koshish|फ़ायदा fayda faayda|नुकसान nuksaan nuksan|फ़र्क farak|शुरुआत shuruaat shuruat|शुरू shuru|ख़त्म khatam khatm|पता pata|नाम naam|दोस्त dost|भाई bhai|बच्चे bachche bacche|बच्चा bachcha baccha|कहानी kahani|ख़बर khabar|ख़ुशी khushi|ख़ुश khush|दुख dukh|अफ़सोस afsos|हिसाब hisaab hisab|सामान saamaan saman|दुकान dukaan dukan|शहर shahar sheher|रास्ता raasta rasta|हिस्सा hissa|ज़िंदगी zindagi|इंसान insaan insan|आदमी aadmi|जगह jagah|बार baar|ओर or_|आराम aaram aaraam|इंतज़ार intezaar intezar intzaar|भरोसा bharosa|सा sa|सी see_|पा pa|पाया paya paaya|पाए paye paaye|पाता paata pata_|पाती paati|पाते paate|बाकी baaki baki|बिल bil_|मौका mauka|मन mann|दिल dil|दिमाग dimaag dimag
बड़ा bada badaa|बड़ी badi|बड़े bade|छोटा chhota chota|छोटी chhoti choti|छोटे chhote chote|नया naya|नई nayi nai|नए naye|पुराना purana|पुरानी purani|बेहतर behtar|सस्ता sasta|महँगा mehenga mehnga|ख़राब kharab kharaab|साफ़ saaf|अलग alag|दूसरा doosra dusra|दूसरी doosri dusri|दूसरे doosre dusre|वही wahi|यही yahi|ऐसा aisa|कम kam_|लंबा lamba|तैयार taiyaar tayyar taiyar|बंद band_|चालू chaalu chalu|आख़िरी aakhri akhiri aakhiri|मेहनत mehnat|शानदार shandaar shaandaar|बढ़िया badhiya badiya
एक ek|तीन teen_|चार chaar char_|पाँच paanch panch|छह chhah chhe|सात saat|आठ aath|नौ nau|दस das_|सौ sau|हज़ार hazaar hazar hajar|लाख lakh laakh|करोड़ crore karod
गया gaya|गयी gayi gai|गए gaye|जाता jaata jata|जाती jaati jati|जाते jaate jate|जाना jaana|जाने jaane|जाए jaaye jaye|जाएगा jaayega jayega jaega|जाएगी jaayegi jayegi jaegi|जाएँगे jaayenge jayenge|जाऊँगा jaunga jaaunga|जाऊँगी jaungi jaaungi|जाओ jaao jao|जाइए jaiye jaaiye|आया aaya|आई aayi aai|आए aaye|आता aata|आती aati|आते aate|आना aana|आने aane|आएगा aayega aaega|आएगी aayegi aaegi|आएँगे aayenge|आओ aao|आइए aaiye aiye
रहा raha|रही rahi|रहे rahe|रहता rehta rahta|रहती rehti rahti|रहते rehte rahte|रहना rehna rahna|रहेगा rahega|रहेगी rahegi|रखा rakha|सकता sakta|सकती sakti|सकते sakte|सका saka|सके sake_|चुका chuka|चुकी chuki|चुके chuke|चाहिए chahiye chahie chaahiye|चाहता chahta chaahta|चाहती chahti chaahti|चाहते chahte chaahte|चाहो chaho|चाहें chahe chahein
किया kiya|की kee|किए kiye|करके karke|करूँ karu karun karoon|लिया liya|ली lee_|लिए liye|लेता leta|लेती leti|लेते lete|लेना lena|लेने lene|लेंगे lenge|लूँगा lunga loonga|लूँगी lungi loongi|लेगा lega|लेगी legi|लीजिए lijiye leejiye|लेकर lekar leke|दिया diya|दी dee di|दिए diye|देता deta|देती deti|देते dete|देना dena|देने dene|देंगे denge|दूँगा dunga doonga|दूँगी dungi doongi|देगा dega|देगी degi|दीजिए dijiye deejiye|दीजिएगा dijiyega|कीजिए kijiye keejiye|कीजिएगा kijiyega|देकर dekar deke|दूँ doon dun_|लूँ loon_ lun|वाला wala waala vala|वाली wali waali vali|वाले wale waale vale
समझा samjha|समझी samjhi|समझे samjhe|समझाना samjhana|समझाता samjhata|समझाती samjhati|समझाऊँ samjhaun samjhau|मिला mila|मिली mili|मिले mile_|हुआ hua|लगा laga|लगी lagi|लगे lage|बना bana|बनी bani|बने bane_|बताया bataya|बताई batayi|चला chala|चली chali|चले chale|भेजा bheja|भेजी bheji|टूटा toota tuta|टूटी tooti tuti|टूट toot_|पहुँचा pahuncha|पहुँच pahunch|पहुँचेगा pahunchega|पहुँचेगी pahunchegi|पहुँचा pahuncha|जानना jaanna janna|जानता jaanta janta|जानती jaanti janti|जानते jaante jante|जान jaan|मान maan|मानना maanna|मानता maanta
जो jo|जिस jis|जिसे jise|जिसने jisne|जिसमें jisme jismein|जिनके jinke|जितना jitna|जहाँ jahan jahaan|तो toh|उनसे unse|इनसे inse|इनमें inme inmein|उनमें unme unmein|उसी usi|इसी isi|किसे kise|यहीं yahin|वहीं wahin|हों hon|दें dein|कई kai|तरह tarah|अरे arre arey|वापस wapas vaapas wapis|अक्सर aksar|धीरे dheere dhire|बराबर barabar|सीधा seedha sidha|उल्टा ulta|अकेले akele|अकेला akela|असली asli|पक्का pakka|पक्की pakki|भारी bhaari bhari|सख़्त sakht|झूठी jhoothi|झूठा jhootha
इस्तेमाल istemal istemaal|इंसानी insaani insani|जगहों jagahon|दौरान dauraan dauran|यानी yaani yani|फ़ैसला faisla|हिस्से hisse|ख़र्चा kharcha|ख़र्च kharch|ग़लती galti|ग़लतियाँ galtiyan galtiyaan|अंदाज़ा andaaza andaza|अंदाज़े andaaze andaze|हाथ haath|पिछली pichhli pichli|पिछला pichhla pichla|अगला agla|अगली agli|अगले agle|भरोसे bharose|तारीफ़ taareef tareef|ग़लतफ़हमी galatfehmi|प्यार pyaar pyar|फ़र्क fark|राहत raahat rahat|नौकरी naukri|दिक्कत dikkat|गड़बड़ gadbad|पड़ोसी padosi|चाय chai|पसंद pasand|मायने maayne mayne|दूसरों doosron dusron|डर dar|डराना darana|पहचाना pehchaana pehchana|सकें sakein saken|आएँ aayein aayen|जाएँ jaayein jayein|कहूँगा kahunga|कहूँगी kahungi|बीस bees|जानकारी jaankari jankari|समझदार samajhdar|महसूस mehsoos|असल asal|शिकायत shikayat|सुझाव sujhaav sujhav|ग्राहक graahak|किताब kitaab kitab|पढ़ाई padhai padhaai|इम्तिहान imtihaan|आवाज़ aawaz awaaz aawaaz awaz|बातचीत baatcheet|बुरा bura|बुरी buri|चाहूँगा chahunga|चाहूँगी chahungi|ध्यान dhyaan dhyan|जानकर jaankar jankar|खलेगा khalega|ख़तरा khatra|ख़तरे khatre|ख़याल khayal khyaal khyal|किससे kisse|मज़ा maza|सलाह salah salaah|शब्द shabd|शब्दों shabdon|सुनाई sunai sunaai|तय tay|थका thaka|थकी thaki|थके thake|तुलना tulna|याद yaad|सी si
"""
# Verbs: every form of them is made. (in its own letters, in Latin letters)
_VERBS = {"कर": "kar", "बोल": "bol", "देख": "dekh", "सुन": "sun", "समझ": "samajh samjh", "मिल": "mil", "चल": "chal", "रुक": "ruk", "भेज": "bhej", "रख": "rakh", "लिख": "likh", "पढ़": "padh", "पूछ": "pooch puch poochh puchh", "खोल": "khol",
          "सोच": "soch", "लग": "lag", "बन": "ban", "ख़रीद": "khareed kharid", "बेच": "bech", "बदल": "badal badl", "रह": "reh rah", "कह": "keh kah", "निकल": "nikal nikl", "भूल": "bhool bhul", "दब": "dab", "पहुँच": "pahunch", "छोड़": "chhod chod", "जोड़": "jod", "हट": "hat", "चुन": "chun", "ढूँढ": "dhoondh dhoond dhundh", "बच": "bach", "बढ़": "badh", "माँग": "maang", "अटक": "atak atk", "निपट": "nipat nipt", "पड़": "pad", "सीख": "seekh sikh", "नाप": "naap", "माप": "maap", "झुक": "jhuk", "चुभ": "chubh", "बैठ": "baith", "खेल": "khel", "छूट": "chhoot chhut", "गिन": "gin", "दिख": "dikh", "टिक": "tik"}
_ENDS = {"ना": "na", "ने": "ne", "नी": "ni", "ता": "ta", "ते": "te", "ती": "ti", "ो": "o", "िए": "iye ie", "िएगा": "iyega", "कर": "kar", "ूँ": "un oon", "ूँगा": "unga oonga", "ूँगी": "ungi oongi", "ेंगे": "enge", "ोगे": "oge", "ेगा": "ega", "ेगी": "egi", "ें": "ein en", "ा": "a", "ी": "i", "े": "e"}
_OPEN_VERBS = {"बता": "bata", "बना": "bana", "दिखा": "dikha dikhaa", "खा": "kha", "चला": "chala", "लगा": "laga", "दबा": "daba", "मँगवा": "mangwa", "करवा": "karwa", "समझा": "samjha", "पहुँचा": "pahuncha", "हटा": "hata", "बचा": "bacha", "डरा": "dara", "सिखा": "sikha", "खो": "kho"}
_OPEN_ENDS = {"ना": "na", "ने": "ne", "नी": "ni", "ता": "ta", "ते": "te", "ती": "ti", "ओ": "o", "इए": "iye ie", "इएगा": "iyega", "कर": "kar", "ऊँ": "un oon", "ऊँगा": "unga oonga aunga", "ऊँगी": "ungi oongi aungi", "एँगे": "yenge enge", "ओगे": "oge", "एगा": "yega ega", "एगी": "yegi egi", "या": "ya", "ई": "yi", "ए": "ye", "": ""}
_NOT_THESE = {"rahi", "kara", "kari", "kare", "suna", "hate", "hati", "hata", "ruka", "bane", "bani", "mile", "male", "chale", "chala", "date", "bola", "ban", "sun", "mil", "lag", "hat", "dab", "chuna", "dabo", "lage", "pade", "gina", "gine", "gino", "pado", "gini", "ginne", "bache"}  # made by the rule, but English, a name, or written in another way

# Hindi and English at once: the words around it decide
_EITHER = {"main": "मैं", "me": "में", "to": "तो", "do": "दो", "is": "इस", "us": "उस", "hum": "हम", "ham": "हम", "par": "पर", "mat": "मत", "tab": "तब", "sab": "सब", "ab": "अब", "har": "हर", "hi": "ही", "na": "ना", "the": "थे", "log": "लोग", "bad": "बाद",
           "teen": "तीन", "char": "चार", "das": "दस", "lo": "लो", "le": "ले", "de": "दे", "ja": "जा", "aa": "आ", "jab": "जब", "kam": "कम", "sake": "सके", "pure": "पूरे", "use": "उसे", "man": "मन", "mile": "मिले", "band": "बंद", "bane": "बने", "bani": "बनी",
           "ruka": "रुका", "bola": "बोला", "suna": "सुना", "kare": "करे", "kari": "करी", "chuna": "चुना", "hata": "हटा", "kara": "करा"}
_WEAK = set("lie mere din hue ho se sa der di pa ya ye pe bas tu ne ke ka ki ko wo bol tha ji dee nau sau paya bata kha saal bada naye bina ek aye laga mila kal dil kis roz dost dam naam niche matlab milo jo jis hon kai dar bees pad gin khel bacha dara bach asal chai maap si tik kisse maza".split())  # names, short forms or words of other languages: alone they say nothing
_STEMS = {"ban": "बन", "sun": "सुन", "mil": "मिल", "lag": "लग", "hat": "हट", "dab": "दब", "toot": "टूट"}  # Hindi only before one of these:
_AFTER_STEM = set("raha rahi rahe gaya gayi gaye jaye jaaye jayega jaayega jayegi jaayegi jata jaata jati jaati jate jana jaana sakta sakti sakte liya lijiye lo lete leta leti diya dijiye chuka chuki chuke kar ke pa paya".split())
_BEFORE_THAT = set("hai hain tha thi bataya batao bataiye bola kaha socha lagta laga pata matlab kyunki yeh ye itna jaise boliye suna dekha samjha chahta chahti chahte".split())  # "kaha ki": that, not "of"
_MAIN_ENGLISH = set("problem problems reason reasons issue issues point points goal thing cause question part blocker step focus concern office branch page menu door road idea topic product feature difference challenge task".split())
_ENGLISH = set("a an of and or for with what how when where why who which can could will would should i you we they it he she this that these those don't doesn't didn't isn't can't won't let's it's i'm you're my your our their his her from by at on in are was were be been "
               "not have has had there here then than if but because so all any some please thank thanks know want need does did about into out up as no yes more like".split())


def _table() -> dict[str, str]:
    out: dict[str, str] = {}
    for verbs, ends in ((_VERBS, _ENDS), (_OPEN_VERBS, _OPEN_ENDS)):
        for own, ways in verbs.items():
            for end, lasts in ends.items():
                for way in ways.split():
                    for last in lasts.split() or [""]:
                        out.setdefault(way + last, own + end)
    for own, ways in _VERBS.items():
        for way in ways.split():
            out.setdefault(way, own)
    for word in _NOT_THESE:
        out.pop(word, None)
    for entry in re.split(r"[|\n]", _TABLE):
        own, *ways = entry.split() or [""]
        out |= {w: own for w in ways if not w.endswith("_")}  # "_": that one is English, or stands among _EITHER
    return out


_HINDI = _table()
DIGITS = ("शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस "
          "इकतालीस बयालीस तैंतालीस चौवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर "
          "पचहत्तर छिहत्तर सतहत्तर अठहत्तर उनासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पंचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे").split()
_UNITS = {"kg": "किलो", "kgs": "किलो", "km": "किलोमीटर", "kms": "किलोमीटर", "cm": "सेंटीमीटर", "mm": "मिलीमीटर", "ml": "मिलीलीटर", "gm": "ग्राम", "g": "ग्राम", "hrs": "घंटे", "hr": "घंटे", "mins": "मिनट", "min": "मिनट", "gb": "G B", "mb": "M B", "%": "परसेंट", "°c": "डिग्री"}
_HALVES = {"lakh": "लाख", "lakhs": "लाख", "laakh": "लाख", "crore": "करोड़", "crores": "करोड़", "karod": "करोड़", "hazaar": "हज़ार", "hazar": "हज़ार", "kg": "किलो", "kilo": "किलो", "ghante": "घंटे", "baje": "बजे"}
_MONEY = {"₹": "रुपये", "rs": "रुपये", "inr": "रुपये", "$": "डॉलर", "usd": "डॉलर", "€": "यूरो", "eur": "यूरो"}
_OWN = r"\u0900-\u0963\u0966-\u097F"  # the letters of Hindi, without its full stop


def number(n: int) -> str:
    """As it is said in India: 125000 is one lakh twenty-five thousand."""
    if n < 100:
        return DIGITS[n]
    for size, name in ((10_000_000, "करोड़"), (100_000, "लाख"), (1000, "हज़ार"), (100, "सौ")):
        if n >= size:
            return f"{number(n // size)} {name}" + (f" {number(n % size)}" if n % size else "")
    return ""


def _amount(digits: str, next_word: str = "") -> str:
    whole, _, part = digits.replace(",", "").partition(".")
    if not part or not int(part):
        return number(int(whole))
    if part == "5" and int(whole) and (next_word.lower() in _HALVES or next_word in _HALVES.values()):
        return {1: "डेढ़", 2: "ढाई"}.get(int(whole), f"साढ़े {number(int(whole))}")
    return f"{number(int(whole))} पॉइंट {' '.join(DIGITS[int(d)] for d in part)}"


def _clock(m: re.Match) -> str:
    hour, minute, word = int(m[1]), int(m[2]), (m[3] or "").strip()
    if hour > 24 or minute > 59:
        return m[0]
    if 13 <= hour:
        hour -= 12
    baje = " बजे" if word or not minute else ""
    return {0: f"{number(hour)} बजे", 15: f"सवा {number(hour)}{baje}", 45: f"पौने {number(hour % 12 + 1)}{baje}", 30: ({1: "डेढ़", 2: "ढाई"}.get(hour) or f"साढ़े {number(hour)}") + baje}.get(minute, f"{number(hour)} बजकर {number(minute)} मिनट")


_N = r"\d[\d,]*(?:\.\d+)?"


def _figures(text: str) -> str:
    """Only in a sentence that is Hindi. What holds letters and figures together (B4, 7QX415) stays."""
    text = re.sub(r"(?<![\w.,:])(\d{1,2}):(\d\d)\b(\s*(?:baje|बजे))?(?![:\d])", _clock, text)
    text = re.sub(rf"(₹|\$|€|\b(?:rs|inr|usd|eur)\b\.?)\s*({_N})(?![\w])(\s+(?:lakhs?|laakh|crores?|karod|hazaa?r|लाख|करोड़|हज़ार)(?![\w]))?",
                  lambda m: f"{_amount(m[2], (m[3] or '').strip())}{' ' + _HALVES.get(m[3].strip().lower(), m[3].strip()) if m[3] else ''} {_MONEY[m[1].lower().rstrip('.')]}", text, flags=re.I)
    text = re.sub(rf"(?<![\w.,:/-])({_N})\s?(kgs?|kms?|cm|mm|ml|gm|g|hrs?|mins?|gb|mb|%|°c)(?![\w])", lambda m: f"{_amount(m[1], m[2])} {_UNITS[m[2].lower()]}", text, flags=re.I)
    text = re.sub(rf"(?<![\w.,:/-])(\d{{1,3}})\s?-\s?(\d{{1,3}})(?=\s+[a-z{_OWN}])", lambda m: f"{number(int(m[1]))} {number(int(m[2]))}", text, flags=re.I)  # "3-4 din"
    return re.sub(rf"(?<![\w.,:/-])({_N})(?![\w:/-]|[.,]\d)(?=(?:\s+([a-z]+|[{_OWN}]+))?)", lambda m: _amount(m[1], m[2] or ""), text, flags=re.I)


def is_hindi_word(word: str) -> bool:
    return word.lower() in _HINDI and word.lower() not in _WEAK or bool(re.fullmatch(rf"[{_OWN}]+", word))


def _short_form(word: str) -> bool:
    return word.isascii() and word.isupper() and 1 < len(word) < 5  # PE, KA


def _sentence(text: str) -> str:
    places = [(m.start(), m.end(), m[0]) for m in re.finditer(rf"[{_OWN}]+|[A-Za-z]+(?:['’][a-z]+)?", text)]
    low = [w.lower().replace("’", "'") for _, _, w in places]
    if not any(is_hindi_word(w) and not _short_form(t) for w, (_, _, t) in zip(low, places)):
        return text
    sure = [(w in _HINDI or is_hindi_word(w)) and not _short_form(t) for w, (_, _, t) in zip(low, places)]
    side = [1 if s else -1 if w in _ENGLISH else 0 for s, w in zip(sure, low)]
    lean = 1 if sum(side) >= 0 else -1

    def around(n: int) -> bool:
        """The nearest word of which the language is known, on both sides; between two equally near ones the whole sentence decides."""
        for far in range(1, len(low)):
            found = {side[i] for i in (n - far, n + far) if 0 <= i < len(low)} - {0}
            if found:
                return (found.pop() if len(found) == 1 else lean) > 0
        return lean > 0

    def hindi(n: int) -> str:
        w, after, before = low[n], low[n + 1] if n + 1 < len(low) else "", low[n - 1] if n else ""
        if w == "ki" and before in _BEFORE_THAT:
            return "कि"
        if w == "kaha":  # said, or where
            return "कहा" if before[-2:] == "ne" or after in ("ki", "tha", "hai") and n else "कहाँ"
        if sure[n]:
            return _HINDI.get(w, "")
        if w in _STEMS:
            return _STEMS[w] if after in _AFTER_STEM else ""
        if w not in _EITHER or w == "use" and text[places[n][0] - 1:places[n][0]] == "-":
            return ""  # "single-use" is English in every sentence
        last = n + 1 == len(low) or text[places[n][1]:places[n + 1][0]].strip() != ""  # before a comma or the end
        wrong = (w == "main" and after in _MAIN_ENGLISH or w == "the" and not (last and n and side[n - 1] >= 0) or w == "log" and after in ("in", "out", "file", "files") or w == "tab" and (before in ("new", "this", "browser") or after in ("pe", "par", "mein", "me", "kholo"))
                 or w == "is" and (last or n and side[n - 1] < 0 or not sure[n + 1] and after not in _EITHER and not (n + 2 < len(low) and sure[n + 2] and (n == 0 or side[n - 1] > 0))) or w == "use" and after[:3] in ("kar", "kiy", "hot", "hua", "ho") or w == "pure" and side[n - 1] <= 0 and after not in ("din", "saal") or w == "band" and after[:3] not in ("hai", "ho", "kar", "kiy", "hua", "hoj", "ho "))
        return "" if wrong or not around(n) else _EITHER[w]

    out, at = [], 0
    for n, (a, b, w) in enumerate(places):
        out += [text[at:a], hindi(n) or w]
        at = b
    return _figures("".join(out) + text[at:])


# ---------- Spanish and Hebrew: what stands in figures, in words of the same language
# As a card writes them: "1,000" is a thousand, "1.5" and "1,5" are one and a half. "1.500" can be read in two ways, so it is said as it is written, figure by figure.
_ES = ("cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro veinticinco veintiséis veintisiete veintiocho veintinueve").split()
_ES_TENS = "treinta cuarenta cincuenta sesenta setenta ochenta noventa".split()
_ES_HUNDREDS = "ciento doscientos trescientos cuatrocientos quinientos seiscientos setecientos ochocientos novecientos".split()
_HE_F = "אפס אחת שתיים שלוש ארבע חמש שש שבע שמונה תשע עשר".split()
_HE_M = "אפס אחד שניים שלושה ארבעה חמישה שישה שבעה שמונה תשעה עשרה".split()
_HE_TENS = "עשרים שלושים ארבעים חמישים שישים שבעים שמונים תשעים".split()
_HE_THOUSANDS = "אלף אלפיים שלושת ארבעת חמשת ששת שבעת שמונת תשעת עשרת".split()
# (one, many, "f" or "m")
_THINGS = {
    "es": {"ml": ("mililitro", "mililitros", "m"), "l": ("litro", "litros", "m"), "mm": ("milímetro", "milímetros", "m"), "cm": ("centímetro", "centímetros", "m"), "km": ("kilómetro", "kilómetros", "m"), "kg": ("kilogramo", "kilogramos", "m"),
           "g": ("gramo", "gramos", "m"), "mg": ("miligramo", "miligramos", "m"), "µg": ("microgramo", "microgramos", "m"), "µm": ("micra", "micras", "f"), "%": ("por ciento", "por ciento", ""), "°c": ("grado", "grados", "m"), "°": ("grado", "grados", "m"),
           "h": ("hora", "horas", "f"), "min": ("minuto", "minutos", "m"), "€": ("euro", "euros", "m"), "$": ("dólar", "dólares", "m"), "₹": ("rupia", "rupias", "f"), "₪": ("séquel", "séqueles", "m")},
    "he": {"ml": ("מיליליטר", "מיליליטר", "m"), "l": ("ליטר", "ליטר", "m"), "mm": ("מילימטר", "מילימטר", "m"), "cm": ("סנטימטר", "סנטימטר", "m"), "km": ("קילומטר", "קילומטר", "m"), "kg": ("קילוגרם", "קילוגרם", "m"),
           "g": ("גרם", "גרם", "m"), "mg": ("מיליגרם", "מיליגרם", "m"), "µg": ("מיקרוגרם", "מיקרוגרם", "m"), "µm": ("מיקרון", "מיקרון", "m"), "%": ("אחוז", "אחוזים", "m"), "°c": ("מעלה", "מעלות", "f"), "°": ("מעלה", "מעלות", "f"),
           "h": ("שעה", "שעות", "f"), "min": ("דקה", "דקות", "f"), "€": ("יורו", "יורו", "m"), "$": ("דולר", "דולר", "m"), "₹": ("רופי", "רופי", "m"), "₪": ("שקל", "שקלים", "m")}}
_SAME_THING = {"μg": "µg", "mcg": "µg", "μm": "µm", "hrs": "h", "hr": "h", "mins": "min", "usd": "$", "eur": "€", "inr": "₹", "rs": "₹", "rs.": "₹", "ils": "₪", "nis": "₪", "euros": "€", "kgs": "kg"}
_SIGNS = {"es": {"plus": "más", "point": "punto", "comma": "coma", "minus": "menos", "at": "arroba", "by": "por", "to": "a", "am": "de la mañana", "pm": "de la tarde", "night": "de la noche"},
          "he": {"plus": "פלוס", "point": "נקודה", "comma": "נקודה", "minus": "מינוס", "at": "שטרודל", "by": "על", "to": "עד", "am": "בבוקר", "pm": "אחר הצהריים", "night": "בערב"}}
_ES_MALE = set("día días sistema sistemas problema problemas programa programas idioma idiomas tema temas mapa mapas gramas".split())
_HE_FEMALE = set("שנים פעמים מילים נשים ערים ביצים דרכים אבנים רגליים ידיים עיניים פעם אבן דרך יד עיר".split())  # they look male
_HE_MALE = set("שבועות לילות מקומות מספרים שולחנות חלונות רחובות אבות ארונות קירות יתרונות פתרונות חשבונות רעיונות דוחות עמודות לילה מקרה בית צוות שירות אירוע צעד".split()) - {"עמודות"}  # they look female


_HE_COUNTED = set("יום שנה איש אדם שבוע חודש לילה שעה דקה שנייה פעם יחידה קופסה מוצר דוח דבר שלב פריט אריזה מידה גודל אחד".split()) - {"אחד"}  # one, or more than ten, of them


def _es(n: int, of: str = "") -> str:
    """`of`: "m" or "f" for the thing that is counted, "" when nothing is."""
    if n < 30:
        return {"m": {1: "un", 21: "veintiún"}, "f": {1: "una", 21: "veintiuna"}}.get(of, {}).get(n) or _ES[n]
    if n < 100:
        return _ES_TENS[n // 10 - 3] + (f" y {_es(n % 10, of)}" if n % 10 else "")
    if n < 1000:
        return "cien" if n == 100 else " ".join(filter(None, (re.sub("os$", "as" if of == "f" else "os", _ES_HUNDREDS[n // 100 - 1]), n % 100 and _es(n % 100, of))))
    size, name = (1_000_000, "millones") if n >= 1_000_000 else (1000, "mil")
    many = n // size
    head = ("un millón" if size > 1000 else "mil") if many == 1 else f"{_es(many, 'm').replace('cientos', 'cientas' if of == 'f' and size == 1000 else 'cientos')} {name}"
    return head + (f" {_es(n % size, of)}" if n % size else "")


def _he_parts(n: int, of: str) -> list[str]:
    small = _HE_M if of == "m" else _HE_F
    if n <= 10:
        return [small[n]]
    if n < 20:
        first = {1: "אחד" if of == "m" else "אחת", 2: "שנים" if of == "m" else "שתים"}.get(n - 10) or small[n - 10]
        return [first + (" עשר" if of == "m" else " עשרה")]
    if n < 100:
        return [_HE_TENS[n // 10 - 2], *([small[n % 10]] if n % 10 else [])]
    if n < 1000:
        return [{1: "מאה", 2: "מאתיים"}.get(n // 100) or f"{_HE_F[n // 100]} מאות", *(_he_parts(n % 100, of) if n % 100 else [])]
    size = 1_000_000 if n >= 1_000_000 else 1000
    many, rest = divmod(n, size)
    if size == 1000:
        head = _HE_THOUSANDS[many - 1] + (" אלפים" if many > 2 else "") if many <= 10 else f"{_he(many, 'm')} אלף"
    else:
        head = {1: "מיליון", 2: "שני מיליון"}.get(many) or f"{_he(many, 'm')} מיליון"
    return [head, *(_he_parts(rest, of) if rest else [])]


def _he(n: int, of: str = "") -> str:
    *first, last = _he_parts(n, of)
    return " ".join([*first, ("ו" if first else "") + last])


def _gender(word: str, tongue: str, one: bool = False) -> str:
    """Of the thing that is counted, as its end shows it."""
    if not word:
        return ""
    if tongue == "he" and not re.search("(?:ים|ות)$", word) and word not in _HE_COUNTED or tongue == "es" and not one and word[-1:] != "s":
        return ""  # "2027 היו": nothing is counted here
    if tongue == "es":
        return "f" if word.lower() not in _ES_MALE and re.search(r"(?:as?|ción|ciones|dad|dades|ud|veces|noches|tardes|clases|partes|bases|llaves)$", word.lower()) else "m"
    return "f" if word in _HE_FEMALE or word not in _HE_MALE and re.search("[הת]$", word) else "m"


def _said(digits: str, tongue: str, of: str = "") -> tuple[str, int | None]:
    """(the number in words, its worth when it is a whole one)"""
    say, signs = _es if tongue == "es" else _he, _SIGNS[tongue]
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", digits):
        digits = digits.replace(",", "")
    whole, sign, part = re.match(r"(\d+)([.,]?)(\d*)$", digits).groups()
    if not part:
        n = int(whole)
        return (say(n, of), n) if n < 1_000_000_000 and (len(whole) < 2 or whole[0] != "0") else (" ".join(say(int(d)) for d in whole), None)
    return " ".join([say(int(whole)), signs["point" if sign == "." and len(part) == 3 and whole != "0" else "comma"], *(say(int(d)) for d in part)]), None


def _counted(digits: str, tongue: str, thing: tuple[str, str, str] | None = None, word: str = "") -> str:
    """"1 caja" is "una caja", "2 ימים" is "שני ימים". `thing`: from _THINGS, or `word`: as it stands in the sentence."""
    of = thing[2] if thing else "" if re.fullmatch(r"(?:19|20)\d\d", digits) else _gender(word, tongue, digits == "1")
    said, n = _said(digits, tongue, of)
    name = (thing[0] if n == 1 or tongue == "he" and thing[0] == "אחוז" and not (n and 2 <= n <= 10) or tongue == "he" and thing[0] == "שקל" and n and n > 10 and n % 100 > 10 else thing[1]) if thing else word
    if tongue == "he" and not of:
        return f"{said} {name}".strip()
    if tongue == "he" and n == 1 and name:
        return f"{name} {said}"
    if tongue == "he" and n == 2 and name:
        said = "שני" if of == "m" else "שתי"
    return f"{said} {name}".strip()


_FIGURE = r"\d+(?:,\d{3})*(?:[.,]\d+)?"
_UNIT = r"(ml|mm|cm|km|kgs?|mg|mcg|[µμ]g|[µμ]m|g|l|hrs?|h|mins?|%|°\s?c|°)"
_COIN = r"(€|\$|₹|₪|usd|eur|euros|inr|ils|nis|rs\.?)"


def figures(text: str, tongue: str) -> str:
    """A Spanish ("es") or Hebrew ("he") sentence without a figure in it: numbers, units, money, times, telephone numbers, codes and addresses in words. What holds letters and figures together (B4, COVID-19) stays."""
    if not re.search(r"\d|@|www\.", text):
        return text
    signs, things, one = _SIGNS[tongue], _THINGS[tongue], (lambda d: _said(d, tongue)[0])
    own = "[a-záéíóúüñ]+" if tongue == "es" else "[\u05d0-\u05ea]+"
    thing = lambda x: things[_SAME_THING.get(x, x)] if (x := re.sub(r"\s", "", x.lower())) else None  # noqa: E731

    def clock(m: re.Match) -> str:
        hour, minute, part = int(m[1]), int(m[2]), (m[3] or "").replace(".", "").strip().lower()
        if hour > 24 or minute > 59:
            return m[0]
        say = "una" if tongue == "es" and hour == 1 else one(m[1].lstrip("0") or "0")
        if minute and tongue == "es":
            say += {15: " y cuarto", 30: " y media"}.get(minute) or f" y {one(str(minute))}"
        elif minute:
            say += {15: " ורבע", 30: " וחצי"}.get(minute) or (" " if minute > 20 and minute % 10 else " ו") + one(str(minute))
        return say + (f" {signs['night' if part == 'pm' and 8 <= hour < 12 else part]}" if part in ("am", "pm") else "")

    def code(m: re.Match) -> str:
        if not (re.search(r"\d", m[0]) and re.search(r"[A-Z]", m[0])) or re.fullmatch(r"\d+(?:G|FR|ML|MM)|COVID-19", m[0]):
            return m[0]
        return ", ".join(" ".join(one(ch) if ch.isdigit() else ch for ch in part) for part in re.split(r"[/\-]", m[0]) if part)

    t = re.sub(r"(?<![\w.])[\w.\-]+@[\w\-]+(?:\.[\w\-]+)+", lambda m: m[0].replace("@", f" {signs['at']} ").replace(".", f" {signs['point']} "), text)
    t = re.sub(r"\bwww\.([\w.\-]+?)(?=[.,]?(?:\s|$))", lambda m: f"w w w {signs['point']} " + m[1].replace(".", f" {signs['point']} "), t)
    t = re.sub(r"(\+?)(\d[\d -]{8,}\d)", lambda m: " ".join(([signs["plus"]] if m[1] else []) + [one(d) for d in m[2] if d.isdigit()]), t)
    t = re.sub(r"(?<![A-Za-z0-9])[A-Z0-9][A-Z0-9/\-]{3,}(?![A-Za-z0-9])", code, t)
    t = re.sub(r"(?<![\w.,:])(\d{1,2}):(\d\d)(?![:\d])(?:\s?h\b)?(\s?[ap]\.?m\b\.?)?", clock, t)
    t = re.sub(r"\b24/7\b", lambda m: f"{one('24')} {one('7')}", t)
    t = re.sub(rf"(?<![\w.,:/-])({_FIGURE})\s?[x×]\s?({_FIGURE})(?![\w])", lambda m: f"{one(m[1])} {signs['by']} {m[2]}", t)
    gauge = (lambda m: f"calibre {one(m[1])}") if tongue == "es" else (lambda m: f"{one(m[1])} גייג'")
    t = re.sub(r"(?<![\w.,:/-])(\d\d)\s?G\b", gauge, t)
    t = re.sub(rf"(?<![\w.,:/-])({_FIGURE})\s?-\s?(?={_FIGURE}(?:\s|%))(\S+)(?=\s?({own})?)", lambda m: f"{one(m[1]) if not m[3] or tongue == 'es' else _said(m[1], tongue, _gender(m[3], tongue))[0]} {signs['to']} {m[2]}", t, flags=re.I)  # "3-5 días"
    t = re.sub(rf"(?<![\w.,:/])(?:(?<=\s)|(?<=^))[-\u2212](?={_FIGURE}\s?°)", f"{signs['minus']} ", t)
    t = re.sub(rf"(?<![\w.,:/]){_COIN}\s?({_FIGURE})(?![\w])", lambda m: _counted(m[2], tongue, thing(m[1])), t, flags=re.I)
    t = re.sub(rf"(?<![\w.,:/])({_FIGURE})\s?{_COIN}(?![\w])", lambda m: _counted(m[1], tongue, thing(m[2])), t, flags=re.I)
    before = "(?<![a-zA-Z0-9_.,:/-])" if tongue == "es" else "(?<![a-zA-Z0-9_.,:/])(?<![a-zA-Z0-9]-)"
    t = re.sub(rf"{before}({_FIGURE})\s?{_UNIT}(?![\w])", lambda m: _counted(m[1], tongue, thing(m[2])), t, flags=re.I)
    t = re.sub(rf"{before}({_FIGURE})(?![\w:/]|-[\w]|[.,]\d)(?:\s({own}))?", lambda m: _counted(m[1], tongue, word=m[2] or ""), t, flags=re.I)
    return re.sub("(?<![\u05d0-\u05ea])([ושהבלמכ]{1,2})-(?=[\u05d0-\u05ea])", r"\1", t) if tongue == "he" else t  # "ב-10" is one word


_MARK = re.compile("[¿¡ñáéíóú]")
_IN_SPANISH = re.compile(r"\b(?:el|la|las|los|un|una|de|del|en|es|y|que|para|por|con|su|sus|pero|muy|muchas|muchos|cosas|vez|esa|ese|eso|esta|este|tiene|puede|cuando|donde|porque|solo|usted|vale|claro|son|menos|bien|no|se|lo|le|me|dos|tres|dias|viene|mide|pesa|cuesta|hay)\b", re.I)
_IN_ANOTHER = re.compile(r"\b(?:hai|hain|nahi|nahin|kya|ka|ki|ke|ko|mein|aur|aap|hoon|raha|rahi|rahe|the|is|are|and|of|you|for|with|my|to|has|have|needs?|we|it|in|on|at|i|he|she|this|that|your|our|can|what|how|main|tum|hum|do|din|bhi|toh|abhi|chahiye|karo|dijiye|dena|lena)\b", re.I)


def _which(text: str) -> str:
    """"he", "es" or "" (English, Hindi, or nobody knows). Spanish only on proof: a mark that only Spanish has, or two small words, and none of English or Hindi."""
    if re.search("[\u05d0-\u05ea]", text):
        return "he"
    return "es" if not has_hindi(text) and (_MARK.search(text) or len(_IN_SPANISH.findall(text)) >= 2 and not all(re.fullmatch("de|me|la|le|lo|el|no|se|y|un|a", x, re.I) for x in _IN_SPANISH.findall(text))) and not _IN_ANOTHER.search(text) else ""


def speakable(text: str, tongue: str = "") -> str:
    """`tongue`: the language of the talk, when it is known; else the line shows it."""
    if (of := tongue if tongue in _SIGNS else "" if tongue else _which(text)):
        return figures(text, of)
    if text.isascii() and not any(is_hindi_word(w) for w in re.findall(r"[a-z]+", text.lower())):
        return text
    return "".join(_sentence(part) for part in re.split(r"(?<=[.?!।])(?<!\bRs\.)(?<!\brs\.)(?<!\bDr\.)(?<!\bMr\.)(?<!\bNo\.)(?=\s)", text))


# ---------- for Kokoro: the sounds themselves. Its own text step knows one language for a sentence; here every word is read in its own
_MENDED = [(re.compile(a), b) for a, b in ((r"r\.(h?)", r"ɽ\1"),  # "." would be a full stop inside of बड़ा
                                           (r"\bj[ˌˈ]?əh\b", "jˈeː"), (r"\bʋ[ˌˈ]?əh\b", "ʋˈoː"),  # यह, वह as people say them
                                           (r"ʌhə(?=[lnt])ˌ?", "ɛh"), (r"\bməhˈʌnɡ", "mˈɛhɛ̃ɡ"), (r"ɽhən", "ɽʰn"), (r"ək([ˌˈ]?)əɾ\b", r"k\1əɾ"))]  # पहले, कहना, महँगा, पढ़ना, सुनकर
_INDIAN = str.maketrans({"t": "ʈ", "d": "ɖ", "ɹ": "ɾ", "θ": "t", "ð": "d", "ɾ": "ʈ", "ɚ": "ə"})  # English words in the mouth of a Hindi speaker


def for_kokoro(text: str, kokoro, indian: bool = False) -> tuple[str, dict]:
    """What Kokoro.create gets: the text itself when it holds no Hindi letters, else its sounds. `kokoro`: a kokoro_onnx.Kokoro."""
    return (sounds(text, kokoro.tokenizer.phonemize, indian), {"is_phonemes": True}) if has_hindi(text) else (text, {})


def has_hindi(text: str) -> bool:
    return bool(re.search(rf"[{_OWN}]", text))


def sounds(text: str, read, indian: bool = False) -> str:
    """`text`: from speakable. `read(words, language)`: words to sounds, "hi" or "en-us" (kokoro's tokenizer.phonemize). `indian`: English words as a Hindi voice says them."""
    out = []
    for part in re.findall(rf"[{_OWN}]+(?:\s+[{_OWN}]+)*|[A-Za-z0-9](?:[^{_OWN}.,;:!?।—]*[A-Za-z0-9])?|[.,;:!?।—]+|\s+", text):
        if not part.strip():
            out.append(" ")
        elif part[0] in ".,;:!?।—":
            out.append(part.replace("।", "."))
        elif has_hindi(part):
            said = read(part, "hi")
            for wrong, right in _MENDED:
                said = wrong.sub(right, said)
            out.append(said)
        else:
            said = read(part, "en-us").strip()
            out.append(said.translate(_INDIAN) if indian else said)
    return re.sub(r"\s+", " ", "".join(out)).strip()
