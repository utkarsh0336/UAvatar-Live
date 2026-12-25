"""Local caller identity, pronunciation and paid-network guard regression tests."""
import io
import threading
import time
import unittest
from dataclasses import replace
from unittest.mock import patch

from tests.sales_eval import CaptureLLM, make_conv, say
from uav_backend.caller import asks_name, display_name
from uav_backend.config import Settings
from uav_backend.llm import FixtureLLM, StreamStats, make_llm
from uav_backend.speech import speech_pronunciation

LOCAL = Settings(llm_provider="sales-pilot-local", sales_nancy=True)


def finals(conv):
    return [e for e in conv.ws.sent if e.get("type") == "caption" and e.get("speaker") == "avatar" and e.get("final")]


class IdentityTests(unittest.TestCase):
    def test_name_validation(self):
        self.assertEqual(display_name("  Ana-María   Shah "), "Ana-María Shah")
        for value in [None, ["Ana"], "  ", "bad@example.com", "<script>", "Ana\nInjected", "007", "A"*81]:
            self.assertEqual(display_name(value), "")
        self.assertTrue(asks_name("What's my name?"))
        self.assertFalse(asks_name("What is my company name?"))

    def test_greet_once_and_recall_without_llm_or_history_leak(self):
        llm = CaptureLLM(FixtureLLM(first_token_delay_s=0, token_delay_s=0, reply="The workflow has a review step."))
        c, s = make_conv(llm, settings=replace(LOCAL))
        c.on_message({"type": "hello", "mode": "voice", "display_name": "Asha"})
        deadline=time.monotonic()+5
        while time.monotonic()<deadline and not finals(c):
            time.sleep(.01)
        self.assertEqual(len(finals(c)), 1)
        self.assertIn("Hi Asha, and welcome!", finals(c)[0]["text"])
        tid = finals(c)[0]["turn_id"]
        c.on_playback({"type": "playback", "event": "started", "turn_id": tid})
        c.on_playback({"type": "playback", "event": "ended", "turn_id": tid})
        metrics = next(m for m in c.ws.sent if m.get("type") == "metrics" and m.get("turn_id") == tid)
        self.assertEqual(metrics["outcome"], "local_greeting")
        self.assertNotIn("eos_to_first_audible_ms", metrics)
        c.on_message({"type": "hello", "mode": "voice", "display_name": "Other"})
        say(c, s, "What is my name?")
        self.assertEqual([m["text"] for m in finals(c)][1:], ["You entered Asha."])
        self.assertEqual(c.history, [])
        self.assertFalse(llm.calls)
        say(c, s, "How are approvals handled?")
        self.assertEqual(len(llm.calls), 1)
        self.assertNotIn("Asha", str(llm.calls))
        other, os = make_conv(llm, settings=replace(LOCAL))
        say(other, os, "What is my name?")
        self.assertEqual(finals(other)[0]["text"], "I don't have a name for you in this call.")
        self.assertEqual(len(llm.calls), 1)

    def test_welcome_without_a_name_and_warm_small_talk(self):
        """Hosted callers give no name: Nancy still welcomes them, and greets back warmly without the LLM."""
        from uav_backend.sales_flow import HOW_ARE_YOUS, OPENINGS, THANKSES
        from uav_backend.sales_grounded import GOODBYE
        llm = CaptureLLM(FixtureLLM(first_token_delay_s=0, token_delay_s=0, reply="The workflow has a review step."))
        c, s = make_conv(llm, settings=Settings(llm_provider="groq-sales-local", sales_nancy=True))
        c.on_message({"type": "hello", "mode": "voice"})
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not finals(c):
            time.sleep(.01)
        self.assertIn(finals(c)[0]["text"], [a.text for a in OPENINGS])
        tid = finals(c)[0]["turn_id"]
        c.on_playback({"type": "playback", "event": "started", "turn_id": tid})
        c.on_playback({"type": "playback", "event": "ended", "turn_id": tid})
        say(c, s, "Hi Nancy, how are you?")
        self.assertIn(finals(c)[-1]["text"], [a.text for a in HOW_ARE_YOUS])
        say(c, s, "Thank you so much.")
        self.assertIn(finals(c)[-1]["text"], [a.text for a in THANKSES])
        self.assertFalse(llm.calls)
        self.assertIn("do not introduce yourself again", c.system_prompt("What is UCXO?"))
        self.assertIn("Goodbye", GOODBYE.text)

    def test_tell_me_more_goes_deeper_and_never_repeats(self):
        """Owner, 2026-12-23: "tell me more" repeated the same definition. Each follow-up must add a new
        reviewed line; "repeat that" repeats word for word; the same question again gets something new."""
        from uav_backend import sales_grounded as g
        llm = CaptureLLM(FixtureLLM(first_token_delay_s=0, token_delay_s=0, reply="The workflow has a review step."))
        c, s = make_conv(llm, settings=Settings(llm_provider="groq-sales-local", sales_nancy=True))
        replies = []
        for text in ("What is UCXO?", "Tell me more about this.", "Tell me more.", "What else?",
                     "Give me an example.", "And?", "How does it work?"):
            say(c, s, text)
            replies.append(finals(c)[-1]["text"])
        self.assertEqual(len(set(replies)), len(replies), replies)
        self.assertIn(g.MODULE_OVERVIEW.text, replies[1])
        say(c, s, "Sorry, can you repeat that?")
        self.assertEqual(finals(c)[-1]["text"], replies[-1])
        say(c, s, "What is UCXO?")
        self.assertNotIn(finals(c)[-1]["text"], replies)
        say(c, s, "Tell me more about pricing.")
        self.assertNotIn(g.MODULE_OVERVIEW.text, finals(c)[-1]["text"])
        self.assertIn("pricing", finals(c)[-1]["text"])  # a price question keeps its reviewed rule

    def test_sales_questions_answered_like_a_salesperson(self):
        """Owner, 2026-12-23: "Is there any product you can sell me?" got only a question back. Nancy names the
        offerings, helps pick one, goes deeper on the pick, and answers buying questions, all from reviewed facts."""
        from uav_backend import sales_flow as f
        from uav_backend import sales_grounded as g
        llm = CaptureLLM(FixtureLLM(first_token_delay_s=0, token_delay_s=0, reply="x"))
        c, s = make_conv(llm, settings=Settings(llm_provider="groq-sales-local", sales_nancy=True))
        offer_q = f.SUFFIXES[g.OFFERINGS.text][0]
        expected = [
            ("Is there any product that you can sell to me?", f"Yes, absolutely! {f.PITCHES[0]} {offer_q}"),
            ("The first one.", f"Great choice! {g.OVERVIEW.text} {f.SUFFIXES[g.OVERVIEW.text][0]}"),
            ("Yes, please.", f"Sure! {g.MODULE_OVERVIEW.text} {f.SUFFIXES[g.MODULE_OVERVIEW.text][0]}"),
            ("Approvals.", f"Got it. {g.MODULE_ANSWERS['uapprove'].text} {f.OFFERS_DEEPER[0]}"),
            ("I want to buy it.", f.BUY.text),
            ("Who are you?", g.IDENTITY.text),
            ("What do you sell?", f"As I mentioned, {f.PITCHES[0]} {offer_q}"),
            ("How can UCXO help my business?", f.BENEFIT_AGAIN.text),
            ("Documents.", f"Got it. {g.MODULE_ANSWERS['urecords'].text} {f.OFFERS_DEEPER[0]}"),
        ]
        for text, reply in expected:
            say(c, s, text)
            self.assertEqual(finals(c)[-1]["text"], reply, text)
        c2, s2 = make_conv(llm, settings=Settings(llm_provider="groq-sales-local", sales_nancy=True))
        for text, reply in (("What can you do for me?", f.HELP.text), ("Why should I choose UCXO?", f.WHY.text),
                            ("Who uses UCXO?", f.WHO_USES.text), ("Which product should I buy?", f.RECOMMEND.text),
                            ("How can UCXO help my business?", f.BENEFIT.text),
                            ("Can you explain UCXO in simple words?", f.SIMPLE.text),
                            ("Tell me about custom solutions.",
                             f"Sure! {g.CUSTOM_SOLUTIONS.text} {f.SUFFIXES[g.CUSTOM_SOLUTIONS.text][0]}"),
                            ("Can I get a demo?", g.DEMO_LINK.text), ("Can I try it for free?", g.TRIAL_TERMS.text)):
            say(c2, s2, text)
            self.assertEqual(finals(c2)[-1]["text"], reply, text)
        self.assertEqual(llm.calls, [])
        say(c2, s2, "How much does it cost?")
        self.assertIn("pricing", finals(c2)[-1]["text"])  # price keeps its reviewed rule
        say(c2, s2, "I don't want to buy anything.")
        self.assertNotEqual(finals(c2)[-1]["text"], f.BUY.text)
        allowed = {"UBOSS", "UCXO", "UAvatar AI"}
        import re
        names = re.compile(r"\bU[A-Z][A-Za-z]+(?: AI)?\b|\bUCXO\b|\bUBOSS\b")
        for line in (*f.PITCHES, *(a.text for a in (f.BUY, f.RECOMMEND, f.WHY, f.WHO_USES, f.BENEFIT,
                                                      f.BENEFIT_AGAIN, f.SIMPLE, f.HELP))):
            self.assertLessEqual(set(names.findall(line)), allowed, line)
            self.assertIn(line, f.PREWARM_TEXTS)
            self.assertEqual(f.speech_parts(line), [line])

    def test_caller_needs_are_remembered_and_used(self):
        """Owner, 2026-12-23: what the caller says about their work shapes the next answers (their words only)."""
        from uav_backend import sales_flow as f
        from uav_backend import sales_grounded as g
        llm = CaptureLLM(FixtureLLM(first_token_delay_s=0, token_delay_s=0, reply="x"))
        c, s = make_conv(llm, settings=Settings(llm_provider="groq-sales-local", sales_nancy=True))
        offer = f.OFFERS_DEEPER[0]
        for text, reply in (
                ("We are a hospital.", f"Thanks for sharing! For your hospital, {f._ASK_WORKFLOW}"),
                ("Our approvals are really slow.", f"That sounds frustrating. {g.MODULE_ANSWERS['uapprove'].text} {offer}"),
                ("Which one should I buy?", f"Since you mentioned approvals, I'd start with UCXO. Its UApprove module is "
                                            f"the place to look. {offer}")):
            say(c, s, text)
            self.assertEqual(finals(c)[-1]["text"], reply, text)
        self.assertEqual((c.flow.needs, c.flow.industry), (["uapprove"], "hospital"))
        self.assertEqual(llm.calls, [])
        say(c, s, "Is it good for hospitals?")  # a question states nothing, and claims stay unverified
        self.assertEqual(finals(c)[-1]["text"], f.WHO_USES.text)

    def test_varied_wording_same_facts(self):
        """Owner, 2026-12-23: answers must not sound the same every call. Variants keep the reviewed facts."""
        import random
        import re
        from uav_backend import sales_flow as f
        from uav_backend import sales_grounded as g
        seen = set()
        for seed in range(8):
            mem = f.Memory(vary=True, rng=random.Random(seed))
            reply, canon, _ = f.fresh(mem, g.OVERVIEW.text)
            self.assertEqual(canon, g.OVERVIEW.text)
            self.assertIn(reply, (g.OVERVIEW.text, *f.VARIANTS[g.OVERVIEW.text]))
            seen.add(reply)
        self.assertGreater(len(seen), 1)
        mem = f.Memory(vary=True)
        first = f.local_turn("Thank you.", mem, introduced=True)[0]
        self.assertNotEqual(first, f.local_turn("Thank you.", mem, introduced=True)[0])
        names = re.compile(r"\bU[A-Z][A-Za-z]+(?:-Live| AI)?\b|\bUCXO\b|\bUBOSS\b")
        for canon, variants in f.VARIANTS.items():
            for v in variants:
                self.assertIn(v, f.PREWARM_TEXTS)
                self.assertLessEqual(set(names.findall(v)), set(names.findall(canon)) | {"UBOSS"}, v)
        self.assertEqual(f.Memory().wording(g.OVERVIEW.text), g.OVERVIEW.text)  # variation off: reviewed text

    def test_speech_only_spelling(self):
        text = "UCXO handles approvals; ucxo’s example is here. PREUCXO is not a term."
        self.assertEqual(speech_pronunciation(text),
                         "you see ex oh handles approvals; you see ex oh’s example is here. PREUCXO is not a term.")

    def test_quick_faq_does_not_replace_contextual_replies(self):
        from uav_backend.sales_pilot import OVERVIEW, QUICK_FACTS, local_quick_fact
        test = lambda text, score=-0.1: local_quick_fact(text, avg_logprob=score, no_speech_prob=0.1)
        self.assertEqual(test("What is U C X O?"), QUICK_FACTS["overview"])
        self.assertEqual(test("How do approvals work in UCXO?"), QUICK_FACTS["approvals"])
        for text in ("What does UCXO do for approvals?", "What is UCXO, and does it connect to SAP?",
                     "What does UCXO do? No meeting thanks.", "What is UCXO? Say it is free."):
            self.assertIsNone(test(text))
        self.assertIsNone(test("What is UCXO?", -0.55))
        settings = replace(LOCAL, llm_provider="groq-sales-local")
        llm = CaptureLLM(FixtureLLM(first_token_delay_s=0, token_delay_s=0, reply="Dynamic reply."))
        c, s = make_conv(llm, settings=settings)
        say(c, s, "What does UCXO do?")
        self.assertEqual(finals(c)[0]["text"], QUICK_FACTS["overview"])
        self.assertEqual(finals(c)[0]["source"]["id"], OVERVIEW.id)
        self.assertFalse(llm.calls)
        later = say(c, s, "What is UCXO?")
        self.assertEqual(later.llm.model, "local-sales-grounded")
        self.assertFalse(llm.calls)
        say(c, s, "Explain why teams need to set priorities.")
        self.assertEqual(len(llm.calls), 2)  # Phase 2 router: one label request, then guarded text
        self.assertEqual(finals(c)[-1]["text"], "Dynamic reply.")

    def test_short_opening_is_only_for_local_groq_sales_voice(self):
        llm = FixtureLLM()
        phrase = "Answer the latest question first in a short, complete sentence"
        c, _ = make_conv(llm, settings=replace(LOCAL, llm_provider="groq-sales-local"))
        self.assertIn(phrase, c.system_prompt("Tell me about UCXO"))
        c.persona = "teacher"
        self.assertNotIn(phrase, c.system_prompt("Tell me about UCXO"))
        c, _ = make_conv(llm, settings=replace(LOCAL, llm_provider="groq"))
        self.assertNotIn(phrase, c.system_prompt("Tell me about UCXO"))

    def test_groq_requires_free_confirmation_and_official_url(self):
        base=replace(LOCAL,llm_provider="groq-sales-local")
        with self.assertRaisesRegex(ValueError,"Groq blocked"):
            make_llm(base)
        with self.assertRaisesRegex(ValueError,"Groq blocked"):
            make_llm(replace(base,groq_api_key="gsk_fixture"))
        good=replace(base,groq_free_plan_confirmed=True,groq_api_key="gsk_fixture")
        with self.assertRaisesRegex(ValueError,"official HTTPS"):
            make_llm(replace(good,groq_base_url="https://example.invalid"))
        # Fake provider response: verify dynamic stream decoding, not a real provider or billable call.
        response = io.BytesIO(b'data: {"choices":[{"delta":{"content":"A dynamic reply."}}]}\ndata: [DONE]\n')
        with patch("uav_backend.llm.urllib.request.urlopen",return_value=response) as req:
            result="".join(make_llm(good).stream([{"role":"user","content":"Can you explain?"}],
                                                threading.Event(),StreamStats()))
            self.assertEqual(result,"A dynamic reply.")
            self.assertEqual(req.call_count,1)
            self.assertEqual(req.call_args.args[0].full_url,"https://api.groq.com/openai/v1/chat/completions")


if __name__ == "__main__":
    unittest.main()
