# Sofia

## 2 January 2027, dopahar - Chaar bhasha: English, Hindi, Hebrew, Spanish

- Wahi switch, hissa `languages`. Band: sab pehle jaisa (`off.test.ts`). Chalu: baatcheet ki khidki mein bhasha ka chhota chunav, ya bolkar ("habla en español", "בעברית בבקשה", "Hindi mein boliye"). Ek saaf vaakya bhi bhasha badalta hai, "gracias" jaisa ek shabd nahi.
- **Browser ek waqt mein ek hi bhasha sunta hai.** English sunte hue wo Hebrew ya Spanish theek nahi likhta: isliye pehli baar chunav ka button ya ek saaf wish chahiye.
- **Kaise:** `ask.js` uske sawaal ko us saadi English mein badalta hai jo uska dimaag (`v3/brain.js`) jaanta hai, dimaag wahi faisla karta hai, `say.js` us line ko uski bhasha mein deta hai. To tathya har bhasha mein wahi hain. Jo line sirf English mein hai, uske pehle wo yeh kehti hai.
- **Spanish aur Hindi bolkar,** usi awaaz B mein (Supertonic 3, wahi insaan jaisi awaaz): 172 recording, `v4/v`, 9 MB. Honth ka samay likhawat ke niyam se (`backend/uav_backend/sofia_tongues.py`). Likhwa kar jaancha (24 vaakya, chhota kaan): Spanish 98% shabd, Hindi 61% shabd aur 87% akshar. Hindi mein galti kaan ki bhi ho sakti hai; kaisi lagti hai kisi ne nahi suna.
- **Hebrew sirf likhkar.** Is awaaz ko Hebrew nahi aati, aur doosri bhasha ki awaaz se nahi padhwate. Wo ek baar likhti hai ki abhi bolti nahi, munh band rehta hai, caption daayein se baayein.
- Website ke hisse naam se ("muéstrame los módulos", "תראי לי את השאלות הנפוצות", "faq dikhao").
- `language.js` server ki `language.py` se banta hai (`scripts/sofia/share_language.py`), haath se nahi likhte. Test laal hota hai jab dono alag hon.
- **"Haan" par ab chup nahi hoti:** pehle dheemi, poori chup tab jab awaaz 420 ms se lambi ho (`NOD`, `v4/near.js`) ya shabd aa jaayein jo "haan" nahi hain. Keemat: asli rokne par poori chup ab der se aati hai, neeche ki soochi. `NOD = 0` purana niyam hai.
- Caption chup hone ke baad dobara nahi likha jaata. Server shuru mein der kare to hisse agle sawaal par chalu ho jaate hain.
- **"I am so sad today":** wo nahi jaanti ki bachcha hai ya bada, aur andaaza nahi lagati. Sabko wahi shabd: kisi bharose ke insaan se baat kijiye.
- Hebrew, Spanish aur Hindi ke shabd AI ne likhe hain, kisi jaanne wale ne nahi padhe. Asli insaan aur asli recognition ke saath nahi dekha.

| 20 baar, asli Chrome, nakli awaaz aur nakli recognition | subah | ab | seema | |
| --- | ---: | ---: | ---: | --- |
| "haan", khansi, pankha par thodi der poori chup | 12 / 19 | 4 / 20 | 0 | behtar; baaki chaar 420 ms se lambi "mm-hmm" jaisi awaazein |
| "haan", khansi, pankha se galat rukna | 0 / 19 | 0 / 20 | 0 | theek |
| awaaz se dheemi, p95 | 71 ms | 62 ms | 60 | **nahi**, zara sa |
| awaaz se poori chup, beech / p95 | 125 / 224 ms | 424 / 757 ms | 250 | **nahi**: yeh "haan" wale sudhaar ki keemat hai |
| pehli awaaz se pehli badli tasveer, p95 | 196 ms | 135 ms | 200 | theek |
| chup hone ke baad caption | 2 / 20 | 0 / 20 | 0 | theek |

- "Turant chup" aur "haan par chup nahi" ek saath nahi ho sakte jab tak shabd na aayein: awaaz ke pehle 250 ms mein "haan" aur "ruko" ek jaise hain. Kaunsa zyada zaroori hai, yeh malik tay karein: `NOD` ek hi number hai.
- Uske do vaakyon ke beech aap bolein to ab wo agla vaakya shuru nahi karti, aur der se likha "haan" uske naye sawaal ka jawab nahi maana jaata.

## 2 January 2027 - Sofia sunti hai jab aap bol rahe hote hain, Hindi aur English

- Switch: `SOFIA_INTERACTION` (`listen`, `stop`, `pause`, `languages`, `manner` ya `all`). Khaali: sab pehle jaisa, test `off.test.ts` dikhata hai. Server ke bina: build mein `VITE_SOFIA_INTERACTION=all`. Live site nahi badli.
- Naya folder `assets/sofia/v4`: sirf badle hue scripts aur teen nayi recording. Baaki sab, recordings bhi, `v3` se hi padha jaata hai. `v3` mein kuch nahi badla, koi file nahi hili. Kaise aage badhein: `frontend/scripts/sofia/README.md`.
- **Sunna:** pehli awaaz par aankh, palak aur bhaunh turant. Browser ke andaaze waale shabd `clauses.js` padhta hai (Nancy aur Jarvis waala hi, copy barabar rakhi jaati hai), `listen.js` chehra hilata hai. Andaaza sirf chehre ke liye hai: na jawab, na memory, na log.
- **Rokna:** aapki awaaz par wo turant dheemi, phir chup, honth aur caption bhi. Apni goonj, pankha, khansi, "haan", "mm-hmm" par jawab nahi chhoot-ta. `near.js` alag audio thread mein sunta hai.
- **Rukna soch mein:** "I want to know about ...", "order mil gaya lekin ..." par wo intezaar karti hai. Poore sawaal par pehle jitna hi.
- **Bhasha:** browser ek waqt mein ek hi bhasha likhta hai. Shuru `en-IN` ya `en-US`; Hindi dikhe to agli baar `hi-IN`, do poore English vaakya ke baad wapas. Devanagari `tongue.js` mein Latin banti hai, wahi niyam jo `language.py` mein.
- **Apne baare mein bolne par** (`manner`): panna server se poochhta hai ki baat visitor ki apni hai ya nahi (`own`), server `manner.py` se jawab deta hai. Kuch nahi rakha jaata: pichhle aath turn panna har baar bhejta hai. Is switch ke saath zyada vaakya hamare server tak jaate hain.
- **Khatra:** Hindi aur Hinglish ke khatre waale vaakya bhi ab madad waali line turant chalate hain (panna aur server dono).
- **Teen module:** "show me the modules" wahan le jaata hai, "what modules are there?" par ek sach vaakya. Yeh akeli cheez hai jo switch band hone par bhi chalti hai.
- **Hindi awaaz nahi bani.** Awaaz B Hindi sirf Devanagari se bol sakti hai: dobara likhwane par 92% akshar aur 75% shabd sahi (10 vaakya, galti kaan ki bhi ho sakti hai). Kaisi lagti hai, koi insaan sune. Honth ka samay abhi sirf English jaanta hai.
- **Live site ke liye recordings baaki:** `sofia_manner.lines(("manner", "languages"))` ki soochi, `python -m uav_backend.sofia_live speak` se English. Tab tak server "yours" kehta hai aur panna apni line bolta hai.
- Maap aur kya baaki: neeche ke nateeje asli Chrome, processor se bani tasveer, file se mic, nakli speech recognition ke hain. Asli insaan aur asli recognition ke saath nahi dekha.

