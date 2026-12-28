// Sofia's "brain": it runs in the visitor's browser, costs nothing and needs no server.
// think() finds out what one sentence means. createMind() leads the talk: it picks lines she has not said yet, remembers what was asked, and now and then asks something herself.
// To teach her something new: add the line to frontend/scripts/sofia/lines.json, record it (see the README there), then add it to SETS and a row to ANSWERS here.
import { LINES } from './lines.js';

export const PAGES = ['home', 'select', 'call'];       // first page, "Who would you like to talk to?", microphone check before the call with Nancy

// How visitors call each page.
const PAGE_WORDS = {
  create: /\b((create|make|build|train|design|creating|making|building|training) (my |our |me |an? |the |your )+(new |own |custom |first )*(avatar|teacher)|(custom|creat\w+|training|(own|new) avatar) (avatar )?(module|page|screen|studio|steps)|(page|module|steps) (for|about|to make|to create|to train) (my |your |our |an? |the )?(own |new |custom )*avatars?|(want|need|would like|give me|like to have|want to have|like to get|want to get) (my |an? )(own |new |custom )*avatar( of my own)?|(apna|mera|naya) avatar bana\w*)\b/,
  call: /\b(call (page|screen|room)|((start|join|make|begin|have|open|do) (a |an |the |my )?(video |live |voice )?call)|call (with |to )?nancy|(talk|speak|connect me) (to |with )nancy|nancys? (ka |ki )?(page|call|screen)|((mic|microphone) (page|test|check|screen))|(test|check) (my |the )?(mic|microphone))\b/,
  select: /\b((choose|select|pick) (an? |the |my |another )?(avatar|presenter|person|someone)|(avatars?|selection|second|next step|choose|preview) (page|screen|list)|list of avatars|avatar selection|first step|get started)\b/,
  home: /\b(home ?page|home|main page|start page|first page|welcome page|go back|(to|from) the (start|beginning)|wapas)\b|^ (back|back please|please back) $/,
};
// How visitors call the parts of the first page. The key is the line she says there, the value of SECTIONS the id on the page.
const SECTION_WORDS = {
  sec_own: /\b(own|custom) avatars? (part|section)\b/,
  sec_avatars: /\bavatars\b/,
  sec_features: /\bfeatures?\b/,
  sec_how: /\b(how it works|steps|examples?)\b/,
  sec_use: /\buse cases?\b/,
  sec_faq: /\b(faqs?|f a q|(common|frequent\w*( asked)?) questions|questions and answers|questions (part|section))\b/,
};
export const SECTIONS = { sec_avatars: 'avatars', sec_features: 'features', sec_how: 'how', sec_use: 'use-cases', sec_own: 'own-avatar', sec_faq: 'faq', tour_1: 'avatars', tour_2: 'features', tour_3: 'how', tour_4: 'faq' };
// "Is the call with Nancy a video call?" is a question. "Start a video call" is an order for her page.
const KIND = /^(?!.*\b(are you|is this|is that|teach\w*|students?|class|schools?|lessons?|noa|eitan)\b)(?! ((please|now|okay|ok|yes|so|can you|could you|let us|lets) )*(start|open|join|begin|take|go|show|bring)\b).*(\bvideo (call|chat)|\b(nancys?|she|her|call)\b.*\b(video|face to face|on camera)\b|\b(video|face to face)\b.*\bnancys?\b|\bsee (nancys face|nancy|her( face)?)\b(?! (page|screen|call))|\b(only|just) (by )?(a )?(voice|audio)\b|\b(voice|audio) only\b)/;
// "Create my avatar" and "I want my own avatar" are orders for that page; "Can I have an avatar of my own?" is a question, and she answers it.
const MAKE = /^ (please |now |okay |ok |yes |so )*(create|make|build|train)\b|\b(i|we) (want|need|would (like|love))\b|\b(let me|let us|lets|help me|ready to|going to|give me|bana\w*)\b/;
const OPEN = /\b(open|show|get me to|go|take|see|visit|navigate|bring|move|switch|jump|scroll|start|join|begin|call(?= (with |to )?nancy)|(talk|speak|connect me)(?= (to |with )nancy)|kholo|khol|dikhao|dikha|chalo|jao)\b/;

