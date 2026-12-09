"""The live Lua host: Omarchy's Hyprland config, kept loaded.

lua/host.lua --live holds the config's functions; this is the daemon's end of
the pipe. It runs a bind's function, a Lua expression, an hl.on handler or a
timer, and while one runs it answers what the Lua asks: dispatches go to the
same dispatchers hyprctl reaches, queries are answered from niri's state.

Which hl.on events fire. Window events do. Monitor and workspace events
don't: Omarchy's handlers for them put workspaces back on their monitors,
which is niri's job here, and "hyprland.start" would start Omarchy's
Hyprland autostart a second time.
"""

import json
import os
import re
import subprocess
import threading

from .commands import Unsupported
from .niri import NiriError

HOST = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lua", "host.lua")
ENTRY = "~/.config/hypr/hyprland.lua"
MIN_TIMER = 0.005
DEBUG = bool(os.environ.get("NOA_HYPRD_DEBUG"))


def window_object(client, monitors):
    monitor = next((m for m in monitors if m["id"] == client["monitor"]), None)
    return {
        "address": client["address"], "class": client["class"], "title": client["title"],
        "initial_class": client["initialClass"], "initial_title": client["initialTitle"],
        "pid": client["pid"], "floating": client["floating"], "fullscreen": client["fullscreen"],
        "mapped": True, "pinned": bool(client.get("pinned")), "xwayland": False, "tags": list(client.get("tags") or []),
        "at": {"x": client["at"][0], "y": client["at"][1]},
        "size": {"x": client["size"][0], "y": client["size"][1]},
        "workspace": dict(client["workspace"]),
        "monitor": {"id": monitor["id"], "name": monitor["name"]} if monitor else None,
    }


def monitor_object(m):
    return {
        "id": m["id"], "name": m["name"], "description": m["description"],
        "width": m["width"], "height": m["height"], "x": m["x"], "y": m["y"],
        "scale": m["scale"], "transform": m["transform"], "refresh_rate": m["refreshRate"],
        "focused": m["focused"], "is_mirror": False,
        "reserved": dict(zip(("left", "top", "right", "bottom"), m["reserved"])),
        "active_workspace": dict(m["activeWorkspace"]),
    }


def workspace_object(ws, monitors):
    monitor = next((m for m in monitors if m["name"] == ws["monitor"]), None)
    return {
        "id": ws["id"], "name": ws["name"], "windows": ws["windows"], "special": False,
        "is_empty": ws["windows"] == 0,
        "visible": bool(monitor and monitor["activeWorkspace"]["id"] == ws["id"]),
        "monitor": {"id": monitor["id"], "name": monitor["name"]} if monitor else None,
    }


def neighbour(monitors, direction):
    """The monitor next to the focused one in a direction (l, r, u, d)."""
    here = next((m for m in monitors if m["focused"]), None)
    if not here:
        return None

    def centre(m):
        return (m["x"] + m["width"] / m["scale"] / 2, m["y"] + m["height"] / m["scale"] / 2)
    hx, hy = centre(here)
    best = None
    for m in monitors:
        if m is here:
            continue
        x, y = centre(m)
        ahead = {"l": hx - x, "r": x - hx, "u": hy - y, "d": y - hy}[direction]
        aside = abs(y - hy) if direction in "lr" else abs(x - hx)
        if ahead > 0 and ahead >= aside and (best is None or ahead < best[0]):
            best = (ahead, m)
    return best[1] if best else None