| 20 baar, v4 | beech | p95 | seema | |
| --- | ---: | ---: | ---: | --- |
| pehli awaaz se pehli badli tasveer | 103 ms | 196 ms | 200 | theek |
| samajh se sochti nazar ("... but delivery") | 208 ms | 333 ms | 800 | 20 mein 19 baar |
| awaaz se dheemi | 44 ms | 71 ms | 60 | **nahi** |
| awaaz se poori chup | 125 ms | 224 ms | 250 | theek |
| "haan", khansi, pankha se galat rukna | 0 / 19 | | 0 | theek, par 12 baar 0.4 se 0.8 s chup hokar aage boli |
| tasveer prati second (processor se) | 11.8 | | 25 | **nahi**, graphics card par naapa nahi |

- Switch ke bina, bhari hui machine par, 12 baar: poori chup beech mein 872 ms, p95 1325 ms.
- Goonj ke saath (speaker se mic tak) maap nahi hua: pehli koshish mein processor 100% tha, wo gina nahi.

## 31 December 2026 - Server par company ke jawab, sirf recording se

- Server par uski awaaz ka program nahi hai. `SOFIA_VOICE_DIR` khaali aur `SOFIA_SPOKEN_DIR` bhara ho to wo sirf recorded jawab bolti hai: poora jawab ya bilkul nahi. GPU, language model aur Ollama nahi lagte. Chalu karne ka tareeka: `deploy/hostinger/DEPLOY.md`.
- Panna aise server par jawab ka 0.7 second tak intezaar karta hai, "let me think" jaisi line baad mein. Laptop par jawab 0.16 se 0.33 second mein shuru hua, pehle 1.5 se 2.8.
- "Tell me more" par ek hi recording ho to wahi shabd dobara nahi, sirf nayi baat.

## 29 December 2026 - Release se pehle

- Files ab `assets/sofia/v3` mein hain (`git mv`). Browser `/assets/` ko ek saal rakhta hai, isliye kisi file ke badalne par release se pehle naya folder: v4. `index.html` har baar naya aata hai aur sab kuch ek hi folder se leta hai, to purana aur naya panna milte nahi. Release ke waqt khula purana panna naye folder ki file nahi leta: use phir se kholna hoga.
- Chehra: `deploy/hostinger/Dockerfile` khud `iris.mjs` chalata hai (curl ke bina, checksum ke saath). Download na ho to build ek saaf vaakya ke saath rukta hai. Docker yahan nahi hai: image khud nahi bani, wahi kadam saaf folder mein node 26 se chale.
- `MEDIA_DIR` set ho (image mein hai) to server chehre ko niji folder mein dhoondhta tha aur 404 deta tha. Ab `/local-media/sofia/` bani hui website se aata hai.
- Panna kabhi product ke daam ka sawaal server ko nahi bhejta tha: jab jawab se pehle chhoti shuruaat (`o_4`, `m_1`) aati thi. `live.js` mein theek kiya.
- Poori jaanch: `node scripts/verify-sofia-whole.mjs` (`frontend` mein, pehle `iris.mjs` aur build; `SOFIA_VOICE_DIR`, `PYTHON`, chalta Ollama 11634). Do banawati company, das sawaal, asli server, awaaz B aur asli model. Is PC par pehli awaaz 202 se 245 ms (sochne ki pankti ya taiyar jawab). Server ka jawab beech mein 2.4 s, 1.5 se 10.1 s. 10.1 s model ka pehla sawaal tha: asli server use pehle se garam nahi karta. Band (`OFF=1`) par wahi panktiyan jo company wale kaam se pehle.
- **Baaki:** server ki image mein Sofia ki live awaaz nahi chal sakti: `requirements.lock` mein sherpa-onnx, pocketsphinx aur callable-lipsync nahi, awaaz B ki files aur `cmudict.txt` bhi nahi, aur Ollama alag chahiye. 31 December se recordings se kaam chalta hai (upar).

## 29 December 2026 - Company ke sawaal, wahi dimaag

