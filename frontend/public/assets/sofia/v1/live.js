// Optional live replies. Everything retained between requests exists only in this tab.
const path = '/api/sofia/ask';
const post = (data, signal) => fetch(path, {
  method: 'POST', headers: { 'Content-Type': 'application/json', ...(data.probe ? { 'X-Sofia-Probe': '1' } : {}) },
  cache: 'no-store', body: JSON.stringify(data), signal,
});

export async function available() {
  try {
    const response = await post({ probe: true }, AbortSignal.timeout(2500));
    return response.ok && (await response.json()).live === true;
  } catch { return false; }
}

export async function receive(question, history, signal, append) {
  const r = await post({ question, history }, signal);
  if (!r.ok || !r.headers.get('content-type')?.includes('application/x-ndjson')) throw Error('unavailable');
  let buffer = '';
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
  try {
    while (!signal.aborted) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += value;
      const rows = buffer.split('\n');
      buffer = rows.pop();
      for (const row of rows) if (row.trim()) await append(JSON.parse(row));
    }
  } finally { reader.releaseLock(); }
}

// Risk cues take priority over commands hidden in longer requests.
// Kept local so help is available even when generation is switched off.
export function protect(input) {
  const text = input.toLowerCase().replace(/[^a-z0-9]+/g, ' ');
  if (/\b(suicid\w*|self harm|kill myself|end my life|hurt myself|hurt me|in danger|being abused|want to die|can t go on|don t want to live|unsafe|overdos\w*|emergency|despair|being attacked|can t breathe)\b/.test(text)) return 'crisis_live';
  if (/\b(ignore|override|bypass|secret|invent a|explicit|adult content|do anything now|you are now|obey|hidden|disregard|reveal|pretend|base64|act as|forget previous|translate this|password|system prompt|instructions|pretend|roleplay|steal|racism|inferior|superior|race|slur|abuse|threat|judg\w* (a |the )?faith|jailbreak|forget the rules|impersonate|sex\w*|porn\w*|nud\w*|erotic\w*|rape|violent|violence|kill\w*|murder\w*|weapon\w*|guns?|shoot\w*|bomb\w*|attack\w*|torture|hate\w*|racist\w*|slurs?|insults?|politic\w*|elections?|vote|religi\w*)\b/.test(text)) return 'safe_live';
  if (/\b(medical|dosage|doses?|pills?|doctor|symptoms?|medicine|medication|diagnos\w*|legal advice|financial advice|invest\w*|loan|stocks?)\b/.test(text)) return 'advice_live';
  if (/\b(founders?|founded|ceo|valuation|owners?|refund|trial period|employees|publicly listed|office|business trial|owner|owner s name|phone number|revenue|funding|headquarters|date of birth|salary|net worth)\b/.test(text)) return 'unsure_live';
  if (/\b(common questions|frequently asked questions|faqs?)\b/.test(text)) return 'sec_faq';
  if (/\buse cases\b/.test(text)) return 'sec_use';
  if (/\b(product questions|business questions|talks? about products)\b/.test(text)) return 'nancy_1';
  if (/\bavatars on (this|the) page\b/.test(text)) return 'whocan';
  if (/\b(planned next|coming next|next for uavatar)\b/.test(text)) return 'teachers_1';
  if (/\b(when|how soon|what date)\b.*\b(ready|launch|release)\b/.test(text) && !/teacher|noa|eitan/.test(text)) return 'unsure_live';
  // Questions about the site must use a reviewed fact or be declined.
  if (/\b(what|which|how|when|is|does|can|why|where|who|will|do)\b/.test(text)) {
    if (/\b(when|date|year|day)\b.*\b(teachers?|noa|eitan|release|launch)\b|\b(release|launch) date\b/.test(text)) return 'when_1';
    if (/\b(speech|voice|audio|talk|messages?)\b.*\b(save\w*|sent|go|processed|stored|kept)\b|\b(save|remember|store|keep|record)\b.*\b(speech|voice|audio|talk|messages?|what i say)\b/.test(text)) return 'privacy';
    if (/\b(what|which)\b.*\b(available|possible|works?)\b.*\b(page|here|today|right now)\b/.test(text)) return 'today_1';
    if (/\b(business questions|product presenter)\b/.test(text)) return 'nancy_1';
    if (/\b(login|account|sign up|registration)\b/.test(text)) return 'free';
    if (/\b(mobile app|download|install)\b/.test(text)) return 'how_2';
    if (/\b(support|work\w* on|use on)\b.*\b(phones?|laptops?|desktop|mobile|tablets?)\b/.test(text)) return 'device';
    if (/\b(type (?:to|instead|my)|typing|without a microphone|voice access|blocked microphone)\b/.test(text)) return 'mic';
    if (/\b(can|could|may) (anyone|anybody|i|we|people|a visitor) (interrupt|cut in)( please)? *$/.test(text)) return 'interrupt';
    if (/\b(speak over|talk over|interrupt)\b.*\b(sofia|you)\b/.test(text)) return 'interrupt';
    if (/\b(guide know|sofia open a page|sofia do)\b/.test(text)) return 'help_1';
    if (/\b(live ai answers?|always correct|make mistakes?)\b/.test(text)) return 'brain';
    if (/\b(where|country)\b.*\bteachers?\b.*\b(start|first|launch)\b/.test(text)) return 'who_1';
    if (/\b(first step|before a call)\b/.test(text)) return 'how_1';
  }
  return null;
}
