"""The static pass: what Omarchy's Hyprland config asks for, and how much of
it niri can do.

lua/host.lua loads the config against a stand-in that only records. Each
recorded bind is then tried on the daemon's own dispatchers with a niri that
does nothing but take notes, so the answer for a bind is what the daemon
would really do with it:

  niri     it becomes this niri action
  host     it is a Lua function; the bind asks the daemon, which keeps the
           config loaded (luahost.py), to run it
  builtin  niri does this itself, without a bind (dragging with Mod held)
  missing  nothing in niri does this
"""

import json
import os
import re
import subprocess
import sys

from .commands import Commands, Unsupported
from . import niri as niri_module
from . import rules
from .niri import NiriError, State
from .view import MonitorIds, View

HOST = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lua", "host.lua")
ENTRY = "~/.config/hypr/hyprland.lua"

MODS = {"SUPER": "Mod", "SHIFT": "Shift", "CTRL": "Ctrl", "CONTROL": "Ctrl", "ALT": "Alt"}
# Hyprland binds the number row by keycode so that it works in every layout;
# niri binds by the key's name.
CODES = dict({str(10 + i): str((i + 1) % 10) for i in range(10)}, **{"20": "Minus", "21": "Equal", "34": "bracketleft", "35": "bracketright", "49": "grave"})
MOUSE = {"mouse:272": "MouseLeft", "mouse:273": "MouseRight", "mouse:274": "MouseMiddle",
         "mouse:275": "MouseBack", "mouse:276": "MouseForward",
         "mouse_down": "WheelScrollDown", "mouse_up": "WheelScrollUp"}
# niri's recent windows switcher sits on these keys unless its config says
# otherwise, and does what Omarchy binds there: walk the windows, raise one.
SWITCHER_KEYS = ("ALT + TAB", "ALT + SHIFT + TAB")
SWITCHER_DSP = ("window.cycle_next", "window.bring_to_top", "window.alter_zorder")
BUILTIN = {"window.drag": "Mod + left drag moves a window", "window.resize": "Mod + right drag resizes a window"}
# Options of hl.bind that change when a bind fires, which niri can't express.
# "release" is one of them without niri's release-binds patch.
UNSUPPORTED_OPTS = ("long_press", "transparent")


def host_env(features):
    """The environment of the Lua host: it lets the config see the shell's
    global shortcuts only when niri can trigger them."""
    return dict(os.environ, NOA_HYPRD_GLOBAL_SHORTCUTS="1" if "global-shortcuts" in features else "0")


def load(entry=None, lua="lua", features=()):
    """Run the config in the recording host and return what it recorded.
    `features`: the patches the running niri carries."""
    entry = os.path.expanduser(entry or ENTRY)
    try:
        done = subprocess.run([lua, HOST, entry], capture_output=True, text=True, timeout=30, env=host_env(features))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"can't run the Lua host: {e}") from e
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip() or "the Lua host failed")
    return json.loads(done.stdout)


def normal_keys(keys):
    return " + ".join(part.strip().upper() for part in str(keys).split("+"))


def effective(record):
    """The binds left after the config's own hl.unbind calls, in order."""
    steps = [("bind", b) for b in record.get("binds") or []] + [("unbind", u) for u in record.get("unbinds") or []]
    kept = []
    for kind, item in sorted(steps, key=lambda step: step[1]["order"]):
        if kind == "unbind":
            gone = normal_keys(item["keys"])
            kept = [b for b in kept if normal_keys(b["keys"]) != gone]
        else:
            kept.append(item)
    return kept


def niri_key(keys):
    """Hyprland's "SUPER + SHIFT + code:10" as niri's "Mod+Shift+1", or None."""
    parts = [part.strip() for part in str(keys).split("+") if part.strip()]
    if not parts:
        return None
    out = []
    for part in parts[:-1]:
        mod = MODS.get(part.upper())
        if not mod:
            return None
        out.append(mod)
    key = parts[-1]
    if key.upper() in MODS:
        return None  # a modifier on its own; niri binds need a key
    if key.startswith("code:"):
        key = CODES.get(key[5:])
    elif key.lower() in MOUSE:
        key = MOUSE[key.lower()]
    elif key.startswith(("mouse", "switch:")):
        key = None
    elif len(key) > 1 and key.isupper():
        key = key.capitalize()  # RETURN -> Return
    if not key:
        return None
    return "+".join(out + [key])