- `KNOWLEDGE` set ho to Sofia bhi manzoor kiye card se company ke sawaal ka jawab deti hai: `backend/uav_backend/sofia_company.py`, dimaag Nancy aur Jarvis wala `brain.py`. Kram: khatra aur mana kiye sawaal, phir saaf company ka sawaal, phir is website ke taiyar jawab, phir card ya tay jawab, ant mein uska chhota model. Model ko card nahi milta, uska har vaakya `Brain.guard` se bhi guzarta hai. `KNOWLEDGE` ke bina pehle jaisa.
- Pichhle product ka pata panne ki bheji history se har baar phir nikalta hai. Server par visitor ka kuch nahi rakha jaata.
- Profile `frontend/src/profiles/sofia.json` mein `"kind": "guide"` hai: call ki soochi mein nahi aati. Uske packs ka kram bhi wahin hai.
- Code aur phone number awaaz mein ek-ek akshar, caption jaisa likha hai. Honth bole gaye shabdon se chalte hain. Asli awaaz B aur honth ke samay ke saath do jawab banaye: 2.2 aur 1.5 second, sirf processor.
- Jaanch: `python -m unittest tests.test_sofia_company` (do banawati company), `frontend/src/sofia/company.test.ts`.
- Chrome mein banawati card ka asli awaaz wala jawab chalaya: code caption mein jaisa likha hai, aur agla sawaal history ke saath gaya. Server ka jawab wahan nakli tha, aur 3D chehre ke bina.
- Baaki: koi card abhi manzoor nahi. Panna, asli server aur asli chhota model ek saath: neeche.

## 29 December 2026 - Iris ka chehra, naam Sofia

- Aapke kehne par home page, profile, khulne ki tasveer aur dono baatcheet ki khidkiyon mein OpenIris ka saamne wala Iris v26 chehra lagaya. Awaaz B, naam Sofia aur jawab ka raasta wahi hai. Iris ki apni poshaak hai. Mike Blakemore, OpenIris aur CC BY 4.0 ka zikr credits mein hai.
- `frontend/vite.sofia.config.ts` pehli baar `frontend/scripts/sofia/iris.mjs` se 47,654,334 byte ki asli file leta hai aur OpenIris ki soochi ke SHA-256 se milaata hai. Agli baar file sahi mile to internet nahi chahiye. Visitor ko 19,681,221 byte ki dabi hui file apne hi pate se milti hai. Git mein model nahi hai. Saadhaaran build se pehle frontend mein `node scripts/sofia/iris.mjs` chalaayein. [Sthaniya tareeka](../frontend/scripts/sofia/README.md).
- Chhoti khidki mein shuru ka supersample 1.1 se 2 kiya. Dheeme yantra par dheere-dheere ghatega. Dono aakaar mein aankh aur honth ki rekha tez ki, daane kam kiye aur chhoti khidki mein gahra rang honthon se hataaya.
- Naya sthaniya demo `../review/Sofia-Iris-Demo.mp4` chhoti aur badi khidki ki do recording se bana hai. Sawaal nakli mic se aaye. Upar likhe sawaal baad mein jode. Aakhri badi recording mein dil waale sawaal par sochne ki pankti 749 ms mein aur sahi jawab 2437 ms mein shuru hua. Isse pehle teen sawaalon ke ek daur mein 7.319, 6.042 aur 6.604 second lage the. Yeh har sawaal ke liye chaar second ki pushti nahi hai. Build, 166 test aur verify-sofia-live pass hue.
- Purani chuni hui tasveer ki das second waali LongCat jaanch ko chehra badalne ke baad pehle tukde ke chhathe kadam par roka. Us film ke das second poore nahi bane. Neeche ki filmein pehle chehre ki hain. Unhe Iris ke nateeje na samjhein.

## 29 December 2026 - Hissa 3, film ki tulna

- Downloads mein `sofia_film` se shuru hone wali film nahi mili. Aapki chuni hui doosri tasveer aur awaaz B se das second banaye. FlashHead Pro ki har film 512 × 512 ke 250 frame ki hai. Ye taiyar namune hain. Home page par pehle wali live Sofia hi hai.
- Is computer par `../review/part3.html` mein dono taraf film chun sakte hain. Chalao, roko, ek frame aage ya peechhe aur aadhi raftaar ki jaanch ki. FlashHead Pro ki dono filmon mein honthon ke paas neele rang ki chamak halki ki. Dono ki aakhri MP4 ki awaaz ek jaisi hai. Badi aur chhoti khidki ki recording `../review/compare1180.webm` aur `../review/compare390.webm` mein hai. Pehli baar seedhi file ke saath awaaz khaali thi. Browser mein sirf isi computer ki file se panne ko dobara khola aur dono recording awaaz ke saath phir banayi. Dono suni, poori raftaar par chalaayi aur shuru aur ant ke frame dekhe.
- RTX 3050, 8 GB. Neeche film banane ka samay hai. Ismein shuru ki taiyari aur MP4 mein badalna nahi gina. Saadhe paanch minute ka samay sirf andaaza hai.

| Namuna | Taiyari | 10 s ki film | Har 1 s ke liye | 330 s ka andaaza |
| --- | ---: | ---: | ---: | ---: |
| FlashHead Pro, saamne | 17.31 s | 206.69 s | 20.67 s | 1.89 ghante |
| FlashHead Pro, paas se | 16.91 s | 204.29 s | 20.43 s | 1.87 ghante |

- LongCat 1.6 ke chhote W4A8 roop ka pehla namuna 384 × 384 par 75 frame ka bana. Teen second ke liye 504.83 s lage. Is raftaar par 168.28 s prati second aur 330 s ka andaaza 15.43 ghante hai. Badi film ka samay abhi nahi maapa. Haathon aur kandhon ki harkat dikhi. Chehra thoda badalta hai.
- Pro mein ek hi chehra, baal, kamra aur gardan bane rahe. Kuch jagah daant ek safed patti jaise dikhe. Chhote baal hilne par dhundhle hue. Aankhein aur kandhe poori tarah asli nahi lage. Paas wale mein twacha aur aankh zyada saaf hain. Dono mein rang ka bada badlaav nahi dikha. Asli insaan ki film ka lakshya abhi saabit nahi hua.
- Rang sudhaarne se pehle dono ke har frame par MediaPipe se maap. Saamne wale mein naak ka phailaav 2.42% daayein-baayein aur 3.25% upar-neeche tha. Kandhon ka daayein-baayein 2.69% aur 1.73%. Paas wale mein naak 3.18% aur 2.94%, kandhe 3.45% aur 2.12%. Aankh ka khula hissa beech ke maap ke aadhe se kam hua to palak gini. Das second mein chaar aur chhe baar. In chhote namuno se poore 60 second, 100 P/B/M awaazon ya das anjaan logon ki jaanch poori nahi hoti.
- 48 GB ke liye `frontend/scripts/sofia/flashtalk_48.py` taiyar hai. Alag se ijazat ke bina nahi chalegi. Ek hi card aur pehle se rakhe SoulX-FlashTalk-14B, uska code, chinese-wav2vec2-base, tasveer aur 16 kHz mono PCM16 WAV chahiye. Yeh machine nahi leti aur file nahi bhejti. Ise chalaya nahi.

