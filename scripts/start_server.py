"""Start the CareerNova web server in the background.

Run this file with python or pythonw. It reads CN_HOST and CN_PORT from the
.env file in the project folder (or from the system environment), starts
uvicorn inside the project folder and writes the server log to
data/server.log. If the server is already running, the script does nothing.

The default host is 0.0.0.0, so phones and other computers on the same Wi-Fi
can open the site. Set CN_HOST=127.0.0.1 in .env to allow only this computer.
"""
import os
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import app  # noqa: E402,F401  loads .env into the environment

HOST = os.environ.get("CN_HOST", "").strip() or "0.0.0.0"
PORT = int(os.environ.get("CN_PORT", "").strip() or "8000")
LOG_PATH = ROOT / "data" / "server.log"


def server_is_up():
    """True when something already answers on the host and port."""
    address = "127.0.0.1" if HOST in ("0.0.0.0", "::") else HOST
    try:
        with socket.create_connection((address, PORT), timeout=0.5):
            return True
    except OSError:
        return False


def lan_addresses():
    """This computer's addresses on the local network."""
    found = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127."):
                found.add(ip)
    except OSError:
        pass
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.255.255.255", 1))
            found.add(probe.getsockname()[0])
    except OSError:
        pass
    return sorted(found)


def open_links():
    """Links to show in the log for the chosen host."""
    if HOST in ("0.0.0.0", "::"):
        links = [f"http://127.0.0.1:{PORT} (this computer)"]
        for ip in lan_addresses():
            links.append(f"http://{ip}:{PORT} (phones on the same Wi-Fi)")
        return links
    return [f"http://{HOST}:{PORT}"]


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
    for link in open_links():
        print(f"[CareerNova] Open: {link}")
    try:
        uvicorn.run("app.main:app", host=HOST, port=PORT, log_level="info")
    except Exception as error:  # keep the reason in the log file
        print(f"[CareerNova] Server stopped with an error: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