// Questions and their answers. The number is how sure the words make us.
const ANSWERS = [
  ['today_1', 9, /\bwhat (works|can i (use|try)) (here )?(today|right now)\b/],
  ['about_1', 9, /\bwhat is uavatar( live)? (all )?about\b/],
  ['about_2', 9, /\bwho (are you building|do you build) (this|uavatar) for\b/],
  ['isnt_2', 9, /\bis uavatar (an app|finished)\b/],
  ['page_1', 9, /\bwhat can i (find|read) on (this|the home) page\b/],
  ['nancy_me', 9, /\b(difference between|compare) (you|sofia) and nancy\b/],
  // --- leading the talk
  ['hear', 9, /\b(can|do|could) you (still )?hear( me)?\b|\bare you (there|listening|still there)\b|\bhear me\b|\bhello hello\b/],
  ['volume', 9, /\b(can not|do not|could not|barely|hardly) hear you\b|\b(speak|talk) (up|louder)\b|\blouder\b|\bvolume\b|\btoo quiet\b/],
  ['slow', 9, /\b(speak|talk|go|say it|a (bit|little)) (a (bit|little) )?slow(er|ly)\b|\b(too|so) fast\b|\bslow down\b/],
  ['mic', 9, /\b(mic|microphone)\b.{0,16}\b(not|broken|problem|issue|off|blocked)\b|\b(problem|issue|trouble) with (my |the )?(mic|microphone)\b/],
  ['see', 9, /\b(can|do|could) you see( me)?\b|\bare you (watching|looking at) me\b|\bmy camera\b|\bwhat am i wearing\b|\bhow do i look\b/],
  ['wait', 9, /^ ((please|sorry|sofia|no|ok|okay|hey|um|uh|just|oh|yes) )*(wait|hold on|hang on|(just )?(one|a|1) (second|moment|minute|sec)|give me an? (second|moment|minute)|let me think|ek (minute|second)|ruko)( (wait|please|a|one|1|second|moment|minute|sec|on|hold|just|sofia|ruko))* $/],
  ['goon', 9, /\b(go on|go ahead|continue|carry on|keep going|proceed|resume|finish (it|that|your sentence)|where (you|we) (stopped|left|were)|you were saying|aage bolo|chalu rakho)\b/],
  ['first', 9, /\b(what|which) (did|was|were|have|had) (i|my) .{0,24}(ask\w*|say|said|questions?)\b|\bmy (first|last|previous) question\b|\bdo you remember\b/],
  ['sorry', 8, /\b(not what i (asked|meant|said|want\w*)|(that|it) is (wrong|not right|not it|not true)|you (misunderstood|did not understand|got it wrong)|wrong (answer|page)|i did not (ask|mean|say) (that|this|for that))\b/],
  ['no', 8, /^ (i am |oh |so |very |really |ok |okay )*(sorry|my bad|my mistake|my fault|apologies|i apologi[sz]e)( sofia| about that| for that| again)* $/],
  ['repeat', 8, /\b(repeat|say (that|it) (again|once more)|come again|once more|phir se|what did you (just )?say)\b|^ (sorry |i beg your )?(pardon|what|huh)( me| what)? $/],
  ['stop', 9, /^ (\w+ ){0,3}(stop|shh+|quiet) (\w+ ){0,2}$|^ (please )?(stop|be quiet|quiet|silence|shut up|enough|wait|ruko|bas|chup) ?(please|talking|it)? ?$/],
  ['end_how', 9.5, /\bhow (do|can|to) (i |we )?(stop|end|quit|close|finish|leave) (this|the|you|it)?\b/],
  ['bye', 8, /\b((have|need|got|want) to go( now)?|gotta go|leave now|i am done|we are done|bye|goodbye|good night|see you|end (the )?(call|talk)|hang up|that is all|no more questions|alvida)\b/],
  ['tour', 9, /\b(show|walk|guide|take) me (around|through)\b|\b(a|the|quick|short) tour\b|\bgive me a tour\b|\bwhat is on (this|the) (page|site|website)\b|^ tour( please)? $/],
  ['interrupt', 8, /\b(can|may|could|what (happens )?if|when) i (interrupt|cut (you )?in|cut in|stop you)\b|\binterrupt(ing)? you\b/],
  ['more', 6, /\b(tell|show|give) me (a (bit|little) )?more\b|\bmore (details?|info|information|about (it|this|that))\b|\b(go deeper|aur batao|elaborate|in (more )?detail)\b|^ ((ok|okay|and|so|please|yes|cool|nice|great|interesting) )*(more|why|how so|why is that|and then|what then|like what|for example|such as|explain|explain (it|that|this)|go deeper|and)( please)? $/],
  ['help', 6, /\bhelp\b|\bwhat (can|should|could|do) (i|you) (do|ask|say|tell|know)\b|\bwhat else\b|\b(my|the|which) (options|commands|questions)\b|\bmadad\b/],
  ['nudge', 6, /^ ((i|um|uh|hmm|well|really) )*(do not|not) (know|sure)( (what (to|i should) (ask|say)|yet|really))* $|\bno idea what (to|i)\b/],
  ['test', 7, /\b(this is|just|only|i am|we are) (a |just )?(test|testing)( (you|this|it))?\b|^ (testing|test)( testing| test| one| two| three| 1| 2| 3)* $/],
  ['look', 7, /\b(just|only) (looking|browsing|curious|having a look|checking)\b|\blook(ing)? around\b/],
  // --- small talk
  ['love', 8, /\bi (really )?love you\b|\bmarry\b|\b(be my|have a|are you my) (girlfriend|boyfriend|wife|friend forever)\b|\bare you (single|married)\b|\b(date|kiss) (me|you)\b|\bgo out with me\b/],
  ['myname', 8, /\bwhat does (your name|sofia) mean\b|\bmeaning of (your name|sofia)\b|\b(nice|beautiful|lovely|pretty|like your) name\b|\bwhy (is your name|are you called|the name) ?(sofia)?\b/],
  ['nice', 7, /\byou (look|are|seem|sound|speak|have) (a |an )?(so |very |really |quite |pretty )?(real|realistic|beautiful|pretty|nice|amazing|great|good|cute|natural|smart|clever|funny|kind|helpful|lovely|cool|sweet|awesome|well|voice|smile|eyes)\b|\b(nice|great|lovely|beautiful|sweet) (voice|smile|eyes|face)\b|\bi (really )?like (you|your)\b|\bdo you like me\b|\b(good|great|nice) job\b|\bwell done\b/],
  ['rude', 8, /\b(stupid|idiot|dumb|useless|you suck|hate you|fuck\w*|shit|bitch|moron|bakwas|bewakoof|pagal|annoying|you are (bad|terrible|awful|horrible|boring|wrong|slow))\b/],
  ['doing', 8, /\bwhat are you (doing|up to)\b|\bkya kar rahi\b/],
  ['fun', 8, /\b(hobby|hobbies|free time|for fun|spare time)\b|\bwhat do you like to do\b/],
  ['friends', 8, /\b(have|got|any) (any |a )?(friends?|family|brothers?|sisters?|parents|children|kids)\b|\byour (friends?|family|mother|father|parents)\b/],
  ['age', 8, /\bhow old are you\b|\byour (age|birthday)\b|\bwhen (were|was) you (born|made|created)\b|\bumar\b/],
  ['where', 8, /\bwhere are you( from| now| located| based)?\b(?! (stopped|left))|\bwhere do you (live|come from)\b|\bwhere is your (home|office)\b|\bkahan se\b/],
  ['feel', 7, /(?<!how )\bdo you (ever )?(sleep|eat|drink|dream|breathe|feel|get (tired|bored|hungry|sad|lonely)|have (feelings?|emotions?|a (soul|heart|body)))\b|\bare you (tired|happy|sad|lonely|bored|hungry|alive|conscious|awake)\b|\bfeelings\b/],
  ['colour', 8, /\b(favou?rite|which|what) colou?rs?\b|\bcolou?r do you\b/],
  ['fav', 7, /\b(your )?favou?rite\b|\bdo you like (?!me|nancy|it|your|this|working|to)\w+\b|\bwhat do you like\b/],
  ['weather', 8, /\bweather\b|\b(is it|will it) (rain|raining|sunny|cold|hot|snow|snowing)\b|\btemperature\b|\bmausam\b/],
  ['clock', 8, /\bwhat time is it\b|\bwhat is the (time|date|day)\b|\bthe time (now|please)\b|\bwhat (day|date|year|month) is (it|today)\b|\btodays date\b|\bcurrent time\b|\bkitne baje\b/],
  ['sums', 8, /\b\d+ ?(plus|minus|times|x|multiplied by|divided by|into|and) ?\d+\b|\b(one|two|three|four|five|six|seven|eight|nine|ten) (plus|minus|times|divided by) \w+\b|\b(calculate|square root|multiply|solve)\b|\bsum of\b/],
  ['bored', 8, /\bi am (so |very |a (bit|little) )?bored\b|\b(this|that) is (so )?boring\b|\bentertain me\b|\bsurprise me\b|\bsomething (fun|funny|interesting|cool)\b|\bfun fact\b/],
  ['sing', 8, /\bsing\b|\bsong\b|\bgaana\b/],
  ['story', 8, /\bstory\b|\bstories\b|\bkahani\b/],
  ['joke', 8, /\bjokes?\b|\bmake me laugh\b|\bchutkula\b/],
  ['name', 8, /\bmy name is \w+|\bcall me (?!back|later)\w+|\bmera naam \w+/],
  ['wish', 7, /\b(merry christmas|happy (new year|birthday|diwali|holi|easter|holidays|weekend)|have a (nice|good|great|lovely) (day|evening|night|time|weekend|one)|good luck|same to you|you too|take care)\b/],
  ['back', 8, /\bi am back\b|\b(it is )?me again\b|\bmissed me\b/],
  ['sad', 6, /\bi (am|feel|had) (not (so |very |feeling |doing )?(good|great|well|fine|okay)|(so |very |really |a (bit|little) )?(sad|tired|sick|ill|stressed|exhausted|lonely|angry|unhappy|upset|down)|a (bad|hard|long|terrible|rough) day)\b|\bnot (so |very |too )(good|great|well)\b/],
  ['glad', 5, /\bi (am|feel) (also |very |really |so |doing |quite |pretty |feeling )*(good|fine|great|well|okay|ok|happy|perfect|excellent|amazing|super)\b|\b(doing|feeling) (good|great|well|fine)\b/],
  ['fine', 6, /\bhow (are|r) (you|u)\b|\bhow is it going\b|\bhow is your day\b|\bhow do you (do|feel)\b|\bhow have you been\b|\b(and|what about|how about) (you|yourself)\b(?! (avatar|teach\w*))|\b(kaise|kaisi) ho\b|\bwhat is up\b|\bkya haal\b/],
  // --- Sofia herself
  ['me', 7, /\b(your name|who (are|r) (you|u)|who is (sofia|speaking|there|this(?! for))|what are you|introduce yourself|(tell me|talk|know)( something| more)? about (you|yourself|sofia)|(aap|tum) kaun|(tumhara|aapka) naam|kaun ho)\b(?! (doing|avatar|up to))/],
  ['real', 8, /\b(are you|you are|is this|is that|is sofia)\b.*\b(real|human|person|robot|machine|ai|a i|computer|bot|chatbot|recording|video|fake|animated|cartoon|alive)\b/],
  ['real', 8, /\b(talking|speaking|talk) (to|with) an? (\w+ )?(machine|robot|computer|bot|chatbot|program|ai)\b|\b(human|person|somebody|someone) behind (you|this)\b/],
  ['brain', 9, /\b(chat ?gpt|g ?p ?t|claude|gemini|siri|alexa|l ?l ?m|language model|which (ai|model)|what (ai|model)|neural)\b|\bhow (smart|clever|intelligent) are you\b|\bdo you (really )?(understand|think|learn|know everything)\b|\b(are you|you are) (so )?(intelligent|limited|scripted|learning)\b|\bare your answers\b|\bhow do you (know|choose|decide|find|think|understand)\b|\bwhy do you (know|say) (so )?(little|the same)\b/],
  ['face', 9, /\b(your (face|lips?|mouth|eyes|head|expressions?)|the lips)\b.*\b(works?|moves?|moving|made|real|drawn|follow|synced?|animated)\b|\bhow (do|does|did|can|are|is|was|were) (you|your|u) (face |lips |mouth |voice |eyes )?(work|move|speak|talk|made|created|animated|drawn|listen|hear)\b|\blip ?sync\b|\bhow (is|was) this (made|possible|done|built)\b/],
  ['tech', 8, /\b(technolog\w+|tech stack|software|open source|kokoro|web ?gl|built with|made with|made of|program\w* language|which (voice|engine)|text to speech|what voice)\b/],
  ['maker', 8, /\bwho (made|built|created|developed|designed|owns?|programmed|trained|invented) (you|this|it|uavatar|sofia)\b|\byour (creator|maker|developer|owner|boss|founder|team)\b|\bwho is (behind|the (founder|owner|ceo|boss))\b|\bkisne banaya\b/],
  // --- UAvatar
  ['how', 8, /\b(how (it|this|that|uavatar|everything|the (site|website|page|call)) works?|how does (it|this|that|uavatar|everything|the (site|website|page|call)) work|steps|process|procedure|how (do|can|should|to) (i |we )?(start|begin|use|talk|try|join|call)|kaise kaam|do i (need|have) to (install|download|sign up|register|log ?in)|(need|have) an account|installation)\b/],
  ['device', 8, /\b(on|with|from|using) (my |an? |the )?(phone|mobile|iphone|ipad|android|tablet|laptop|computer|mac)\b|\b(which|what) (browser|device|phone)\b|\bmobile (app|version|phone)\b|\b(chrome|safari|firefox|edge)\b|\bis there an app\b|\bwhat do i need\b/],
  ['price', 8, /\b(pric\w*|costs?|plans?|fees?|charges?|rates?|packages?|expensive|cheap\w*|afford\w*|budget|discounts?|subscription|how much|kimat|daam|paisa|paise|kitna (hai|ka|paisa))\b/],
  ['contact', 7, /\b(contacts?|e ?mail|phone number|reach you|get in touch|book|booking|register|sampark|your team|call me|call back|meeting|appointment|whatsapp|(talk|speak) (to|with) (a |an |some )?(real )?(human|person|someone|somebody|people))\b/],
  ['custom', 8, /\b(custom|own (avatar|teacher|\w+ teacher|face)|my (own|avatar|teacher|\w+ teacher)|avatar of (me|my|myself)|(turn|make) (me|him|her|us|them) into|(become|as) an avatar|upload|module|(make|create|build|get|have|want) an? (new |own )?(avatar|teacher)|photos?|pictures?)\b/],
  ['when', 8, /\bwhen (will|can|does|is|do|are) (it|this|uavatar|you|we|i|they|the \w+( \w+)?) .{0,24}(ready|start\w*|launch\w*|live|available|use|released?|open|come|coming|finished)\b|\b(launch|release|start) date\b|\bis (it|this|uavatar) (ready|live|available(?! (in|on|for)\b)) (now|yet|already)?|\b(coming|ready) soon\b|\bwhat is next\b|\bkab\b/],
  ['nancy_real', 9, /\b(is|are) (she|nancy|nancy (and you|also|too))( also| too)? (a |an )?(real|human|person|robot|ai|a i|avatar|machine|bot|recording)\b/],
  ['nancy_call', 9, KIND],
  ['nancy', 8, /\bnancy\b|\b(other|another|different) (avatar|presenter|person|one)\b|\b(man|male|guy) (avatar|teacher|presenter)?\b|\byour colleague\b/],
  ['noa', 9, /\b(noa|noah)\b/],
  ['eitan', 9, /\b(eitan|eytan|aitan|etan|ethan)\b/],
  ['planned', 7, /\b(riya|ria|rhea|meera|mira|meira|daniel|kabir|kabeer)\b/],
  ['whocan', 8, /\bwho (else )?(can|could|should) i (talk|speak) (to|with)\b|\b(which|what|how many|other|any more) avatars\b|\bwho else\b|\bavatars (do|are)\b/],
  ['avatar', 8, /\bwhat (is|are) (an |a |the )?(ai |talking |live )?avatars?\b|\bwhat does avatar mean\b/],
  ['privacy', 7, /\b(record|recording|recorded|save|saved|store|privacy|private|stored|my data|my voice|safe|secure|gdpr|spy|(read|see|hear) what i)\b/],
  ['vision', 8, /\b(vision|mission|goals?|purpose|aim|achieve|big idea|idea behind|in (five|ten|\d+) years|what problem|solving|the future|why (did|do|are) (you|they) (make|made|build|building|built|create|created))\b/],
  ['why', 8, /\bwhy (should|would|do) (i|we|anyone|people|somebody) (use|need|want|talk|try|care)\b|\b(benefits?|advantages?|what is (so )?(special|good|new)|better than|different from|usp|the point)\b/],
  ['biz', 8, /\b(my|our|a|for) (\w+ )?(business|company|shop|store|startup|clinic|hospital|customers|clients|website|office|firm)\b|\b(use|have|put) (it|you|this|an avatar|one) (for|on|in|at) (my|our)\b|\bfor work\b/],
  ['demo', 7, /\bdemos?\b|\btry it\b|\btrial\b/],
  ['language', 7, /\b(hebrew|arabic|hindi|urdu|languages?|spanish|french|german|russian|chinese|tamil|marathi|gujarati|bengali|speak english)\b/],
  ['time', 9, /\b(how long|how fast|how quickly|how soon|how many (hours|days|weeks)|how much time|(hours|days?|weeks?)|kitna time)\b.*\b(train\w*|take|ready|finished|done|need|lagega)\b|\btrain(ing)?\b.*\b(hours?|days?|weeks?|fast|quick\w*|long)\b|\btraining time\b/],
  ['free', 9, /\b(is (this|it)|this|are you) (talk |call |demo |chat )?(is )?(really )?free\b|\bfor free\b|\bfree (demo|talk|trial|of charge)\b|\bhow (many|much) (minutes|time)( do i have| is left| left)?\b|\btime (is )?left\b|\btime limit\b|\bhow long (can|may|do) (i|we)\b|\bpay for (this|the) (chat|talk|call|conversation|demo)\b|\bdo i (have to|need to) pay\b/],
  ['questions', 7, /\b(students?|child|children|kids?|class|pupils?)\b.*\b(asks?|asking|questions?|doubts?|interrupt\w*|stop)\b|\b(answers?) (the |their |my )?(questions|doubts)\b|\bask (a )?questions?\b|\b(student|child|pupil|kid|class)\b.*\b(understand\w*|confused|stuck|talk to)\b/],
  ['board', 7, /\b(board|boards|whiteboard|blackboard|equations?|write|writes|writing|stylus|draw|draws|pen)\b/],
  ['subjects', 9, /\b(my|our|own|upload|use|give it) (own |the |our |my )?(documents?|books?|materials?|notes|pdfs?|syllabus|curriculum)\b/],
  ['subjects', 7, /\b(subjects?|maths?|mathematics|science|physics|chemistry|history|biology|geography|topics?|documents?|books?|curriculum|syllabus)\b/],
  ['who', 7, /\b(israeli?|schools?|made for|which (country|countries|schools?)|for whom|who is (it|this|that|uavatar) for|who uses|customers?)\b/],
  ['teachers', 6, /\b(ai )?teachers?\b|\bteach(es|ing)?\b|\blive lessons?\b|\blessons?\b|\beducation\b|\btutors?\b/],
  ['what', 7, /\bwhat (is|are|does|do) (this|it|uavatar( live)?|(the|your|this) (company|website|site|project|platform|product|business|app|page))\b(?!.*\b(name|price|cost|time)\b)|\b(tell me|explain|talk|know)( me| us)?( something| more| all)? about (uavatar|your (company|site|project|platform)|(the|this) (company|site|website|project|platform))\b|\bwhat do you (do|offer|sell)\b|\babout uavatar\b|\b(uavatar|yeh?) kya\b|\bkya hai\b|\b(exactly|company|project|website) (is |this )?.{0,16}about\b|\b(introduction|introduce|overview|explain what|what .{0,8}building)\b/],
  ['what', 4, /\buavatar\b/],
  // --- short reactions and orders
  ['down', 6, /\bscroll\b(?!.*\b(up|top)\b)|\b(go|move|page|further|little|bit) (\w+ )?down\b|\bneeche\b/],
  ['up', 7, /\b(scroll|go|move) (back )?(up|to the top)\b|\btop of the page\b|\bupar\b/],
  ['next', 6, /\bnext( page| one| screen)?\b|\bpage after\b|\bagla\b/],
  ['wow', 5, /\b(wow|impressive|fantastic|interesting|incredible|unbelievable|brilliant|oh really|no way|not bad|(this|that|it) is (so |very |really |pretty )?(nice|cool|great|amazing|awesome|good|crazy|fun|funny|beautiful))\b|\b(ha ?){2,}\b|^ (really|funny|lol) $/],
  ['thanks', 5, /\b(thanks?|thank you|shukriya|dhanyavad|thx|appreciate)\b/],
  ['wow', 4, /^ (?!(can|could|do|does|did|what|who|where|when|how|which|is|are|will|tell|give|show|i|you) )(\w+ ){0,3}(amazing|wonderful|excellent|great|awesome|perfect|nice|cool|super|good|lovely|badhiya|mast)( \w+){0,2} $/],
  ['hello', 4.5, /^ ?(hi|hello|hey|shalom|namaste|namaskar|good (morning|evening|afternoon))\b/],
];

