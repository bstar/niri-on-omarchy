"""Window rules, workspaces and monitors from the recorded Hyprland config,
as niri config.

niri decides most of these when a window opens, from its own config file, so
unlike binds there is no daemon in between: a rule either has a niri spelling
or it is lost. Each effect of each rule ends up as one of

  niri   written into a window-rule
  moot   nothing to do: niri behaves that way anyway, or has no such feature
         to switch off (blur, dimming, Hyprland plugins)
  lost   niri can't do it
"""

import json
import re

# Effects with nothing to translate.
MOOT = {
    "center": "floating windows open centered",
    "no_blur": "no blur to turn off", "no_dim": "no dimming to turn off",
    "decorate": "Hyprland decorations", "hyprbars:no_bar": "Hyprland plugin",
    "suppress_event": "niri windows don't resize themselves on request",
}
MATCH_KEYS = {"class": "app-id", "title": "title"}


def string(value):
    return json.dumps(str(value), ensure_ascii=False)


def whole(regex):
    """Hyprland matches the whole string, niri any part of it."""
    return string(f"^(?:{regex})$")


def criteria(match):
    """A Hyprland match table as niri match properties, or (None, why)."""
    out = {}
    for key, value in match.items():
        if isinstance(value, str) and value.startswith("negative:"):
            return None, f"negative match on {key}"
        if key in MATCH_KEYS:
            out[MATCH_KEYS[key]] = whole(value)
        elif key == "float" and isinstance(value, bool):
            out["is-floating"] = "true" if value else "false"
        elif key == "fullscreen" and value is False:
            continue
        else:
            return None, f"match on {key}"
    return out, None


def merge(a, b):
    """Both sets of criteria at once; None if they test the same property."""
    if set(a) & set(b):
        return None
    return dict(a, **b)


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def effect(key, value, features=()):
    """(status, niri lines or reason) for one effect of a rule. `features`:
    the patches the running niri carries."""
    if key in MOOT:
        return "moot", MOOT[key]
    if key == "float" and value is True:
        return "niri", ["open-floating true"]
    if key == "pin" and value is True and "pin-window" in features:
        return "niri", ["open-pinned true"]
    if key == "idle_inhibit" and value in ("none", "always", "focus", "fullscreen") and "idle-inhibit" in features:
        return "niri", ['idle-inhibit "%s"' % ("off" if value == "none" else value)]
    if key == "tile" and value is True:
        return "niri", ["open-floating false"]
    if key == "fullscreen" and value is True:
        return "niri", ["open-fullscreen true"]
    if key == "maximize" and value is True:
        return "niri", ["open-maximized true"]
    if key == "size" and isinstance(value, list) and len(value) == 2 and all(number(v) and v > 0 for v in value):
        return "niri", [f"default-column-width {{ fixed {int(value[0])}; }}",
                        f"default-window-height {{ fixed {int(value[1])}; }}"]
    if key == "workspace" and re.fullmatch(r"(name:)?[\w-]+( silent)?", str(value)):
        name = str(value).split()[0].removeprefix("name:")
        if name != "special":
            return "niri", [f"open-on-workspace {string(name)}"] + (["open-focused false"] if " silent" in str(value) else [])
    if key == "opacity":
        first = str(value).split()[0]
        if re.fullmatch(r"[01](\.\d+)?", first):
            return "niri", [f"opacity {first}"]  # niri has one value; Hyprland's is the focused one
    if key == "border_size" and value == 0:
        return "niri", ["border { off; }", "focus-ring { off; }"]
    if key == "no_shadow" and value is True:
        return "niri", ["shadow { off; }"]
    if key == "rounding" and number(value):
        return "niri", [f"geometry-corner-radius {int(value)}", "clip-to-geometry true"]
    if key == "no_screen_share" and value is True:
        return "niri", ['block-out-from "screencast"']
    if key in ("no_initial_focus", "no_focus") and value is True:
        return "niri", ["open-focused false"]
    return "lost", f"{key} = {json.dumps(value)}"


