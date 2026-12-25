import hashlib, importlib.util, json, sys, tempfile, types, unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np

SOURCE = Path(__file__).resolve().parents[2] / "benchmark/flashhead/pod/fh_stream_server.py"


class FakeDecode:
    def __init__(self, path):
        self.i = 0
        self.name = Path(path).stem
    def read(self):
        self.i += 1
        return (self.i <= 14, np.full((4,4,3),self.i,dtype=np.uint8))
    def release(self):
        pass


def load_idle_lib():
    spec=importlib.util.spec_from_file_location("flashhead_face_lib_fixture",SOURCE)
    mod=importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules,{"cv2":types.SimpleNamespace(VideoCapture=FakeDecode)}):
        spec.loader.exec_module(mod)
    return mod.IdleLib


class FaceLibraryTests(unittest.TestCase):
    def test_identity_lock_and_state_specific_forward_play(self):
        idle_cls=load_idle_lib()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            anchor=root/"avatar.png"; anchor.write_bytes(b"example fixture only")
            meta={"face_profile":"nancy-sales-face-v1","anchor_sha256":hashlib.sha256(anchor.read_bytes()).hexdigest(),
                  "segments":[{"file":s+".mp4","state":s} for s in ("idle","listening","thinking")]}
            idx=root/"index.json"; idx.write_text(json.dumps(meta),encoding="utf8")
            rig=idle_cls(root,4,anchor=anchor)
            rig.set_state("listening")
            path=rig._pick()
            self.assertEqual(path,[(1,i) for i in range(14)])
            rig.set_state("untrusted")
            self.assertEqual(rig.state,"listening")
            anchor.write_bytes(b"different fixture")
            with self.assertRaisesRegex(ValueError,"exact speaking-portrait"):
                idle_cls(root,4,anchor=anchor)
            anchor.write_bytes(b"example fixture only")
            meta["segments"].pop()
            idx.write_text(json.dumps(meta),encoding="utf8")
            with self.assertRaisesRegex(ValueError,"three validated"):
                idle_cls(root,4,anchor=anchor)

