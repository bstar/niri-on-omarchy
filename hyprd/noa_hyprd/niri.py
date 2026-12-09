"""niri's side: its IPC socket, and the state its event stream describes."""

import json
import os
import re
import socket
import subprocess


class NiriError(Exception):
    pass


def socket_path():
    path = os.environ.get("NIRI_SOCKET")
    if not path:
        raise NiriError("NIRI_SOCKET is not set")
    return path


def request(payload, path=None, timeout=5):
    """Send one request to niri and return what it answered inside "Ok"."""
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(timeout)
            s.connect(path or socket_path())
            s.sendall((json.dumps(payload) + "\n").encode())
            line = s.makefile().readline()
    except OSError as e:
        raise NiriError(str(e)) from e
    try:
        reply = json.loads(line)
    except ValueError as e:
        raise NiriError("niri sent no answer") from e
    if "Ok" not in reply:
        raise NiriError(str(reply.get("Err", reply)))
    ok = reply["Ok"]
    # Queries answer {"Outputs": {...}}; actions answer "Handled".
    if isinstance(ok, dict) and len(ok) == 1:
        return next(iter(ok.values()))
    return ok


def action(*args, timeout=5):
    """Run `niri msg action ...`. niri's command line is its documented
    surface for actions, so it stays right when the JSON form of one changes."""
    try:
        done = subprocess.run(["niri", "msg", "action", *args], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise NiriError(str(e)) from e
    if done.returncode != 0:
        raise NiriError((done.stderr or done.stdout).strip() or "niri refused the action")


def output(name, *args, timeout=5):
    try:
        done = subprocess.run(["niri", "msg", "output", name, *args], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise NiriError(str(e)) from e
    if done.returncode != 0:
        raise NiriError((done.stderr or done.stdout).strip() or "niri refused the output change")


def features(version):
    """The patches a niri carries, from its version: the fork at
    ~/projects/niri ends it with "+noa(hide-window,release-binds)"."""
    found = re.search(r"\+noa\(([^)]*)\)", str(version))
    return {name for name in found.group(1).split(",") if name} if found else set()


class State:
    """What niri's event stream says is true now. The stream opens with the
    whole state (WorkspacesChanged, WindowsChanged, ...) and then sends changes."""

    def __init__(self):
        self.workspaces = {}
        self.windows = {}
        self.layouts = {"names": [], "current_idx": 0}
        self.outputs = {}
        self.config_loads = 0
        # Hyprland's special workspaces, kept by the daemon: niri window id ->
        # the special workspace's name. See Commands.dsp_togglespecialworkspace.
        self.features = set()  # see features()
        self.tags = {}  # Hyprland's window tags, kept by the daemon: window id -> names
        self.special = {}
        self.special_floating = set()
        self.screens_off = False  # by our own dpms dispatch  # those that were floating before they went there
        self.special_seeding = None  # (name, deadline) while a seeded window is awaited

    def apply(self, event):
        """Apply one event. Returns its name, or None for one that isn't used."""
        if not isinstance(event, dict) or len(event) != 1:
            return None
        name, e = next(iter(event.items()))
        handler = getattr(self, "_" + name, None)
        if handler is None:
            return None
        handler(e)
        return name

    def _WorkspacesChanged(self, e):
        self.workspaces = {ws["id"]: ws for ws in e["workspaces"]}

    def _WorkspaceUrgencyChanged(self, e):
        if e["id"] in self.workspaces:
            self.workspaces[e["id"]]["is_urgent"] = e["urgent"]

    def _WorkspaceActivated(self, e):
        target = self.workspaces.get(e["id"])
        if not target:
            return
        for ws in self.workspaces.values():
            if ws.get("output") == target.get("output"):
                ws["is_active"] = False
            if e["focused"]:
                ws["is_focused"] = False
        target["is_active"] = True
        if e["focused"]:
            target["is_focused"] = True

    def _WorkspaceActiveWindowChanged(self, e):
        if e["workspace_id"] in self.workspaces:
            self.workspaces[e["workspace_id"]]["active_window_id"] = e["active_window_id"]

    def _WindowsChanged(self, e):
        self.windows = {w["id"]: w for w in e["windows"]}

    def _WindowOpenedOrChanged(self, e):
        window = e["window"]
        if window.get("is_focused"):
            for w in self.windows.values():
                w["is_focused"] = False
        self.windows[window["id"]] = window

    def _WindowClosed(self, e):
        self.windows.pop(e["id"], None)
        self.tags.pop(e["id"], None)

    def _WindowFocusChanged(self, e):
        for wid, w in self.windows.items():
            w["is_focused"] = wid == e["id"]

    def _WindowFocusTimestampChanged(self, e):
        if e["id"] in self.windows:
            self.windows[e["id"]]["focus_timestamp"] = e["focus_timestamp"]

    def _WindowUrgencyChanged(self, e):
        if e["id"] in self.windows:
            self.windows[e["id"]]["is_urgent"] = e["urgent"]

    def _WindowLayoutsChanged(self, e):
        for wid, layout in e["changes"]:
            if wid in self.windows:
                self.windows[wid]["layout"] = layout

    def _KeyboardLayoutsChanged(self, e):
        self.layouts = e["keyboard_layouts"]

    def _KeyboardLayoutSwitched(self, e):
        self.layouts = dict(self.layouts, current_idx=e["idx"])

    def _ConfigLoaded(self, e):
        self.config_loads += 1