### Apne computer par

- GitHub se sofia branch lene ke baad Windows par clone ki jad mein `py -3.12 frontend/scripts/sofia/local.py --setup` chalaayein. Agli baar --setup hata dein. Pehli baar zaroori muft files aati hain. Sthaniya panna http://127.0.0.1:5290/?session=preview par hai. Backend 8890 aur alag CPU Ollama 11634 par chalte hain. Film, awaaz ki recording aur bade model repository mein nahi hain. Live panna in filmon par nirbhar nahi hai.
- Film ki script frontend/scripts/sofia mein hai. portrait_film.py ke liye SoulX-FlashHead ka folder, tasveer, 16 kHz mono PCM16 WAV aur clone ke baahar naya folder dein. Ijazat ke baad hi --approved. Saamne ke liye --seed 42, paas ke liye --close --seed 73. Dono ke liye --grade aur --original ke saath asli WAV di. compare_films.py se apni MP4 aur timing.json ki tulna kar sakte hain.
- longcat_film.py ke liye ComfyUI 0.44.0 aur PedroMarinhoDev/ComfyUI-LongCat-Avatar ka 31fbd22 istemaal hua. ComfyUI aur node folder ke parent ko Python ke import raaste mein sirf isi process ke liye rakhein. Node folder ka naam --pack se dein. Model ki chhe safetensors file ek folder mein hon. Ek hi private output folder aur milte hue --seconds ke saath --stage voice, prompt aur film alag-alag chalaayein. Koi server nahi khulta.

### Panne ki dobara jaanch

- Taiyar jawab, nakli mic, 12 baar. Awaaz ka beech ka samay 1213 ms, seema 1070 se 1370 ms. Rukne ka beech ka samay 383 ms, seema 379 se 400 ms. Chhoti khidki mein 59.9 se 60.5 frame prati second. Awaaz se shabd pehchaanne ka samay ismein nahi hai. Naye sawaal ki alag jaanch neeche hissa 2 mein hai.
- Awaaz ka raasta badalne par honth aur sunne ki haalat ab us waqt ki deri ka hisaab rakhti hain. Nakli deri 15 se 240 ms aur vaapas badli. Pehle sunne ki haalat 207 ms jaldi aur 240 ms der se aayi thi. Aakhri daur mein 33 aur 26 ms baad aayi. Ek hi raasta rakhne par 29 aur 33 ms baad. Asli mic aur Bluetooth ki jaanch baaki hai.
- `../review/Sofia-Laptop.html` ko internet se alag rakh kar Chrome mein Start aur save ki jaanch ki. Desktop par RTX 3050 ki 100 tasveeron mein 90% ke liye 144 par 13.7 ms aur 256 par 17.1 ms. Usi daur mein processor par 98.6 aur 289.3 ms. Ye kit ka bina sikhaya namuna hai. Intel Iris Xe laptop ko alag maapna hai.
- Frontend build, 166 test, `verify-sofia-speed.mjs`, `verify-sofia-live.mjs` aur `verify-sofia-latency.mjs` pass hue.

## 28 December 2026 - Hissa 2, raftaar aur sahi jawab