class Queries:
    """hl.get_*, answered from a view of niri's state."""

    def __init__(self, view):
        self.monitors = view.monitors()
        self.clients = view.clients()
        self.workspaces = view.workspaces()
        self.active = view.active_window()

    def window(self, client):
        return window_object(client, self.monitors) if client else None

    def answer(self, what, args):
        arg = args[0] if args else None
        if what == "active_window":
            return self.window(self.active)
        if what == "windows":
            return [self.window(c) for c in self.clients if matches(c, arg)]
        if what == "window":
            addr = str(arg or "").removeprefix("address:")
            return self.window(next((c for c in self.clients if c["address"] == addr), None))
        if what == "monitors":
            return [monitor_object(m) for m in self.monitors]
        if what == "active_monitor":
            return next((monitor_object(m) for m in self.monitors if m["focused"]), None)
        if what == "monitor":
            if arg in ("l", "r", "u", "d"):
                found = neighbour(self.monitors, arg)
            else:
                found = next((m for m in self.monitors if arg in (m["name"], m["id"])), None)
            return monitor_object(found) if found else None
        if what == "workspaces":
            return [workspace_object(ws, self.monitors) for ws in self.workspaces]
        if what == "active_workspace":
            focused = next((m for m in self.monitors if m["focused"]), None)
            wanted = focused["activeWorkspace"]["id"] if focused else None
            return next((workspace_object(ws, self.monitors) for ws in self.workspaces if ws["id"] == wanted), None)
        if what == "workspace":
            if isinstance(arg, dict):
                arg = arg.get("id")
            found = next((ws for ws in self.workspaces
                          if arg == ws["id"] or str(arg) in (ws["name"], f'name:{ws["name"]}', str(ws["id"]))), None)
            return workspace_object(found, self.monitors) if found else None
        if what == "workspace_windows":
            wanted = arg.get("id") if isinstance(arg, dict) else arg
            return [self.window(c) for c in self.clients if on_workspace(c, wanted)]
        return None


def on_workspace(client, wanted):
    """Whether a client is on the workspace a config names by id, by number
    as text, or by name."""
    ws = client["workspace"]
    return wanted == ws["id"] or str(wanted) in (str(ws["id"]), ws["name"], f'name:{ws["name"]}')


def matches(client, wanted):
    """hl.get_windows takes a table that narrows the list. A filter that is
    not understood matches nothing: a config that asks for the windows with a
    tag acts on each one it is handed."""
    if not isinstance(wanted, dict):
        return True
    for key, value in wanted.items():
        if key == "tag":
            if value not in (client.get("tags") or []):
                return False
        elif key == "workspace":
            if not on_workspace(client, value.get("id") if isinstance(value, dict) else value):
                return False
        elif key == "floating":
            if bool(client.get("floating")) != bool(value):
                return False
        elif key in ("class", "title"):
            if not re.fullmatch(str(value), str(client.get(key) or "")):
                return False
        else:
            return False
    return True


# Hyprland's socket events that have an hl.on name here, and how many of the
# event's comma-separated fields to keep.
EVENTS = {"openwindow": "window.open", "closewindow": "window.destroy", "activewindowv2": "window.active",
          "windowtitlev2": "window.title", "movewindowv2": "window.move_to_workspace", "fullscreen": "window.fullscreen"}


