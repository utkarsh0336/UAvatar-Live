import json
import socket
import struct
import tempfile
import unittest
from pathlib import Path
from dataclasses import replace

from uav_backend.config import Settings
from uav_backend.live_provider import make_live_provider
from uav_backend.local_video_fixture import JPEG_NAMES,start_fixture


class WireTests(unittest.TestCase):
    def test_fixture_sends_audio_clocked_frames_and_honors_cancel(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for k in JPEG_NAMES:
                (root/(k+".jpg")).write_bytes(bytes.fromhex("ffd8")+k.encode()+bytes.fromhex("ffd9"))
            server=start_fixture(root)
            try:
                with socket.create_connection(server.server_address,timeout=3) as c, c.makefile("rb") as r:
                    def receive():
                        n,=struct.unpack("<I",r.read(4))
                        return r.read(n)
                    def send(t,p):
                        c.sendall(struct.pack("<I",len(p)+1)+t+p)
                    self.assertTrue(json.loads(receive()[1:])["fake"])
                    self.assertEqual(receive()[:2],bytes.fromhex("4600"))
                    send(b"B",b'{"turn":1}')
                    send(b"A",struct.pack("<II",1,0)+bytes(1280))
                    frame=receive()
                    self.assertEqual(frame[:2],bytes.fromhex("4601"))
                    self.assertEqual(struct.unpack("<I",frame[2:6])[0],1)
                    send(b"C",b'{"turn":1}')
                    self.assertEqual(receive()[:2],bytes.fromhex("4600"))
                    send(b"A",struct.pack("<II",1,1)+bytes(1280))
                    send(b"P",b'{}')
                    self.assertEqual(receive(),b'P{}')
            finally:
                server.shutdown()
                server.server_close()

    def test_fixture_rejects_hosted_and_gpu(self):
        base=Settings(live_avatar="local-fixture")
        for variant in (replace(base,deploy_mode="hosted"), replace(base,live_gpu="runpod"),
                        replace(base,host="0.0.0.0"), replace(base,live_speech_port=8791)):
            with self.assertRaisesRegex(ValueError,"strict loopback"):
                make_live_provider(variant)
