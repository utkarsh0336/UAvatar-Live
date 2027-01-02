/**
 * What the pages of a call say, in the language of the talk: one list for the sheet before the call, the microphone, the line, the waiting card, the call, its notices and errors, the page after it, and the
 * other call screen (screens/CallRoom.tsx). The key is the English sentence as the page has it, so without the part "languages" nothing changes; {name}, {n} and {time} are put in.
 * Hindi stands in Latin letters, as the avatar writes it. No sentence guesses whether the caller or the avatar is a man or a woman.
 * Written by the AI. Nobody who speaks Hindi, Hebrew or Spanish from home has read these sentences yet.
 */
import type { Tongue } from "../session/types";

export const TONGUES: readonly Tongue[] = ["en", "hi", "he", "es"];
/** In the choice each language has its own name. */
export const OWN_NAME: Record<Tongue, string> = { en: "English", hi: "Hindi", he: "עברית", es: "Español" };

/** The languages on the card of an avatar: those that the server offers for a call (UAV_INTERACTION with "languages"), otherwise those of its profile. */
export const onCard = (offered: Tongue[] | undefined, profile: string[]): string[] => (offered?.length ? offered.map((l) => OWN_NAME[l]) : profile);

/** English: [Hindi, Hebrew, Spanish]. */
export const ROWS: Record<string, readonly [hi: string, he: string, es: string]> = {
  // ---- before the call
  "Talk to {name}": ["{name} se baat karein", "שיחה עם {name}", "Hablar con {name}"],
  "Language": ["Bhasha", "שפה", "Idioma"],
  "This is an AI avatar. Your voice is used to answer you and is not kept. Your words are sent as text to a language service.": [
    "Yeh ek AI avatar hai. Aapki awaaz sirf jawab dene ke liye istemal hoti hai aur rakhi nahi jaati. Aapke shabd text ke roop mein ek language service ko bheje jaate hain.",
    "זהו אווטאר של בינה מלאכותית (AI). הקול שלך משמש רק כדי לענות לך ואינו נשמר. המילים שלך נשלחות כטקסט לשירות שפה.",
    "Este es un avatar de IA. Su voz se usa para responderle y no se guarda. Sus palabras se envían como texto a un servicio de lenguaje."],
  "In a video call your voice is also processed on a computer that we rent.": ["Video call mein aapki awaaz ek kiraye ke computer par bhi process hoti hai.", "בשיחת וידאו הקול שלך מעובד גם במחשב שאנחנו שוכרים.", "En una videollamada su voz también se procesa en un ordenador que alquilamos."],
  "A cookie and a scrambled form of your address count your calls for one day.": ["Ek cookie aur aapke address ka chhupa hua roop ek din ke liye aapki calls ginte hain.", "קובץ Cookie וצורה מוצפנת של הכתובת שלך סופרים את השיחות שלך ליום אחד.", "Una cookie y una forma cifrada de su dirección cuentan sus llamadas durante un día."],
  "Start the call": ["Call shuru karein", "התחלת השיחה", "Empezar la llamada"],
  "AI avatar": ["AI avatar", "אווטאר AI", "Avatar de IA"],
  "{name}, an AI avatar": ["{name}, ek AI avatar", "{name}, אווטאר AI", "{name}, un avatar de IA"],
  "Check your microphone": ["Apna microphone jaanchein", "בדיקת המיקרופון", "Compruebe su micrófono"],
  "Allow the microphone in your browser.": ["Apne browser mein microphone ki ijaazat dein.", "יש לאשר את המיקרופון בדפדפן.", "Permita el micrófono en su navegador."],
  "Say something to test it.": ["Jaanchne ke liye kuch boliye.", "אפשר לומר משהו כדי לבדוק.", "Diga algo para probarlo."],
  "We can hear you": ["Aapki awaaz aa rahi hai", "שומעים אותך", "Le oímos"],
  "Try again": ["Phir se koshish karein", "ניסיון נוסף", "Intentar de nuevo"],
  "Join the call": ["Call mein judein", "הצטרפות לשיחה", "Entrar en la llamada"],
  "Leave": ["Baahar jaayein", "יציאה", "Salir"],
  "It is your turn": ["Ab aapki baari hai", "הגיע תורך", "Es su turno"],
  "You are number {n}, about {time}": ["Aapka number {n} hai, lagbhag {time}", "מקומך בתור: {n}, בערך {time}", "Es el número {n}, aproximadamente {time}"],
  "Another visitor is in a call. Keep this page open.": ["Abhi ek aur visitor call par hai. Yeh page khula rakhein.", "יש כרגע שיחה עם מישהו אחר. כדאי להשאיר את הדף פתוח.", "Hay otra visita en una llamada. Deje esta página abierta."],
  "Your place is kept for {n} s.": ["Aapki jagah {n} second tak rakhi hai.", "המקום שלך נשמר ל-{n} שניות.", "Su lugar se guarda {n} s."],
  // ---- the waiting card
  "{name} is getting ready": ["{name} ki taiyaari ho rahi hai", "{name} בהכנה", "{name} se está preparando"],
  "{name} is getting ready, about {time}": ["{name} ki taiyaari ho rahi hai, lagbhag {time}", "{name} בהכנה, בערך {time}", "{name} se está preparando, aproximadamente {time}"],
  "{name} needs a little longer today. Please stay, the video is still coming": ["Aaj thoda aur samay lag raha hai. Kripya rukiye, {name} ka video aa raha hai", "היום זה לוקח קצת יותר זמן. כדאי להישאר, הווידאו של {name} בדרך", "Hoy {name} necesita un poco más de tiempo. Quédese, por favor, el vídeo está en camino"],
  "{name} is joining now": ["{name} ab call mein", "{name} כבר בדרך לשיחה", "{name} se une ahora"],
  "{name} cannot hear you yet, and will greet you first.": ["{name} tak aapki awaaz abhi nahi pahunchti. Pehla namaste wahin se aayega.", "עדיין לא שומעים אותך. {name} בפתיחה, ואז תורך.", "{name} todavía no puede oírle y saludará primero."],
  "Talk by voice now": ["Abhi sirf awaaz se baat karein", "מעבר לשיחה קולית", "Hablar solo por voz ahora"],
  "Video calls are full for today": ["Aaj ke liye video calls poori ho chuki hain", "שיחות הווידאו להיום מלאות", "Las videollamadas de hoy están completas"],
  "{name}'s video can't start right now": ["{name} ka video abhi shuru nahi ho sakta", "הווידאו של {name} לא יכול להתחיל כרגע", "El vídeo de {name} no puede empezar ahora"],
  // ---- in the call
  "Connecting…": ["Call jud rahi hai…", "מתחברים…", "Conectando…"],
  "Reconnecting…": ["Call phir se jud rahi hai…", "מתחברים מחדש…", "Conectando de nuevo…"],
  "Getting ready": ["Taiyaari ho rahi hai", "בהכנה", "Preparando"],
  "Listening": ["Aap boliye", "בהקשבה", "Escuchando"],
  "Thinking…": ["Ek pal…", "רק רגע…", "Pensando…"],
  "Speaking": ["Jawab", "תשובה", "Hablando"],
  "Call ended": ["Call khatam", "השיחה הסתיימה", "Llamada terminada"],
  "Call failed": ["Call nahi ho payi", "השיחה נכשלה", "La llamada falló"],
  "Goodbye": ["Namaste", "להתראות", "Hasta luego"],
  "You": ["Aap", "אני", "Usted"],
  "Only you see this": ["Sirf aapko dikhta hai", "מוצג רק לך", "Solo usted ve esto"],
  "In writing only": ["Sirf likhkar", "בכתב בלבד", "Solo por escrito"],
  "{time} left": ["{time} baaki", "נותרו {time}", "Quedan {time}"],
  "Time left": ["Bacha hua samay", "הזמן שנותר", "Tiempo restante"],
  "Call with {name}": ["{name} ke saath call", "שיחה עם {name}", "Llamada con {name}"],
  "Call controls": ["Call ke button", "כפתורי השיחה", "Botones de la llamada"],
  "Mute": ["Mic band karein", "השתקת המיקרופון", "Silenciar"],
  "Unmute": ["Mic chalu karein", "הפעלת המיקרופון", "Activar el micrófono"],
  "Turn camera on": ["Camera chalu karein", "הפעלת המצלמה", "Encender la cámara"],
  "Turn camera off": ["Camera band karein", "כיבוי המצלמה", "Apagar la cámara"],
  "End": ["Call khatam karein", "סיום השיחה", "Terminar"],
  "Room sound": ["Kamre ki awaaz", "צלילי החדר", "Sonido de la sala"],
  "Captions": ["Subtitles", "כתוביות", "Subtítulos"],
  "Close": ["Band karein", "סגירה", "Cerrar"],
  "Close the table": ["Table band karein", "סגירת הטבלה", "Cerrar la tabla"],
  // ---- may the browser look?
  "May {name} notice your reactions?": ["Kya {name} aapke reactions dekhe?", "לאפשר ל-{name} לראות את התגובות שלך?", "¿Puede {name} notar sus reacciones?"],
  "Your own browser looks for simple signs, such as a nod, a smile, a raised hand, a phone, or whether you look away. No picture leaves this device or is kept, and you can switch it off at any time.": [
    "Aapka apna browser saral ishaare dekhta hai, jaise sir hilana, muskaan, utha hua haath, phone, ya nazar hatana. Koi tasveer is device se baahar nahi jaati aur na rakhi jaati hai, aur aap ise kabhi bhi band kar sakte hain.",
    "הדפדפן שלך מחפש סימנים פשוטים, כמו הנהון, חיוך, יד מורמת, טלפון או מבט הצידה. שום תמונה לא יוצאת מהמכשיר הזה ולא נשמרת, ואפשר לכבות את זה בכל רגע.",
    "Su propio navegador busca señales sencillas, como asentir, sonreír, una mano levantada, un teléfono o si mira a otro lado. Ninguna imagen sale de este dispositivo ni se guarda, y puede desactivarlo en cualquier momento."],
  "Yes": ["Haan", "כן", "Sí"],
  "No, thanks": ["Nahi, shukriya", "לא, תודה", "No, gracias"],
  "{name} notices your reactions": ["{name} ko aapke reactions dikhte hain", "התגובות שלך מגיעות אל {name}", "{name} nota sus reacciones"],
  "One moment…": ["Ek pal…", "רק רגע…", "Un momento…"],
  "Switch off": ["Band karein", "כיבוי", "Desactivar"],
  "Switch off: {name} notices your reactions": ["Band karein: {name} ko aapke reactions dikhte hain", "כיבוי: התגובות שלך מגיעות אל {name}", "Desactivar: {name} nota sus reacciones"],
  "This device cannot look for reactions. The call goes on as before.": ["Yeh device reactions nahi dekh sakta. Call pehle jaisi chalti rahegi.", "המכשיר הזה לא יכול לזהות תגובות. השיחה ממשיכה כרגיל.", "Este dispositivo no puede buscar reacciones. La llamada sigue como antes."],
  // ---- notices and reasons
  "The video stopped. We go on by voice.": ["Video ruk gaya. Ab awaaz se baat jaari hai.", "הווידאו נעצר. ממשיכים בקול.", "El vídeo se ha parado. Seguimos por voz."],
  "Your microphone has stopped. Press its button to try again.": ["Aapka microphone band ho gaya. Phir se koshish ke liye uska button dabaiye.", "המיקרופון שלך הפסיק לעבוד. לחיצה על הכפתור שלו מנסה שוב.", "Su micrófono se ha parado. Pulse su botón para intentarlo de nuevo."],
  "The sound has stopped. Tap the screen to go on.": ["Awaaz ruk gayi. Jaari rakhne ke liye screen ko chhuein.", "הצליל נעצר. נגיעה במסך ממשיכה.", "El sonido se ha parado. Toque la pantalla para seguir."],
  "The live avatar stream was lost; continuing with voice.": ["Live video toot gaya. Ab awaaz se baat jaari hai.", "הווידאו החי נותק. ממשיכים בקול.", "Se perdió el vídeo en directo. Seguimos por voz."],
  "The answer could not be made. Please ask again.": ["Jawab nahi ban paya. Kripya phir se poochiye.", "לא הצלחנו להכין תשובה. אפשר לשאול שוב.", "No se pudo preparar la respuesta. Pregunte de nuevo, por favor."],
  "Something went wrong.": ["Kuch gadbad ho gayi.", "משהו השתבש.", "Algo salió mal."],
  "You ended the call": ["Call aapki taraf se khatam hui", "השיחה הסתיימה מהצד שלך", "Usted terminó la llamada"],
  "You left the call": ["Aap call se baahar hain", "יצאת מהשיחה", "Usted salió de la llamada"],
  "The time is over": ["Samay poora ho gaya", "הזמן נגמר", "Se acabó el tiempo"],
  "The call has finished.": ["Call khatam ho gayi.", "השיחה הסתיימה.", "La llamada ha terminado."],
  "The call reached its time limit. You can start a new one.": ["Call ka samay poora ho gaya. Aap nayi call shuru kar sakte hain.", "השיחה הגיעה למגבלת הזמן. אפשר להתחיל שיחה חדשה.", "La llamada llegó a su límite de tiempo. Puede empezar otra."],
  "The connection to {name} was lost.": ["{name} se connection toot gaya.", "החיבור אל {name} נותק.", "Se perdió la conexión con {name}."],
  "Your browser couldn't start audio for the voice preview.": ["Aapka browser awaaz shuru nahi kar paya.", "הדפדפן שלך לא הצליח להפעיל את הקול.", "Su navegador no pudo iniciar el audio."],
  "No usable microphone, so video was not started.": ["Koi chalne wala microphone nahi mila, isliye video shuru nahi hua.", "אין מיקרופון זמין, ולכן הווידאו לא התחיל.", "No hay un micrófono disponible, por eso no empezó el vídeo."],
  "Your access has expired. Reload the page and enter the access code again.": ["Aapki access ka samay khatam ho gaya. Page reload karein aur access code phir se daalein.", "תוקף הגישה שלך פג. יש לטעון את הדף מחדש ולהזין שוב את קוד הגישה.", "Su acceso ha caducado. Recargue la página e introduzca de nuevo el código."],
  "{name} is in another call right now. Please try again in a few minutes.": ["{name} ki abhi ek aur call chal rahi hai. Kripya kuch minute baad koshish karein.", "יש כרגע שיחה אחרת עם {name}. אפשר לנסות שוב בעוד כמה דקות.", "{name} está ahora en otra llamada. Inténtelo de nuevo en unos minutos."],
  "Couldn't connect to {name}. Check your connection and try again.": ["{name} se connection nahi ho paya. Apna internet jaanchein aur phir koshish karein.", "לא הצלחנו להתחבר אל {name}. כדאי לבדוק את החיבור ולנסות שוב.", "No se pudo conectar con {name}. Compruebe su conexión e inténtelo de nuevo."],
  // ---- after the call, and why there is none
  "Thank you for the call": ["Call ke liye shukriya", "תודה על השיחה", "Gracias por la llamada"],
  "You can call now": ["Ab aap call kar sakte hain", "אפשר להתקשר עכשיו", "Ya puede llamar"],
  "You can call again in {n} s.": ["Aap {n} second baad phir call kar sakte hain.", "אפשר להתקשר שוב בעוד {n} שניות.", "Puede llamar de nuevo en {n} s."],
  "Call again": ["Phir se call karein", "שיחה נוספת", "Llamar de nuevo"],
  "Back to the first page": ["Pehle page par wapas", "חזרה לדף הראשון", "Volver a la primera página"],
  "That was all for today": ["Aaj ke liye itna hi", "זה הכול להיום", "Eso es todo por hoy"],
  "You can make 3 calls a day. Please come back tomorrow.": ["Ek din mein 3 calls ho sakti hain. Kripya kal phir aaiye.", "אפשר לקיים 3 שיחות ביום. נשמח לראותך שוב מחר.", "Puede hacer 3 llamadas al día. Vuelva mañana, por favor."],
  "One moment, please": ["Kripya ek pal", "רק רגע, בבקשה", "Un momento, por favor"],
  "Between two calls there is a minute for other visitors.": ["Do calls ke beech ek minute doosre visitors ke liye hota hai.", "בין שתי שיחות יש דקה למבקרים אחרים.", "Entre dos llamadas hay un minuto para otras visitas."],
  "You are already in a call": ["Aapki ek call pehle se chal rahi hai", "כבר יש לך שיחה פתוחה", "Ya tiene una llamada abierta"],
  "It is open in another tab of this browser. End it there first.": ["Woh isi browser ke doosre tab mein khuli hai. Pehle use wahan khatam karein.", "היא פתוחה בלשונית אחרת של הדפדפן הזה. קודם יש לסיים אותה שם.", "Está abierta en otra pestaña de este navegador. Termínela allí primero."],
  "Many visitors are waiting": ["Bahut se visitors intezaar mein hain", "הרבה מבקרים ממתינים", "Hay muchas visitas esperando"],
  "Please try again in about {time}.": ["Kripya lagbhag {time} baad phir koshish karein.", "אפשר לנסות שוב בעוד {time} בערך.", "Inténtelo de nuevo en aproximadamente {time}."],
  "Your place went to the next visitor": ["Aapki jagah agle visitor ko mil gayi", "המקום שלך עבר למבקר הבא", "Su lugar pasó a la siguiente visita"],
  "Each place is kept for 30 seconds. You can wait again in a few minutes.": ["Har jagah 30 second tak rakhi jaati hai. Aap kuch minute baad phir intezaar kar sakte hain.", "כל מקום נשמר 30 שניות. אפשר להמתין שוב בעוד כמה דקות.", "Cada lugar se guarda 30 segundos. Puede esperar de nuevo en unos minutos."],
  "Somebody else is waiting already": ["Koi aur pehle se intezaar mein hai", "מישהו אחר כבר ממתין", "Ya hay otra persona esperando"],
  "From one internet connection one visitor can wait at a time. Please try again in about {time}.": ["Ek internet connection se ek samay mein ek hi visitor intezaar kar sakta hai. Kripya lagbhag {time} baad phir koshish karein.", "מחיבור אינטרנט אחד אפשר להמתין רק פעם אחת בכל זמן. אפשר לנסות שוב בעוד {time} בערך.", "Desde una conexión a internet solo puede esperar una visita a la vez. Inténtelo de nuevo en aproximadamente {time}."],
  "Your place was not used": ["Aapki jagah ka istemal nahi hua", "המקום שלך לא נוצל", "Su lugar no se usó"],
  "You can wait again in about {time}.": ["Aap lagbhag {time} baad phir intezaar kar sakte hain.", "אפשר להמתין שוב בעוד {time} בערך.", "Puede esperar de nuevo en aproximadamente {time}."],
  "Your browser did not send its cookie": ["Aapke browser ne cookie nahi bheji", "הדפדפן שלך לא שלח את ה-Cookie", "Su navegador no envió la cookie"],
  "We need one cookie to count the calls of a day. Allow it for this site and try again.": ["Ek din ki calls ginne ke liye ek cookie chahiye. Is site ke liye ijaazat dein aur phir koshish karein.", "נדרש Cookie אחד כדי לספור את השיחות ביום. יש לאשר אותו לאתר הזה ולנסות שוב.", "Necesitamos una cookie para contar las llamadas del día. Permítala para este sitio e inténtelo de nuevo."],
  "{name} can't be reached": ["{name} se sampark nahi ho pa raha", "אין חיבור אל {name}", "No se puede contactar con {name}"],
  "Check your connection and try again.": ["Apna internet jaanchein aur phir koshish karein.", "כדאי לבדוק את החיבור ולנסות שוב.", "Compruebe su conexión e inténtelo de nuevo."],
  // ---- microphone and camera (media/media.ts)
  "Your microphone can only be used on a secure page": ["Microphone sirf secure page par chal sakta hai", "אפשר להשתמש במיקרופון רק בדף מאובטח", "El micrófono solo se puede usar en una página segura"],
  "Your camera can only be used on a secure page": ["Camera sirf secure page par chal sakta hai", "אפשר להשתמש במצלמה רק בדף מאובטח", "La cámara solo se puede usar en una página segura"],
  "Browsers allow camera and microphone access only on secure (https://) pages.": ["Browser camera aur microphone ki ijaazat sirf secure (https://) pages par dete hain.", "דפדפנים מאפשרים מצלמה ומיקרופון רק בדפים מאובטחים (https://).", "Los navegadores permiten la cámara y el micrófono solo en páginas seguras (https://)."],
  "Open UAvatar-Live from its https:// address.": ["UAvatar-Live ko uske https:// address se kholein.", "יש לפתוח את UAvatar-Live מכתובת ה-https:// שלו.", "Abra UAvatar-Live desde su dirección https://."],
  "Microphone access is blocked": ["Microphone ki ijaazat band hai", "הגישה למיקרופון חסומה", "El acceso al micrófono está bloqueado"],
  "Camera access is blocked": ["Camera ki ijaazat band hai", "הגישה למצלמה חסומה", "El acceso a la cámara está bloqueado"],
  "Your browser or system settings are not letting this page use your microphone. Nothing was recorded.": ["Browser ya system ki settings is page ko microphone nahi dene detin. Kuch bhi record nahi hua.", "הגדרות הדפדפן או המערכת לא מאפשרות לדף הזה להשתמש במיקרופון. שום דבר לא הוקלט.", "La configuración del navegador o del sistema no deja que esta página use el micrófono. No se grabó nada."],
  "Your browser or system settings are not letting this page use your camera. Nothing was recorded.": ["Browser ya system ki settings is page ko camera nahi dene detin. Kuch bhi record nahi hua.", "הגדרות הדפדפן או המערכת לא מאפשרות לדף הזה להשתמש במצלמה. שום דבר לא הוקלט.", "La configuración del navegador o del sistema no deja que esta página use la cámara. No se grabó nada."],
  "Select the lock or settings icon next to the address bar.": ["Address bar ke paas lock ya settings ka icon chunein.", "יש לבחור בסמל המנעול או ההגדרות ליד שורת הכתובת.", "Elija el icono del candado o de ajustes junto a la barra de direcciones."],
  "Set Microphone to \"Allow\" for this site.": ["Is site ke liye Microphone ko \"Allow\" karein.", "יש להגדיר את המיקרופון כ\"מותר\" לאתר הזה.", "Ponga Micrófono en «Permitir» para este sitio."],
  "Set Camera to \"Allow\" for this site.": ["Is site ke liye Camera ko \"Allow\" karein.", "יש להגדיר את המצלמה כ\"מותר\" לאתר הזה.", "Ponga Cámara en «Permitir» para este sitio."],
  "If it is already allowed, check your system privacy settings for microphone access.": ["Agar ijaazat pehle se hai, to system ki privacy settings mein microphone jaanchein.", "אם הוא כבר מותר, כדאי לבדוק את הגישה למיקרופון בהגדרות הפרטיות של המערכת.", "Si ya está permitido, revise el acceso al micrófono en la privacidad del sistema."],
  "If it is already allowed, check your system privacy settings for camera access.": ["Agar ijaazat pehle se hai, to system ki privacy settings mein camera jaanchein.", "אם היא כבר מותרת, כדאי לבדוק את הגישה למצלמה בהגדרות הפרטיות של המערכת.", "Si ya está permitida, revise el acceso a la cámara en la privacidad del sistema."],
  "Then choose Try again.": ["Phir \"Phir se koshish karein\" chunein.", "ואז לבחור ב\"ניסיון נוסף\".", "Después elija «Intentar de nuevo»."],
  "No microphone found": ["Koi microphone nahi mila", "לא נמצא מיקרופון", "No se encontró ningún micrófono"],
  "No camera found": ["Koi camera nahi mila", "לא נמצאה מצלמה", "No se encontró ninguna cámara"],
  "We couldn't find a microphone.": ["Humein koi microphone nahi mila.", "לא מצאנו מיקרופון.", "No pudimos encontrar un micrófono."],
  "We couldn't find a camera.": ["Humein koi camera nahi mila.", "לא מצאנו מצלמה.", "No pudimos encontrar una cámara."],
  "We couldn't find a microphone matching your selection.": ["Aapke chunaav ka koi microphone nahi mila.", "לא מצאנו מיקרופון שמתאים לבחירה שלך.", "No encontramos un micrófono que coincida con su selección."],
  "We couldn't find a camera matching your selection.": ["Aapke chunaav ka koi camera nahi mila.", "לא מצאנו מצלמה שמתאימה לבחירה שלך.", "No encontramos una cámara que coincida con su selección."],
  "Connect a microphone, or choose a different one, then try again.": ["Ek microphone lagaiye ya doosra chuniye, phir koshish karein.", "יש לחבר מיקרופון או לבחור אחר, ואז לנסות שוב.", "Conecte un micrófono o elija otro e inténtelo de nuevo."],
  "Connect a camera, or choose a different one, then try again.": ["Ek camera lagaiye ya doosra chuniye, phir koshish karein.", "יש לחבר מצלמה או לבחור אחרת, ואז לנסות שוב.", "Conecte una cámara o elija otra e inténtelo de nuevo."],
  "Your microphone is busy or unavailable": ["Aapka microphone vyast hai ya uplabdh nahi", "המיקרופון שלך תפוס או לא זמין", "Su micrófono está ocupado o no está disponible"],
  "Your camera is busy or unavailable": ["Aapka camera vyast hai ya uplabdh nahi", "המצלמה שלך תפוסה או לא זמינה", "Su cámara está ocupada o no está disponible"],
  "Another app or browser tab may be using it.": ["Shayad koi doosri app ya tab ise istemal kar rahi hai.", "ייתכן שאפליקציה או לשונית אחרת משתמשת בו.", "Quizá lo esté usando otra aplicación o pestaña."],
  "Close other apps that use the microphone, then try again.": ["Microphone istemal karne wali doosri apps band karein, phir koshish karein.", "יש לסגור אפליקציות אחרות שמשתמשות במיקרופון, ואז לנסות שוב.", "Cierre otras aplicaciones que usen el micrófono e inténtelo de nuevo."],
  "Close other apps that use the camera, then try again.": ["Camera istemal karne wali doosri apps band karein, phir koshish karein.", "יש לסגור אפליקציות אחרות שמשתמשות במצלמה, ואז לנסות שוב.", "Cierre otras aplicaciones que usen la cámara e inténtelo de nuevo."],
  "We couldn't start your microphone": ["Aapka microphone shuru nahi ho paya", "לא הצלחנו להפעיל את המיקרופון שלך", "No pudimos iniciar su micrófono"],
  "We couldn't start your camera": ["Aapka camera shuru nahi ho paya", "לא הצלחנו להפעיל את המצלמה שלך", "No pudimos iniciar su cámara"],
  "Something unexpected went wrong while starting it.": ["Shuru karte samay kuch gadbad ho gayi.", "משהו לא צפוי השתבש בזמן ההפעלה.", "Algo inesperado falló al iniciarlo."],
  "Try again. If it keeps happening, reload the page.": ["Phir koshish karein. Agar baar baar ho, to page reload karein.", "אפשר לנסות שוב. אם זה חוזר, כדאי לטעון את הדף מחדש.", "Inténtelo de nuevo. Si sigue pasando, recargue la página."],
  // ---- the other call screen (screens/CallRoom.tsx): what somebody who talks sees there
  "Connecting to {name}": ["{name} se call jud rahi hai", "מתחברים אל {name}", "Conectando con {name}"],
  "Connection interrupted": ["Connection ruk gaya", "החיבור נקטע", "Conexión interrumpida"],
  "You can still mute or end the call.": ["Aap abhi bhi mic band ya call khatam kar sakte hain.", "עדיין אפשר להשתיק או לסיים את השיחה.", "Aún puede silenciar o terminar la llamada."],
  "Cancel": ["Rehne dein", "ביטול", "Cancelar"],
  "Retry video": ["Video phir se", "ניסיון נוסף לווידאו", "Reintentar el vídeo"],
  "Use voice only": ["Sirf awaaz se", "קול בלבד", "Solo voz"],
  "You're muted": ["Aapka mic band hai", "המיקרופון שלך מושתק", "Su micrófono está silenciado"],
  "No mic": ["Mic nahi", "אין מיקרופון", "Sin micrófono"],
  "Camera on": ["Camera chalu", "המצלמה פועלת", "Cámara encendida"],
  "Camera off": ["Camera band", "המצלמה כבויה", "Cámara apagada"],
  "End call": ["Call khatam karein", "סיום השיחה", "Terminar la llamada"],
  "Captions off": ["Subtitles band", "כתוביות כבויות", "Sin subtítulos"],
  "With": ["Kiske saath", "עם", "Con"],
  "Duration": ["Samay", "משך", "Duración"],
  "Your microphone and camera are off.": ["Aapka microphone aur camera band hain.", "המיקרופון והמצלמה שלך כבויים.", "Su micrófono y su cámara están apagados."],
  "Mode": ["Call kaisi thi", "סוג השיחה", "Tipo"],
  "Topics": ["Vishay", "נושאים", "Temas"],
  "Source": ["Srot", "מקור", "Fuente"],
  "Contact the UBOSS team": ["UBOSS team se sampark karein", "יצירת קשר עם צוות UBOSS", "Contactar con el equipo de UBOSS"],
  "Your camera": ["Aapka camera", "המצלמה שלך", "Su cámara"],
  "Your microphone level": ["Aapki awaaz ka level", "עוצמת המיקרופון שלך", "Nivel de su micrófono"],
  "Your camera is off": ["Aapka camera band hai", "המצלמה שלך כבויה", "Su cámara está apagada"],
  "Self-view hidden": ["Aapki tasveer chhupi hai", "התמונה שלך מוסתרת", "Su imagen está oculta"],
  "Hide self-view": ["Apni tasveer chhupayein", "הסתרת התמונה שלי", "Ocultar mi imagen"],
  "Show self-view": ["Apni tasveer dikhayein", "הצגת התמונה שלי", "Mostrar mi imagen"],
  "Hide": ["Chhupayein", "הסתרה", "Ocultar"],
  "Dismiss": ["Theek hai", "סגירת ההודעה", "Descartar"],
  "You're in listen-only mode.": ["Abhi aap sirf sun sakte hain.", "כרגע אפשר רק להקשיב.", "Por ahora solo puede escuchar."],
  "Microphone unavailable": ["Microphone uplabdh nahi", "המיקרופון לא זמין", "Micrófono no disponible"],
  "Hide captions": ["Subtitles chhupayein", "הסתרת הכתוביות", "Ocultar los subtítulos"],
  "Show captions": ["Subtitles dikhayein", "הצגת הכתוביות", "Mostrar los subtítulos"],
  "Layout": ["Layout", "פריסה", "Vista"],
  "Spotlight": ["Bada", "מוגדל", "Ampliado"],
  "Switch to side-by-side layout": ["Dono saath-saath dikhayein", "מעבר לתצוגה זה לצד זה", "Ver uno al lado del otro"],
  "Switch to spotlight layout": ["Ek ko bada dikhayein", "מעבר לתצוגה מוגדלת", "Ver uno en grande"],
  "Fullscreen": ["Poori screen", "מסך מלא", "Pantalla completa"],
  "Exit full": ["Chhoti screen", "יציאה ממסך מלא", "Salir"],
  "Enter fullscreen": ["Poori screen par dikhayein", "מעבר למסך מלא", "Pasar a pantalla completa"],
  "Exit fullscreen": ["Poori screen se baahar", "יציאה ממסך מלא", "Salir de pantalla completa"],
  "AI-generated": ["AI se bana", "נוצר ב-AI", "Generado por IA"],
  "You'll hear a stock AI voice, not {name}'s own. Use headphones to avoid echo.": ["Aap ek taiyaar AI awaaz sunenge, {name} ki apni nahi. Goonj se bachne ke liye headphones lagayein.", "הקול הוא קול AI מוכן, לא הקול של {name}. אוזניות מונעות הד.", "Oirá una voz de IA genérica, no la de {name}. Use auriculares para evitar el eco."],
  "Live": ["Live", "חי", "En directo"],
  "Voice preview": ["Awaaz ki call", "שיחה קולית", "Llamada de voz"],
  "Video replies": ["Video mein jawab", "תשובות בווידאו", "Respuestas en vídeo"],
  "Live video call": ["Live video call", "שיחת וידאו חיה", "Videollamada en directo"],
  "Live animated video": ["Live video, AI se chalta hua", "וידאו חי מונפש", "Vídeo animado en directo"],
  "Starting live video": ["Live video shuru ho raha hai", "הווידאו החי מתחיל", "Empezando el vídeo en directo"],
  "Live video unavailable": ["Live video uplabdh nahi", "הווידאו החי לא זמין", "Vídeo en directo no disponible"],
  "Voice only · still portrait": ["Sirf awaaz · tasveer ruki hui", "קול בלבד · תמונה קבועה", "Solo voz · imagen fija"],
  "{name}’s video could not start or stopped. A still portrait is not live video.": ["{name} ka video shuru nahi hua ya ruk gaya. Ruki hui tasveer live video nahi hai.", "הווידאו של {name} לא התחיל או נעצר. תמונה קבועה אינה וידאו חי.", "El vídeo de {name} no empezó o se paró. Una imagen fija no es vídeo en directo."],
  "You can hear {name}, but the portrait is not animated.": ["Aap {name} ko sun sakte hain, par tasveer hilti nahi.", "שומעים את {name}, אבל התמונה לא זזה.", "Puede oír a {name}, pero la imagen no se mueve."],
  "{name}’s face is animated as the conversation happens.": ["Baatcheet ke saath {name} ka chehra AI se chalta hai.", "הפנים של {name} מונפשות בזמן השיחה.", "La cara de {name} se anima durante la conversación."],
  "{name}’s portrait is shown while the video connects. Live animation has not started yet.": ["Video judne tak {name} ki tasveer dikhti hai. Live video abhi shuru nahi hua.", "התמונה של {name} מוצגת עד שהווידאו מתחבר. ההנפשה החיה עוד לא התחילה.", "Se muestra la imagen de {name} mientras conecta el vídeo. La animación en directo aún no ha empezado."],
  "Call {name} again": ["{name} ko phir se call karein", "שיחה נוספת עם {name}", "Llamar de nuevo a {name}"],
  "Back to avatars": ["Avatars par wapas", "חזרה לאווטארים", "Volver a los avatares"],
};

