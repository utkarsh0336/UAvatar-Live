"""How much of the card is in use, twice a second, one JSON a line to whoever connects: {"at": seconds, "memory_gb", "load"}. Only beside a measuring run (UAV_LIVE_METER=1 in live_app.py).

    python card_meter.py <port>
"""
import json
import socket
import subprocess
import sys
import threading
import time


def now() -> dict:
    try:
        said = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10).stdout.splitlines()[0].split(",")
        return {"memory_gb": round(int(said[0]) / 1024, 2), "load": int(said[1])}
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return {}


def tell(line: socket.socket, read=now, every: float = 0.5) -> None:
    with line:
        try:
            while True:
                line.sendall(json.dumps({"at": round(time.time(), 2)} | read()).encode() + b"\n")
                time.sleep(every)
        except OSError:
            pass


if __name__ == "__main__":
    with socket.create_server(("127.0.0.1", int(sys.argv[1]))) as door:
        print("METER READY", flush=True)
        while True:
            threading.Thread(target=tell, args=(door.accept()[0],), daemon=True).start()