class LuaHost:
    def __init__(self, commands, get_view, entry=None, log=print, lua="lua"):
        self.commands = commands
        self.get_view = get_view
        self.entry = os.path.expanduser(entry or ENTRY)
        self.log = log
        self.lua = lua
        self.lock = threading.RLock()
        self.process = None
        self.record = None
        self.timers = {}  # id -> {"ms", "repeat", "enabled", "handle"}
        self.closed = {}  # address -> the window object, for window.destroy

    def start(self):
        """Load the config. False if it didn't load; the daemon works without."""
        if not os.path.exists(self.entry):
            return False
        try:
            from .binds import host_env
            self.process = subprocess.Popen([self.lua, HOST, "--live", self.entry], stdin=subprocess.PIPE,
                                            stdout=subprocess.PIPE, text=True, bufsize=1,
                                            env=host_env(self.get_view().state.features))
            with self.lock:
                done = self.pump()
        except OSError as e:
            self.log(f"noa-hyprd: can't start the Lua host: {e}")
            return False
        if not done or "ready" not in done:
            self.log("noa-hyprd: the Lua host didn't load the config")
            self.stop()
            return False
        self.record = done["ready"]
        for problem in self.record.get("problems") or []:
            self.log(f'noa-hyprd: Lua config: {problem.get("module")}: {problem.get("error")}')
        return True

    def stop(self):
        for timer in self.timers.values():
            if timer.get("handle"):
                timer["handle"].cancel()
        self.timers = {}
        process, self.process = self.process, None
        if process:
            try:
                process.stdin.close()
                process.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                process.kill()
                process.wait()
            process.stdout.close()

    def alive(self):
        return bool(self.process and self.process.poll() is None)

    def write(self, message):
        self.process.stdin.write(json.dumps(message) + "\n")
        self.process.stdin.flush()

    def pump(self):
        """Serve the host until it says the call is over. Returns that line."""
        queries = None  # one view per call, made when first asked for
        while True:
            line = self.process.stdout.readline()
            if not line:
                return None
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if "done" in message or "ready" in message:
                return message
            if message.get("note") == "timer":
                self.set_timer(message)
            elif message.get("rpc") == "dispatch":
                self.write({"ok": self.dispatch(message.get("dsp"), message.get("args"))})
                queries = None
            elif message.get("rpc") == "get":
                queries = queries or Queries(self.get_view())
                args = message.get("args")
                self.write({"value": queries.answer(message.get("what"), args if isinstance(args, list) else [])})
            elif "rpc" in message:
                self.write({})

    def dispatch(self, name, args):
        if DEBUG:
            self.log(f"noa-hyprd: Lua dispatches hl.dsp.{name} {json.dumps(args)[:120]}")
        try:
            self.commands.lua(str(name), args)
            return True
        except Unsupported as e:
            self.commands.miss(f"dispatch hl.dsp.{name}", str(e), once=True)
        except NiriError as e:
            self.log(f"noa-hyprd: hl.dsp.{name}: {e}")
        return False

    def call(self, **request):
        """Run one call in the host. Returns an error message, or None."""
        with self.lock:
            if not self.alive():
                return "the Lua host is not running"
            try:
                self.write(request)
                done = self.pump()
            except OSError:
                done = None
            if done is None:
                self.log("noa-hyprd: the Lua host stopped")
                return "the Lua host stopped"
            return done.get("error")

    # Timers. Lua's hl.timer asks; the clock is here.

    def set_timer(self, note):
        tid = note.get("id")
        old = self.timers.pop(tid, None)
        if old and old.get("handle"):
            old["handle"].cancel()
        if note.get("enabled"):
            timer = {"ms": note.get("ms") or 0, "repeat": bool(note.get("repeat"))}
            self.timers[tid] = timer
            self.arm(tid, timer)

    def arm(self, tid, timer):
        timer["handle"] = threading.Timer(max(MIN_TIMER, timer["ms"] / 1000), self.fire, args=(tid, timer))
        timer["handle"].daemon = True
        timer["handle"].start()

    def fire(self, tid, timer):
        if self.timers.get(tid) is not timer:
            return  # disabled or replaced while waiting
        if not timer["repeat"]:
            self.timers.pop(tid, None)
        problem = self.call(call="timer", id=tid)
        if problem:
            self.log(f"noa-hyprd: Lua timer: {problem}")
        if timer["repeat"] and self.timers.get(tid) is timer and self.alive():
            self.arm(tid, timer)

    # Events.

    def handles(self, name):
        return bool(self.record) and any(call and call[0] == name for call in (self.record.get("calls") or {}).get("on") or [])

    def events(self, lines):
        """Run the hl.on handlers for a batch of Hyprland socket events."""
        if not self.alive():
            return
        for line in lines:
            kind, _, data = line.partition(">>")
            name = EVENTS.get(kind)
            if not name:
                continue
            queries = Queries(self.get_view())
            address = "0x" + data.split(",")[0] if kind != "fullscreen" else None
            window = queries.window(next((c for c in queries.clients if c["address"] == address), None)) \
                if address else queries.window(queries.active)
            if window:
                self.closed[window["address"]] = window
            if kind == "closewindow":
                window = self.closed.pop(address, None) or {"address": address}
            if not self.handles(name):
                continue
            args = [window]
            if kind == "movewindowv2" and window:
                args.append(dict(window["workspace"]))
            if window is None and kind != "activewindowv2":
                continue
            if DEBUG:
                self.log(f"noa-hyprd: hl.on({name}) for {line}")
            problem = self.call(call="event", name=name, args=args, n=len(args))
            if problem:
                self.log(f"noa-hyprd: hl.on({name}): {problem}")
