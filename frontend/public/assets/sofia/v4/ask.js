// What a visitor asks in Hindi, Hebrew or Spanish about this page, in the plain English that her brain (../v3/brain.js) knows: [his words, the English]. The first that fits counts.
// Spanish stands here without accents, Hebrew without points, Hindi in Latin letters, as fold() and latin() of tongue.js give them.
// Nothing fits: null. Then the server is asked, with his own words; without a server she says that she does not know it.
import { talk } from './clauses.js';

const ES = [
  [/^(?:si|claro|vale|dale|por supuesto|de acuerdo|ok|okay|perfecto|bueno)(?: (?:si|claro|por favor|gracias|vale|hazlo|hagalo))*$/, 'yes please'],
  [/^(?:no|ahora no|no gracias|mejor no|nada mas)$/, 'no thanks'],
  [/\b(?:me (?:oye|oyes|escucha|escuchas)|(?:estas|esta|sigue|sigues) ahi)\b/, 'can you hear me'], [/\bmas (?:alto|fuerte)\b|\bno (?:te|le|la) (?:oigo|escucho)\b/, 'speak louder'], [/\bmas (?:despacio|lento)\b/, 'speak slower'],
  [/\bmicrofono\b.*\b(?:no|problema)\b|\bno\b.*\bmicrofono\b/, 'my microphone is not working'], [/\b(?:me (?:ve|ves|puede ver|puedes ver)|(?:puede|puedes) verme)\b/, 'can you see me'],
  [/\b(?:repit\w*|repet\w*|otra vez|que (?:dijo|dijiste|ha dicho))\b/, 'repeat that'], [/\b(?:equivoc\w*|no es (?:eso|lo que)|no pregunte eso|no me refiero)\b/, 'that is not what i asked'],
  [/^(?:sigue|siga|sigamos|continua|continue|adelante|prosiga)\b/, 'go on'], [/\b(?:cuenta\w*|cuente\w*|di|dime|diga\w*|explica\w*|explique\w*|sabe\w*) (?:un poco )?mas\b(?!.*\b(?:uavatar|nancy|modulos|avatar))|\bmas (?:detalles|informacion)\b|^(?:y )?(?:por que|algo mas)$/, 'tell me more'],
  [/\b(?:termin|colg|cerr|cuelg|cierr|sal)\w*\b.*\b(?:llamada|conversacion|esto)\b.*|\bcomo (?:termino|cuelgo|cierro|salgo)\b/, 'how do i end this'], [/\binterrump\w*|\binterrumpir\w*/, 'can i interrupt you'],
  [/\b(?:recorrido|tour|visita guiada)\b|\b(?:muestr|ensen)\w* (?:todo|la pagina|el sitio|la web)\b/, 'show me around'],
  // the parts of the page and the other pages, by their names
  [/\b(?:muestr\w*|ensen\w*|abr\w*|llev\w*|ver|vamos|ir|donde|baj\w*)\b.*\bmodulos?\b/, 'show me the modules'], [/\bmodulos?\b.*\b(?:entrenamiento|training)\b.*\blecciones\b/, 'does the training module have lessons'], [/\bmodulos\b/, 'what modules are there'],
  [/\b(?:preguntas (?:frecuentes|comunes|y respuestas)|faq)\b/, 'show me the faq'], [/\bcasos de uso\b|\b(?:muestr\w*|ensen\w*|ver|abr\w*|llev\w*|ir)\b.*\busos\b/, 'show me the use cases'],
  [/\b(?:funciones|caracteristicas|prestaciones)\b/, 'show me the features'], [/\b(?:muestr\w*|ensen\w*|ver|abr\w*|llev\w*|ir)\b.*\b(?:como funciona|pasos|ejemplos)\b/, 'show me the steps'],
  [/\b(?:seccion|parte)\b.*\bavatar propio\b/, 'show me the own avatar section'], [/\b(?:muestr\w*|ensen\w*|ver|abr\w*|llev\w*|ir)\b.*\bavatares\b/, 'show me the avatars'],
  [/\b(?:pagina (?:principal|inicial|de inicio)|primera pagina|al inicio|volver)\b/, 'open the home page'],
  [/\b(?:eleg\w*|elij\w*|escog\w*|selecc\w*)\b.*\bavatar\w*\b/, 'go to choose an avatar'],
  [/\b(?:llam\w*|hablar|hable|habla|comunic\w*|pas\w*|conect\w*|inici\w*|empez\w*|empiez\w*|pon|ponme|ponedme)\b.*\b(?:con|a) nancy\b(?!.*\b(?:video|voz)\b)/, 'call nancy'], [/\b(?:crear|creemos|crea|hacer|construir|quiero)\b.*\b(?:mi|un|mi propio) (?:propio )?avatar\b/, 'create my avatar'],
  // questions
  [/\bque (?:puedo hacer|funciona|se puede hacer) (?:hoy|ahora|ya)\b/, 'what works today'], [/\bque (?:hay|puedo encontrar|encuentro)\b.*\bpagina\b/, 'what can i find on this page'],
  [/\bque (?:es|son|significa) (?:un |los )?avatar\w*$/, 'what is an avatar'], [/\bdiferencia\b.*\bnancy\b/, 'what is the difference between you and nancy'], [/\bnancy\b.*\b(?:real|humana|persona|robot|maquina)\b/, 'is nancy a real person'],
  [/\b(?:video|videollamada|voz)\b.*\bnancy\b|\bnancy\b.*\b(?:video|videollamada|voz)\b|\bllamada\b.*\b(?:video|voz)\b/, 'is the call with nancy a video call'], [/\bnancy\b/, 'who is nancy'], [/\beitan\b/, 'who is eitan'], [/\bnoa\b/, 'who is noa'],
  [/\bcon quien (?:puedo|se puede) hablar\b|\bque avatares\b|\bcuantos avatares\b/, 'who can i talk to'],
  [/\b(?:eres|es usted|es esto|hablo con)\b.*\b(?:real|humana|humano|persona|robot|maquina|inteligencia artificial|ia|grabacion)\b/, 'are you a real person'],
  [/\bquien (?:te|la|lo|le) (?:hizo|creo|ha hecho|ha creado|fabrico)\b|\bquien esta detras\b/, 'who made you'], [/\bquien (?:eres|es usted|es sofia|habla)\b|\b(?:tu|su) nombre\b|\bcomo (?:te llamas|se llama)\b|\bque eres\b/, 'who are you'],
  [/\b(?:chatgpt|gpt|que modelo|que ia)\b|\bcomo sabes?\b|\bentiende[s]? (?:todo|de verdad)\b/, 'which ai model are you'], [/\b(?:tu|su) (?:cara|boca|rostro|voz)\b/, 'how does your face work'],
  [/\b(?:precios?|cuesta|cuestan|tarifas?|costes?|costos?|cuanto (?:vale|sale|cobran))\b/, 'what is the price'], [/\b(?:gratis|gratuit[oa]|hay que pagar)\b/, 'is this free'], [/\b(?:registrar(?:me|se|nos)?|una cuenta|crear cuenta)\b/, 'is uavatar an app'], [/\b(?:de que (?:va|trata)|sobre que es)\b.*\b(?:web|pagina|sitio|esto)\b/, 'what is this page'],
  [/\b(?:grab\w*|guard\w*|privacidad|mis datos|seguro|segura)\b/, 'do you record this'],
  [/\bcuanto (?:tiempo|tarda|dura)\b/, 'how long does the training take'], [/\bcuando\b/, 'when will it be ready'],
  [/\bque idiomas?\b|\b(?:hablas?|entiendes?|puedes? hablar) (?:en )?(?:espanol|ingles|hebreo|hindi|arabe|frances)\b|\bidiomas\b/, 'which languages do you speak'],
  [/\b(?:estudiantes?|alumn[oa]s?|ninos)\b.*\b(?:pregunt\w*|dudas?|entiend\w*)\b/, 'can a student ask questions'], [/\bpizarra\b/, 'how does the board work'], [/\b(?:asignaturas?|materias?|matematicas|ciencias|libros?|documentos?|materiales?)\b/, 'which subjects can it teach'],
  [/\bpara quien\b|\b(?:escuelas?|colegios?)\b|\bquien (?:lo|la) usa\b/, 'who is it for'], [/\b(?:profesor\w*|maestr[oa]s?|ensenar|clases?|aula|lecciones|educacion)\b/, 'tell me about the ai teachers'],
  [/\b(?:mi|un|tener un) (?:propio )?avatar(?: propio)?\b|\bavatar (?:propio|a medida|personalizado)\b|\bfotos?\b/, 'can i have my own avatar'],
  [/\b(?:contact\w*|correo|email|numero de telefono|reunion|cita|hablar con (?:una persona|alguien|su equipo))\b/, 'how can i contact you'], [/\b(?:movil|celular|telefono|ordenador|computadora|navegador|tableta)\b/, 'does it work on my phone'],
  [/\b(?:empresa|negocio|tienda|clinica|clientes)\b/, 'can i use it for my business'], [/\bpor que (?:deberia|usar|hablar)\b|\bventajas?\b|\bbeneficios?\b/, 'why should i use it'], [/\b(?:vision|mision|objetivo|meta)\b/, 'what is your vision'], [/\b(?:demo|demostracion|probar\w*)\b/, 'demo'],
  [/\bcomo (?:funciona|empiezo|empezar|se usa|lo uso|puedo (?:empezar|hablar|usar)|va esto)\b/, 'how does it work'],
  [/\b(?:que es|que hace|cuenta\w*|cuente\w*|explica\w*|explique\w*|habla\w*|informacion|saber)\b.*\b(?:uavatar|u avatar|esto|esta (?:pagina|web|empresa)|este sitio)\b|^(?:y )?que es esto$|\buavatar\b/, 'what is uavatar'],
  [/\b(?:ayuda\w*|que puedo (?:preguntar|hacer|decir)|que sabes hacer|en que puedes ayudar)\b/, 'what can i ask'],
  [/\b(?:como estas|como esta|que tal)\b/, 'how are you'], [/\bestoy (?:muy |un poco )?(?:triste|mal|cansad[oa]|agotad[oa])\b/, 'i am sad'], [/^(?:estoy )?(?:muy )?bien(?: gracias)?$/, 'i am good'],
  [/\bgracias\b/, 'thank you'], [/^(?:hola|buen[oa]s)\b/, 'hello'], [/\bno (?:lo )?se (?:que|si)\b/, 'i do not know what to ask'],
];
const HE = [
  [/^(?:כן|בטח|ברור|בסדר|אוקיי|אוקי|יאללה|סבבה|בשמחה|קדימה)(?: (?:כן|בבקשה|תודה|בטח))*$/, 'yes please'], [/^(?:לא|לא תודה|לא עכשיו|אולי אחר כך)$/, 'no thanks'],
  [/(?:שומעת|שומעים) אותי|^(?:את|סופיה את) שם/, 'can you hear me'], [/חזק יותר|יותר חזק|לא שומעי?ם? אותך|לא שומעת? אותך/, 'speak louder'], [/לאט יותר|יותר לאט/, 'speak slower'], [/המיקרופון .*(?:לא|בעיה)|(?:לא|בעיה).* מיקרופון/, 'my microphone is not working'], [/רואה אותי|רואים אותי/, 'can you see me'],
  [/(?:תחזרי|לחזור|חזרי) על|עוד פעם|שוב פעם|מה אמרת/, 'repeat that'], [/לא (?:את זה|זה מה) (?:ש)?(?:שאלתי|התכוונתי)|לא התכוונתי|טעית/, 'that is not what i asked'], [/^(?:תמשיכי|להמשיך|אפשר להמשיך|המשיכי)/, 'go on'],
  [/(?:ספרי|תספרי|לספר|לשמוע|להסביר|תסבירי)(?: לי)? (?:עוד|יותר)|עוד (?:פרטים|מידע)|^(?:למה|ומה עוד)$/, 'tell me more'], [/איך (?:מסיימים|סוגרים|מנתקים|יוצאים)/, 'how do i end this'], [/לקטוע|להפריע|להתפרץ/, 'can i interrupt you'],
  [/סיור|(?:תראי|להראות|הראי)(?: לי)? (?:את )?(?:הכול|הכל|העמוד|האתר)/, 'show me around'],
  [/(?:תראי|להראות|הראי|לראות|איפה|פתחי|תפתחי|לפתוח|לכי|לעבור|קחי).*מודול/, 'show me the modules'], [/מודול.*(?:training|אימון|הדרכה).*שיעורים/, 'does the training module have lessons'], [/מודולים/, 'what modules are there'],
  [/שאלות (?:ה?נפוצות|ו?תשובות)/, 'show me the faq'], [/(?:מקרי|דוגמאות) (?:ה)?שימוש|שימושים/, 'show me the use cases'], [/(?:^| )ה?(?:תכונות|אפשרויות|יכולות)(?: |$)/, 'show me the features'],
  [/(?:תראי|להראות|הראי|לראות|פתחי|לכי|לעבור|קחי).*(?:איך (?:זה )?עובד|השלבים|הדוגמאות)/, 'show me the steps'], [/(?:חלק|אזור|מקטע).*אווטאר (?:אישי|משלי)/, 'show me the own avatar section'], [/(?:תראי|להראות|הראי|לראות|פתחי|לכי|לעבור|קחי).*אווטארים/, 'show me the avatars'],
  [/(?:ה)?עמוד (?:הבית|הראשי|הראשון)|לדף הבית|דף הבית|לחזור להתחלה/, 'open the home page'], [/(?:לבחור|בחירת|תבחרי|נבחר) .*אווטאר/, 'go to choose an avatar'],
  [/(?:לדבר|להתקשר|תתקשרי|תעבירי|לעבור|חברי|תחברי|להתחיל שיחה|שיחה).* (?:עם |ל|אל )?ננסי(?!.*(?:וידאו|קול))/, 'call nancy'], [/(?:ליצור|לבנות|להכין|ניצור|רוצה).*אווטאר/, 'create my avatar'],
  [/מה (?:עובד|אפשר לעשות) (?:היום|עכשיו|כבר)/, 'what works today'], [/מה (?:יש|אפשר למצוא) בעמוד/, 'what can i find on this page'], [/מה זה (?:ה)?אווטאר(?:ים)?$/, 'what is an avatar'], [/הבדל.*ננסי/, 'what is the difference between you and nancy'],
  [/ננסי.*(?:אמיתית|אנושית|בן אדם|אדם|רובוט|מכונה)/, 'is nancy a real person'], [/(?:וידאו|קולית|קול).*ננסי|ננסי.*(?:וידאו|קולית|בקול)|שיחת (?:וידאו|קול)/, 'is the call with nancy a video call'], [/ננסי/, 'who is nancy'], [/איתן/, 'who is eitan'], [/(?:^| )נועה/, 'who is noa'],
  [/עם מי (?:אפשר|אני יכול|אני יכולה) לדבר|(?:אילו|איזה|כמה) אווטארים/, 'who can i talk to'], [/(?:^| )(?:את|זה|זאת|אני מדבר עם|אני מדברת עם) .*(?:אמיתי|אמיתית|אנושית|בן אדם|אדם|רובוט|מכונה|בינה מלאכותית|הקלטה)/, 'are you a real person'],
  [/מי (?:יצר|בנה|עשה|המציא|פיתח)|מי עומד מאחורי/, 'who made you'], [/מי את|מה את(?:$| )|איך קוראים לך|מה השם שלך|מה שמך|מי זאת סופיה|מי זו סופיה|מי מדבר/, 'who are you'], [/gpt|איזה מודל|איזו בינה|באמת מבינה/i, 'which ai model are you'], [/(?:הפנים|השפתיים|הפה|הקול) שלך/, 'how does your face work'],
  [/מחיר|כמה (?:זה )?(?:עולה|עולים)|עלות|תעריף/, 'what is the price'], [/חינם|צריך לשלם/, 'is this free'], [/להירשם|הרשמה|חשבון/, 'is uavatar an app'], [/^(?:אז )?על מה (?:ה)?(?:אתר|דף|עמוד)/, 'what is this page'], [/מקליט|הקלטה|שומרת|שומרים|נשמר|פרטיות|המידע שלי|בטוח/, 'do you record this'], [/כמה זמן/, 'how long does the training take'], [/(?:^| )מתי/, 'when will it be ready'],
  [/(?:איזה|אילו|באיזו|באילו) שפ|(?:מדברת|מבינה|לדבר) (?:ב)?(?:עברית|אנגלית|ספרדית|הינדי|ערבית|צרפתית)|שפות/, 'which languages do you speak'],
  [/(?:תלמיד|תלמידים|סטודנט|ילד|ילדים).*(?:לשאול|שואל|שאלה|שאלות|לא מבין)/, 'can a student ask questions'], [/(?:^| )ה?לוח/, 'how does the board work'], [/מקצועות|מקצוע|מתמטיקה|מדעים|ספרים|מסמכים|חומרי לימוד/, 'which subjects can it teach'],
  [/למי זה|בשביל מי|בתי ספר|בית ספר|מי משתמש/, 'who is it for'], [/(?:^| )ה?(?:מורה|מורים|מורות)|ללמד|שיעור|כיתה|חינוך/, 'tell me about the ai teachers'], [/אווטאר (?:משלי|אישי|שלי)|תמונות|תמונה/, 'can i have my own avatar'],
  [/ליצור קשר|יצירת קשר|מייל|מספר טלפון|פגישה|לדבר עם (?:מישהו|אדם|בן אדם|הצוות)/, 'how can i contact you'], [/(?:ב|ה|מ|ל)?(?:טלפון|נייד|מחשב|דפדפן|טאבלט)/, 'does it work on my phone'], [/עסק|חברה שלי|חנות|מרפאה|לקוחות/, 'can i use it for my business'],
  [/למה (?:כדאי|להשתמש|לדבר)|יתרונות|יתרון/, 'why should i use it'], [/חזון|מטרה/, 'what is your vision'], [/הדגמה|דמו|לנסות/, 'demo'], [/איך (?:זה |האתר |השיחה )?(?:עובד|עובדת|מתחילים|משתמשים|מדברים)|איך (?:אפשר|אני יכולה?) (?:להתחיל|לדבר|להשתמש)/, 'how does it work'],
  [/(?:מה זה|מה זאת|מה עושה|ספרי|תספרי|לספר|הסבר|להסביר|תסבירי|לדעת|מידע).*(?:uavatar|יו אווטאר|האתר|העמוד|החברה|הזה)|^(?:אז )?מה זה$|uavatar|יו אווטאר/i, 'what is uavatar'],
  [/עזרה|לעזור|מה אפשר (?:לשאול|לעשות|להגיד)|מה את יודעת/, 'what can i ask'], [/מה שלומך|מה נשמע|מה קורה|איך את/, 'how are you'], [/(?:אני )?(?:עצוב|עצובה|עייף|עייפה|מותש|מותשת)|יום (?:קשה|רע)/, 'i am sad'], [/^(?:אני )?(?:בסדר גמור|מצוין|מצוינת|ממש טוב|טוב תודה|הכול טוב)/, 'i am good'],
  [/תודה/, 'thank you'], [/^(?:שלום|היי|הי|בוקר טוב|ערב טוב|צהריים טובים)/, 'hello'], [/לא יודעת? מה/, 'i do not know what to ask'],
];
const HI = [
  [/^(?:haan|ha|ji|ji haan|haan ji|theek hai|thik hai|bilkul|zaroor|accha|acha)(?: (?:haan|ji|please|zaroor|theek hai|dikhao|bataiye|batao|karo))*$/, 'yes please'], [/^(?:nahi|nahin|ji nahi|abhi nahi|nahi shukriya)$/, 'no thanks'],
  [/\b(?:sun|sunai)\w* (?:de |pa )?(?:rahi|raha|rahe|sakti)\b|\bmeri (?:awaaz|awaz|aawaz) aa\b/, 'can you hear me'], [/\b(?:zor se|tez aawaz|awaaz badha|aawaz badha)\w*/, 'speak louder'], [/\b(?:dheere|dhire|aaraam se) (?:bol|baat)\w*/, 'speak slower'],
  [/\b(?:mujhe|hamein) dekh\w*\b.*\b(?:sakti|rahi|pa)\b/, 'can you see me'], [/\b(?:phir se|dobara|dubara|ek baar aur)\b|\bkya (?:kaha|bola)\b/, 'repeat that'], [/\b(?:galat samjh\w*|yeh nahi poocha|mera matlab yeh nahi|maine yeh nahi)\b/, 'that is not what i asked'], [/^(?:aage (?:bolo|boliye|bataiye)|jaari rakh\w*|chalu rakho)\b/, 'go on'],
  [/^(?:aur|thoda aur|zyada|aur kuch) (?:bata\w*|samjha\w*)|\bdetail (?:mein|me)\b/, 'tell me more'], [/\b(?:tok|beech mein bol)\w*/, 'can i interrupt you'], [/\b(?:band|khatam) kaise\b|\bkaise (?:band|khatam)\b/, 'how do i end this'], [/\b(?:page|site|website|sab|sab kuch) (?:dikha|ghuma)\w*\b/, 'show me around'],
  [/\bmodules?\b.*\b(?:dikha|khol|kahan|le chal)\w*/, 'show me the modules'], [/\btraining module\b.*\blessons?\b/, 'does the training module have lessons'], [/\bmodules\b/, 'what modules are there'], [/\b(?:faq|aam sawaal|sawaal jawab|common questions)\b/, 'show me the faq'], [/\buse cases?\b/, 'show me the use cases'], [/\bfeatures?\b/, 'show me the features'],
  [/\b(?:steps|examples?|udaharan)\b.*\b(?:dikha|khol)\w*/, 'show me the steps'], [/\bavatars?\b.*\b(?:dikha|khol)\w*/, 'show me the avatars'], [/\b(?:home ?page|pehla page|pehle page|wapas)\b/, 'open the home page'], [/\bavatar\b.*\bchun\w*/, 'go to choose an avatar'],
  [/\bnancy\b.*\b(?:se|ko) (?:\w+ )?(?:baat|call|phone|mila|jod)\w*(?!.*\bkaise\b)|\bnancy ko call\b/, 'call nancy'], [/\b(?:apna|mera|ek) (?:khud ka )?avatar\b.*\b(?:bana|banwa)\w*/, 'create my avatar'],
  [/\baaj kya\b/, 'what works today'], [/\bavatar kya (?:hai|hota)/, 'what is an avatar'], [/\bnancy\b.*\b(?:fark|antar)\b|\b(?:fark|antar)\b.*\bnancy\b/, 'what is the difference between you and nancy'], [/\bnancy\b.*\b(?:asli|insaan|robot|real)\b/, 'is nancy a real person'], [/\bnancy\b.*\bvideo\b|\bvideo call\b/, 'is the call with nancy a video call'],
  [/\bnancy\b/, 'who is nancy'], [/\beitan\b/, 'who is eitan'], [/\bnoa\b/, 'who is noa'], [/\bkis ?se baat\b|\bkis kis se\b|\bkaunse avatars?\b|\bkitne avatars?\b/, 'who can i talk to'], [/\b(?:aap|tum|yeh)\b.*\b(?:asli|insaan|robot|machine|real|ai|recording)\b/, 'are you a real person'],
  [/\b(?:kisne|kis ne) (?:\w+ )?bana\w*/, 'who made you'], [/\b(?:aap|tum) kaun\b|\b(?:aapka|tumhara) naam\b|\bsofia kaun\b/, 'who are you'], [/\b(?:chehra|awaaz|awaz|aawaz|honth) kaise\b/, 'how does your face work'],
  [/\b(?:price|daam|keemat|kimat|cost|kharcha|kitne ka|kitne paise|paise kitne|kitna (?:lagega|lagta|paisa))\b/, 'what is the price'], [/\b(?:free|muft|paise dene)\b/, 'is this free'], [/\b(?:record|save|privacy|mera data|safe)\w*\b/, 'do you record this'],
  [/\bkitna (?:time|samay|waqt)\b|\bkitne (?:ghante|din)\b/, 'how long does the training take'], [/\bkab\b/, 'when will it be ready'], [/\b(?:kaunsi|kitni|kaun kaun si) (?:bhasha|language)\w*|\bhindi (?:bol|aati|samajh)\w*/, 'which languages do you speak'],
  [/\b(?:student|bachch|bachche|bachcha|vidyarthi)\w*\b.*\b(?:pooch|puch|sawaal|sawal|samajh)\w*/, 'can a student ask questions'], [/\bboard\b/, 'how does the board work'], [/\b(?:subjects?|vishay|maths?|science|kitab|documents?)\b/, 'which subjects can it teach'], [/\b(?:kis ?ke liye|kin ?ke liye|schools?)\b/, 'who is it for'],
  [/\b(?:teachers?|classroom|class|padha|padhai|lessons?)\w*\b/, 'tell me about the ai teachers'], [/\b(?:apna|khud ka|mera) avatar\b|\bphotos?\b/, 'can i have my own avatar'], [/\b(?:contact|sampark|email|phone number|meeting|kisi insaan se)\b/, 'how can i contact you'], [/\b(?:mobile|phone|computer|laptop|browser)\b/, 'does it work on my phone'],
  [/\b(?:business|company|dukaan|shop|clinic|customers?)\b/, 'can i use it for my business'], [/\bkyun? (?:istemal|use|chahiye)\b|\b(?:fayda|fayde)\b/, 'why should i use it'], [/\bdemo\b/, 'demo'], [/\bkaise (?:kaam|chalta|shuru|use|istemal|baat)\b/, 'how does it work'],
  [/\b(?:uavatar|u avatar|yeh|yah|is (?:site|website|page))\b.*\b(?:kya|bata|samjha|baare)\w*|\buavatar\b/, 'what is uavatar'], [/\b(?:madad|help)\b|\bkya (?:pooch|puch)\w*/, 'what can i ask'], [/\b(?:kaise|kaisi) (?:ho|hain)\b|\bkya haal\b/, 'how are you'], [/\bmain (?:bahut |thoda )?(?:dukhi|udaas|thak|pareshan)\w*/, 'i am sad'], [/^(?:main )?(?:theek|thik|accha|badhiya) hoon?\b/, 'i am good'],
  [/\b(?:shukriya|dhanyavaad|dhanyavad|thanks|thank_you)\b/, 'thank you'], [/^(?:namaste|namaskar|hello|hi)\b/, 'hello'],
];
const RULES = { es: ES, he: HE, hi: HI };
/** `t`: folded and in small letters. */
export function english(t, tongue) {
  const s = t.toLowerCase().replace(/[^\p{L}\p{N}' ]+/gu, ' ').replace(/\s+/g, ' ').trim(), is = tongue === 'hi' ? null : talk(t, tongue);
  if (is?.has('only_stop')) return 'stop'; if (is?.has('bye') || /^(?:alvida|phir milenge)\b/.test(s)) return 'bye';
  return RULES[tongue]?.find(([his]) => his.test(s))?.[1] ?? null;
}