export function clean(text) {
  return ' ' + text.toLowerCase()
    .replace(/[’'`]/g, '').replace(/\b(what|who|how|where|when|that|it|there|she|he)s\b/g, (m, a) => a + ' is').replace(/\bim\b/g, 'i am').replace(/\byoure\b/g, 'you are').replace(/\btheyre\b/g, 'they are').replace(/\bive\b/g, 'i have')
    .replace(/\b(can|do|did|does|is|are|was|could|would|should|have)nt\b/g, '$1 not').replace(/\bcannot\b|\bcant\b/g, 'can not').replace(/\bwont\b/g, 'will not').replace(/\bwanna\b/g, 'want to').replace(/\bgonna\b/g, 'going to').replace(/\bgimme\b/g, 'give me')
    .replace(/\b(nanc(ie|i|ee|e)|nans(y|i|ie)|nenc[yi])\b/g, 'nancy').replace(/\b(sofiya|safiya|sofya|sophia|sofi|sophie|safia|sofie)\b/g, 'sofia')
    .replace(/\b(you|u|your|new|the you|yu|ew|q)[ -]?avatars?\b/g, (m, a) => a === 'your' || a === 'new' ? m : 'uavatar')
    .replace(/[^a-z0-9\u0900-\u097f ]+/g, ' ').replace(/\s+/g, ' ').trim() + ' ';
}

// Returns { say, open, section, more }: what to answer, which page to open, which part of the first page to show, and whether the visitor wants to hear more.
export function think(text) {
  const s = clean(text), none = { say: 'again', open: null, section: null, more: false }; if (s.trim().length < 2) return none;
  let page = null; for (const p of ['call', 'create', 'select', 'home']) if (PAGE_WORDS[p].test(s)) { page = p; break; }
  if (page === 'create' && /\b(how (long|much|many|fast|do|does|can|could|is|are)|what (is|does|do)|when) /.test(s) && !/\bpage\b/.test(s)) page = null;      // a question about it, not an order
  if (page === 'call' && KIND.test(s)) page = null;
  const wants = OPEN.test(s) || /\bpage\b/.test(s) || (page === 'create' && MAKE.test(s)), more = ANSWERS.find(([id]) => id === 'more')[2].test(s); let best = ['', 0];
  for (const [id, sure, re] of ANSWERS) if (sure > best[1] && re.test(s) && !(id === 'more' && best[1])) best = [id, sure];
  const is = (say, rest) => ({ ...none, say, more: more && say !== 'more', ...rest });
  if (page && wants && !['stop', 'wait', 'tour', 'end_how'].includes(best[0])) return is(page, { open: page });                      // a clear order for a page wins
  if (/\b(open|show|go|take|see|scroll|jump|bring|dikhao)\b/.test(s) && !['tour', 'see', 'custom'].includes(best[0])) for (const [id, re] of Object.entries(SECTION_WORDS)) if (re.test(s)) return is(id, { section: id });
  if (best[1] >= 5) return is(best[0]);
  if (page) return is(page, { open: page });
  return is(best[1] ? best[0] : 'unknown');
}
// Two texts of the same sentence (first a guess of the speech recognition, then the final words) have the same sense when they lead to the same answer.
export const sense = (text) => { const r = think(text); return [r.say, r.open, r.section].join(); };

// ---------- what she can say
// All the lines for one meaning. She goes through them without saying one twice; the lines of an inner list come in any order. Every other meaning has one line with the same name.
// These clips describe server-generated replies. Never serve them as
// ordinary answers while the guide is using only the prepared library.
export const LIVE_CUES = Object.freeze({
  explanation: 'made_1',
  fallback: Object.freeze(['busy_live', 'crisis_live', 'safe_live', 'advice_live', 'unsure_live']),
  thinking: Object.freeze(['think_1', 'think_2', 'think_3', 'think_4', 'think_5', 'think_6']),
});

const SETS = {
  hi: [['hi_1', 'hi_time']], back: [['back_1', 'back_2']], hello: [['hello_1', 'hello_2', 'hello_3']], fine: [['fine_1', 'fine_2'], 'fine_3'], glad: [['glad_1', 'glad_2']], sad: ['sad_1', 'sad_2'], hear: ['hear_1', ['hear_2', 'hear_3']],
  wait: [['wait_1', 'wait_2', 'wait_3']], goon: [['goon_1', 'goon_2', 'goon_3']], else: [['else_1', 'else_2', 'else_3', 'else_4']], no: [['no_1', 'no_2', 'no_3']], wow: [['wow_1', 'wow_2', 'wow_3']], thanks: [['thanks_1', 'thanks_2', 'thanks_3']],
  nice: [['nice_1', 'nice_2', 'nice_3']], rude: ['rude_1', 'rude_2'], sorry: [['sorry_1', 'sorry_2']], bye: [['bye_1', 'bye_2', 'bye_3']], joke: [['joke_1', 'joke_2', 'joke_3', 'joke_4'], 'joke_end'], name: [['name_1', 'name_2']],
  me: [['me_1', 'me_2']], real: [['real_1', 'real_2'], 'real_3', 'isnt_1'], what: [['what_1', 'what_2'], 'what_3'], how: [['how_1', 'how_2']], nancy: ['nancy_1', 'nancy_2'], teachers: ['teachers_1', 'teachers_2', 'teachers_3'], who: ['who_1', 'who_2'], when: ['when_1', 'when_2'],
  price: ['price_1', 'price_2'], language: ['language_1', 'language_2'], help: [['help_1', 'help_2']], select: [['select_1', 'select_2']], create: ['create_1', 'create_2'], planned: ['planned_1', 'planned_2'], home: [['home_1', 'home_2']], down: [['down_1', 'down_2']], any: [['any_1', 'any_2']],
  unknown: [['u_1', 'u_2', 'u_3', 'u_4', 'u_5', 'u_6', 'u_7']], again: [['again_1', 'again_2', 'again_3']],
};
// Answers with facts. After these she may ask something herself, and they are not told twice without a word about it.
const FACTS = new Set(['what', 'how', 'whocan', 'nancy', 'nancy_call', 'nancy_real', 'noa', 'eitan', 'teachers', 'who', 'board', 'questions', 'subjects', 'when', 'price', 'free', 'contact', 'custom', 'time', 'privacy', 'language', 'interrupt', 'vision', 'why', 'biz', 'demo', 'device', 'avatar', 'tech', 'maker', 'face', 'brain', 'me', 'real', 'age', 'where', 'feel', 'myname', 'friends', 'fun', 'story']);
// "Tell me more": where the thread goes on.
const MORE = {
  what: ['what', 'how', 'vision'], avatar: ['avatar', 'what', 'face'], how: ['how', 'interrupt', 'device'], nancy: ['nancy', 'nancy_call', 'nancy_real', 'biz'], nancy_call: ['nancy_call', 'nancy', 'nancy_real'], teachers: ['teachers', 'board', 'questions', 'subjects', 'who', 'when'], noa: ['noa', 'board', 'questions', 'eitan'], eitan: ['eitan', 'questions', 'board', 'noa'], board: ['board', 'questions', 'subjects'], questions: ['questions', 'board', 'subjects'],
  subjects: ['subjects', 'board', 'questions'], who: ['who', 'teachers', 'subjects'], custom: ['custom', 'time', 'biz'], time: ['time', 'custom'], biz: ['biz', 'nancy', 'custom'], price: ['price', 'free'], free: ['free', 'price'], when: ['when', 'teachers'], me: ['me', 'brain', 'face', 'myname'], real: ['real', 'brain', 'face'],
  brain: ['brain', 'face', 'tech'], face: ['face', 'tech', 'brain'], tech: ['tech', 'face', 'brain'], maker: ['maker', 'tech', 'vision'], vision: ['vision', 'teachers'], why: ['why', 'vision', 'biz'], privacy: ['privacy', 'brain'], interrupt: ['interrupt', 'face'], joke: ['joke'], story: ['story', 'joke'], language: ['language', 'who'],
};
// Her own questions, what a "yes" to each of them brings, and after which answers they fit.
const ASKS = { page_1: 'tour', q_what: 'what', q_how: 'how', q_nancy: 'nancy', q_call: 'call', q_call2: 'call', q_select: 'select', q_teach: 'teachers', q_board: 'board', q_quest: 'questions', q_own: 'custom', q_create: 'create', q_time: 'time', q_tour: 'tour', q_face: 'face', q_joke: 'joke' };
const ANY = ['q_what', 'q_nancy', 'q_teach', 'q_tour', 'q_face', 'q_how', 'q_own', 'q_joke'];
const NEXT = {
  what: ['q_how', 'q_teach', 'q_nancy'], avatar: ['q_face', 'q_what'], how: ['q_tour', 'q_nancy'], whocan: ['q_select', 'q_nancy'], nancy: ['q_call', 'q_call2'], nancy_call: ['q_call', 'q_call2'], nancy_real: ['q_call2', 'q_face'], biz: ['q_nancy', 'q_own'], demo: ['q_nancy'], teachers: ['q_board', 'q_quest'], noa: ['q_board', 'q_quest'], eitan: ['q_quest', 'q_board'], board: ['q_quest'], questions: ['q_board', 'q_own'],
  who: ['q_teach', 'q_nancy'], when: ['q_teach', 'q_call2'], price: ['q_what', 'q_nancy'], free: ['q_joke', 'q_tour'], contact: ['q_call2'], custom: ['q_create', 'q_time'], time: ['q_create', 'q_tour'], privacy: ['q_face', 'q_how'], language: ['q_teach'], interrupt: ['q_tour', 'q_what'], vision: ['q_teach'], why: ['q_tour', 'q_nancy'], device: ['q_call2', 'q_how'],
  tech: ['q_tour', 'q_joke'], maker: ['q_face', 'q_what'], face: ['q_joke', 'q_tour'], brain: ['q_face', 'q_tour'], me: ['q_what', 'q_face'], real: ['q_face', 'q_what'], age: ['q_joke'], where: ['q_face'], feel: ['q_joke'], friends: ['q_nancy'], story: ['q_joke'], joke_end: ['q_tour', 'q_what'], unknown: ANY, okay: ANY, thanks: ANY,
};
const OPENERS = { vision: 'o_3', teachers: 'o_3', custom: 'o_3', how: 'o_1', face: 'o_1', brain: 'o_1', privacy: 'o_1', when: 'o_4', price: 'o_4', device: 'o_2', whocan: 'o_2', what: 'o_2' };   // a short start before some answers
const IMPLIED = { select_1: 'call', select_2: 'call', nancy_2: 'call', nancy_call: 'call', demo: 'call', contact: 'call', custom: 'create', help_2: 'tour', slow: 'repeat', joke_1: 'joke', joke_2: 'joke', joke_3: 'joke', joke_4: 'joke' };       // a clear "yes" after these lines, though she did not ask
const EXPECT = { fine_1: 'mood', fine_2: 'mood', fav: 'fav', subjects: 'subject', fun: 'smile' };                       // what the next words are about
const ASKED = { hear: 'hear', what: 'what', avatar: 'what', demo: 'what', why: 'vision', vision: 'vision', price: 'price', free: 'price', how: 'how', device: 'how', interrupt: 'how', board: 'board', questions: 'questions', custom: 'custom', create: 'custom', biz: 'custom', noa: 'teachers', eitan: 'teachers', real: 'real', nancy_real: 'nancy', nancy: 'nancy', call: 'nancy', teachers: 'teachers', select: 'select', whocan: 'select', who: 'who', subjects: 'subjects', language: 'language', when: 'when', joke: 'joke', privacy: 'privacy', time: 'time', contact: 'contact', home: 'page', tour: 'page', unknown: 'other', me: 'you', age: 'you', where: 'you', feel: 'you', brain: 'you', face: 'you', tech: 'you', maker: 'you', myname: 'you', friends: 'you', fun: 'you', doing: 'you', colour: 'you', fav: 'you' };   // for "What did I ask first?": the line f_...

const SURE_YES = /^ (yes|yeah|yep|yup|sure|please|of course|do it|why not|absolutely|definitely|lets (go|do it)|haan|ha|ji)( (yes|please|sure|do it|go ahead|open it|that|sounds good|thanks|thank you|of course|i do|i would|sofia|ji|why not|lets (go|do it)|(i would|id) (love|like) (to|that)|tell me|show me|go on))* $/;
const YES = /^ (yes|yeah|yep|yup|sure|ok|okay|please|of course|go ahead|do it|why not|absolutely|definitely|correct|right|all right|alright|lets (go|do it)|tell me|show me|i do|i would|sounds good|haan|ha|ji|theek hai|accha|achha)( (yes|please|sure|do it|go ahead|open it|that|sounds good|thanks|thank you|of course|i do|i would|sofia|ji|why not|tell me|show me|lets (go|do it)|(i would|id) (love|like) (to|that)|go on|then))* $/;
const NO = /^ (no|nope|nah|not (now|yet|really|today)|nothing|never mind|maybe later|later|that is (all|it)|i am (good|fine)|nahi|nahin)( (no|not now|thanks|thank you|that is (all|it|fine|okay)|nothing( else)?|i am (good|fine)|sofia|maybe later|later|it is (okay|fine)))* $/;
const LEAD = /^ ((stop|wait|sorry|excuse me|hey|hello|hi|ok|okay|sofia|um|uh|hmm|no|well|so|actually|but|and|then|listen|hold on|one second|please|yes|yeah|right|thanks|thank you|great|nice|cool|not what i asked|that is not what i (asked|meant|said)|it is not what i (asked|meant)|i did not ask that) )+/;
// Short sounds of agreement: she goes on speaking.
export const NODS = /^ ((mm+|hm+|mhm+|uh huh|uhuh|aha|ah|oh|yeah|yes|yep|ok|okay|right|i see|sure|cool|nice|great|good|wow|got it|haan|accha|achha|theek hai|ji) )+$/;

// reply(text) gives her plan: { play: [lines], open: page, section, resume, listen, end, skipFirst }
export function createMind({ random = Math.random, hour = () => new Date().getHours() } = {}) {
  let S = { used: [], queue: {}, asked: [], told: [], offer: null, implied: null, expect: '', cut: null, topic: '', main: [], last: '', turn: 0, askedAt: -9, openedAt: -9, calm: 0, lost: 0, talks: 0, again: -9 }, before = null;
  const plan = (...play) => ({ play, open: null }), was = (id) => S.used.includes(id), mark = (id) => { if (!was(id)) S.used.push(id); return id; };
  const mix = (a) => { a = [...a]; for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
  const lines = (topic) => SETS[topic] || [topic], fresh = (topic) => !S.queue[topic] || S.queue[topic].length > 0;
  function pick(topic) {                               // the next line for this meaning that she has not said yet; after the last one they start again, in another order
    let q = S.queue[topic]; if (!q?.length) { const old = S.main.at(-1); q = lines(topic).flatMap((x) => (Array.isArray(x) ? mix(x) : [x])); if (q.length > 1 && q[0] === old) q.push(q.shift()); }
    const id = q[0]; S.queue[topic] = q.slice(1); return id === 'hi_time' ? 'hi_' + (hour() < 12 ? 'morning' : hour() < 17 ? 'afternoon' : 'evening') : id;
  }
  function ask(topic) {                                // now and then she asks something herself: never twice the same, never about something already told, not in every answer
    if (S.turn < S.calm || S.turn - S.askedAt < 2) return []; const q = (NEXT[topic] || []).find((q) => !was(q) && !S.told.includes(ASKS[q])); if (!q) return []; mark(q); S.askedAt = S.turn; return [q];
  }
  const followUp = (topic, id) => (/\?$/.test(LINES[id] || '') ? [] : ask(topic));
  function tell(topic, start = []) {                   // one answer: a short start (sometimes), the line, a question of hers (sometimes)
    const first = !S.told.includes(topic), play = [...start], had = !fresh(topic);
    if (first) S.told.push(topic); else if (FACTS.has(topic) && !play.length) { if (had) { if (S.last !== 'm_4' && S.turn - S.again > 2) { play.push('m_4'); S.again = S.turn; } } else if (!was('m_1')) play.push(mark('m_1')); }
    const o = OPENERS[topic]; if (first && !play.length && o && !was(o) && S.turn > 1 && S.turn - S.openedAt > 2) { play.push(mark(o)); S.openedAt = S.turn; }
    const id = pick(topic); S.main = [id]; if (FACTS.has(topic) || topic === 'joke') S.topic = topic; play.push(id); if (topic === 'bored') { const j = pick('joke'); S.main = [j]; S.topic = 'joke'; play.push(j); return { play, open: null }; }
    if (FACTS.has(topic)) play.push(...followUp(topic, id)); else if (id === 'joke_end') play.push(...ask('joke_end'));
    return { play, open: null };
  }
  function deeper(topic) {                             // "tell me more"
    const next = (MORE[topic] || [topic]).find((t) => fresh(t)); if (!next) return plan('m_3', ...ask('okay')); if (next === topic) return tell(topic, was('m_1') || !S.told.includes(topic) ? [] : [mark('m_1')]);
    return tell(next, was('m_2') ? [] : [mark('m_2')]);
  }
  function accept(topic) {                             // "yes" to something she offered
    if (topic === 'repeat') return plan(...S.main); if (topic === 'tour') return tour(); if (['call', 'select', 'create'].includes(topic)) return go(topic); return tell(topic);
  }
  const go = (page) => { S.topic = { call: 'nancy', create: 'custom' }[page] || page; const id = pick(page); S.main = [id]; return { play: [id], open: page }; }, tour = () => { S.told.push('tour'); S.main = ['tour_1']; return { play: ['tour_1', 'tour_2', 'tour_3', 'tour_4'], open: null }; };
  const note = (say) => { if (ASKED[say]) S.asked.push(ASKED[say]); };

  function answer(text) {
    const s = clean(text).replace(/^ ((h+m+|u+m*|oh|ah|well) )+(?=\w)/, ' '), offer = S.offer, implied = S.implied, hope = S.expect, broken = S.cut; let r = /\bsorry ?\?\s*$/i.test(text) ? { ...think(text), say: 'repeat' } : think(text); S.offer = S.implied = S.cut = null; S.expect = '';
    if (r.say === 'wait') { S.offer = offer; S.implied = implied; S.expect = hope; S.cut = broken; return plan(pick('wait')); }
    if (r.say === 'stop') { S.cut = broken; return { play: [], listen: true }; }
    S.turn++;
    if (r.say === 'goon' && broken) return { play: [pick('goon')], resume: broken };
    // "Stop. How much does it cost?" and "No, that is not what I asked. Open the first page.": the rest counts
    const rest = s.replace(LEAD, ' '); if (rest !== s && rest.trim().split(' ').length > 1) { const q = think(rest); if (!['unknown', 'again', 'hello'].includes(q.say) || (q.say === 'unknown' && rest.trim().split(' ').length > 3 && ['hello', 'thanks', 'wow', 'glad'].includes(r.say))) r = q; }
    // A short goodbye ends the call even when we just asked a question.
    if (r.say === 'bye') return { play: [pick('bye')], end: true };
    if (offer && (YES.test(s) || r.say === 'goon' || (r.say === 'more' && !broken))) return accept(offer);
    if (implied && SURE_YES.test(s)) return accept(implied);
    if (NO.test(s) && !(hope === 'mood' && /\bi am (good|fine)\b/.test(s))) { S.calm = S.turn + 3; return offer || S.last.startsWith('q_') ? plan(pick('no')) : /^any_|^thanks_|^else_/.test(S.last) ? { ...plan(pick('bye')), end: true } : plan(pick('no')); }
    if (hope === 'mood' && !/\bhow are you\b/.test(s)) { if (r.say === 'sad' || /\b(not|bad|tired|sad|sick|ill|busy|so so|awful|terrible)\b/.test(s)) return plan(pick('sad')); if (['glad', 'wow', 'thanks', 'unknown', 'again'].includes(r.say) && /\b(good|fine|great|well|okay|ok|super|perfect|excellent|amazing|happy|thanks|thank|nice|badhiya|theek|accha|mast)\b/.test(s)) return plan(pick('glad')); }
    if (hope === 'fav' && (['unknown', 'again', 'fav', 'colour', 'wow'].includes(r.say) || s.trim().split(' ').length < 4)) return plan('fav_ok');
    if (hope === 'smile' && (['wow', 'glad', 'nice', 'thanks', 'unknown'].includes(r.say) || YES.test(s))) return plan(pick('nice'));
    if (hope === 'subject' && ['unknown', 'again', 'subjects', 'language', 'sums'].includes(r.say)) { S.topic = 'subjects'; return plan('subject_ok'); }
    if (YES.test(s) || r.say === 'goon') { if (r.say === 'goon' && MORE[S.topic]) return deeper(S.topic); const q = /^ (ok|okay|right|all right|alright|i see|accha|achha|theek hai)\b/.test(s) ? ask('okay') : []; if (q.length) return plan(...q); return plan(pick('else')); }
    if (r.say === 'repeat') return S.main.length ? { ...plan(...(/\b(what|huh|pardon)\b/.test(s) || was('rep') ? [] : [mark('rep')]), ...S.main), open: null } : plan(pick('hi'));
    if (r.say === 'first') { if (!S.asked.length) return plan('f_none'); const later = /\b(last|previous|before|just now)\b/.test(s); S.main = ['f_' + (later ? S.asked.at(-1) : S.asked[0])]; return { play: [...S.main], open: null, skipFirst: later }; }
    note(r.say);
    if (S.topic === 'joke' && /\b(another|one more|more|next) ?(one)? $/.test(s)) return tell('joke');
    if (r.say === 'more') return S.topic ? deeper(S.topic) : tell('what');
    if (r.open) return go(r.open);
    if (r.section) { S.main = [r.say]; return { ...plan(r.say), section: r.section }; }
    if (r.say === 'tour') return tour();
    if (['down', 'up', 'next'].includes(r.say)) return { ...plan(...(r.say === 'down' ? [pick('down')] : [])), move: r.say };
    if (r.say === 'fine' && /\bi am (\w+ )?(good|fine|great|well|okay|ok)\b|^ (good|fine|great|very well)\b/.test(s)) return plan('fine_4');
    if (r.say === 'unknown' && s.trim().split(' ').length < 3 && S.lost < 2) r = { ...r, say: 'again' };                  // one or two words that make no sense: probably not heard well
    if (r.say === 'unknown' || r.say === 'again') { if (r.say === 'again' && ++S.lost % 3 === 0) return { ...plan('again_4', ...ask('okay')), openQuestion: true }; const id = pick(r.say); S.main = [id]; return { ...plan(id, ...(r.say === 'again' ? [] : ask('unknown'))), openQuestion: true }; }
    S.lost = 0; if (r.more && MORE[r.say] && S.told.includes(r.say)) return deeper(r.say);
    if (r.say === 'thanks') { S.main = [pick('thanks')]; return plan(...S.main, ...(was('any_1') || was('any_2') ? [] : [mark(pick('any'))])); }
    return tell(r.say);
  }
  return {
    // The first words of a talk.
    greet() { const id = pick(S.talks++ ? 'back' : 'hi'); S.main = [id]; return plan(id); },
    reset() { S.main = []; S.cut = null; S.last = ''; S.offer = S.implied = null; S.expect = ''; S.topic = ''; before = null; },
    remembered(ids) { S.main = [...ids]; S.offer = S.implied = null; S.expect = ''; S.lost = 0; },
    interrupted(at) { S.cut = at; },                   // where she was when the visitor spoke
    begins(id) { S.last = id; mark(id); S.offer = ASKS[id] || null; S.implied = IMPLIED[id] || null; S.expect = EXPECT[id] || ''; },   // she starts to say this line
    asks: (id) => !!ASKS[id],                          // is this line one of her own questions?
    reply(text) { before = structuredClone(S); return answer(text); },
    open: (page) => go(page),
    likely: () => ['what', 'how', 'nancy', 'price', 'me', 'real', 'fine', 'hello', 'help', 'unknown', 'again', 'else', 'hear', 'wait', 'wow', 'thanks'].map((t) => (S.queue[t] ||= lines(t).flatMap((x) => (Array.isArray(x) ? mix(x) : [x])))[0]).filter(Boolean),   // to be loaded before they are needed
    undo() { if (before) S = before; before = null; },    // the visitor had not finished: forget the answer to half a sentence
    get last() { return S.last; },
  };
}
