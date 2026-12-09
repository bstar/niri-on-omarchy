"""niri's state, described the way Hyprland describes its own.

Hyprland's JSON is what Omarchy's scripts, the real hyprctl and Quickshell's
Hyprland module read, so the field names and types here follow `hyprctl -j`.

Workspace ids. Hyprland numbers workspaces globally; niri gives each output
its own list, named or not:
  - a niri workspace named with a number ("7") is Hyprland workspace 7;
  - one with any other name gets a negative id, as Hyprland's named ones do;
  - an unnamed one gets 1000 + niri's id, and is listed only while it has
    windows or is showing, since Hyprland has no empty unnamed workspaces.
"""

TRANSFORMS = {
    "Normal": 0, "90": 1, "180": 2, "270": 3,
    "Flipped": 4, "Flipped90": 5, "Flipped180": 6, "Flipped270": 7,
}
UNNAMED_BASE = 1000
NAMED_BASE = -1337
SPECIAL_ID = -99


def address(window_id):
    return hex(window_id)


def window_id(addr):
    """niri's window id from a Hyprland address ("0x1f" or "1f"), or None."""
    try:
        return int(addr, 16)
    except (TypeError, ValueError):
        return None


class MonitorIds:
    """Hyprland monitor ids are small numbers that a monitor keeps while it is
    connected. niri has only names, so each name gets the next free number
    the first time it is seen."""

    def __init__(self):
        self.ids = {}

    def get(self, name):
        if name not in self.ids:
            self.ids[name] = len(self.ids)
        return self.ids[name]


def workspace_id(ws):
    name = ws.get("name")
    if name is None:
        return UNNAMED_BASE + ws["id"]
    if name.isascii() and name.isdigit() and int(name) > 0:
        return int(name)
    return NAMED_BASE - ws["id"]


def workspace_name(ws):
    return ws["name"] if ws.get("name") is not None else str(workspace_id(ws))


