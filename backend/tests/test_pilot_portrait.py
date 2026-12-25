"""Smoke-test the private avatar endpoint without models, cloud or a real portrait."""
import tempfile
import threading
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import urlopen

from uav_backend.config import Settings
from uav_backend.server import serve


class PilotPortraitTests(unittest.TestCase):
    def test_local_mode_serves_no_store_and_hosted_does_not_serve(self):
        signature = bytes.fromhex("89504e470d0a1a0a")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"still.png"
            path.write_bytes(signature + b"fixture")
            base = Settings(host="127.0.0.1",port=0,llm_provider="groq-sales-local",presenter_image=str(path))
            for mode,allowed in (("local",True),("hosted",True),("local",False)):
                settings=replace(base,deploy_mode=mode)
                gate=SimpleNamespace(allowed=lambda cookie: allowed)
                app=SimpleNamespace(settings=settings,gate=gate)
                server=serve(settings,app)
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                try:
                    url=f"http://127.0.0.1:{server.server_address[1]}/api/local-pilot/portrait.png"
                    if mode=="local" and allowed:
                        with urlopen(url,timeout=3) as r:
                            self.assertEqual(r.headers["Content-Type"],"image/png")
                            self.assertEqual(r.headers["Cache-Control"],"private, no-store")
                            self.assertEqual(r.read(),path.read_bytes())
                    else:
                        with self.assertRaises(HTTPError) as error:
                            urlopen(url,timeout=3)
                        self.assertEqual(error.exception.code,404)
                finally:
                    server.shutdown()
                    server.server_close()
                    thread.join(2)


if __name__=="__main__":
    unittest.main()
