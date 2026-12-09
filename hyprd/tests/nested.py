#!/usr/bin/python3 -I
"""Drive the daemon with the real hyprctl against a nested niri.

Not a unit test: it opens and closes windows, so it only ever talks to a
niri that runs as a window inside your session, never to the session itself.

    niri -c hyprd/tests/nested.kdl &                # opens the test window
    NIRI_SOCKET=<its socket> bin/noa-hyprd &
    hyprd/tests/nested.py <its socket>

The socket is the newest $XDG_RUNTIME_DIR/niri.*.sock; niri also logs it.
With no screen (CI, a container), hyprd/tests/headless.sh does all three.
"""

import json
import os
import socket
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "hyprd"))

from noa_hyprd import niri  # noqa: E402
from noa_hyprd.server import instance_dir, signature  # noqa: E402


def refuse_session(path):
    """Stop unless the socket belongs to a nested niri."""
    try:
        pid = int(os.path.basename(path).removesuffix(".sock").rsplit(".", 1)[1])
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            words = f.read().split(b"\0")
    except (IndexError, ValueError, OSError):
        sys.exit(f"can't tell which niri owns {path}; not touching it")
    if b"--session" in words or not os.path.basename(words[0]) == b"niri":
        sys.exit(f"{path} is a login session's niri; this test only runs against a nested one")


