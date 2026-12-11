"""Close an owned llama.cpp child when the parent control pipe closes."""

import os
import signal
import subprocess
import sys
import threading


def main():
    windows = sys.platform == "win32"
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if windows else 0
    child = subprocess.Popen(sys.argv[1:], stdin=subprocess.DEVNULL, creationflags=flags)
    closed = threading.Event()

    def watch_owner():
        try:
            os.read(sys.stdin.fileno(), 1)
        finally:
            closed.set()

    threading.Thread(target=watch_owner, daemon=True).start()
    try:
        while child.poll() is None and not closed.wait(.2):
            pass
    finally:
        if child.poll() is None:
            try:
                child.send_signal(signal.CTRL_BREAK_EVENT if windows else signal.SIGTERM)
                child.wait(8)
            except (OSError, subprocess.TimeoutExpired):
                if child.poll() is None:
                    child.kill()
                child.wait(4)
    return child.returncode


if __name__ == "__main__":
    sys.exit(main())