const PLACE = { hi: 0, he: 1, es: 2 } as const;
const some = (n: number, one: string, two: string, many: string) => (n === 1 ? one : n === 2 ? two : `${n} ${many}`);
const TIME: Record<Exclude<Tongue, "en">, (n: number, minutes: boolean) => string> = {
  hi: (n, minutes) => `${n} ${minutes ? "minute" : "second"}`,
  he: (n, minutes) => (minutes ? some(n, "דקה אחת", "שתי דקות", "דקות") : some(n, "שנייה אחת", "שתי שניות", "שניות")),
  es: (n, minutes) => `${n} ${minutes ? "minuto" : "segundo"}${n === 1 ? "" : "s"}`,
};
const FAILED = /^Reply failed \(\w+\)\.$/; // for the log of a tester; a caller is told what to do
const SPAN = /(?<=about )(\d+) (minute|second)s?/, NUMBER = /(?<=^You are number )\d+/;

/** The sentence without what changes in it: that is how it stands in the list. */
export const keyOf = (english: string, name = "") => (FAILED.test(english) ? "The answer could not be made. Please ask again." : name ? english.replaceAll(name, "{name}") : english).replace(SPAN, "{time}").replace(NUMBER, "{n}");

/** An English sentence of the page in the language of the talk. What the list does not have stays English. */
export function say(tongue: Tongue, english: string, name = ""): string {
  const row = tongue === "en" ? undefined : ROWS[keyOf(english, name)];
  if (!row || tongue === "en") return english;
  const span = SPAN.exec(english);
  return row[PLACE[tongue]].replaceAll("{name}", name).replace("{time}", () => (span ? TIME[tongue](Number(span[1]), span[2] === "minute") : "{time}")).replace("{n}", () => NUMBER.exec(english)?.[0] ?? "{n}");
}
/** The same for a sentence with a clock in it, which is an element of its own: what stands before it and after it. `key` as in the list. */
export function around(tongue: Tongue, key: string, hole: "{time}" | "{n}"): [before: string, after: string] {
  const text = tongue === "en" ? key : (ROWS[key]?.[PLACE[tongue]] ?? key), at = text.indexOf(hole);
  return [text.slice(0, at), text.slice(at + hole.length)];
}