class Run:
    def __init__(self, path):
        self.path = path
        self.sig = signature(path)
        self.env = dict(os.environ, NIRI_SOCKET=path, HYPRLAND_INSTANCE_SIGNATURE=self.sig)
        self.events = []
        self.failed = 0
        self.passed = 0
        listener = socket.socket(socket.AF_UNIX)
        listener.connect(os.path.join(instance_dir(self.sig), ".socket2.sock"))
        threading.Thread(target=self.listen, args=(listener,), daemon=True).start()

    def listen(self, sock):
        for line in sock.makefile():
            self.events.append(line.rstrip("\n"))

    def hyprctl(self, *args):
        done = subprocess.run(["hyprctl", *args], env=self.env, capture_output=True, text=True, timeout=10)
        return done.stdout.strip()

    def query(self, name):
        return json.loads(self.hyprctl("-j", name))

    def niri(self, what):
        return niri.request(what, path=self.path)

    def wait(self, predicate, timeout=4):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                if predicate():
                    return True
            except (KeyError, IndexError, StopIteration, TypeError):
                pass
            time.sleep(0.05)
        return False

    def check(self, title, predicate, events=()):
        """`predicate` must come true, and each of `events` (prefixes) must
        have arrived on the event socket since the last check."""
        ok = self.wait(predicate)
        missing = [e for e in events if not self.wait(lambda: any(line.startswith(e) for line in self.events), 2)]
        if ok and not missing:
            self.passed += 1
            print(f"  ok    {title}")
        else:
            self.failed += 1
            print(f"  FAIL  {title}" + ("" if ok else "  (state never matched)")
                  + (f"  (no event {missing})" if missing else ""))
            print("        events: " + " | ".join(self.events[-12:]))
        self.events.clear()

    def dispatch(self, *args):
        answer = self.hyprctl("dispatch", *args)
        if answer != "ok":
            print(f"        hyprctl dispatch {' '.join(args)} -> {answer!r}")
        return answer


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    path = sys.argv[1]
    refuse_session(path)
    r = Run(path)

    def clients():
        return {c["class"]: c for c in r.query("clients")}

    def focused_ws():
        return next(ws for ws in r.niri("Workspaces") if ws["is_focused"])

    def nwin(app):
        return next(w for w in r.niri("Windows") if w["app_id"] == app)

    def ws_name(niri_id):
        return next(ws["name"] for ws in r.niri("Workspaces") if ws["id"] == niri_id)

    print(f"instance {r.sig}")
    for client in r.query("clients"):  # left by a run that was interrupted
        if client["class"] in ("noa-a", "noa-b"):
            r.hyprctl("dispatch", "closewindow", f'address:{client["address"]}')
    r.check("version names niri", lambda: "niri" in r.query("version")["tag"])
    r.dispatch("workspace", "1")
    r.check("one monitor, workspace 1 focused",
            lambda: len(r.query("monitors")) == 1 and r.query("activeworkspace")["id"] == 1)

    r.dispatch("exec", "foot --app-id noa-a --title Alpha")
    r.check("exec opens a window", lambda: "noa-a" in clients(), ["openwindow>>", "activewindowv2>>"])
    r.dispatch("exec", "foot --app-id noa-b --title Beta")
    r.check("second window, focused", lambda: r.query("activewindow")["class"] == "noa-b", ["openwindow>>", "activewindow>>noa-b"])
    a, b = clients()["noa-a"]["address"], clients()["noa-b"]["address"]

    r.dispatch("workspace", "3")
    r.check("workspace 3", lambda: focused_ws()["name"] == "3" and r.query("activeworkspace")["id"] == 3,
            ["workspace>>3", "workspacev2>>3,3"])
    r.dispatch("hl.dsp.focus({ workspace = \"1\" })")
    r.check("Lua focus workspace 1", lambda: focused_ws()["name"] == "1", ["workspacev2>>1,1"])
    r.dispatch("workspace", "name:web")
    r.check("workspace by name", lambda: focused_ws()["name"] == "web", ["workspace>>web"])
    r.dispatch("workspace", "previous")
    r.check("previous workspace", lambda: focused_ws()["name"] == "1")

    r.dispatch("focuswindow", f"address:{a}")
    r.check("focuswindow by address", lambda: nwin("noa-a")["is_focused"], [f"activewindowv2>>{a[2:]}"])
    r.dispatch("focuswindow", "class:noa-b")
    r.check("focuswindow by class", lambda: nwin("noa-b")["is_focused"], ["activewindow>>noa-b,"])
    r.dispatch("movefocus", "l")
    r.check("movefocus l", lambda: nwin("noa-a")["is_focused"])
    r.dispatch("hl.dsp.focus({ direction = \"r\" })")
    r.check("Lua focus direction r", lambda: nwin("noa-b")["is_focused"])

    r.dispatch("movetoworkspacesilent", f"2,address:{a}")
    r.check("move a window to 2, silently",
            lambda: ws_name(nwin("noa-a")["workspace_id"]) == "2" and focused_ws()["name"] == "1"
            and clients()["noa-a"]["workspace"]["id"] == 2,
            [f"movewindowv2>>{a[2:]},2,2"])
    r.dispatch("hl.dsp.window.move({ workspace = \"3\" })")
    r.check("Lua move focused window to 3, following",
            lambda: ws_name(nwin("noa-b")["workspace_id"]) == "3" and focused_ws()["name"] == "3",
            [f"movewindowv2>>{b[2:]},3,3", "workspacev2>>3,3"])

    r.dispatch("togglefloating")
    r.check("togglefloating", lambda: nwin("noa-b")["is_floating"] and clients()["noa-b"]["floating"],
            [f"changefloatingmode>>{b[2:]},1"])
    r.dispatch("hl.dsp.window.float({ action = \"toggle\" })")
    r.check("Lua float toggle back", lambda: not nwin("noa-b")["is_floating"], [f"changefloatingmode>>{b[2:]},0"])

    r.dispatch("fullscreen", "0")
    r.check("fullscreen", lambda: clients()["noa-b"]["fullscreen"] == 2, ["fullscreen>>1"])
    r.dispatch("fullscreen", "0")
    r.check("fullscreen off", lambda: clients()["noa-b"]["fullscreen"] == 0, ["fullscreen>>0"])

    width = nwin("noa-b")["layout"]["window_size"][0]
    r.dispatch("hl.dsp.window.resize({ x = -100, y = 0, relative = true })")
    r.check("Lua relative resize", lambda: nwin("noa-b")["layout"]["window_size"][0] == width - 100)

    r.dispatch("movetoworkspace", "2")
    r.check("join the other window on 2", lambda: focused_ws()["name"] == "2")
    r.dispatch("hl.dsp.window.swap({ direction = \"l\" })")
    r.check("Lua swap left",
            lambda: nwin("noa-b")["layout"]["pos_in_scrolling_layout"][0] < nwin("noa-a")["layout"]["pos_in_scrolling_layout"][0])

    answer = r.hyprctl("--batch", "dispatch workspace 1 ; dispatch workspace 3")
    r.check("batch", lambda: focused_ws()["name"] == "3" and answer.split() == ["ok", "ok"])
    r.check("unknown dispatcher is refused",
            lambda: r.hyprctl("dispatch", "lockgroups") != "ok" and r.hyprctl("dispatch", "focuswindow", "address:0xdead") != "ok")

    r.dispatch("closewindow", f"address:{a}")
    r.check("closewindow by address", lambda: "noa-a" not in clients(), [f"closewindow>>{a[2:]}"])
    r.dispatch("focuswindow", f"address:{b}")
    r.dispatch("hl.dsp.window.close()")
    r.check("Lua close focused", lambda: not r.query("clients"), [f"closewindow>>{b[2:]}"])

    print(f"{r.passed} passed, {r.failed} failed")
    return 1 if r.failed else 0


if __name__ == "__main__":
    sys.exit(main())
