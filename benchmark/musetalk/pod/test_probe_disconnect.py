"""mt_stream_server must survive readiness probes: connect, read the 5-byte frame header, disconnect at once.

usage (local, fake renderer): python test_probe_disconnect.py AVATAR_DIR [port]
Starts the server in --fake mode, probes it 30 times like the GPU manager does, then checks a normal client still
gets a hello event and the server process is alive. Prints PASS or exits non-zero.
"""
import json
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

avatar = sys.argv[1]
port = int(sys.argv[2]) if len(sys.argv) > 2 else 8799
here = Path(__file__).resolve().parent
out = tempfile.mkdtemp(prefix="probe-")
log = open(Path(out) / "server.log", "w")
srv = subprocess.Popen([sys.executable, str(here / "mt_stream_server.py"), "--avatar", avatar, "--out", out,
                        "--fake", "--port", str(port)], stdout=log, stderr=subprocess.STDOUT)
try:
    for _ in range(600):
        if (Path(out) / "READY").exists():
            break
        if srv.poll() is not None:
            sys.exit(f"FAIL server exited during start (see {out}/server.log)")
        time.sleep(0.2)
    for i in range(30):
        with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
            head = s.recv(5)
            assert len(head) == 5 and head[4:5] in (b"M", b"F"), head
        time.sleep(0.05)
    time.sleep(0.5)
    assert srv.poll() is None, "server died after probes"
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        f = s.makefile("rb")
        n = struct.unpack("<I", f.read(4))[0]
        body = f.read(n)
        assert body[:1] == b"M" and json.loads(body[1:])["type"] == "hello", body[:40]
    assert srv.poll() is None, "server died after the client"
    print("PASS: 30 header-only probes + 1 client; server alive")
finally:
    srv.terminate()
    srv.wait(5)