class Recorder:
    """Stands in for the niri module: notes what would be sent."""

    def __init__(self):
        self.sent = []  # ("action", [words]) or ("request", {Action})

    def action(self, *args, **kw):
        self.sent.append(("action", list(args)))

    def request(self, payload, **kw):
        if isinstance(payload, dict) and "Action" in payload:
            self.sent.append(("request", payload["Action"]))
            return "Handled"
        return ""

    def output(self, name, *args, **kw):
        self.sent.append(("output", [name, *args]))

    def summary(self):
        return "; ".join(" ".join(what) if kind != "request" else json.dumps(what, separators=(",", ":"))
                         for kind, what in self.sent)


def kdl_string(value):
    return json.dumps(str(value), ensure_ascii=False)


# Actions whose argument niri's config takes as a number, not a string.
INDEX_ACTIONS = {"focus-window-in-column", "focus-column", "move-column-to-index"}


def kdl_action(sent, workspaces):
    """What the daemon would send, as the action of a bind in niri's config;
    None when a bind can't say it. `workspaces` maps niri ids to names."""
    if len(sent) != 1:
        return None  # a bind is one action
    kind, what = sent[0]
    if kind == "action":
        name, words, props = what[0], [], []
        rest = what[1:]
        while rest:
            word = rest.pop(0)
            if word == "--":
                words += rest
                break
            if word.startswith("--"):
                if not rest:
                    return None
                props.append(f"{word[2:]}={rest.pop(0)}")
            else:
                words.append(word)
        if name in INDEX_ACTIONS and all(w.isdigit() for w in words):
            return " ".join([name] + words + props)
        return " ".join([name] + [kdl_string(w) for w in words] + props)
    if kind == "request" and len(what) == 1:
        name, args = next(iter(what.items()))
        if name == "ToggleWindowPinned" and args.get("id") is None:
            return "toggle-window-pinned"
        if name == "GlobalShortcut":
            return f'global-shortcut {kdl_string(args["name"])}'
        ref = args.get("reference") or {}
        if "Id" in ref:
            target = workspaces.get(ref["Id"])
            target = kdl_string(target) if target is not None else None
        elif "Name" in ref:
            target = kdl_string(ref["Name"])
        else:
            target = str(ref.get("Index")) if "Index" in ref else None
        if target is None:
            return None
        if name == "FocusWorkspace":
            return f"focus-workspace {target}"
        if name == "MoveWindowToWorkspace" and args.get("window_id") is None:
            return f"move-window-to-workspace {target}" + ("" if args.get("focus", True) else " focus=false")
    return None


