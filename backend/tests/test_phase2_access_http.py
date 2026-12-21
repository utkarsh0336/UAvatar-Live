"""Test the actual HTTP access/WS entry point without a real invitation."""
import hashlib
import json
import secrets
import threading
import unittest
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from uav_backend.access import AccessGate
from uav_backend.config import Settings
from uav_backend.server import serve


class Phase2AccessHTTP(unittest.TestCase):
    def test_invite_required_on_the_call_entry_point(self):
        code = secrets.token_urlsafe(18)
        digest = hashlib.sha256(code.encode()).hexdigest()
        gate = AccessGate([digest], secrets.token_hex(32), secure_cookie=False)
        settings = Settings(host="127.0.0.1", port=0)
        app = SimpleNamespace(settings=settings, gate=gate, video_renderer=None, live_provider=None, active=0)
        server = serve(settings, app)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            with urlopen(base+"/api/access", timeout=3) as r:
                self.assertEqual(json.load(r), {"required":True,"ok":False,"video_replies":False,
                                                "live_video":False,"calls_available":True})
            with self.assertRaises(HTTPError) as denied:
                urlopen(base+"/ws",timeout=3)
            self.assertEqual(denied.exception.code,401)
            body=json.dumps({"code": code}).encode()
            with urlopen(Request(base+"/api/access", data=body, headers={"Content-Type":"application/json"}),
                         timeout=3) as r:
                cookie=r.headers["Set-Cookie"].split(";",1)[0]
            with urlopen(Request(base+"/api/access",headers={"Cookie":cookie}),timeout=3) as r:
                self.assertTrue(json.load(r)["ok"])
            with self.assertRaises(HTTPError) as after_login:
                urlopen(Request(base+"/ws",headers={"Cookie":cookie}),timeout=3)
            self.assertEqual(after_login.exception.code,400)  # admitted; request lacks a WS upgrade
        finally:
            server.shutdown()
            server.server_close()
            thread.join(2)