class View:
    def __init__(self, state, monitor_ids):
        self.state = state
        self.monitor_ids = monitor_ids
        occupied = {w.get("workspace_id") for w in state.windows.values() if not w.get("is_hidden")}
        # niri workspace id -> the niri workspace, for those Hyprland would list.
        self.listed = {
            wid: ws for wid, ws in state.workspaces.items()
            if ws.get("output") and (ws.get("name") is not None or ws.get("is_active") or wid in occupied)
        }
        self.by_hypr_id = {workspace_id(ws): ws for ws in self.listed.values()}
        self.focused_ws = next((ws for ws in state.workspaces.values() if ws.get("is_focused")), None)
        self.focused_output = self.focused_ws.get("output") if self.focused_ws else None
        self.focused_window = next((w for w in state.windows.values() if w.get("is_focused")), None)

    def ws_ref(self, ws):
        if not ws:
            return {"id": -1, "name": ""}
        return {"id": workspace_id(ws), "name": workspace_name(ws)}

    def window_ws_ref(self, window):
        """The workspace Hyprland would report for a window. One that niri is
        hiding is on a special workspace, as far as Hyprland's clients know."""
        if window.get("is_hidden"):
            name = getattr(self.state, "special", {}).get(window["id"], "scratchpad")
            return {"id": SPECIAL_ID if name == "scratchpad" else SPECIAL_ID + 1, "name": "special:" + name}
        return self.ws_ref(self.state.workspaces.get(window.get("workspace_id")))

    def is_fullscreen(self, window):
        """niri doesn't report fullscreen, so it is inferred: a tiled window
        exactly as large as its output."""
        if window.get("is_floating"):
            return False
        ws = self.state.workspaces.get(window.get("workspace_id"))
        logical = (self.state.outputs.get(ws.get("output")) or {}).get("logical") if ws else None
        size = (window.get("layout") or {}).get("window_size")
        return bool(logical and size and list(size) == [logical["width"], logical["height"]])

    def monitors(self, include_disabled=False):
        result = []
        for name in sorted(self.state.outputs, key=self.monitor_ids.get):
            o = self.state.outputs[name]
            logical = o.get("logical")
            if not logical and not include_disabled:
                continue
            mode = o["modes"][o["current_mode"]] if o.get("current_mode") is not None else None
            active = next((ws for ws in self.state.workspaces.values()
                           if ws.get("output") == name and ws.get("is_active")), None)
            physical = o.get("physical_size") or [0, 0]
            result.append({
                "id": self.monitor_ids.get(name),
                "name": name,
                "description": " ".join(p for p in (o.get("make"), o.get("model"), o.get("serial")) if p),
                "make": o.get("make") or "",
                "model": o.get("model") or "",
                "serial": o.get("serial") or "",
                "width": mode["width"] if mode else 0,
                "height": mode["height"] if mode else 0,
                "physicalWidth": physical[0],
                "physicalHeight": physical[1],
                "refreshRate": mode["refresh_rate"] / 1000 if mode else 0,
                "x": logical["x"] if logical else 0,
                "y": logical["y"] if logical else 0,
                "activeWorkspace": self.ws_ref(active),
                "specialWorkspace": {"id": 0, "name": ""},
                "reserved": [0, 0, 0, 0],
                "scale": logical["scale"] if logical else 1.0,
                "transform": TRANSFORMS.get(logical["transform"], 0) if logical else 0,
                "focused": name == self.focused_output,
                "dpmsStatus": bool(logical) and not self.state.screens_off,
                "vrr": bool(o.get("vrr_enabled")),
                "solitary": "0",
                "activelyTearing": False,
                "directScanoutTo": "0",
                "disabled": not logical,
                "currentFormat": "XRGB8888",
                "mirrorOf": "none",
                "availableModes": [
                    f'{m["width"]}x{m["height"]}@{m["refresh_rate"] / 1000:.2f}Hz' for m in o.get("modes", [])
                ],
            })
        return result

    def workspaces(self):
        result = []
        for ws in sorted(self.listed.values(), key=workspace_id):
            windows = [w for w in self.state.windows.values()
                       if w.get("workspace_id") == ws["id"] and not w.get("is_hidden")]
            last = self.state.windows.get(ws.get("active_window_id"))
            result.append(dict(
                self.ws_ref(ws),
                monitor=ws["output"],
                monitorID=self.monitor_ids.get(ws["output"]),
                windows=len(windows),
                hasfullscreen=any(self.is_fullscreen(w) for w in windows),
                lastwindow=address(last["id"]) if last else "0x0",
                lastwindowtitle=(last.get("title") or "") if last else "",
                ispersistent=ws.get("name") is not None,
                tiledLayout="scrolling",
            ))
        return result

    def active_workspace(self):
        if not self.focused_ws:
            return {}
        return next((w for w in self.workspaces() if w["id"] == workspace_id(self.focused_ws)), {})

    def clients(self):
        # Hyprland ranks windows by how recently each had focus, 0 being now.
        def stamp(w):
            t = w.get("focus_timestamp") or {}
            return (t.get("secs", -1), t.get("nanos", 0))
        order = sorted(self.state.windows.values(), key=stamp, reverse=True)
        rank = {w["id"]: i for i, w in enumerate(order)}
        result = []
        for w in sorted(self.state.windows.values(), key=lambda w: w["id"]):
            ws = self.state.workspaces.get(w.get("workspace_id"))
            fullscreen = 2 if self.is_fullscreen(w) else 0
            result.append({
                "address": address(w["id"]),
                "mapped": True,
                "hidden": bool(w.get("is_hidden")),
                "at": [0, 0],
                "size": list((w.get("layout") or {}).get("window_size") or [0, 0]),
                "workspace": self.window_ws_ref(w),
                "floating": bool(w.get("is_floating")),
                "pseudo": False,
                "monitor": self.monitor_ids.get(ws["output"]) if ws and ws.get("output") else -1,
                "class": w.get("app_id") or "",
                "title": w.get("title") or "",
                "initialClass": w.get("app_id") or "",
                "initialTitle": w.get("title") or "",
                "pid": w.get("pid") or -1,
                "xwayland": False,
                "pinned": bool(w.get("is_pinned")),
                "fullscreen": fullscreen,
                "fullscreenClient": fullscreen,
                "grouped": [],
                "tags": sorted(self.state.tags.get(w["id"], ())),
                "swallowing": "0x0",
                "focusHistoryID": rank[w["id"]],
                "inhibitingIdle": False,
                "xdgTag": "",
                "xdgDescription": "",
                "contentType": "none",
            })
        return result

    def active_window(self):
        if not self.focused_window:
            return {}
        addr = address(self.focused_window["id"])
        return next((c for c in self.clients() if c["address"] == addr), {})

    def devices(self):
        names = self.state.layouts.get("names") or []
        idx = self.state.layouts.get("current_idx") or 0
        return {
            "mice": [],
            "keyboards": [{
                "address": "0x0",
                "name": "niri-keyboard",
                "rules": "", "model": "", "variant": "", "options": "",
                "layout": ",".join(names),
                "active_keymap": names[idx] if idx < len(names) else "",
                "active_layout_index": idx,
                "capsLock": False, "numLock": False,
                "main": True,
            }],
            "tablets": [], "touch": [], "switches": [],
        }
