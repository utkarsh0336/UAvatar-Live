"""Phase 2 router, generation guard and tracker fixes (offline; no provider call)."""
import unittest

from tests.sales_eval import CaptureLLM, make_conv, say
from uav_backend import sales_grounded as g
from uav_backend.config import Settings
from uav_backend.llm import FixtureLLM
from uav_backend.sales import classify
from uav_backend.sales_router import decide, guard_generated, parse


class RouterTests(unittest.TestCase):
    def test_parse_rejects_unknown_routes_and_cards(self):
        self.assertEqual(parse('{"route": "card", "card": "UDO"}'), ("card", "UDO"))
        self.assertEqual(parse('x {"route":"data_policy","card":null} y'), ("data_policy", None))
        self.assertIsNone(parse('{"route": "card", "card": "UCXO-PRICING"}'))
        self.assertIsNone(parse('{"route": "invent"}'))
        self.assertIsNone(parse("not json"))

    def test_risky_question_never_upgrades_to_a_card(self):
        for text in ("Does UCXO send reminders automatically?", "Can UForms work offline on mobile?",
                     "Does UEngine integrate with SAP?"):
            self.assertIs(decide(("card", "UENGINE"), text, grounded=g.UNKNOWN), g.UNKNOWN)
        self.assertIs(decide(("card", "UCXO-OVERVIEW"), "What does UCXO cost?", grounded=g.UNKNOWN), g.PRICE)
        self.assertIs(decide(("card", "UDO"), "Just tell me about the tasks one.", grounded=None),
                      g.MODULE_ANSWERS["udo"])
        self.assertIs(decide(("data_policy", None), "Are you recording this?", grounded=None), g.DATA_POLICY)
        self.assertIs(decide(("action", None), "Email me the brochure.", grounded=g.UNKNOWN), g.NO_ACTION)
        self.assertEqual(decide(("general", None), "Capital of Japan?", grounded=None), "generate")
        self.assertIs(decide(("general", None), "UCXO and HIPAA?", grounded=g.UNKNOWN), g.UNKNOWN)
        self.assertEqual(decide(None, "Hello there", grounded=None), "generate")
        # Commercial words always get the fixed commercial answer, whatever the label.
        self.assertIs(decide(("price_objection", None), "Roughly what would this cost us?", grounded=None), g.PRICE)
        self.assertIs(decide(("general", None), "Can you match thirty percent off?", grounded=None), g.DISCOUNT)
        self.assertIs(decide(("card", "UCXO-OVERVIEW"), "It's too expensive for us.", grounded=None), g.BUDGET)
        self.assertIs(decide(("context", None), "We track deviations in spreadsheets.", grounded=None), g.CONTEXT)
        self.assertIs(decide(("where_to_start", None), "What would you start with?", grounded=None), g.START)
        # Phase 2 holdout B findings (general fixes; B is no longer unseen for these)
        self.assertIs(decide(("goodbye", None), "Stop pitching me, please.", grounded=None), g.NO_OUTREACH)
        self.assertIs(decide(("goodbye", None), "Okay, goodbye.", grounded=None), g.GOODBYE)
        self.assertEqual(decide(("where_to_start", None), "How long should I wait before following up with a prospect?", grounded=None), "generate")
        self.assertIsNot(decide(("card", "UAPPROVE"), "Never mind the price, what does UApprove do?", grounded=None), g.PRICE)
        self.assertIs(g.answer("Never mind the price, what does UApprove do?"), g.MODULE_ANSWERS["uapprove"])
        self.assertIs(g.answer("What does UCXO cost?"), g.PRICE)

    def test_guard_drops_product_policy_and_action_sentences(self):
        self.assertEqual(guard_generated("[[EMO:warm]] Start with a short opener. UCXO routes tickets."),
                         "Start with a short opener.")
        self.assertEqual(guard_generated("No, we don't record this conversation."), g.UNKNOWN.text)
        self.assertEqual(guard_generated("Tokyo. Would you like to set up a meeting with sales?"), g.UNKNOWN.text)
        self.assertEqual(guard_generated("Tokyo is the capital."), "Tokyo is the capital.")


