"""python -m trainer.service: the service alone. `python -m trainer` is easier: it also brings the Python packages."""
import os
import signal
import sys
import threading

from ..home import home
from .web import HOST, PORT, Server


def main() -> None:
    try:
        server = Server(int(os.environ.get("TRAINER_PORT", PORT)))
    except OSError:
        sys.exit(f"The service is already running on http://{HOST}:{PORT}, or another program uses this port.")
    print(f"Avatar Trainer: http://{HOST}:{server.server_port}\nData: {home()}\nStop it with Ctrl+C. A run goes on at the next start.", flush=True)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    server.trainer.go_on()
    try:
        while True:
            threading.Event().wait(1)  # short waits: on Windows Ctrl+C does not wake a long one
    except KeyboardInterrupt:
        print("The service ends.")
        server.close()


if __name__ == "__main__":
    main()