const HEBREW = /[\u05d0-\u05ea]/, DEVANAGARI = /[\u0900-\u097f]/;
/** For the element: the direction comes from the language and the letters, not from the first letter, which may be that of a product name. */
export function looks(lang: Tongue | undefined, text: string): { lang?: string; dir?: "ltr" | "rtl" } {
  if (!lang) return {};
  return { lang: lang === "hi" && !DEVANAGARI.test(text) ? "hi-Latn" : lang, dir: HEBREW.test(text) ? "rtl" : "ltr" };
}
/** For a whole page or panel in this language; nothing for English, which the document is in. */
export const pageIn = (tongue: Tongue): { lang?: string; dir?: "ltr" | "rtl" } => (tongue === "en" ? {} : looks(tongue, OWN_NAME[tongue]));

/** For a place that takes only text, such as the title of a dialog: the sentence keeps its own direction there. */
export const apart = (tongue: Tongue, text: string): string => (tongue === "he" ? `\u2067${text}\u2069` : text);

const PART = "[+$€£₹₪]?[A-Za-z0-9]+(?:[.,:/+\\-–×°'&@][A-Za-z0-9]+)*[%°]?", RUN = new RegExp(`${PART}(?: ${PART})*`, "g");
/** A line from right to left in pieces: a name, a price or a telephone number of several groups stays together and is read from left to right. Odd places are such pieces. */
export function pieces(text: string): string[] {
  const all: string[] = [];
  let at = 0;
  for (const m of text.matchAll(RUN)) all.push(text.slice(at, m.index), m[0]), at = m.index + m[0].length;
  return [...all, text.slice(at)];
}

