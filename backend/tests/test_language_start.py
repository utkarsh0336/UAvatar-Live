"""The language chosen on the sheet before the call (the part "languages" of UAV_INTERACTION): the server offers it, the page sends it with "hello", and the talk begins in it. No network, no model."""
import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests.test_seeing import FixtureLLM, Settings, Voice
from uav_backend import conversation
from uav_backend.language import LANGUAGES, Tongue


class TestLanguageStart(unittest.TestCase):
    def begins(self, parts, sent):
        """-> the brain's Tongue after this hello."""
        conv, brain = object.__new__(conversation.Conversation), SimpleNamespace(memory=SimpleNamespace(tongue=Tongue()))
        conv.__dict__.update(brain=brain, brain_for=None, sales_enabled=False, hello_seen=False, settings=SimpleNamespace(interaction=parts), local_name_enabled=False, visit=None)
        with mock.patch.multiple(conversation.Conversation, meet_brain=mock.DEFAULT, on_hello_sales=mock.DEFAULT, local_voice_greeting=mock.DEFAULT):
            conv.on_message({"type": "hello", "avatar": "jarvis", **sent})
        return brain.memory.tongue

    def test_the_talk_begins_in_it_and_goes_on_in_what_he_speaks(self):
        for lang in LANGUAGES:
            self.assertEqual(self.begins(("languages",), {"language": lang}).now, lang)
        begun = self.begins(("languages",), {"language": "he"})
        self.assertEqual(begun.hear("ok").now, "he", "a small word changes nothing")
        self.assertEqual(begun.hear("We got the order, but the delivery is a problem.").now, "en")

    def test_without_the_part_and_with_nonsense_it_is_english_as_before(self):
        for parts, sent in (((), {"language": "he"}), (("listen", "stop"), {"language": "es"}), (("languages",), {}), (("languages",), {"language": "fr"}), (("languages",), {"language": ["he"]}), (("languages",), {"language": {}})):
            self.assertEqual(self.begins(parts, sent), Tongue(), (parts, sent))

    def test_the_sheet_is_offered_it_only_with_the_part(self):
        from tests.visitors_server import Ear
        from uav_backend.server import App, serve
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            (Path(d) / "spm").mkdir()
            (Path(d) / "spm" / "cards.json").write_text((Path(__file__).parent / "fixtures" / "brain_cards.json").read_text("utf-8"), "utf-8")
            for n, (parts, want) in enumerate((((), None), (("listen", "stop"), None), (("listen", "languages"), list(LANGUAGES)))):
                app = App(Settings(port=0, knowledge="spm", knowledge_dir=d, public_calls=True, interaction=parts, visitors_file=str(Path(d) / f"v{n}.json")), Ear(), Voice(), FixtureLLM(0, 0, "Hello."))
                srv = serve(app.settings, app)
                threading.Thread(target=srv.serve_forever, daemon=True).start()
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/access", timeout=5) as a:
                        self.assertEqual(json.loads(a.read())["public_calls"].get("languages"), want)
                finally:
                    srv.shutdown()
                    srv.server_close()


if __name__ == "__main__":
    unittest.main()
