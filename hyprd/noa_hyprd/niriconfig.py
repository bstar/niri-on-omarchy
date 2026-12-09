"""The part of niri's config that comes from Omarchy's Hyprland config, kept
in a file that niri's config includes.

`noa-hyprd --session` writes it when it starts and again whenever a file the
Hyprland config is made of changes; niri reloads its config by itself. Besides
what `noa-hyprd binds --kdl` prints, the file sets HYPRLAND_INSTANCE_SIGNATURE
for everything niri spawns, so Omarchy's commands find the daemon.
"""

import os
import re
import subprocess
import tempfile

from . import binds

BIN = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))), "bin")
HYPRCTL = os.path.join(BIN, "noa-hyprctl")


def default_path():
    """Not under XDG_STATE_HOME: niri's config names this file, and has no
    way to ask where that is. NOA_HYPRD_KDL is for a test session, which
    must not write the real session's file."""
    return os.environ.get("NOA_HYPRD_KDL") or os.path.expanduser("~/.local/state/niri-on-omarchy/hyprland.kdl")


def head(signature, version):
    return "\n".join([
        f"// niri: {' '.join(str(version).split())}",
        "// Written by noa-hyprd for this session; edits are overwritten.",
        "environment {",
        f"    HYPRLAND_INSTANCE_SIGNATURE {binds.kdl_string(signature)}",
        "}",
        "",
    ])


DEFAULTS = os.path.join(os.path.dirname(BIN), "share", "niri", "omarchy.kdl")
BIND = re.compile(r"^\s+([A-Za-z0-9_+]+)\s[^{]*\{\s*([a-z-]+)")


key_id = binds.key_id


def native_keys(path=DEFAULTS):
    """The keys this project's own niri defaults bind to a niri action, not to
    a command. Those are niri's way of doing what the Hyprland bind on the
    same key does with a Hyprland-only script, or have no Hyprland
    counterpart, so they stay. By key id: the key as written and what to
    call the bind, its overlay title or else its action."""
    keys, inside = {}, False
    try:
        with open(path) as f:
            for line in f:
                if line.startswith("binds"):
                    inside = True
                elif line.startswith("}"):
                    inside = False
                elif inside and (found := BIND.match(line)) and not found.group(2).startswith("spawn"):
                    title = re.search(r'hotkey-overlay-title="([^"]*)"', line)
                    action = line[line.index("{") + 1:].split(";")[0].replace('"', "").strip()
                    keys[key_id(found.group(1))] = (
                        found.group(1), title.group(1) if title else " ".join([found.group(2).replace("-", " ").capitalize()] + action.split()[1:]))
    except OSError:
        pass
    return keys


def own_outputs(config_dir=None):
    """The outputs the user's own niri config sets."""
    config_dir = config_dir or os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "niri")
    names = set()
    for folder, _, files in os.walk(config_dir):
        for name in files:
            if name.endswith(".kdl"):
                try:
                    with open(os.path.join(folder, name)) as f:
                        names.update(re.findall(r'^\s*output\s+"([^"]+)"', f.read(), re.M))
                except OSError:
                    pass
    return names


def render(signature, version, entry=None, defaults=DEFAULTS, config_dir=None, listed=None):
    """The file's text and the files it was made from. `listed`: a list to
    fill with the binds the session then has, as `hyprctl binds` gives them."""
    entry = os.path.expanduser(entry or binds.ENTRY)
    state = binds.session_state()
    record = binds.load(entry, features=state.features)
    rep = binds.report(record, state, entry)
    kept = native_keys(defaults)
    if listed is not None:
        listed[:] = binds.hypr_binds(rep, kept)
    for b in rep["binds"]:
        if b.get("niri_key") and key_id(b["niri_key"]) in kept:
            b["notes"] = list(b["notes"]) + ["niri-on-omarchy's defaults bind this key to a niri action"]
    text = binds.kdl(rep, state.outputs, own_outputs(config_dir))
    # niri runs binds with its own PATH, which has no reason to hold our bin.
    text = text.replace('spawn "noa-hyprctl" ', f"spawn {binds.kdl_string(HYPRCTL)} ")
    return head(signature, version) + text + "\n", sorted(set(record.get("files") or [entry]) | {defaults})


def running_niri():
    """The binary of the niri this session runs: its socket's name ends in
    its pid. The session's next niri (bin/noa-niri) when that can't be read."""
    try:
        pid = os.path.basename(os.environ.get("NIRI_SOCKET", "")).removesuffix(".sock").rsplit(".", 1)[1]
        exe = os.readlink(f"/proc/{int(pid)}/exe")
        if os.access(exe, os.X_OK):
            return exe
    except (IndexError, ValueError, OSError):
        pass
    return os.path.join(BIN, "noa-niri")


def problem(text, niri=None):
    """What the session's niri says is wrong with the text, or None. A file
    niri can't read would take the whole config down with it, so nothing
    is written unchecked."""
    with tempfile.NamedTemporaryFile("w", suffix=".kdl") as f:
        f.write(text)
        f.flush()
        try:
            done = subprocess.run([niri or running_niri(), "validate", "-c", f.name],
                                  capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired) as e:
            return f"can't run niri validate: {e}"
    if done.returncode == 0:
        return None
    lines = [line.strip() for line in done.stderr.splitlines() if "×" in line]
    return "; ".join(dict.fromkeys(lines[-3:])) or f"niri validate failed ({done.returncode})"


def write(path, text):
    """Replace the file in one step. False if it already said this."""
    try:
        with open(path) as f:
            if f.read() == text:
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, path)
    return True


def stamps(files):
    """What tells a change in the files apart: each one's mtime and size."""
    out = {}
    for name in files:
        try:
            st = os.stat(name)
            out[name] = (st.st_mtime_ns, st.st_size)
        except OSError:
            out[name] = None
    return out
