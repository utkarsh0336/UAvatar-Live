"""python -m trainer.service: the service alone. `python -m trainer` is easier: it also brings the Python packages and the website.

python -m trainer.service index: builds the index again from the folders.
"""
import os
import sys
import threading

from .. import lists
from ..settings import Wrong, data, settings
from .store import Store


def main() -> None:
    if sys.argv[1:] == ["index"]:
        store = Store()
        avatars, events = store.build()
        store.close()
        return print(f"The index is built again: {avatars} avatar{'s' * (avatars != 1)}, {events} event{'s' * (events != 1)}.")
    try:
        port = settings().port
        lists.check()
    except (Wrong, lists.WrongList) as e:
        sys.exit(f"The service does not start. {e}")
    from .web import HOST, Running
    try:
        running = Running(port)
    except OSError:
        sys.exit(f"The service is already running on http://{HOST}:{port}, or another program uses this port.")
    count = running.service.found[0]
    print(f"The service: http://{HOST}:{running.port}, all its calls: http://{HOST}:{running.port}/docs\nThe data: {data()}, {count} avatar{'s' * (count != 1)}\nStop it with Ctrl+C.", flush=True)
    if os.environ.get("TRAINER_UNTIL_CLOSED"):  # started by `python -m trainer`: it ends together with that
        threading.Thread(target=lambda: (sys.stdin.read(), running.end()), daemon=True).start()
    try:
        running.run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
