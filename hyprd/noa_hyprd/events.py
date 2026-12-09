"""Hyprland's event socket (socket2), produced by comparing two views.

niri's events don't map one to one onto Hyprland's, so after each niri event
the daemon takes a snapshot of what Hyprland would report and emits the
events that explain the difference from the last one. Each line is
`NAME>>DATA`, as on Hyprland's .socket2.sock; addresses carry no "0x".
"""

from .view import workspace_id, workspace_name


def snapshot(view):
    state = view.state
    windows = {}
    for w in state.windows.values():
        ref = view.window_ws_ref(w)
        windows[format(w["id"], "x")] = {
            "ws_id": ref["id"],
            "ws_name": ref["name"],
            "class": w.get("app_id") or "",
            "title": w.get("title") or "",
            "floating": bool(w.get("is_floating")),
            "urgent": bool(w.get("is_urgent")),
            "fullscreen": view.is_fullscreen(w),
        }
    active = format(view.focused_window["id"], "x") if view.focused_window else None
    names = state.layouts.get("names") or []
    idx = state.layouts.get("current_idx") or 0
    return {
        "monitors": {
            name: (view.monitor_ids.get(name),
                   " ".join(p for p in (o.get("make"), o.get("model"), o.get("serial")) if p))
            for name, o in state.outputs.items() if o.get("logical")
        },
        "workspaces": {workspace_id(ws): (workspace_name(ws), ws["output"]) for ws in view.listed.values()},
        "windows": windows,
        "focused_ws": view.ws_ref(view.focused_ws) if view.focused_ws else None,
        "focused_mon": view.focused_output,
        "active": active,
        "layout": names[idx] if idx < len(names) else "",
        "config_loads": state.config_loads,
    }


def diff(old, new):
    """The Hyprland events that turn `old` into `new`, in the order Hyprland
    would send them: things appear, then change, then focus moves, then go."""
    if old is None:
        return []
    out = []

    for name, (mid, desc) in new["monitors"].items():
        if name not in old["monitors"]:
            out += [f"monitoradded>>{name}", f"monitoraddedv2>>{mid},{name},{desc}"]

    for wid, (name, mon) in new["workspaces"].items():
        before = old["workspaces"].get(wid)
        if before is None:
            out += [f"createworkspace>>{name}", f"createworkspacev2>>{wid},{name}"]
        elif before[1] != mon:
            out += [f"moveworkspace>>{name},{mon}", f"moveworkspacev2>>{wid},{name},{mon}"]
        elif before[0] != name:
            out.append(f"renameworkspace>>{wid},{name}")

    for addr, w in new["windows"].items():
        before = old["windows"].get(addr)
        if before is None:
            out.append(f'openwindow>>{addr},{w["ws_name"]},{w["class"]},{w["title"]}')
            continue
        if before["ws_id"] != w["ws_id"]:
            out += [f'movewindow>>{addr},{w["ws_name"]}', f'movewindowv2>>{addr},{w["ws_id"]},{w["ws_name"]}']
        if before["title"] != w["title"]:
            out += [f"windowtitle>>{addr}", f'windowtitlev2>>{addr},{w["title"]}']
        if before["floating"] != w["floating"]:
            out.append(f'changefloatingmode>>{addr},{int(w["floating"])}')
        if w["urgent"] and not before["urgent"]:
            out.append(f"urgent>>{addr}")

    ws = new["focused_ws"]
    if ws and new["focused_mon"] and new["focused_mon"] != old["focused_mon"]:
        out += [f'focusedmon>>{new["focused_mon"]},{ws["name"]}', f'focusedmonv2>>{new["focused_mon"]},{ws["id"]}']
    if ws and ws != old["focused_ws"]:
        out += [f'workspace>>{ws["name"]}', f'workspacev2>>{ws["id"]},{ws["name"]}']

    if new["active"] != old["active"]:
        w = new["windows"].get(new["active"]) if new["active"] else None
        out += [f'activewindow>>{w["class"]},{w["title"]}' if w else "activewindow>>,",
                f'activewindowv2>>{new["active"] or ""}']

    def fullscreen(snap):
        w = snap["windows"].get(snap["active"]) if snap["active"] else None
        return bool(w and w["fullscreen"])
    if fullscreen(new) != fullscreen(old):
        out.append(f"fullscreen>>{int(fullscreen(new))}")

    for addr in old["windows"]:
        if addr not in new["windows"]:
            out.append(f"closewindow>>{addr}")

    for wid, (name, _) in old["workspaces"].items():
        if wid not in new["workspaces"]:
            out += [f"destroyworkspace>>{name}", f"destroyworkspacev2>>{wid},{name}"]

    for name, (mid, desc) in old["monitors"].items():
        if name not in new["monitors"]:
            out += [f"monitorremoved>>{name}", f"monitorremovedv2>>{mid},{name},{desc}"]

    if new["layout"] != old["layout"]:
        out.append(f'activelayout>>niri-keyboard,{new["layout"]}')
    if new["config_loads"] != old["config_loads"]:
        out.append("configreloaded>>")
    return out