class Classifier:
    def __init__(self, state=None):
        self.state = state or State()
        self.ids = MonitorIds()
        self.recorder = Recorder()
        self.commands = Commands(lambda fresh_outputs=False: View(self.state, self.ids),
                                 niri=self.recorder, log=lambda message: None)

    def action(self, action):
        """(status, detail) for a recorded bind action."""
        if not isinstance(action, dict):
            return "missing", "not a dispatcher"
        if action.get("__function"):
            if action.get("command"):
                name, args = "exec_cmd", action["command"]
            else:
                return "host", action.get("expression") or "a Lua function"
        elif "__dsp" in action:
            name, args = action["__dsp"], action.get("args")
        else:
            return "missing", "not a dispatcher"
        if name in BUILTIN and not args:
            return "builtin", BUILTIN[name]
        self.daemon_dispatch = None
        special = None
        if name == "workspace.toggle_special" and isinstance(args, str):
            special = ["togglespecialworkspace", args]
        elif name == "window.move" and isinstance(args, dict) and str(args.get("workspace", "")).startswith("special") \
                and "window" not in args:
            special = ["movetoworkspace" if args.get("follow", True) is not False else "movetoworkspacesilent",
                       str(args["workspace"])]
        if special:
            if "hide-window" not in self.state.features:
                return "missing", "special workspaces (need niri with the hide-window patch)"
            self.daemon_dispatch = special
            return "daemon", "special workspace " + special[1].removeprefix("special:")
        self.recorder.sent = []
        try:
            self.commands.lua(name, args)
        except Unsupported as e:
            return "missing", str(e) or f"hl.dsp.{name}"
        except NiriError as e:
            return "missing", f"hl.dsp.{name}: {e}"
        return "niri", self.recorder.summary()

    def bind(self, bind):
        status, detail = self.action(bind.get("action"))
        action = bind.get("action")
        if isinstance(action, dict) and action.get("__dsp") in SWITCHER_DSP \
                and normal_keys(bind.get("keys")) in SWITCHER_KEYS:
            status, detail = "builtin", "Alt+Tab is niri's recent windows switcher"
        opts = bind.get("opts") if isinstance(bind.get("opts"), dict) else {}
        release = bool(opts.get("release"))
        notes, caveats = [], []
        if release and "release-binds" not in self.state.features:
            notes.append("no 'release' binds in niri (need niri with the release-binds patch)")
        for name in UNSUPPORTED_OPTS:
            if not opts.get(name):
                continue
            if name == "transparent" and release and not notes:
                # The window doesn't see the key go up either; nothing a
                # push-to-talk key needs.
                caveats.append("the key is not passed on to the window")
            else:
                notes.append(f"no '{name}' binds in niri")
        key = niri_key(bind.get("keys"))
        if key is None:
            notes.append("key has no niri name")
        kdl = None
        if status == "host" and key and not release:
            # The daemon runs the function; see Commands.cmd_dispatch.
            kdl = f'spawn "noa-hyprctl" "dispatch" "noabind" {kdl_string(normal_keys(bind.get("keys")))}'
        if status == "daemon" and key:
            kdl = "spawn " + " ".join(kdl_string(word) for word in ["noa-hyprctl", "dispatch"] + self.daemon_dispatch)
        if status == "niri":
            names = {ws["id"]: ws["name"] for ws in self.state.workspaces.values() if ws.get("name") is not None}
            kdl = kdl_action(self.recorder.sent, names)
            if kdl is None:
                notes.append("not one niri action; needs the daemon")
        return {
            "kdl": kdl, "locked": bool(opts.get("locked")), "repeating": bool(opts.get("repeating")),
            "keys": bind.get("keys"), "niri_key": key, "description": opts.get("description") or "",
            "status": status, "detail": detail, "notes": notes, "caveats": caveats, "release": release,
            "ready": status in ("niri", "builtin") and not notes and not caveats,
        }


def try_functions(classifier, binds, entry):
    """Run each Lua function bind once against the note-taking niri. One that
    only asks for things niri can't do would make its key do nothing, and take
    the key from applications, so it counts as missing."""
    from .luahost import LuaHost
    commands = classifier.commands
    host = LuaHost(commands, lambda: View(classifier.state, classifier.ids), entry=entry, log=lambda message: None)
    if not host.start():
        return
    try:
        for b in binds:
            if b["status"] != "host":
                continue
            classifier.recorder.sent, commands.misses = [], {}
            host.call(call="bind", keys=b["keys"])
            if commands.misses and not classifier.recorder.sent:
                b.update(status="missing", kdl=None, ready=False,
                         detail="its Lua only asks for " + ", ".join(k.removeprefix("dispatch ") for k in commands.misses))
    finally:
        host.stop()
        commands.misses = {}


def report(record, state=None, entry=None):
    """`entry`: the config the record came from, to try its Lua functions."""
    classifier = Classifier(state)
    binds = [classifier.bind(b) for b in effective(record)]
    if entry:
        try_functions(classifier, binds, entry)
    counts = {}
    for b in binds:
        counts[b["status"]] = counts.get(b["status"], 0) + 1
    calls = record.get("calls") or {}
    window_rules, tally = rules.window_rules(calls.get("window_rule") or [], classifier.state.features)
    return {
        "window_rules": window_rules, "window_rule_effects": tally,
        "calls": {name: calls.get(name) or [] for name in ("workspace_rule", "monitor")},
        "binds": binds,
        "counts": dict(counts, total=len(binds), ready=sum(b["ready"] for b in binds),
                       unbound=len(record.get("unbinds") or [])),
        "rules": {name: len(calls.get(name) or []) for name in
                  ("window_rule", "layer_rule", "workspace_rule", "monitor", "env", "on", "timer")},
        "problems": record.get("problems") or [],
        "popen": record.get("popen") or [],
    }