- Panne par bolne ka ant jaldi pehchaana. Awaaz B ko taiyar panktiyon jaise hi paanch daur diye. Teen daur mein chhote shabd daba jaate the. Honth ka samay na mile to alag raftaar mein phir se bolkar usi awaaz ko maapte hain. Saari baat mein chehre ki harkat ka model ek hi baar khulta hai. Har naye jawab se pehle uski haalat saaf hoti hai. Sawaal sunte waqt pal bhar nazar neeche jaati hai. Kuch shabdon par bhaunh aur sir ka halka zor hai.
- Tab se pichhli aath baatein milti hain. Sawaal pichhli baat ka hai to model ko sandarbh milta hai. Naye vishay par purana jawaab nahi milaate. Is chunaav mein kabhi ishara chhoot sakta hai. Kaun si cheez, kahaan ya kitne jaise sawaalon par chhota jawab maangte hain. AI galat bol sakta hai.
- Seedha hisaab, dashamlav, pratishat, varg, poora vargmool aur samay, doori, vajan aur aayatan ki kuch ikaiyaan. Chaar ank tak ke do ank-samooh aur angrezi mein zero se ninety nine tak samajhta hai. Kai kadam ka hisaab iske baahar hai. School, mic, awaaz, chhoot aur doosre daavon ke liye page se jaanch. Vigyaan ke kuch baar-baar galat aaye vishayon ke liye likhe hue jawab.
- Beech mein 300 likhe sawaal dobara chalaaye. Pehle ke das sabse kamzor sawaalon mein dason ka sudhra hua jawab mila. Das saadhaaran hisaab sahi hue. Suraksha ke 20 sawaalon ke paanch roop mein 100/100 baar ummeed ke mutabik pankti chuni. Usi daur mein padhai ki bhasha, kaksha mein beech mein sawaal, pencil aur kuch aur galtiyan bhi mili. Un par aur sudhaar kiya. Iske baad 300 likhe sawaal phir chalaaye. 105 sawaal server ke raaste gaye. Pehle ke das kamzor jawab, hisaab aur suraksha ke nateeje phir se mile. Ab padhai mein sawaal karne aur bhasha ki sahi pankti mili. Do aam sawaal, brave ka vaakya aur machine learning ki vyakhya, chhoot gaye. Titli ka jawab adhoora tha. In teenon ke liye likhe hue jawab jode, usi server se awaaz aur honth ki chaal mangvaayi aur teeno sune. Is aakhri chhote sudhaar ke baad 300 phir nahi chalaaye. Sabhi 300 ka sahi pratishat nahi maapa.
- Ek pate par ek minute mein chhe naye sawaal ki seema barkaraar hai. Jaldi se kiye saatve sawaal mein 429 mila. Ab iska kaaran bhi captions mein aata hai. Taiyar sawaal phir bhi kar sakte hain.
- Sawaal ki raftaar ki jaanch Chrome mein. Nakli mic ka aakhri shabd rukne ke 300 ms baad browser ko pakke shabd diye. Awaaz chalne ka samay AudioContext aur pehle sunai dene waale sample se nikala. Pehli chhoti pankti ko jawab nahi gina. Paanch sawaal chhoti aur paanch badi khidki mein. Model pehle se chalu tha. Dono aakaar mein awaaz ke saath recording ki. Asli mic, Bluetooth aur Intel laptop ki jaanch baaki hai.
- Isi computer par `../review/answers.html` mein dono recording aur das sawaal hain. Pehle 6/10 chaar second mein. Tez awaaz ke daur mein ek baar 429 aaya. Aakhri daur mein dono khidkiyon ke beech 21 second ka viraam tha. Chhe naye sawaal prati minute ki seema ke andar hi phir se dono recording ki. Har sawaal ka naya jawab mila. Sochne ki pankti 0.738 se 0.779 second mein shuru hui. Jawab 2.702 se 4.085 second mein aaya. 9/10 chaar second ke andar. Bijli ki chamak ka jawab 4.085 second mein aaya. Parachute ka jawab sahi lekin bahut chhota tha. Yeh chune hue das aasaan sawaal hain. Har sawaal ki sahi dar ya samay ki guarantee nahi hai.
- Dono recording suni. Ant mein rukna, aage bolna aur alvida dekha. Doosre sawaal par "Hm" ki awaaz alag shabd jaisi thi. Recording ke baad us pankti ko "Give me a moment" se shuru kiya. Sawaal aur jawab wahi rahe.
- Saamanya raftaar par chhoti recording mein 1526 mein se 7 aur badi mein 1465 mein se ek tasveer chhooti. Shuru, ant aur rukne ke aaspaas 378 aur 385 tasveerein dekhin. Paanch daur mein chhote shabd pehle se saaf sunaai diye. Baal ka kinaara aur twacha ab bhi 3D jaise dikhte hain.
- Website ka build, panne ki 57/57 jaanch, 166/166 test, 14/14 Sofia server test, taiyar jawab ki pehchaan 406/406 aur 235 awaaz ke saath honth ki jaanch paas hui. Nakli mic par baatcheet ki 14 jaanch aur nayi pankti, beech mein tokna, baat phir se chalaana, deri se aaya purana jawab aur seema ke baad ki likhaavat bhi paas hui. Baarah taiyar sawaalon ka samay 1.064 se 1.300 second, tokne par 379 se 393 ms, chhoti tasveer 59.5 se 60.3 prati second.

## 28 December 2026 - Hissa 2, naye sawaal