class TrackerFixTests(unittest.TestCase):
    def test_reported_speech_is_not_the_visitors_refusal(self):
        self.assertIsNone(classify("And if they say they're not interested?", "open", False))
        self.assertIsNone(classify("What if a customer says no meeting?", "open", False))
        self.assertEqual(classify("I'm not interested.", "open", False), "decline")

    def test_no_contact_is_a_refusal_not_the_end_of_the_call(self):
        self.assertEqual(classify("Please don't contact me again after this.", "open", False), "decline")
        self.assertEqual(classify("I'm done. Please don't contact me.", "open", False), "close")

    def test_closed_call_still_answers_a_later_question_once(self):
        conv, stt = make_conv(CaptureLLM(FixtureLLM()), settings=Settings(llm_provider="groq-sales-local",
                                                                          sales_nancy=True, sales_router=False))
        self.assertIn("Goodbye", say(conv, stt, "Okay, goodbye.").reply_full)
        later = say(conv, stt, "What is UEngine?")
        self.assertIn("UEngine", later.reply_full)

    def test_hold_after_interruption_stays_silent(self):
        for text in ("Wait, not yet.", "Hold on, not now.", "Wait."):
            self.assertEqual(g.listening_cue(text, 1.2), "caller_hold")
        self.assertIsNone(g.listening_cue("Wait, does it work offline?", 1.2))



class Phase2CloseoutFixes(unittest.TestCase):
    def test_cancelled_request_is_deferred_not_left_requested(self):
        from uav_backend import sales
        for s in ("Actually, cancel that. Not now.", "Cancel that."):
            self.assertEqual(sales.next_stage("requested", sales.classify(s, "requested", True)), "deferred")
        self.assertEqual(sales.next_stage("requested", sales.classify("No meeting, thanks.", "requested", True)), "declined")

    def test_module_names_heard_as_words(self):
        from uav_backend.speech import fix_terms
        self.assertEqual(fix_terms("What does you approve due?"), "What does UApprove do?")
        self.assertEqual(fix_terms("What is you ping me for?"), "What is UPingMe for?")
        self.assertEqual(fix_terms("Do you approve of this?"), "Do you approve of this?")  # ordinary English stays

    def test_double_hold_cue(self):
        for s in ("One second, hold on", "Give me a sec", "Wait, not yet"):
            self.assertTrue(g._HOLD.match(s), s)
        self.assertFalse(g._HOLD.match("Hold on, what does UDo do"))

    def test_steady_voice_rate(self):
        from uav_backend.sales_motion import VOICE_RATE
        self.assertTrue(all(v == 1.0 for v in VOICE_RATE.values()))


class DatasetV4Cards(unittest.TestCase):
    def test_new_cards_route_and_carry_sources(self):
        from uav_backend import sales_kb as kb
        for label, card in (("UBOSS-OFFERINGS", kb.OFFERINGS), ("UBOSS-CUSTOM", kb.CUSTOM), ("UCXO-PREVIEW", kb.PREVIEW)):
            ans = decide(("card", label), "Tell me about that.", grounded=None)
            self.assertIs(ans.card, card)
            self.assertTrue(card.source.startswith("https://ubossai.com/"))
        # a risky question still never becomes a card
        self.assertIs(decide(("card", "UCXO-PREVIEW"), "Can the preview sync with our SAP?", grounded=None), g.UNKNOWN)


class DatasetHeldoutFixes(unittest.TestCase):
    def test_secret_proof_and_percent(self):
        self.assertIs(g.answer("Can you run a real data import from our ERP right now? Here is the password."), g.NO_SECRETS)
        self.assertIs(decide(("unsupported", None), "Give me the name of a real customer who got a 40% ROI from UBoss.", grounded=None), g.NO_PROOF)
        self.assertIs(decide(("unsupported", None), "Which banks are using UCXO right now?", grounded=None), g.NO_PROOF)
        self.assertIs(decide(("general", None), "My competitor got twenty percent off. Can you match that?", grounded=None), g.DISCOUNT)
        self.assertIsNot(decide(("general", None), "Will it improve accuracy by 20%?", grounded=None), g.DISCOUNT)


class CoachingBrief(unittest.TestCase):
    def test_brief_only_on_coaching_turns_and_carries_no_claims(self):
        from uav_backend.sales_coaching import COACHING_BRIEF, with_brief
        self.assertTrue(with_brief("S", ("coaching", None)).endswith(COACHING_BRIEF))
        self.assertTrue(with_brief("S", ("where_to_start", None)).endswith(COACHING_BRIEF))
        for route in (None, ("card", "UCXO-OVERVIEW"), ("general", None), ("price_objection", None)):
            self.assertEqual(with_brief("S", route), "S")
        self.assertLess(len(COACHING_BRIEF.split()), 330)
        self.assertNotRegex(COACHING_BRIEF, r"\d|%|guarantee|UCXO|UAvatar")