def text(rep):
    c = rep["counts"]
    lines = [
        f'{c["total"]} binds ({c["unbound"]} hl.unbind calls applied)',
        f'  {c.get("niri", 0):4}  become a niri action ({c["ready"]} with nothing lost)',
        f'  {c.get("builtin", 0):4}  are built into niri',
        f'  {c.get("host", 0):4}  are Lua functions, run by the daemon',
        f'  {c.get("daemon", 0):4}  are done by the daemon (special workspaces)',
        f'  {c.get("missing", 0):4}  have no niri equivalent',
    ]
    for status, title in (("missing", "No niri equivalent"), ("host", "Lua functions")):
        groups = {}
        for b in rep["binds"]:
            if b["status"] == status:
                kind = re.sub(r"\(.*", "", b["detail"]) if status == "host" else b["detail"]
                groups.setdefault(kind, []).append(b)
        if groups:
            lines += ["", title + ":"]
        for kind, members in sorted(groups.items(), key=lambda g: -len(g[1])):
            sample = ", ".join(str(m["keys"]) for m in members[:3]) + (", ..." if len(members) > 3 else "")
            lines.append(f"  {len(members):4}  {kind}  [{sample}]")
    noted = [b for b in rep["binds"] if b["notes"] or b["caveats"]]
    if noted:
        lines += ["", "Translated with something lost:"]
        lines += [f'        {b["keys"]}: {"; ".join(b["notes"] + b["caveats"])}' for b in noted]
    effects = rep["window_rule_effects"]
    total = {status: sum(found.values()) for status, found in effects.items()}
    lines += ["", f'{len(rep["window_rules"])} window rules with {sum(total.values())} effects',
              f'  {total.get("niri", 0):4}  become niri window rules',
              f'  {total.get("moot", 0):4}  need nothing under niri',
              f'  {total.get("lost", 0):4}  are lost: '
              + ", ".join(f"{name} ({n})" for name, n in sorted(effects.get("lost", {}).items(), key=lambda i: -i[1]))]
    lines += ["", "Also in the config: " + ", ".join(f"{n} {name}" for name, n in rep["rules"].items() if n)]
    for p in rep["problems"]:
        lines.append(f'problem in {p.get("module")}: {p.get("error")}')
    return "\n".join(lines)


def kdl(rep, outputs=None, own_outputs=()):
    """The binds niri can do by itself, as a `binds {}` block for its config.
    Hyprland allows several binds on one key and niri doesn't: the first wins.
    A key's press and its release are two binds."""
    lines, seen, skipped = [], set(), []
    for b in rep["binds"]:
        if not (b["kdl"] and not b["notes"] and b["status"] in ("niri", "host", "daemon")):
            if b["status"] != "builtin":
                skipped.append(b)
            continue
        if (b["niri_key"].lower(), b["release"]) in seen:
            skipped.append(dict(b, notes=["the key already has a bind"]))
            continue
        seen.add((b["niri_key"].lower(), b["release"]))
        props = ["release=true"] if b["release"] else []
        if b["description"]:
            props.append(f'hotkey-overlay-title={kdl_string(b["description"])}')
        if b["locked"]:
            props.append("allow-when-locked=true")
        if not b["repeating"] and not b["release"] and not b["niri_key"].split("+")[-1].startswith(("Mouse", "Wheel")):
            props.append("repeat=false")  # Hyprland binds repeat only when asked to
        lines.append(f'    {" ".join([b["niri_key"]] + props)} {{ {b["kdl"]}; }}')
    out = ["// Generated by `noa-hyprd binds --kdl` from Omarchy's Hyprland config.",
           f"// {len(lines)} binds; {len(skipped)} left out, listed at the end.", "binds {"] + lines + ["}", ""]
    for b in skipped:
        why = "; ".join(b["notes"]) or {"host": "a Lua function", "missing": "no niri equivalent"}.get(b["status"], "")
        out.append(f'// left out: {b["keys"]} ({b["description"] or b["detail"]}): {why}')
    workspaces, _ = rules.workspaces_kdl(rep["calls"]["workspace_rule"])
    outputs, _ = rules.outputs_kdl(rep["calls"]["monitor"], outputs, own_outputs)
    out += ["", "// Monitors and persistent workspaces."] + outputs + workspaces
    out += ["", "// Window rules. Later rules win, as in Hyprland."] + rules.window_rules_kdl(rep["window_rules"])
    return "\n".join(out)


