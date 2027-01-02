// Her lines in Hindi, Hebrew and Spanish, and what the questions of a visitor in these languages are in plain English (the part "languages" of SOFIA_INTERACTION).
// Her brain (../v3/brain.js) thinks in English: english() turns the question, the brain decides, its(id, tongue) finds the line. So yes, no, "tell me more" and the open offers go on as ever.
// Every line says what the English one of the same name says, nothing more (test: src/sofia/tongues.test.ts holds the numbers and names). Written by the AI; no native reader has seen them yet.
// Hindi and Spanish are recorded in her voice: v/hi_price.mp3 ... (scripts/sofia/more.py). Hebrew has no voice here: it is written, and she says so.
import { LINES } from '../v3/lines.js';
import { register, spoken } from './face.js';

const T = `hi: Hi, main Sofia hoon! Aap kya jaanna chahenge?|Hola, soy Sofia. ¿Qué le gustaría saber?|היי, אני סופיה! מה תרצו לדעת?
hello: Namaste!|¡Hola!|שלום!
back: Phir se namaste! Aur kya bataoon?|¡Hola de nuevo! ¿Qué más le cuento?|שלום שוב! מה עוד אפשר לספר?
what: UAvatar par aap AI avatars se seedhe baat kar sakte hain. Aap bolte hain, ve jawab dete hain, aur aap beech mein kabhi bhi tok sakte hain.|Con UAvatar se habla con avatares de inteligencia artificial en tiempo real. Usted habla, ellos responden, y puede interrumpir cuando quiera.|ב-UAvatar מדברים עם אווטארים של בינה מלאכותית בזמן אמת. אתם מדברים, הם עונים, ואפשר לקטוע אותם בכל רגע.
isnt: Yeh app nahi hai, aur account ki zaroorat nahi hai. Yeh abhi poora bana bhi nahi hai. AI teachers aur aapka apna avatar abhi ban rahe hain.|No es una aplicación, y no hace falta una cuenta. Tampoco está terminado. Los profesores de inteligencia artificial y su propio avatar todavía están en construcción.|זו לא אפליקציה, ולא צריך חשבון. זה גם עוד לא גמור. המורים של הבינה המלאכותית והאווטאר האישי עדיין בבנייה.
page: Is page par aap avatars se mil sakte hain, dekh sakte hain ki baatcheet kaise hoti hai, aur neeche aam sawaalon ke jawab hain.|En esta página puede conocer a los avatares, ver cómo funciona una conversación, y más abajo hay respuestas a preguntas comunes.|בעמוד הזה אפשר להכיר את האווטארים ולראות איך שיחה עובדת, ולמטה יש תשובות לשאלות נפוצות.
today: Aaj do cheezein chalti hain. Mujhse aap muft mein baat kar sakte hain. Aur aap Nancy ko call kar sakte hain.|Hoy funcionan dos cosas. Conmigo puede hablar gratis. Y puede llamar a Nancy.|היום עובדים שני דברים. איתי אפשר לדבר בחינם. ואפשר להתקשר לננסי.
nancy_me: Main yahan guide hoon. Nancy products ke liye hai, aur ve jaanche hue facts par hi rehti hai.|Yo soy la guía aquí. Nancy es la de los productos, y se limita a datos comprobados.|אני המדריכה כאן. ננסי היא זו של המוצרים, והיא נצמדת לעובדות שנבדקו.
hear: Haan, mujhe aapki baat sunai de rahi hai. Boliye.|Sí, le oigo bien. Adelante.|כן, שומעים היטב. בבקשה.
volume: Main isse zor se nahi bol sakti. Kya aap apne device ki awaaz badha sakte hain?|No puedo hablar más alto. ¿Puede subir el volumen de su dispositivo?|אני לא יכולה לדבר חזק יותר. אפשר להגביר את עוצמת הקול במכשיר?
slow: Abhi main dheere nahi bol sakti, maaf kijiye. Lekin main phir se keh sakti hoon.|Todavía no puedo hablar más despacio, lo siento. Pero puedo repetirlo.|אני עוד לא יכולה לדבר לאט יותר, סליחה. אבל אני יכולה לחזור על זה.
mic: Dekhiye ki browser aapka microphone istemal kar sakta hai ya nahi. Aap mujhe likh bhi sakte hain.|Compruebe que el navegador puede usar su micrófono. También puede escribirme.|כדאי לבדוק שהדפדפן יכול להשתמש במיקרופון. אפשר גם לכתוב לי.
see: Nahi, main aapko dekh nahi sakti. Mujhe sirf aapke shabd milte hain.|No, no puedo verle. Solo recibo sus palabras.|לא, אני לא יכולה לראות אתכם. אני מקבלת רק את המילים.
wait: Zaroor, aaraam se.|Claro, sin prisa.|בטח, אין לחץ.
goon: Theek hai, main aage batati hoon.|De acuerdo, sigo.|בסדר, אני ממשיכה.
else: Theek hai. Aur kya jaanna chahenge?|Muy bien. ¿Qué más le gustaría saber?|בסדר. מה עוד תרצו לדעת?
sorry: Maaf kijiye, main galat samjhi. Aapka matlab kya tha?|Perdón, lo entendí mal. ¿Qué quería decir?|סליחה, הבנתי לא נכון. למה הייתה הכוונה?
no: Koi baat nahi.|No pasa nada.|אין בעיה.
end_how: Bas alvida kahiye, ya laal button dabaiye.|Diga adiós, o pulse el botón rojo.|אפשר פשוט להגיד להתראות, או ללחוץ על הכפתור האדום.
bye: Aapse baat karke accha laga. Alvida!|Ha sido un placer hablar con usted. ¡Adiós!|היה נעים לדבר. להתראות!
interrupt: Haan, kabhi bhi. Bas bolna shuru kijiye, main ruk jaungi.|Sí, cuando quiera. Empiece a hablar y me detengo.|כן, בכל רגע. פשוט מתחילים לדבר, ואני עוצרת.
help: Aap pooch sakte hain ki UAvatar kya hai, yeh kaise kaam karta hai, ya Nancy kaun hai. Main aapko page bhi dikha sakti hoon.|Puede preguntar qué es UAvatar, cómo funciona o quién es Nancy. También puedo enseñarle la página.|אפשר לשאול מה זה UAvatar, איך זה עובד או מי זאת ננסי. אני יכולה גם להראות את העמוד.
nudge: Koi jaldi nahi. Aap pooch sakte hain ki yeh kaise kaam karta hai, ya Nancy kaun hai.|Sin prisa. Puede preguntarme cómo funciona esto, o quién es Nancy.|אין לחץ. אפשר לשאול איך זה עובד, או מי זאת ננסי.
me: Main Sofia hoon, ek AI avatar. Main yahan logon ko page dikhati hoon, aur UAvatar ke baare mein jawab deti hoon.|Soy Sofia, un avatar de inteligencia artificial. Enseño la página y respondo preguntas sobre UAvatar.|אני סופיה, אווטאר של בינה מלאכותית. אני מראה את העמוד ועונה על שאלות על UAvatar.
real: Nahi, main asli insaan nahi hoon. Main ek AI avatar hoon. Mera chehra, meri harkatein aur meri awaaz, sab computer se aate hain.|No, no soy una persona real. Soy un avatar de inteligencia artificial. Mi cara, mis movimientos y mi voz salen de un ordenador.|לא, אני לא אדם אמיתי. אני אווטאר של בינה מלאכותית. הפנים, התנועות והקול שלי באים ממחשב.
brain: Pehle main ve jawab deti hoon jo team ne jaanche hain. Naye sawaalon mein ek chhota AI madad kar sakta hai. Us se galti ho sakti hai.|Empiezo con respuestas que el equipo ha comprobado. Con otras preguntas puede ayudarme una pequeña inteligencia artificial. Puede equivocarse.|אני מתחילה בתשובות שהצוות בדק. בשאלות אחרות בינה מלאכותית קטנה יכולה לעזור לי. היא יכולה לטעות.
face: Browser aapke shabd sunta hai, main jawab chunti hoon, aur bolte waqt mera chehra banta hai.|Su navegador oye las palabras, yo elijo una respuesta, y mi cara se dibuja mientras hablo.|הדפדפן שומע את המילים, אני בוחרת תשובה, והפנים שלי מצוירות תוך כדי דיבור.
tech: Aapka browser mera chehra banata hai. Meri awaaz Supertonic se aati hai.|Su navegador dibuja mi cara. La voz me la da Supertonic.|הדפדפן מצייר את הפנים שלי. הקול שלי מגיע מ-Supertonic.
maker: Mujhe UAvatar ki team ne banaya hai. Neeche credits diye gaye hain.|Me hizo el equipo de UAvatar. Más abajo están los créditos.|הצוות של UAvatar יצר אותי. הקרדיטים מופיעים למטה.
how: Yeh aasan hai. Aap ek avatar chunte hain, microphone jaanchte hain, aur baat shuru karte hain. Bilkul phone call ki tarah.|Es fácil. Elige un avatar, prueba el micrófono y empieza a hablar. Como una llamada de teléfono.|זה קל. בוחרים אווטאר, בודקים את המיקרופון ומתחילים לדבר. בדיוק כמו שיחת טלפון.
device: Haan, yeh computer par bhi chalta hai aur phone par bhi. Bas ek browser aur ek microphone chahiye.|Sí, funciona en un ordenador y en un teléfono. Solo necesita un navegador y un micrófono.|כן, זה עובד במחשב ובטלפון. צריך רק דפדפן ומיקרופון.
price: Mujhse baat karna muft hai. Baaki cheezon ke daam abhi tay nahi hue hain.|Hablar conmigo es gratis. Los precios de lo demás todavía no están fijados.|לדבר איתי זה בחינם. המחירים של כל השאר עוד לא נקבעו.
free: Haan, yeh baatcheet muft hai. Na account chahiye, na samay ki koi seema hai.|Sí, esta conversación es gratis. Sin cuenta y sin límite de tiempo.|כן, השיחה הזאת בחינם. בלי חשבון ובלי הגבלת זמן.
contact: Yahan abhi koi contact form nahi hai. Main aapko sirf Nancy ke saath ek call de sakti hoon.|Aquí todavía no hay un formulario de contacto. Lo mejor que puedo ofrecer es una llamada con Nancy.|עוד אין כאן טופס יצירת קשר. מה שאני יכולה להציע זו שיחה עם ננסי.
custom: Yeh hamari yojana mein hai. Aap photos dete hain, aur un se ek avatar banta hai jo padha sakta hai. Yeh abhi khula nahi hai, lekin aap steps dekh sakte hain.|Está planeado. Usted nos da fotos, y se convierten en un avatar que puede enseñar. Todavía no está abierto, pero ya puede probar los pasos.|זה בתכנון. נותנים לנו תמונות, והן הופכות לאווטאר שיכול ללמד. זה עוד לא פתוח, אבל כבר אפשר לנסות את השלבים.
when: AI teachers ke liye mere paas abhi koi tareekh nahi hai. Hum unhe abhi bana rahe hain.|Todavía no tengo una fecha para los profesores de inteligencia artificial. Aún los estamos construyendo.|עוד אין לי תאריך למורים של הבינה המלאכותית. אנחנו עדיין בונים אותם.
nancy_real: Nancy bhi ek AI avatar hai, meri tarah.|Nancy también es un avatar de inteligencia artificial, como yo.|גם ננסי היא אווטאר של בינה מלאכותית, בדיוק כמוני.
nancy_call: Yeh ek live voice call hai. Aap Nancy ki tasveer dekhte hain, aur ve sunti hai aur bolkar jawab deti hai.|Es una llamada de voz en directo. Usted ve la imagen de Nancy, y ella escucha y responde en voz alta.|זו שיחה קולית חיה. רואים את התמונה של ננסי, והיא מקשיבה ועונה בקול.
nancy: Nancy products aur sales ki presenter hai. Aap use voice call karte hain, aur ve products samjhati hai aur aapke sawaalon ke jawab deti hai.|Nancy presenta los productos y las ventas. Usted la llama por voz, y ella le explica los productos y responde a sus preguntas.|ננסי היא המציגה של המוצרים והמכירות. מתקשרים אליה בקול, והיא מסבירה על המוצרים ועונה על השאלות.
noa: Noa hamari AI teachers mein se ek hai, smart board par live lessons ke liye. Use hum abhi bana rahe hain.|Noa es una de nuestras profesoras de inteligencia artificial, para clases en directo en una pizarra digital. Todavía la estamos construyendo.|נועה היא אחת המורות שלנו של הבינה המלאכותית, לשיעורים חיים על לוח חכם. אנחנו עדיין בונים אותה.
eitan: Eitan bhi Noa ki tarah ek AI teacher hai. Smart board par lessons, aur har sawaal ke liye samay. Abhi taiyar nahi hai.|Eitan también es un profesor de inteligencia artificial, como Noa. Clases en una pizarra digital, con tiempo para cada pregunta. Todavía no está listo.|גם איתן הוא מורה של בינה מלאכותית, כמו נועה. שיעורים על לוח חכם, עם זמן לכל שאלה. הוא עוד לא מוכן.
planned: Yeh un avatars mein se ek hai jinki hum yojana bana rahe hain. Aaj aap Nancy se baat kar sakte hain, aur mujhse.|Es uno de los avatares que planeamos. Hoy puede hablar con Nancy y conmigo.|זה אחד האווטארים שבתכנון. היום אפשר לדבר עם ננסי ואיתי.
whocan: Abhi hum do hain, Nancy aur main. Main is site mein madad karti hoon, aur ve products ke baare mein batati hai.|Por ahora somos dos, Nancy y yo. Yo ayudo con este sitio, y ella habla de productos.|כרגע אנחנו שתיים, ננסי ואני. אני עוזרת באתר הזה, והיא מדברת על מוצרים.
avatar: Avatar screen par ek chehra hai jise computer zinda karta hai. Aur yahan ve sunta aur bolta bhi hai.|Un avatar es una cara en la pantalla a la que un ordenador da vida. Y aquí también escucha y habla.|אווטאר הוא פנים על המסך שמחשב מפיח בהן חיים. וכאן הוא גם מקשיב ומדבר.
privacy: Live jawab chalu hon to naye sawaal aur pichhle kuch sandesh hamare server par jaate hain. Hum baatcheet save nahi karte. Aapka browser bolne ko likhne ke liye online service istemal kar sakta hai.|Con las respuestas en directo, las preguntas nuevas y los mensajes recientes van a nuestro servidor. No guardamos la conversación. Su navegador puede usar un servicio en línea para reconocer la voz.|כשהתשובות החיות פועלות, שאלות חדשות והודעות אחרונות נשלחות לשרת שלנו. אנחנו לא שומרים את השיחה. הדפדפן יכול להשתמש בשירות מקוון לזיהוי הדיבור.
vision: Hum chahte hain ki computer se baat karna insaan se baat karne jaisa lage. Aur har student ko ek teacher mile jiska sabr khatam na ho.|Queremos que hablar con un ordenador se sienta como hablar con una persona. Y que cada estudiante tenga un profesor con paciencia infinita.|אנחנו רוצים שלדבר עם מחשב ירגיש כמו לדבר עם אדם. ושלכל תלמיד יהיה מורה עם סבלנות בלי סוף.
why: Kyunki bolna padhne se aasan hai. Aap apne shabdon mein poochhte hain, aur jawab turant milta hai.|Porque hablar es más fácil que leer. Usted pregunta con sus propias palabras y recibe la respuesta enseguida.|כי לדבר קל יותר מלקרוא. שואלים במילים שלכם ומקבלים תשובה מיד.
biz: Yahi soch hai. Nancy aaj bhi products ke baare mein batati hai, aur aapka apna avatar yojana mein hai.|Esa es la idea. Nancy ya habla de productos, y un avatar propio está planeado.|זה הרעיון. ננסי כבר מדברת על מוצרים, ואווטאר משלכם בתכנון.
demo: Aap abhi ek demo mein hi hain! Aur chahein to Nancy ko bhi call kar sakte hain.|¡Ya está en una! Y si quiere, también puede llamar a Nancy.|אתם כבר באמצע הדגמה! ואם תרצו, אפשר גם להתקשר לננסי.
language: Mujhse aap English, Hindi, Hebrew aur Spanish mein baat kar sakte hain. Hebrew mein main likhkar jawab deti hoon.|Puede hablarme en inglés, hindi, hebreo y español. En hebreo respondo por escrito.|אפשר לדבר איתי באנגלית, הינדית, עברית וספרדית. בעברית אני עונה בכתב.
time: Ek avatar ki training ke liye lagbhag teen ghante ki yojana hai.|El plan es de unas tres horas de entrenamiento para un avatar.|התוכנית היא בערך שלוש שעות אימון לאווטאר אחד.
questions: Student kabhi bhi pooch sakta hai. Teacher rukta hai, jawab deta hai, aur wahin se aage badhta hai.|Un estudiante puede preguntar en cualquier momento. El profesor se detiene, responde y sigue desde el mismo punto.|תלמיד יכול לשאול בכל רגע. המורה עוצר, עונה, וממשיך מאותו המקום.
board: Teacher ek kaale smart board par stylus se likhega, aur har step samjhayega.|El profesor escribirá en una pizarra digital negra con un lápiz, y explicará cada paso.|המורה יכתוב על לוח חכם שחור בעט, ויסביר כל שלב.
subjects: School teacher ko apne documents deta hai, aur teacher un par kaam karta hai.|La escuela da al profesor sus propios documentos, y él trabaja con ellos.|בית הספר נותן למורה את המסמכים שלו, והמורה עובד לפיהם.
who: AI teachers Israel ke schools se shuru honge. Pehle English mein, phir Hebrew aur Arabic mein.|Los profesores de inteligencia artificial empiezan en escuelas de Israel. Primero en inglés, luego en hebreo y árabe.|המורים של הבינה המלאכותית מתחילים בבתי ספר בישראל. קודם באנגלית, אחר כך בעברית ובערבית.
teachers: Yeh hamara agla bada kaam hai. Ek AI teacher jo live video call mein aata hai, smart board par samjhata hai, aur class ke sawaal leta hai.|Es nuestro próximo gran proyecto. Un profesor de inteligencia artificial que entra en una videollamada, explica en una pizarra digital y responde a la clase.|זה הדבר הגדול הבא שלנו. מורה של בינה מלאכותית שמצטרף לשיחת וידאו חיה, מסביר על לוח חכם ועונה לשאלות הכיתה.
sec_own: Yeh aapke apne avatar ke baare mein hai.|Esto trata de un avatar propio.|כאן מדובר על אווטאר משלכם.
sec_avatars: Yeh ve avatars hain jinse aap baat kar sakte hain.|Estos son los avatares con los que puede hablar.|אלה האווטארים שאפשר לדבר איתם.
sec_features: Yahan dikhta hai ki baatcheet mein kya ho sakta hai.|Aquí está lo que puede hacer una conversación.|כאן רואים מה אפשר לעשות בשיחה.
sec_how: Yeh hissa dikhata hai ki baatcheet kaise hoti hai.|Esta parte muestra cómo funciona una conversación.|החלק הזה מראה איך שיחה עובדת.
sec_use: Yahan dikhta hai ki avatars kis kaam aate hain.|Aquí se ve para qué sirven los avatares.|כאן רואים למה אווטארים טובים.
sec_faq: Yahan kuch sawaal aur jawab hain.|Aquí hay algunas preguntas y respuestas.|כאן יש כמה שאלות ותשובות.
tour: Aaiye, main dikhati hoon. Yeh ve avatars hain jinse aap baat kar sakte hain.|Venga conmigo. Estos son los avatares con los que puede hablar.|בואו, אני אראה. אלה האווטארים שאפשר לדבר איתם.
tour_2: Yahan dikhta hai ki baatcheet mein kya ho sakta hai. Aap mujhe tok bhi sakte hain.|Esto es lo que puede hacer una conversación. También puede interrumpirme.|זה מה שאפשר לעשות בשיחה. אפשר גם לקטוע אותי.
tour_3: Yahan dikhta hai ki yeh kaise kaam karta hai, ek ek step, kuch udaharan ke saath.|Aquí se ve cómo funciona, paso a paso, con algunos ejemplos.|כאן רואים איך זה עובד, שלב אחרי שלב, עם כמה דוגמאות.
tour_4: Aur yahan aam sawaalon ke jawab hain. Bas itna hi tha.|Y aquí abajo están las respuestas a preguntas comunes. Eso es todo.|וכאן למטה התשובות לשאלות נפוצות. זה הכול.
home: Hum pehle page par hain.|Estamos en la primera página.|אנחנו בעמוד הראשון.
select: Yahan aap chunte hain ki kis se baat karni hai.|Aquí elige con quién hablar.|כאן בוחרים עם מי לדבר.
call: Zaroor, main aapko Nancy ke paas le chalti hoon. Wahan apna microphone jaanchiye, phir call mein aaiye.|Claro, le llevo con Nancy. Pruebe allí su micrófono y luego entre en la llamada.|בטח, אני מעבירה לננסי. שם בודקים את המיקרופון, ואז נכנסים לשיחה.
create: Zaroor, aaiye! Yahan dikhta hai ki aap apna avatar kaise banayenge: pehle photos, phir naam aur awaaz, phir training. Abhi yeh sirf preview hai, kuch upload nahi hota.|Claro, venga. Aquí se ve cómo hará su propio avatar: primero fotos, luego un nombre y una voz, después el entrenamiento. Por ahora es una vista previa, no se sube nada.|בטח, בואו! כאן רואים איך יוצרים אווטאר משלכם: קודם תמונות, אחר כך שם וקול, ואז האימון. בינתיים זו תצוגה מקדימה, ושום דבר לא נשלח.
locked: Nancy ke page ke liye access code chahiye. Use box mein likhiye, phir main page kholti hoon.|La página de Nancy necesita un código de acceso. Escríbalo en el cuadro y abro la página.|לעמוד של ננסי צריך קוד גישה. כותבים אותו בתיבה, ואז אני פותחת את העמוד.
still: Kya aap abhi bhi yahan hain? Kuch boliye, ya baad mein button dabaiye.|¿Sigue ahí? Diga algo, o pulse el botón cuando quiera hablar de nuevo.|אתם עדיין כאן? אפשר להגיד משהו, או ללחוץ על הכפתור כשתרצו לדבר שוב.
thanks: Aapka swagat hai.|De nada.|בשמחה.
fine: Main theek hoon, shukriya! Aur aap?|Estoy muy bien, gracias. ¿Y usted?|אני בסדר גמור, תודה! ומה איתכם?
glad: Sunkar accha laga!|¡Me alegra oírlo!|שמחה לשמוע!
sad: Oh, yeh sunkar dukh hua. Ummeed hai aapka din behtar hoga.|Oh, lo siento mucho. Espero que su día mejore.|אוי, צר לי לשמוע. אני מקווה שהיום ישתפר.
u: Yeh mujhe nahi pata.|Eso no lo sé.|את זה אני לא יודעת.
again: Maaf kijiye, main samajh nahi paayi. Kya aap phir se keh sakte hain?|Perdón, no lo he entendido. ¿Puede repetirlo?|סליחה, לא הבנתי. אפשר לומר את זה שוב?
crisis_live: Main sirf ek AI hoon. Mujhe afsos hai ki aap is se guzar rahe hain. Abhi kisi bharose ke insaan se baat kijiye, ya apna local emergency number lagaiye.|Solo soy una inteligencia artificial. Siento que esté pasando por esto. Por favor, acuda ahora a alguien de confianza, o llame a su número local de emergencias.|אני רק בינה מלאכותית. צר לי על מה שקורה. בבקשה לפנות עכשיו לאדם שסומכים עליו, או להתקשר למספר החירום המקומי.
safe_live: Is mein main madad nahi kar sakti.|Con eso no puedo ayudar.|בזה אני לא יכולה לעזור.
unsure_live: Is page par yeh jaankari mere paas nahi hai. Main andaaza nahi lagana chahti.|No tengo esa información en esta página. Prefiero no adivinar.|המידע הזה לא נמצא אצלי בעמוד. אני מעדיפה לא לנחש.
busy_live: Maaf kijiye, abhi main iska jawab nahi de sakti. Is page ke baare mein aap ab bhi pooch sakte hain.|Perdón, ahora mismo no puedo responder a eso. Puede seguir preguntándome sobre esta página.|סליחה, אני לא יכולה לענות על זה כרגע. אפשר עדיין לשאול אותי על העמוד הזה.
modules: Yeh rahe: Sales, Education aur Training.|Aquí están: Sales, Education y Training.|הנה הם: Sales, Education ו-Training.
modules_1: Teen hain. Sales mein aap Nancy ko call karte hain, Training mein Jarvis ko, aur Education ek preview hai jiska apna sign in hai.|Hay tres. En Sales llama a Nancy, en Training llama a Jarvis, y Education es una vista previa con su propio acceso.|שלושה. ב-Sales מתקשרים לננסי, ב-Training מתקשרים לג'רוויס, ו-Education הוא תצוגה מקדימה עם כניסה משלו.
modules_2: Abhi nahi. Aaj Training Jarvis ke saath ek call hai, lessons wala course nahi.|Todavía no. Hoy Training es una llamada con Jarvis, no un curso con lecciones.|עוד לא. היום Training היא שיחה עם ג'רוויס, לא קורס עם שיעורים.
only_english: Iska jawab mere paas sirf English mein hai.|Esa respuesta solo la tengo en inglés.|את התשובה הזאת יש לי רק באנגלית.`;
export const TONGUES = ['en', 'hi', 'he', 'es'];
/** { price: { hi, es, he }, ... } */
export const SAYS = Object.fromEntries(T.split('\n').map((l) => { const at = l.indexOf(': '), [hi, es, he] = l.slice(at + 2).split('|'); return [l.slice(0, at), { hi, es, he }]; }));
export const IN_WRITING = 'אני עוד לא מדברת עברית בקול, אז אני כותבת.';