/** An English sentence in the talk of somebody who speaks another language (the welcome, a fact without an approved wording in his own) does not make the page English. */
export const follows = (his: Tongue, yours: Tongue | undefined): boolean => his !== "en" || !yours || yours === "en";

// ---- the choice before the call
const KEPT = "uav-talk-language";
/** The first language of the browser that is one of the four, else English. `iw` is the old sign for Hebrew. */
export function fromBrowser(wished: readonly string[], offered: readonly Tongue[] = TONGUES): Tongue {
  for (const w of wished) {
    const code = w.toLowerCase().split("-")[0].replace("iw", "he") as Tongue;
    if (offered.includes(code)) return code;
  }
  return "en";
}
/** The language to begin with: the choice of this visit, else that of the browser. Without an offer of the server English, and nothing is kept. */
export function firstTongue(offered: readonly Tongue[] | undefined): Tongue {
  if (!offered?.length) return "en";
  try {
    const kept = sessionStorage.getItem(KEPT) as Tongue | null;
    if (kept && offered.includes(kept)) return kept;
  } catch {
    /* this browser keeps nothing */
  }
  return fromBrowser(navigator.languages ?? [navigator.language], offered);
}
export function keepTongue(tongue: Tongue): void {
  try {
    sessionStorage.setItem(KEPT, tongue);
  } catch {
    /* then the browser's language counts again */
  }
}