def window_rules(calls, features=()):
    """Returns (rules, tally). Each rule: {"matches", "excludes", "lines",
    "lost", "source"}; tally counts effects by status and name."""
    rules = [call[0] for call in calls if call and isinstance(call[0], dict)]
    # Hyprland rules can tag windows and other rules match the tag. niri has
    # no tags, so a rule on a tag becomes a rule on what earned the tag.
    tags = {}
    for rule in rules:
        tag = rule.get("tag")
        if isinstance(tag, str) and tag[:1] in "+-":
            found, _ = criteria({k: v for k, v in (rule.get("match") or {}).items() if k != "tag"})
            tags.setdefault(tag[1:], {"+": [], "-": []})[tag[0]].append(found)

    out, tally = [], {}

    def count(status, key):
        tally.setdefault(status, {})
        tally[status][key] = tally[status].get(key, 0) + 1

    for rule in rules:
        match = dict(rule.get("match") or {})
        effects = {k: v for k, v in rule.items() if k not in ("match", "name", "tag")}
        if not effects:
            continue
        tag = match.pop("tag", None)
        own, why = criteria(match)
        matches, excludes, missed = [], [], None
        if own is None:
            pass
        elif tag is None:
            matches = [own]
        elif tag in tags and any(tags[tag]["+"]):
            earners = tags[tag]["+"]
            matches = [merge(own, earned) for earned in earners if earned]
            excludes = [e for e in tags[tag]["-"] if e]
            if None in matches:
                matches, why = [], f"tag {tag} and the rule test the same property"
            elif not all(earners):
                # Some ways to earn the tag (content type, say) are invisible
                # to niri; the rule still holds for the rest.
                missed = f"tag {tag}: {len(earners) - len(matches)} of {len(earners)} rules that set it can't be matched"
        elif tag in tags:
            why = f"tag {tag} is set by something niri can't match"
        else:
            why = f"no rule sets tag {tag}"
        lines, lost = [], []
        for key, value in sorted(effects.items()):
            status, result = effect(key, value, features)
            if status == "niri" and not matches:
                status, result = "lost", f"{key}: {why}"
            count(status, key)
            if status == "niri":
                lines += [line for line in result if line not in lines]
            elif status == "lost":
                lost.append(result)
        if missed and lines:
            lost.append(missed)
        out.append({"matches": matches, "excludes": excludes, "lines": lines, "lost": lost, "source": rule})
    return out, tally


def window_rules_kdl(rules):
    blocks = []
    for rule in rules:
        if not rule["lines"]:
            continue
        body = [f'    match {" ".join(f"{k}={v}" for k, v in sorted(m.items()))}'.rstrip() for m in rule["matches"]]
        body += [f'    exclude {" ".join(f"{k}={v}" for k, v in sorted(m.items()))}' for m in rule["excludes"]]
        body += ["    " + line for line in rule["lines"]]
        if rule["lost"]:
            body.insert(0, "    // lost: " + "; ".join(rule["lost"]))
        blocks.append("window-rule {\n" + "\n".join(body) + "\n}")
    return blocks


def workspaces_kdl(calls):
    """Hyprland's persistent workspaces as niri's named ones."""
    found, lost = {}, 0  # a later rule for the same workspace replaces the earlier
    for call in calls:
        rule = call[0] if call and isinstance(call[0], dict) else {}
        name = str(rule.get("workspace", ""))
        if rule.get("persistent") and re.fullmatch(r"(name:)?[\w-]+", name):
            found[name.removeprefix("name:")] = rule.get("monitor")
        else:
            lost += 1
    lines = [f"workspace {string(name)}" + (f" {{ open-on-output {string(monitor)}; }}" if monitor else "")
             for name, monitor in found.items()]
    return lines, lost


def output_mode(mode, known):
    """Hyprland's mode as niri takes it. niri matches the refresh rate to
    three decimals and falls back to the preferred mode otherwise, so the
    rate is kept only as one of the modes niri lists for the output."""
    size, _, rate = mode.partition("@")
    if not rate or not known:
        return size  # niri picks the highest rate at that size
    width, height = (int(n) for n in size.split("x"))
    rates = [m["refresh_rate"] for m in known.get("modes", []) if (m["width"], m["height"]) == (width, height)]
    best = min(rates, key=lambda r: abs(r - float(rate) * 1000), default=None)
    if best is None or abs(best - float(rate) * 1000) > 500:
        return size
    return f"{size}@{best / 1000:.3f}"


def outputs_kdl(calls, known=None, own=()):
    """`known` is niri's Outputs answer, when a session runs. `own` are the
    outputs the user's niri config sets: niri takes the first block it reads
    for an output, and the generated file is read first."""
    blocks, lost = [], 0
    own = {str(n).lower() for n in own}
    for call in calls:
        rule = call[0] if call and isinstance(call[0], dict) else {}
        name = rule.get("output")
        if not name:
            lost += 1  # Hyprland's rule for any other monitor; niri's defaults do that
            continue
        if str(name).lower() in own:
            blocks.append(f"// left out: output {string(name)}: your niri config sets it")
            continue
        if rule.get("disabled"):
            blocks.append(f"output {string(name)} {{ off; }}")
            continue
        body = []
        if re.fullmatch(r"\d+x\d+(@[\d.]+)?", str(rule.get("mode", ""))):
            body.append(f'mode {string(output_mode(str(rule["mode"]), (known or {}).get(name)))}')
        if number(rule.get("scale")):
            body.append(f'scale {rule["scale"]}')
        position = re.fullmatch(r"(-?\d+)x(-?\d+)", str(rule.get("position", "")))
        if position:
            body.append(f"position x={position.group(1)} y={position.group(2)}")
        blocks.append(f"output {string(name)} {{ " + "; ".join(body) + "; }" if body else f"output {string(name)} {{ }}")
    return blocks, lost