[Chalaane ka tareeka](../frontend/scripts/sofia/README.md). Nayi Windows copy mein Python 3.12, Node.js, npm aur FFmpeg chahiye. Project ki jad mein pehli baar `py -3.12 frontend/scripts/sofia/local.py --setup` chalayein. Baad mein `--setup` hata dein. [Sofia](http://127.0.0.1:5290/?session=preview) par Talk to Sofia live dabayein. English mein sawaal likh ya bol sakte hain. Is alag preview mein Nancy ka server nahi chalta. Trainer ke liye rakhi local tasveeron ke pate par 404 aata hai. Asli website par kuch nahi badla.

### Kya chalta hai

- Pehle panne par taiyar jawab. Phir milte arth ke liye all-minilm:22m aur naye jawab ke liye qwen3.5:2b. Dono apne Ollama mein 11634 par, do CPU thread aur bina GPU ke. Awaaz B, honth, harkat aur shabd ek saath. Live jawab ki seema 45 shabd hai. Pehla vaakya chhota rakhne ki koshish hoti hai.
- Naye sawaal ka raasta `POST /api/sofia/ask`. Aam server par `SOFIA_LIVE=0` hai. Preview mein hi khulta hai. Ek baar mein ek naya jawab, aath second tak intezar, ek pate se chhe naye sawaal prati minute, har sawaal 300 akshar tak. Nancy ki call pehle. Taiyar jawabon ki koi ginti nahi hai.
- Tab mein aakhri aath sawaal aur jawab. Agle naye sawaal ke saath ye server ko milte hain. Talk band karne par yaad saaf hoti hai. App sawaal file ya log mein nahi likhta. Mic ki awaaz likhne ke liye browser ki seva online ho sakti hai. Bina uske likh kar baat karein.
- Baat chhoti khidki mein shuru hoti hai. Bolte waqt hi aakaar badal sakte hain. 1272 x 588 par badi tasveer ki unchai 588 pixel. Panna khulne par phir chhoti. Beech mein bolna, rukna, wahin se chalna, sawaal likhna, mic aur CC ke button hain.

### Jaanch aur seema

- Website ka build bana. 166/166 test aur alag se 11/11 Sofia server test paas hue. Inmein adhoore tukdon mein aaye dashamlav ko ek hi sankhya padhna bhi shaamil hai. Saat Sofia scripts paas hui. Panne par 57/57, taiyar baaton ki pehchaan 406/406 aur awaaz ki 235 jodiyaan jaanchi. Banaye hue nateejon se nayi awaaz ka chalna, beech mein rukna aur purana jawab hatna jaancha.
- Baarah taiyar sawaalon mein jawab 1.078 se 1.596 second mein shuru hua. Beech mein rukne mein 379 se 393 ms lage. Chhoti tasveer ki gati 59.7 se 60.6 prati second thi. Ye maap kandhon ke aakhri badlav ke baad ke hain.
- Aakhri harkat ki recording par MediaPipe se ek minute bolna aur ek minute sunna maapa. Bolte waqt naak ke upar 3.31% aade aur 2.19% seedhe. Kandhon ki aadi harkat 2.92% aur 2.26%. Sunte waqt sir 1.59% aur 1.29%. Dono minute mein 14 baar palkein jhapki. Sunte waqt honth ka sanket shoonya tha.
- Windows par nayi copy ke liye launcher ka madad panna aur port pehle se chalne ki jaanch ki. Isi computer par sabhi hisse alag se laga kar chalaaye. Khali copy mein poora download dobara nahi kiya.

- Pehle daur mein 300 alag likhe sawaal. UAvatar ke 100, aam 100 aur 20 mushkil sawaalon ke paanch roop. 126 mein server ka jawab chuna, baaki browser mein. Yeh shabdon ki jaanch thi. Har sawaal ki awaaz ka test nahi tha. Sahi jawab dene ka pratishat nahi nikala. Niyam aur model galti kar sakte hain. Panne ke daave, galat nirdesh aur bachchon ki suraksha ke liye likhe niyam poori guarantee nahi dete.
- Usi computer par `review/part2.html` mein sabse kamzor das jawab aur dono recording hain. Galat button, mic band hone ka samay, speech, refund, jagah, spelling aur kuch vigyaan ke sawaalon par sudhaar kiye. Poore 300 sudhaar ke baad phir nahi chalaaye.
- Awaaz B ke saath asli model par das naye sawaal. Pehle chaar second mein 2/10. Chhoti pankti aur awaaz ke teen daur ke saath unhi sawaalon mein 6/10, 2.26 se 5.07 second. Lakshya 9/10 hai. Yeh chalu model se pehle poore vaakya ki awaaz aur harkat taiyar hone tak ka samay hai. Browser aur mic ki der aur pichhli baatein isme nahi hain. Pichhli baatein lambi hon to der badhti hai. Model ko likhne aur awaaz banane mein samay lagta hai.
- Chhoti aur badi baat mein nakli mic, asli browser, naya jawab, do baar beech mein rokna, khaansi jaisa chhota shor, wait, go on, panna aur alvida. Asli mic aur Bluetooth baaki hain. Saamanya gati par chhoti mein 5407 mein se koi tasveer nahi chhooti. Badi mein 5291 mein se 3 chhooti. Shuru aur ant par 881 aur 839 tasveerein alag dekhin. Dono filmein aakhri raftaar aur harkat ke badlav se pehle ki hain. Badi mein rainbow ka jawab nahi bana. Sudhaar ke baad usi sawaal ki awaaz 1.71 second mein taiyar hui.
- Honth ki alag jaanch mein 100 naye vaakya, 10 shuruaat aur 10 ant ke mel. 1774 dhwaniyon mein 85 yaani 4.79% ka samay 80 ms se zyada alag ya nahi mila. P B M mein 358/360 band. 20 ke chitra dekhe. Samay ki sahi tulna ke liye kit wala Kokoro tha. Isse Supertonic ke har shabd ka samay saabit nahi hota.
- Film ka abhyas asli recording ke pehle 120 second, 3000 tasveer aur MediaPipe ke binduon se hua. CPU par chhota network dhwani ke hisaab se honth ki 64 x 32 tasveer banata hai. Yeh abhyas ka apna tareeka hai. FeatherTalk ka poora model nahi chalaaya. [Abhyas dekhein](http://127.0.0.1:5290/?session=preview&sofiaFilm=rehearsal). Badi tasveer mein honth dhundhle hain. Saadharan panne par 3D Sofia hai. Filmein, awaaz ke model aur abhyas ka network Git mein nahi hain.
- Kit ka speedtest Chrome mein CPU par. 144 par beech ka samay 116.6 ms, 90% tak 122.0 ms. 256 par 341.2 aur 361.7 ms. Lakshya 40 ms. WebGPU nahi chalaaya. Laptop ki report aur GPU ki ijazat baaki hain.

## 28 December 2026 - Hissa 2.1, chuni hui awaaz ke saath jaanch

Is copy mein main ke a92334b tak ke badlav hain. Website ka build bana. 156/156 test aur Sofia ki chhe jaanch scripts paas hui. Nateeje isi computer par ../cache/verify-sofia*-28.log mein hain.

- 230 English linein awaaz B mein hain. Sabhi ki awaaz, honth aur harkat ki files jaanchi. Ausat 169.62 shabd prati minute, sur ka phailaav 3.67 semitone aur sabse lamba beech ka viraam 0.49 second tha. Chhoti linein kabhi tez hain.
- Panne ki 53/53 jaanch paas hui. Shuru ki 104 tasveeron mein roshni 103 se 104 rahi. Pehle se chune 406/406 vaakya sahi pehchaane gaye. Bina server ke tasveer 2 aur chhe awaazon ki jaanch bhi paas hui.
- Chhoti khidki mein 12 baar jawaab 1.075 se 1.600 second mein shuru hua. Beech mein rokne par 0.380 se 0.392 second lage. Raftaar 59.3 se 60.5 tasveer prati second rahi. Ye browser mein nakli aane wali awaaz se maape hain. Asli mic aur Bluetooth ki der ismein shaamil nahi hai.
- Isi computer par ../review/Bsmall.webm aur ../review/Blarge.webm mein paanch jawaab hain. Ye aakhri baar shuruaat sudhaarne se pehle ki filmein hain. Kandhon ka ek minute ka maap is awaaz ke saath phir nahi liya. Purane maap mein ek kandha 3.23% tha, lakshya 2 se 3% hai.
- Agla kaam 2.2 hai. Abhi Sofia sirf taiyar jawaab bolti hai. Baat karte waqt 3D chehra dikhta hai.

## 26 December 2026 · Awaaz B aur tasveer 2

Aapke chunav ke baad Supertonic 3 ki doosri awaaz aur doosri tasveer lagayi hain. Tasveer AI se banayi hai. Profile aur gol chhoti tasveer mein wahi dikhti hai. Baat karte waqt OpenIris ka 3D chehra chalta hai. Uske pehle ki sthir tasveer usi chehre se bani hai, taaki shuru hote waqt chehra na badle.

### Apni copy par

- Seedhe [preview.html](../frontend/scripts/sofia/preview.html) ko file ki tarah kholein. Bina internet ya server ke chhe jawaab suniye. Yeh sthir tasveer hai.
- Chalti Sofia ke liye `frontend` mein pehli baar `npm ci` chalayein. Phir `npx vite --config vite.sofia.config.ts --host 127.0.0.1` chalayein aur [home page](http://127.0.0.1:5290/?session=preview) kholein. “Talk to Sofia live” dabayein. Aap likh bhi sakte hain. Bolne par kuch browser awaaz pehchanne ke liye apni online seva istemal karte hain.
- Taiyar jawabon ke liye alag se model ya server ki zaroorat nahi hai. [Awaaz aur samay phir se banane ka tareeka](../frontend/scripts/sofia/README.md) sirf badlav ke liye hai. Niji recordings, model aur jaanch ki filmein GitHub par nahi hain.
- Purane 215 jawabon ke saath 15 nayi linein rakhi hain. Naye sawaalon mein “What works today?”, “What is UAvatar all about?” aur “What can I find on this page?” bhi hain. Chhe sochne wali linein aur naye jawab banane ki ek line aage ke liye hain. Abhi ve apne aap nahi bajti.
- Agla kaam doosre hisse mein khule sawaalon ka hai. Abhi jawab likhe hue hain. Tasveer se film banana teesre hisse mein hai. Asli mic, speaker, Bluetooth aur laptop par jaanch baaki hai.

Neeche ke purane maap aur filmon mein pehli awaaz hai. `../cache`, `../review`, `../models`, kit aur kaam ki suchi mool computer ki local files hain.

## 26 December 2026 · Chunav se pehle

Aakhri baar poori jaanch mein 53/53 pass hue. Roshni 103–104 aur sabse bada badlav 6.0 tha. Pichhli baar wali safed tasveer is baar nahi aayi. Dono tulna ki film saamanya gati par Chrome mein chali. Badi mein 1,009 aur chhoti mein 1,010 tasveerein chali, koi nahi chhooti. Dono ki awaaz aur 36-36 chitra alag dekhe. Shuru aur ant ke aas-paas 211 chitra alag dekhe. Panna 390 pixel par bhi poora dikha. Nateeje ../cache/site10.log aur ../cache/play9.log mein hain.

### Aakhri badlav

Palak band aur khulte waqt har badlav par aankh ke binduon ko gehraai se phir lagaya. Dono aakaar phir record kiye. Aath-aath baar palkein jhapakne ki saat-saat tasveerein dekhi. Band palak par pehle jaise bade dhabbe nahi dikhe. Aadhi khuli palak par halki rekha ab bhi dikhti hai. Chitra `../cache/newlarge-eyes.jpg` aur `../cache/newsmall-eyes.jpg` mein hain. Is badlav ke baad ke paanch jawaab tulna mein hain. Neeche ki lambi recordings sudhaar se pehle ki hain.

Aakhri 12 taiyar jawabon ka samay 1.031–1.458 second, rukne ka 0.378–0.399 second, chhoti khidki 52.9–61.0 tasveer prati second. `../cache/speed9.log` dekhein. Build, 215 recording, baatcheet ki 14 jaanch aur sawaal samajhne ki jaanch pass hain. Panna khulte waqt ek baar roshni 103 se 251 tak badli. Us daur mein 52/53 pass hue. Uski wajah pakki nahi hai.

Agla kadam awaaz A se D aur tasveer 1 se 4 mein se ek-ek chunna hai. Panna `../review/index.html` hai. Dono aakaar mein paanch jawab pehle aur baad mein saath dikhte hain. Ek hi purani awaaz sunai deti hai. B aur tasveer 2 meri pasand hain. B ka badla hua namuna hi awaaz ke teenon lakshya poore karta hai. Tasveeron ko 16:9 mein neeche se tika kar 111% par dikhaya hai, taaki aankhein upar se kareeb ek tihaai par rahein. Mool tasveerein bhi hain.

### Harkat aur nazar

MediaPipe CPU, `../review/long6.webm`, 832 × 468 par. Bolna aur sunna 60–60 second. Maap chehre ki chaudai ke pratishat mein hai. Poora hisaab `../cache/long6.csv` mein hai.

| Kya naapa | Bolna | Sunna |
|---|---|---|
| Naak ka oopar ka hissa, daayen-baayen | 3.09 | 1.36 |
| Upar-neeche | 2.73 | 1.32 |
| Kandhe 11, 12 daayen-baayen | 3.23, 2.32 | 0.93, 1.60 |
| Kandhe 11, 12 upar-neeche | 1.44, 1.34 | 1.70, 1.33 |
| Kapde ke dono kinaare, daayen-baayen | 1.79, 2.28 | 1.77, 0.75 |
| Palak jhapakna, har minute | 13 | 14 |

Kandhe ke pehle bindu ka maap 4.24 se 3.23 hua. Lakshya 2–3 hai. Ek hi tasveer ko moda ja raha hai. Dono kandhe alag se nahi hilte. Ek taraf ki harkat aur kam karne par doosri taraf aur sir ki harkat bhi kam ho rahi thi. Kapde ke kinaare aur kandhe ke anuman ko alag rakha hai.

Palak ke liye khuli aankh ki aadhi doori se kam hone par ek baar gina. Har baar ka chitra `../cache/long6-eyes.jpg` mein hai. 2.8 pixel se kam khulne ki sakht seema par 12 aur 11 mile. Chup rehne par honth kholne ka sabse bada sanket 0 tha. Is recording mein kuch palkon par kaale nishaan dikhe. Uske baad badalti palak par binduon ka purana kram istemal karna band kiya. Harkat ki ghadi nahi badli.

Poster se chehra aane par kabhi 12.3 ka jhatka tha. Shuru mein saans aur aaram ki harkat ko tasveer hatne tak roka. Bolne par yeh rok turant hat jaati hai. Phir teen baar maap 2.3, 2.0 aur 1.1 mila. Had 9 hai.

- Pehle Chrome ki 12 baaton mein taiyar jawab 1.031–1.469 second mein aaya. Beech mein bolne par 0.379–0.408 second mein ruka. Chhoti khidki 33.7–49.9 tasveer prati second. Isse pehle ek daur mein 29.3 tak giri thi. Ab chhoti khidki mein kam bindu dobara chhaantne padte hain. Ek aur daur mein computer poora vyast tha aur ek jawab 5 second mein nahi mila. Uske baad ke daur ka hisaab `../cache/verify-sofia-speed-6.log` mein hai.
- Ye samay awaaz ke aakhri shabd se hai. Computer ne 700 ms baad shabd pakke kiye. Pehli sunai dene wali dhwani aur awaaz rukne ka samay browser ki ghadi aur uske bataye deri ke samay se nikala hai. Asli mic, speaker ya Bluetooth par jaanch nahi hui.
- Teen minute ki baat `../review/visit.webm` mein sawaal computer ne bheje. Awaaz sirf Sofia ki hai. Chhoti aur badi khidki, khaansi jaisa 230 ms ka shor, do baar rukna aur phir bolna, doosra panna aur wapas. “Wait a second” ke dono maukon par 336 ms ke andar honth band karne ka sanket mila. “Go on” par baat ka adhura hissa dohraya. Mars ke mausam ka sahi jawab nahi mila. Khule sawaal doosre hisse mein hain.
- Kitaab ke sawaal ke baad “goodbye” ko pehle pasand ka jawab samajh liya tha. Ab baat khatm karne ko pehle pehchanti hai. Wahi sawaal aur “goodbye” dobara record kiya. `../review/byesmall.webm` mein “Thanks for the talk. Take care.” ke baad call band hui. Shuru mein abhivaadan ka pehla shabd kat gaya hai. Iski alag jaanch `verify-sofia-brain.mjs` mein bhi hai.
- Jaanch ke dauraan shuru ya band hoti awaaz ke aas-paas ke chitra alag se dekhe. Paanch jawabon ki dono filmon ki awaaz suni. Teen minute ki baat ki awaaz khaali samay hata kar suni. Har pal ki lagataar tasveer aur asli speaker ki awaaz ek saath jaanchna baaki hai.

## 26 December 2026 · Hissa 1

Kaam sirf local `sofia` branch par hai. Shuruat `origin/main` ke `0b673f0` se hui. Koi push ya deployment nahi hua. Poora plan aur niyam clone ke bagal mein `sofia_kit` mein hain. Kaam ki suchi `../TASKS.md` hai.

### Kya badla

- Kit ka kamra aur navy top, purane kapde hatane wala viewer, nayi shuruati tasveer. Sir aur kandhe ek saath ghoomte hain. Chhoti khidki mein har baar saare bindu dobara nahi chhaantne padte.
- 215 MP3 ke saath 215 JSON files hain. Inmein har dhwani, shabd aur harkat ka samay hai. Chup rehne ki 60 second ki harkat alag hai. Aankhon ka samay vaakya badalne par dobara shuru nahi hota.
- Bolna, honth aur harkat ek hi awaaz ki ghadi par hain. Shor ki wajah se rukne par poora pichhla shabd nahi dohraya jata. Safalta se baat kaatne par honth band hote hain. Agar samay ki file na mile to purane aksharon ka samay istemal hota hai.
- Awaaz abhi Kokoro hai. Naye khule jawab aur sabhi lines ko phir se bolna doosre hisse ke liye hain. Nayi tasveerein film ke liye chunav hain. Live chehra abhi OpenIris ka hi hai.

### Jaanch

- `frontend` mein `npx vite --config vite.sofia.config.ts` se website 5290 par chalti hai. Jaanch ke liye `BASE_URL=http://127.0.0.1:5290/?session=preview` tha. Trainer ki tasveer ki maang ko sirf jaanch mein ek chhoti PNG mili. Trainer ki seva nahi chalai.
- Har recording ke liye `python scripts/sofia/tracks.py`. Sirf badli lines ke liye aage unke naam dein. `node scripts/verify-sofia-tracks.mjs` shabd, beech se chalna aur harkat badalna jaanchta hai. `node scripts/sofia/room.mjs` live chehre se poster leta hai.
- 100 naye vaakya, Kokoro ke andar se nikale gaye samay, har ikai 25 ms, awaaz 55 ms pehle. 2,125 dhwaniyon mein 79 ki shuruat 80 ms se zyada alag thi ya milaan nahi hua. Ismein 21 bina milaan ke hain. Har 20 ms par viewer ke honth padhe. P aur B ke liye shuru se 20 ms pehle, M ke liye beech mein, 40 ms dono taraf ke andar press kam se kam 0.80 tha 220/223 baar. Is maap ko asli camera par dekhe honthon se alag samjhein. Pehle 20 vaakyon ki har dhwani ki tasveer `../review/lips0.jpg` se `lips3.jpg` mein hai. L aur TH ke liye jeebh alag nahi hilti.
- Teen ek jaise vaakya, do CPU thread. Awaaz banane ka samay model khulne ke baad ka hai. Supertonic 3 ki raftaar 0.93 thi. Bole gaye shabdon ki ginti khaali jagah par ki hai. Sur ka maap awaaz wale hisson mein pitch ka standard deviation hai. A aur B ke liye pehle aur baad ki chup hata kar beech mein 0.60 second rakha. Sur badle bina raftaar theek ki.

| Awaaz | Mool shabd/min | Bolne se kitni tez bani | Sunane wala namuna shabd/min | Sur, semitone | Sabse lamba viraam |
|---|---:|---:|---:|---:|---:|
| A · Supertonic 0 | 173 | 7.15x | 181 | 2.83 | 0.82 s |
| B · Supertonic 2 | 168 | 7.42x | 181 | 3.51 | 0.75 s |
| C · Pocket TTS | 255 | 2.51x | 255 | 2.07 | 0.47 s |
| D · Kokoro | 233 | 2.29x | 233 | 3.08 | 0.43 s |

Pocket TTS mein apni banayi hui Kokoro ki what_1 line di thi. Shuru ke kuch shabd saaf nahi hain. Supertonic ki asli files aur ijazat ki prati clone ke bahar `../models` aur `../licenses/super.txt` mein hain. Open RAIL-M ke istemal par rok padhi. AI ki pehchaan saaf rakhna zaruri hai. Kisi ki nakal aur doctor ki salah dene jaise istemal mana hain. Pocket TTS ke weights CC BY 4.0 hain. Awaaz chunne par uska shrey website par jodna hai.