const english = new Map();                             // "es/price" -> "price_1": what her brain calls the line
export const original = (id) => english.get(id) ?? id;
export const tongueOf = (id) => /^(hi|he|es)\//.exec(id)?.[1] ?? 'en';
/** The line in his language: a name for LINES and clip(), or null when it is said in English only. */
export function its(id, tongue) {
  const base = SAYS[id] ? id : id.replace(/_\w+$/, ''), text = (SAYS[id] ?? SAYS[base])?.[tongue]; if (!text) return null;
  const name = `${tongue}/${SAYS[id] ? id : base}`; english.set(name, id); LINES[name] = text; return name;
}
const BESIDE = /^(?:o|q|m|joke|think|made)_/;          // openings, questions of her own, fillers: left out where they are not there in his language
/** Her plan in his language. What is there in English only is said in English, after one sentence that says so. */
export function inHis(play, tongue) {
  if (tongue === 'en') return play; const out = []; let told = false;
  for (const id of play) {
    const his = its(id, tongue); if (his) out.push(his); else if (!BESIDE.test(id)) { if (!told) out.push(its('only_english', tongue)); told = true; out.push(id); }
  }
  return out.length ? out : play.length ? [its('only_english', tongue), ...play] : out;
}

// ---------- recorded in v/
const at = (name) => new URL('v/' + name, import.meta.url).href, file = (id) => id.replace('/', '_');
export const soundOf = (id) => at(file(id) + '.mp3');
export async function prepareHis(id) { const r = await fetch(at(file(id) + '.json')); if (!r.ok) throw new Error('line ' + id); registerHis(id, { text: LINES[id], ...await r.json() }); }
/** As register() of face.js, for words that are not written as they are measured ("qué" is "que" there): word for word, in their order. */
export function registerHis(id, item) {
  const words = item.track.words, text = item.text, times = []; let n = -1, end = 0;
  for (const part of text.matchAll(/\s+|\S+/g)) {
    const word = /[\p{L}\p{N}]/u.test(part[0]) ? words[Math.min(++n, words.length - 1)] : null, len = part[0].length;
    for (let i = 0; i < len; i++) times.push(word ? [word.start + (word.end - word.start) * i / len, word.start + (word.end - word.start) * (i + 1) / len] : [end, end]);
    if (word) end = word.end;
  }
  register(id, { text: '', track: { ...item.track, words: [] }, motion: item.motion }); Object.assign(spoken(id), { text, times, track: item.track });
}
