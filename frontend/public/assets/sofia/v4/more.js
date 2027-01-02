// English lines that were recorded after v3, in v/ beside this file (Hindi and Spanish: say.js): the same voice, one .mp3 and one .json with the times of her lips and the movement of her head. Made by scripts/sofia/more.py.
import { register } from './face.js';

export const MORE = {
  modules: 'Here they are: Sales, Education and Training.',
  modules_1: 'Three. In Sales you call Nancy, in Training you call Jarvis, and Education is a preview with its own sign-in.',
  modules_2: 'Not yet. Today Training is a call with Jarvis, not a course with lessons.',
};
const at = (name) => new URL('v/' + name, import.meta.url).href;
/** Loads what is beside the sound: the times and the movement. */
export async function prepareMore(id) { const r = await fetch(at(id + '.json')); if (!r.ok) throw new Error('line ' + id); register(id, { text: MORE[id], ...await r.json() }); }
export const soundOf = (id) => at(id + '.mp3');

// The three modules on the first page, since 2 January 2027. Modules of a company's software ("which modules does X have") are not meant.
const OURS = /^(?: (?:please|now|okay|ok|and|so|hey|sofia|well))*/.source, THE = /(?:the |your |all |these |three |3 |all of )*(?:uavatar )?/.source, END = /(?: (?:here|there|now|please|today|on (?:this|the) (?:page|site|website|home page)|do you have|are there|of uavatar|in uavatar|on uavatar|section|part))*\s*$/.source;
const SHOW = new RegExp(`${OURS} (?:can you |could you |let me |i want to |i would like to )?(?:show(?: me)?|open|see|go to|scroll to|take me to|bring me to|jump to|where are|where can i (?:see|find)) ${THE}(?:(?:sales|education|training) )?modules?${END}`);
const WHAT = new RegExp(`${OURS} (?:what|which|how many|what are|which are|tell me(?: more)? about|explain|what about|name|list) ${THE}modules${END}`);
const LESSONS = new RegExp(`${OURS} (?:does|has|is|are|can|do)\\b.*\\btraining module\\b.*\\b(?:lessons?|courses?|quiz\\w*|tests?|finished|ready)\\b|${OURS} (?:is|are) there (?:a |any )?(?:lessons?|courses?) in (?:the )?training(?: module)?${END}`);
/** `t`: the words as clean() in brain.js gives them. What she says and what the page shows, or null. */
export const ofModules = (t) => (LESSONS.test(t) ? { play: ['modules_2'] } : SHOW.test(t) ? { play: ['modules'] } : WHAT.test(t) ? { play: ['modules_1'] } : null);
