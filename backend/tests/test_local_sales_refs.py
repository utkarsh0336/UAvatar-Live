import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.sales_eval import CaptureLLM, make_conv, say
from uav_backend.config import Settings
from uav_backend.llm import FixtureLLM
from uav_backend.local_sales_refs import locate, requested_topic


class LocalReferenceTests(unittest.TestCase):
    def test_only_explicit_reference_search_is_routed(self):
        self.assertIsNone(requested_topic("What does UCXO do?"))
        self.assertEqual(requested_topic("Find local sales notes about objections."), "objections")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"index.sqlite"
            db = sqlite3.connect(p)
            db.execute("create virtual table docs using fts5(member UNINDEXED, location UNINDEXED, kind UNINDEXED, text)")
            db.executemany("insert into docs values (?,?,?,?)", [
                ("02_Knowledge/DS18_Example.pdf","7","reference_pdf","sales objection buyer pricing private-fictitious-quartz-793"),
                ("01_Text/DS01/Sample.csv","102","synthetic_sales_examples","objections objections objections"),
            ])
            db.commit()
            db.close()
            self.assertEqual(locate(str(p), "objection"), ("18",7))
            self.assertIsNone(locate(str(p), "zyxwvu"))
            settings = Settings(llm_provider="groq-sales-local",sales_nancy=True)
            llm = CaptureLLM(FixtureLLM())
            conv, stt = make_conv(llm,settings=settings)
            with patch.dict("os.environ",{"SALES_REFERENCE_INDEX":str(p)}):
                say(conv,stt,"Find local sales notes about private fictitious quartz.")
            self.assertTrue(any(m.get("text") == "I found Sales reference D S 18, page 7." for m in conv.ws.sent))
            self.assertFalse(llm.calls)
            self.assertFalse(conv.history)
            with patch.dict("os.environ",{"SALES_REFERENCE_INDEX":str(p)}), patch(
                "uav_backend.local_sales_refs.locate", side_effect=AssertionError("buyer path must not open the private index")
            ):
                say(conv,stt,"Explain UCXO document control.")
                self.assertFalse(llm.calls)
                self.assertTrue(any((m.get("source") or {}).get("id") == "UCXO-RECORDS-01" for m in conv.ws.sent))
                say(conv,stt,"Explain why teams need to set priorities.")
            self.assertTrue(llm.calls)
            self.assertNotIn("private-fictitious-quartz-793", str(llm.calls))


if __name__ == "__main__":
    unittest.main()