def key_id(key):
    """A niri key, however its modifiers are ordered and cased."""
    parts = str(key).lower().split("+")
    return "+".join(sorted(parts[:-1]) + parts[-1:])


HYPR_MODS = {"SHIFT": 1, "CTRL": 4, "CONTROL": 4, "ALT": 8, "SUPER": 64}


def hypr_binds(rep, native=None):
    """The binds that work in this session, as `hyprctl binds` lists them.
    Left out: the ones niri can't do, so a list of keys doesn't promise any
    that do nothing. `native`: `niriconfig.native_keys`, the keys that
    niri-on-omarchy's defaults keep for a niri action. Those are listed as
    what they do here, which isn't always what Hyprland has on the key.

    Every bind is reported the way Hyprland reports one made from Lua: the
    keys as written and `__lua` for what it runs. Omarchy's keybindings menu
    reads the rest from the config itself."""
    def entry(keys, description, locked=False, release=False, repeating=False):
        parts = [part.strip() for part in str(keys).split("+")]
        return {
            "locked": locked, "mouse": parts[-1].lower().startswith("mouse:"), "release": release,
            "repeat": repeating, "longPress": False, "non_consuming": False,
            "has_description": bool(description),
            "modmask": sum({HYPR_MODS[part.upper()] for part in parts if part.upper() in HYPR_MODS}),
            "submap": "", "submap_universal": False, "key": str(keys), "keycode": 0, "catch_all": False,
            "description": description, "dispatcher": "__lua", "arg": "",
        }

    native = dict(native or {})
    out, seen = [], set()
    for b in rep["binds"]:
        key = b["niri_key"]
        if not key or (key.lower(), b["release"]) in seen:
            continue  # niri has one bind a key; the first is the one it got
        if key_id(key) in native:
            if not b["release"]:
                seen.add((key.lower(), False))
                out.append(entry(b["keys"], native.pop(key_id(key))[1], repeating=True))
            continue
        if b["status"] != "builtin" and not (b["kdl"] and not b["notes"] and b["status"] in ("niri", "host", "daemon")):
            continue
        seen.add((key.lower(), b["release"]))
        out.append(entry(b["keys"], b["description"], b["locked"], b["release"], b["repeating"]))
    for key, description in native.values():  # the ones Hyprland has nothing on
        parts = key.split("+")
        hypr = [{"Mod": "SUPER"}.get(part, part.upper()) for part in parts[:-1]] + [parts[-1].upper()]
        out.append(entry(" + ".join(hypr), description, repeating=True))
    return out


def hypr_binds_text(listed):
    """`hyprctl binds` without -j."""
    out = []
    for b in listed:
        flags = "".join(letter for letter, name in (("l", "locked"), ("r", "release"), ("e", "repeat"), ("m", "mouse")) if b[name])
        out.append(f"bind{flags}\n\tmodmask: {b['modmask']}\n\tsubmap: {b['submap']}\n\tkey: {b['key']}\n"
                   f"\tkeycode: {b['keycode']}\n\tcatchall: {str(b['catch_all']).lower()}\n"
                   f"\tdescription: {b['description']}\n\tdispatcher: {b['dispatcher']}\n\targ: {b['arg']}\n")
    return "\n".join(out)


def session_state():
    """Workspaces and outputs of the running niri, read only; empty without one."""
    state = State()
    try:
        state.apply({"WorkspacesChanged": {"workspaces": niri_module.request("Workspaces")}})
        state.outputs = niri_module.request("Outputs")
        state.features = niri_module.features(niri_module.request("Version"))
    except NiriError:
        pass
    return state


def main(argv):
    as_json, as_kdl = "--json" in argv, "--kdl" in argv
    rest = [a for a in argv if a not in ("--json", "--kdl")]
    if len(rest) > 1 or any(a.startswith("-") for a in rest):
        print("usage: noa-hyprd binds [--json | --kdl] [hyprland.lua]", file=sys.stderr)
        return 2
    try:
        entry = os.path.expanduser(rest[0] if rest else ENTRY)
        state = session_state()
        rep = report(load(entry, features=state.features), state, entry)
    except (RuntimeError, ValueError) as e:
        print(f"noa-hyprd: {e}", file=sys.stderr)
        return 1
    print(json.dumps(rep, indent=2) if as_json else kdl(rep, state.outputs) if as_kdl else text(rep))
    return 0