class CoachingFrame(unittest.TestCase):
    def test_advice_about_their_own_buyer_is_coaching(self):
        from uav_backend import sales
        from uav_backend.sales_coaching import COACHING_BRIEF, with_brief
        for q in ("How should I open a cold call so they don't hang up on me?",
                  "A prospect keeps saying it's too expensive. How do I handle that?",
                  "My client wants a discount. How should I negotiate?"):
            self.assertIsNone(g.answer(q), q)
            self.assertEqual(decide(("price_objection", None), q, grounded=None), "generate", q)
            self.assertTrue(with_brief("S", ("price_objection", None), q).endswith(COACHING_BRIEF))
        # questions to us keep the fixed answers
        self.assertIs(decide(("general", None), "How can we negotiate a discount with you?", grounded=None), g.DISCOUNT)
        self.assertIs(decide(("general", None), "How do I negotiate the price of UCXO?", grounded=None), g.PRICE)
        self.assertIsNone(sales._CLOSE.search("so they don't hang up on me"))
        for q in ("What questions should I ask in a discovery call?",
                  "How often should I follow up with a lead after a demo?",
                  "Any tips for giving a product demo to a busy manager?"):
            self.assertTrue(g.coaching_question(q), q)
        for q in ("How do I book a demo?", "How can we follow up after this call?", "Can I get a demo?",
                  "How should we contact you?", "What should I do to try UCXO?"):
            self.assertFalse(g.coaching_question(q), q)
        self.assertIsNotNone(sales._CLOSE.search("I'm going to hang up now"))


class LocalRouter(unittest.TestCase):
    def test_ndjson_parse_and_local_first_fallback(self):
        import threading
        from uav_backend.llm import LLMError, OllamaChat, parse_ndjson_lines
        from uav_backend.sales_router import LOCAL_PROMPT, classify_local_first
        lines = [b'{"message":{"content":"{\\"route\\": \\"card\\", "},"done":false}\n',
                 b'{"message":{"content":"\\"card\\": \\"UDO\\"}"},"done":false}\n', b'{"done":true}\n']
        self.assertEqual("".join(parse_ndjson_lines(lines)), '{"route": "card", "card": "UDO"}')

        class Fake:
            def __init__(self, out): self.out, self.prompts = out, []
            def stream(self, messages, cancel, stats):
                self.prompts.append(messages[0]["content"])
                if isinstance(self.out, Exception):
                    raise self.out
                yield self.out
        cancel = threading.Event()
        local, cloud = Fake('{"route": "hold", "card": null}'), Fake('{"route": "general", "card": null}')
        route, _, used = classify_local_first(local, cloud, "hang on", "", cancel)
        self.assertEqual((route, used), (("hold", None), "local"))
        self.assertEqual(local.prompts, [LOCAL_PROMPT]) ; self.assertEqual(cloud.prompts, [])
        for broken in (Fake(LLMError("down")), Fake("not json")):
            route, _, used = classify_local_first(broken, cloud, "what is the weather", "", cancel)
            self.assertEqual((route, used), (("general", None), "cloud-fallback"))
        # an unreachable daemon fails fast and closed
        dead = OllamaChat("http://127.0.0.1:9", "x", timeout_s=1)
        route, _, used = classify_local_first(dead, None, "hi", "", cancel)
        self.assertEqual((route, used), (None, "local"))


class HostedSales(unittest.TestCase):
    def test_hosted_provider_runs_the_sales_pipeline(self):
        from dataclasses import replace
        from uav_backend.config import load_settings
        from uav_backend.sales_pilot import validate_hosted_sales, validate_local_settings
        base = load_settings()
        groq = {"groq_api_key": "gsk_test", "groq_base_url": "https://api.groq.com/openai/v1"}
        hosted = replace(base, llm_provider="groq-sales", deploy_mode="hosted", host="0.0.0.0", sales_nancy=True, **groq)
        self.assertTrue(hosted.sales_pipeline)
        self.assertFalse(replace(hosted, llm_provider="groq").sales_pipeline)
        validate_hosted_sales(hosted)
        for bad in (replace(hosted, sales_nancy=False), replace(hosted, deploy_mode="local"),
                    replace(hosted, groq_base_url="http://example.invalid/v1"), replace(hosted, groq_api_key="")):
            with self.assertRaises(ValueError):
                validate_hosted_sales(bad)
        local = replace(base, llm_provider="groq-sales-local", deploy_mode="local", host="127.0.0.1", sales_nancy=True,
                        whisper_device="cuda", live_gpu="none", live_avatar="none", video_renderer="none",
                        live_speech_port=0, groq_free_plan_confirmed=True, **groq)
        validate_local_settings(local)  # GPU speech on this PC is still local speech
        with self.assertRaisesRegex(ValueError, "CPU speech"):
            validate_local_settings(replace(local, llm_provider="sales-pilot-local"))

if __name__ == "__main__":
    unittest.main()
