"""Start the CareerNova web server in the background.

Run this file with python or pythonw. It starts uvicorn on 127.0.0.1:8000
inside the project folder and writes the server log to data/server.log.
If the server is already running, the script does nothing.

Set CN_HOST and CN_PORT to change the address. Set CN_HOST=0.0.0.0 to let
other devices on the same Wi-Fi open the site.
"""
import os
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

HOST = os.environ.get("CN_HOST", "127.0.0.1")
PORT = int(os.environ.get("CN_PORT", "8000"))
LOG_PATH = ROOT / "data" / "server.log"


def server_is_up():
    """True when something already answers on the host and port."""
    address = "127.0.0.1" if HOST in ("0.0.0.0", "") else HOST
    try:
        with socket.create_connection((address, PORT), timeout=0.5):
            return True
    except OSError:
        return False


def main():
    if server_is_up():
        print(f"[CareerNova] Already running at http://{HOST}:{PORT}")
        return 0
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    log = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
    sys.stdout = log
    sys.stderr = log
    import uvicorn

    print(f"[CareerNova] Starting server on http://{HOST}:{PORT}")
    try:
        uvicorn.run("app.main:app", host=HOST, port=PORT, log_level="info")
    except Exception as error:  # keep the reason in the log file
        print(f"[CareerNova] Server stopped with an error: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
