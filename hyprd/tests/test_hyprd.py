"""Run from the project root: PYTHONPATH=hyprd python3 -m unittest discover -s hyprd/tests"""

import copy
import json
import unittest

from noa_hyprd.commands import Commands, split_request
from noa_hyprd.events import diff, snapshot
from noa_hyprd.niri import NiriError, State
from noa_hyprd.view import MonitorIds, View


def output(name, x, width=1920, height=1080):
    return {
        "name": name, "make": "Make", "model": "Model", "serial": name + "-serial",
        "physical_size": [600, 340],
        "modes": [{"width": width, "height": height, "refresh_rate": 59997, "is_preferred": True}],
        "current_mode": 0, "vrr_enabled": False,
        "logical": {"x": x, "y": 0, "width": width, "height": height, "scale": 1.0, "transform": "Normal"},
    }


def ws(id, idx, name, output, active=False, focused=False, window=None):
    return {"id": id, "idx": idx, "name": name, "output": output, "is_urgent": False,
            "is_active": active, "is_focused": focused, "active_window_id": window}


def win(id, app, title, workspace, focused=False, floating=False, size=(900, 1000), secs=0):
    return {"id": id, "title": title, "app_id": app, "pid": 1000 + id, "workspace_id": workspace,
            "is_focused": focused, "is_floating": floating, "is_urgent": False,
            "layout": {"window_size": list(size)}, "focus_timestamp": {"secs": secs, "nanos": 0}}


def start():
    """Two outputs. DP-1 has workspaces "1" (focused, two windows), "2" and
    an empty unnamed one; HDMI-1 has "11" (showing), "web" and an unnamed
    one holding a window."""
    state = State()
    state.outputs = {"DP-1": output("DP-1", 0), "HDMI-1": output("HDMI-1", 1920)}
    state.apply({"WorkspacesChanged": {"workspaces": [
        ws(1, 1, "1", "DP-1", active=True, focused=True, window=31),
        ws(2, 2, "2", "DP-1"),
        ws(3, 3, None, "DP-1"),
        ws(11, 1, "11", "HDMI-1", active=True),
        ws(12, 2, "web", "HDMI-1"),
        ws(13, 3, None, "HDMI-1", window=40),
    ]}})
    state.apply({"WindowsChanged": {"windows": [
        win(31, "kitty", "shell", 1, focused=True, secs=30),
        win(32, "zen", "Docs", 1, secs=20),
        win(40, "mpv", "film", 13, secs=10),
    ]}})
    state.apply({"KeyboardLayoutsChanged": {"keyboard_layouts": {"names": ["English (US)", "German"], "current_idx": 0}}})
    ids = MonitorIds()
    for name in sorted(state.outputs):
        ids.get(name)
    return state, ids


class FakeNiri:
    def __init__(self):
        self.calls = []

    def request(self, payload):
        self.calls.append(("request", payload))
        return "26.04" if payload == "Version" else "Handled"

    def action(self, *args):
        self.calls.append(("action", *args))

    def output(self, *args):
        self.calls.append(("output", *args))


class Harness(unittest.TestCase):
    def setUp(self):
        self.state, self.ids = start()
        self.niri = FakeNiri()
        self.logged = []
        self.commands = Commands(lambda fresh_outputs=False: View(self.state, self.ids),
                                 niri=self.niri, log=self.logged.append)

    def view(self):
        return View(self.state, self.ids)

    def events(self, *niri_events):
        before = snapshot(self.view())
        for event in niri_events:
            self.assertIsNotNone(self.state.apply(copy.deepcopy(event)), event)
        return diff(before, snapshot(self.view()))


class Views(Harness):
    def test_workspace_ids_follow_names(self):
        listed = {w["id"]: w for w in self.view().workspaces()}
        self.assertEqual(sorted(listed), [-1349, 1, 2, 11, 1013])
        self.assertEqual(listed[-1349]["name"], "web")
        self.assertEqual(listed[1013]["name"], "1013")
        self.assertNotIn(1003, listed, "an empty unnamed workspace isn't one Hyprland would have")
        self.assertEqual(listed[1]["windows"], 2)
        self.assertEqual(listed[1]["lastwindow"], "0x1f")
        self.assertEqual(listed[11]["monitorID"], 1)
        self.assertTrue(listed[2]["ispersistent"])
        self.assertFalse(listed[1013]["ispersistent"])

    def test_monitors(self):
        mons = self.view().monitors()
        self.assertEqual([(m["id"], m["name"], m["focused"]) for m in mons],
                         [(0, "DP-1", True), (1, "HDMI-1", False)])
        self.assertEqual(mons[0]["activeWorkspace"], {"id": 1, "name": "1"})
        self.assertEqual(mons[1]["x"], 1920)
        self.assertAlmostEqual(mons[0]["refreshRate"], 59.997)
        self.assertEqual(mons[0]["availableModes"], ["1920x1080@60.00Hz"])

    def test_disabled_monitor_only_listed_with_all(self):
        self.state.outputs["HDMI-1"]["logical"] = None
        self.assertEqual([m["name"] for m in self.view().monitors()], ["DP-1"])
        both = self.view().monitors(True)
        self.assertEqual([(m["name"], m["disabled"]) for m in both], [("DP-1", False), ("HDMI-1", True)])

    def test_monitor_keeps_its_id_when_another_leaves(self):
        del self.state.outputs["DP-1"]
        self.assertEqual(self.view().monitors()[0]["id"], 1)

    def test_clients(self):
        clients = {c["address"]: c for c in self.view().clients()}
        self.assertEqual(sorted(clients), ["0x1f", "0x20", "0x28"])
        self.assertEqual(clients["0x1f"]["workspace"], {"id": 1, "name": "1"})
        self.assertEqual(clients["0x28"]["workspace"], {"id": 1013, "name": "1013"})
        self.assertEqual(clients["0x28"]["monitor"], 1)
        self.assertEqual([clients[a]["focusHistoryID"] for a in ("0x1f", "0x20", "0x28")], [0, 1, 2])
        self.assertEqual(self.view().active_window()["class"], "kitty")

    def test_fullscreen_is_inferred_from_size(self):
        self.state.windows[32]["layout"]["window_size"] = [1920, 1080]
        clients = {c["address"]: c for c in self.view().clients()}
        self.assertEqual(clients["0x20"]["fullscreen"], 2)
        self.assertEqual(clients["0x1f"]["fullscreen"], 0)
        self.assertTrue(self.view().active_workspace()["hasfullscreen"])

    def test_no_focus(self):
        self.state.apply({"WindowFocusChanged": {"id": None}})
        self.assertEqual(self.view().active_window(), {})


class Events(Harness):
    def test_first_snapshot_is_silent(self):
        self.assertEqual(diff(None, snapshot(self.view())), [])

    def test_switch_workspace_on_same_monitor(self):
        self.assertEqual(self.events({"WorkspaceActivated": {"id": 2, "focused": True}}),
                         ["workspace>>2", "workspacev2>>2,2"])

    def test_focus_other_monitor(self):
        self.assertEqual(self.events({"WorkspaceActivated": {"id": 11, "focused": True}}),
                         ["focusedmon>>HDMI-1,11", "focusedmonv2>>HDMI-1,11", "workspace>>11", "workspacev2>>11,11"])

    def test_showing_an_unnamed_workspace_creates_it(self):
        self.assertEqual(self.events({"WorkspaceActivated": {"id": 3, "focused": True}}),
                         ["createworkspace>>1003", "createworkspacev2>>1003,1003",
                          "workspace>>1003", "workspacev2>>1003,1003"])
        self.assertEqual(self.events({"WorkspaceActivated": {"id": 1, "focused": True}}),
                         ["workspace>>1", "workspacev2>>1,1",
                          "destroyworkspace>>1003", "destroyworkspacev2>>1003,1003"])

    def test_window_opens_focused(self):
        self.assertEqual(self.events({"WindowOpenedOrChanged": {"window": win(50, "foot", "new", 1, focused=True)}}),
                         ["openwindow>>32,1,foot,new", "activewindow>>foot,new", "activewindowv2>>32"])

    def test_window_changes(self):
        moved = win(32, "zen", "Docs 2", 2, floating=True, secs=20)
        self.assertEqual(self.events({"WindowOpenedOrChanged": {"window": moved}}),
                         ["movewindow>>20,2", "movewindowv2>>20,2,2",
                          "windowtitle>>20", "windowtitlev2>>20,Docs 2", "changefloatingmode>>20,1"])

    def test_window_closes_and_focus_moves(self):
        self.assertEqual(self.events({"WindowClosed": {"id": 31}}, {"WindowFocusChanged": {"id": 32}}),
                         ["activewindow>>zen,Docs", "activewindowv2>>20", "closewindow>>1f"])

    def test_focus_lost(self):
        self.assertEqual(self.events({"WindowFocusChanged": {"id": None}}), ["activewindow>>,", "activewindowv2>>"])

    def test_urgent_layout_and_reload(self):
        self.assertEqual(self.events({"WindowUrgencyChanged": {"id": 40, "urgent": True}}), ["urgent>>28"])
        self.assertEqual(self.events({"KeyboardLayoutSwitched": {"idx": 1}}), ["activelayout>>niri-keyboard,German"])
        self.assertEqual(self.events({"ConfigLoaded": {"failed": False}}), ["configreloaded>>"])

    def test_fullscreen(self):
        self.assertEqual(self.events({"WindowLayoutsChanged": {"changes": [[31, {"window_size": [1920, 1080]}]]}}),
                         ["fullscreen>>1"])

    def test_monitor_removed(self):
        before = snapshot(self.view())
        del self.state.outputs["HDMI-1"]
        self.state.apply({"WorkspacesChanged": {"workspaces": [
            ws(1, 1, "1", "DP-1", active=True, focused=True, window=31), ws(2, 2, "2", "DP-1"),
            ws(11, 3, "11", "DP-1"), ws(12, 4, "web", "DP-1"), ws(13, 5, None, "DP-1", window=40), ws(3, 6, None, "DP-1"),
        ]}})
        self.assertEqual(diff(before, snapshot(self.view())), [
            "moveworkspace>>11,DP-1", "moveworkspacev2>>11,11,DP-1",
            "moveworkspace>>web,DP-1", "moveworkspacev2>>-1349,web,DP-1",
            "moveworkspace>>1013,DP-1", "moveworkspacev2>>1013,1013,DP-1",
            "monitorremoved>>HDMI-1", "monitorremovedv2>>1,HDMI-1,Make Model HDMI-1-serial",
        ])

    def test_unknown_event_is_ignored(self):
        self.assertIsNone(self.state.apply({"SomethingNew": {"x": 1}}))


class Requests(Harness):
    def test_split(self):
        self.assertEqual(split_request("j/monitors all"), [("j", "monitors all")])
        self.assertEqual(split_request("/dispatch exec /usr/bin/foo --bar"), [("", "dispatch exec /usr/bin/foo --bar")])
        self.assertEqual(split_request("[[BATCH]]j/monitors;j/workspaces"), [("j", "monitors"), ("j", "workspaces")])
        self.assertEqual(split_request("dispatch exec a/b"), [("", "dispatch exec a/b")])

    def test_queries_are_json(self):
        self.assertEqual(len(json.loads(self.commands.handle("j/monitors"))), 2)
        self.assertEqual(json.loads(self.commands.handle("j/activeworkspace"))["id"], 1)
        self.assertEqual(json.loads(self.commands.handle("j/activewindow"))["address"], "0x1f")
        self.assertEqual(json.loads(self.commands.handle("j/devices"))["keyboards"][0]["active_keymap"], "English (US)")
        self.assertEqual(json.loads(self.commands.handle("j/version"))["tag"], "niri 26.04")

    def test_binds_answers_what_the_daemon_generated(self):
        from noa_hyprd import binds
        self.commands.binds = binds.hypr_binds({"binds": []}, {"mod+o": ("Mod+O", "Overview")})
        self.assertEqual(json.loads(self.commands.handle("j/binds"))[0]["key"], "SUPER + O")
        self.assertTrue(self.commands.handle("binds").startswith("binde\n\tmodmask: 64\n"), "niri repeats a bind unless told not to")
        self.commands.binds = []
        self.assertEqual(self.commands.handle("j/binds"), "[]")

    def test_batch(self):
        parts = self.commands.handle("[[BATCH]]j/workspaces;j/clients").split("\n\n\n")
        self.assertEqual([len(json.loads(p)) for p in parts], [5, 3])

    def run_dispatch(self, command):
        self.niri.calls.clear()
        answer = self.commands.handle("/dispatch " + command)
        return answer, self.niri.calls

    def test_focus_and_close_window(self):
        self.assertEqual(self.run_dispatch("focuswindow address:0x20"), ("ok", [("action", "focus-window", "--id", "32")]))
        self.assertEqual(self.run_dispatch("focuswindow class:mp.")[1], [("action", "focus-window", "--id", "40")])
        self.assertEqual(self.run_dispatch("closewindow address:0x28")[1], [("action", "close-window", "--id", "40")])
        self.assertEqual(self.run_dispatch("killactive")[1], [("action", "close-window")])
        self.assertEqual(self.run_dispatch("focuswindow address:0x99"), ("niri: no such window: address:0x99", []))
        self.assertEqual(self.run_dispatch("focuswindow class:nothing")[0], "niri: no such window: class:nothing")

    def test_workspace(self):
        focus = lambda ref: [("request", {"Action": {"FocusWorkspace": {"reference": ref}}})]
        self.assertEqual(self.run_dispatch("workspace 11"), ("ok", focus({"Id": 11})))
        self.assertEqual(self.run_dispatch("workspace name:web")[1], focus({"Id": 12}))
        self.assertEqual(self.run_dispatch("workspace 1013")[1], focus({"Id": 13}))
        self.assertEqual(self.run_dispatch("workspace 7")[1], focus({"Index": 7}))
        self.assertEqual(self.run_dispatch("workspace m+1")[1], [("action", "focus-workspace-down")])
        self.assertEqual(self.run_dispatch("workspace -2")[1], [("action", "focus-workspace-up")] * 2)
        self.assertEqual(self.run_dispatch("workspace previous")[1], [("action", "focus-workspace-previous")])

    def test_move_to_workspace(self):
        move = lambda wid, ref, focus: [("request", {"Action": {"MoveWindowToWorkspace": {
            "window_id": wid, "reference": ref, "focus": focus}}})]
        self.assertEqual(self.run_dispatch("movetoworkspace 2"), ("ok", move(None, {"Id": 2}, True)))
        self.assertEqual(self.run_dispatch("movetoworkspacesilent 11,address:0x20")[1], move(32, {"Id": 11}, False))

    def test_other_dispatchers(self):
        self.assertEqual(self.run_dispatch("togglefloating")[1], [("action", "toggle-window-floating")])
        self.assertEqual(self.run_dispatch("fullscreen 0")[1], [("action", "fullscreen-window")])
        self.assertEqual(self.run_dispatch("fullscreen 1")[1], [("action", "maximize-column")])
        self.assertEqual(self.run_dispatch("movefocus l")[1], [("action", "focus-column-left")])
        self.assertEqual(self.run_dispatch("movefocus d")[1], [("action", "focus-window-down")])
        self.assertEqual(self.run_dispatch("movewindow r")[1], [("action", "move-column-right")])
        self.assertEqual(self.run_dispatch("movewindow mon:HDMI-1")[1], [("action", "move-window-to-monitor", "HDMI-1")])
        self.assertEqual(self.run_dispatch("focusmonitor 1")[1], [("action", "focus-monitor", "HDMI-1")])
        self.assertEqual(self.run_dispatch("focusmonitor l")[1], [("action", "focus-monitor-left")])
        self.assertEqual(self.run_dispatch("exec [float] kitty -e top")[1], [("action", "spawn-sh", "--", "kitty -e top")])
        self.assertEqual(self.run_dispatch("dpms off")[1], [("action", "power-off-monitors")])
        self.assertFalse(any(m["dpmsStatus"] for m in self.view().monitors()))
        # Omarchy's idle and lock ask in Lua.
        self.assertEqual(self.run_dispatch('hl.dsp.dpms({ action = "enable" })')[1], [("action", "power-on-monitors")])
        self.assertTrue(all(m["dpmsStatus"] for m in self.view().monitors()))
        self.assertEqual(self.run_dispatch('hl.dsp.dpms({ action = "disable" })')[1], [("action", "power-off-monitors")])
        self.run_dispatch("dpms on")

    def test_lua_dispatch(self):
        focus = lambda ref: [("request", {"Action": {"FocusWorkspace": {"reference": ref}}})]
        self.assertEqual(self.run_dispatch('hl.dsp.focus({ workspace = "11" })'), ("ok", focus({"Id": 11})))
        self.assertEqual(self.run_dispatch('hl.dsp.focus({window = hl.get_window("address:0x20")})')[1],
                         [("action", "focus-window", "--id", "32")])
        self.assertEqual(self.run_dispatch('hl.dsp.focus({ monitor = "HDMI-1" })')[1],
                         [("action", "focus-monitor", "HDMI-1")])
        self.assertEqual(self.run_dispatch('hl.dsp.window.move({ workspace = "2", window = "address:0x28", follow = false })')[1],
                         [("request", {"Action": {"MoveWindowToWorkspace": {
                             "window_id": 40, "reference": {"Id": 2}, "focus": False}}})])
        self.assertEqual(self.run_dispatch("hl.dsp.window.close()")[1], [("action", "close-window")])
        self.assertEqual(self.run_dispatch('hl.dsp.exec_cmd("kitty -e top")')[1],
                         [("action", "spawn-sh", "--", "kitty -e top")])

    def test_lua_dispatch_without_a_niri_equivalent(self):
        answer, calls = self.run_dispatch('hl.dsp.window.set_prop({ prop = "no_anim", value = "1", window = "address:0x20" })')
        self.assertEqual((answer, calls), ("hl.dsp.window.set_prop with prop, value, window", []))
        self.assertEqual(self.run_dispatch('hl.dsp.group.lock()')[0], "hl.dsp.group.lock")
        self.assertEqual(self.run_dispatch('os.execute("id")')[0], "needs the Lua host")
        self.assertIn("unexpected symbol", self.run_dispatch("hl.dsp.focus({")[0])
        self.assertEqual(sorted(self.commands.misses), ["dispatch hl.dsp.focus", "dispatch hl.dsp.group.lock",
                                                        "dispatch hl.dsp.window.set_prop",
                                                        "dispatch os.execute(\"id\")"])
        self.assertEqual(self.niri.calls, [])

    def test_layout_and_monitor_power(self):
        self.assertEqual(self.commands.handle("/switchxkblayout all next"), "ok")
        self.assertEqual(self.commands.handle("/switchxkblayout all sideways"), "invalid arg 2")
        self.assertEqual(self.commands.handle("/keyword monitor HDMI-1,disable"), "ok")
        self.assertEqual(self.commands.handle("/keyword monitor HDMI-1,preferred,auto,1"), "ok")
        self.assertEqual(self.niri.calls, [("action", "switch-layout", "next"),
                                           ("output", "HDMI-1", "off"), ("output", "HDMI-1", "on")])

    def hide(self, wid, hidden=True):
        """What patched niri reports after hide-window or show-window."""
        self.state.windows[wid]["is_hidden"] = hidden
        if hidden:
            self.state.windows[wid].update(is_floating=True, is_focused=False)

    def test_pin_toggles_and_is_reported(self):
        self.assertIn("pin-window patch", self.run_dispatch("pin")[0])
        self.state.features = {"pin-window"}
        toggle = lambda wid: ("request", {"Action": {"ToggleWindowPinned": {"id": wid}}})
        self.assertEqual(self.run_dispatch("pin"), ("ok", [toggle(None)]))
        self.assertEqual(self.run_dispatch('hl.dsp.window.pin({ window = "address:0x28" })'), ("ok", [toggle(40)]))
        self.state.windows[40]["is_pinned"] = True
        self.assertEqual([c["pinned"] for c in self.view().clients() if c["address"] == "0x28"], [True])

    def test_global_shortcut_goes_to_niri(self):
        self.assertIn("global-shortcuts patch", self.run_dispatch("global omarchy:menu.root")[0])
        self.state.features = {"global-shortcuts"}
        sent = ("request", {"Action": {"GlobalShortcut": {"name": "omarchy:menu.root"}}})
        self.assertEqual(self.run_dispatch("global omarchy:menu.root"), ("ok", [sent]))
        self.assertEqual(self.run_dispatch('hl.dsp.global("omarchy:menu.root")'), ("ok", [sent]))

    def test_groups_are_tabbed_columns(self):
        sent = lambda *words: ("ok", [("action", *words)])
        self.assertEqual(self.run_dispatch("togglegroup"), sent("toggle-column-tabbed-display"))
        self.assertEqual(self.run_dispatch("hl.dsp.group.next()"), sent("focus-window-down-or-top"))
        self.assertEqual(self.run_dispatch("changegroupactive b"), sent("focus-window-up-or-bottom"))
        self.assertEqual(self.run_dispatch("hl.dsp.group.active({ index = 2 })"), sent("focus-window-in-column", "2"))
        self.assertEqual(self.run_dispatch('hl.dsp.window.move({ into_group = "l" })'), sent("consume-or-expel-window-left"))
        self.assertIn("its own group", self.run_dispatch('hl.dsp.window.move({ into_group = "u" })')[0])
        self.assertEqual(self.run_dispatch("hl.dsp.window.move({ out_of_group = true })"), sent("expel-window-from-column"))
        self.assertEqual(self.run_dispatch("hl.dsp.window.cycle_next({ next = false })"), sent("focus-column-left-or-last"))
        self.assertEqual(self.run_dispatch("cyclenext"), sent("focus-column-right-or-first"))
        self.assertEqual(self.run_dispatch("hl.dsp.window.bring_to_top()"), ("ok", []))

    def test_pop_out_dispatches(self):
        # What omarchy-hyprland-window-pop sends, apart from float and pin.
        win = '{ window = "address:0x28"'
        self.assertEqual(self.run_dispatch(f"hl.dsp.window.resize({win}, x = 1300, y = 900 }})"), ("ok", [
            ("action", "set-window-width", "--id", "40", "1300"), ("action", "set-window-height", "--id", "40", "900")]))
        self.assertEqual(self.run_dispatch(f"hl.dsp.window.center({win} }})"),
                         ("ok", [("action", "center-window", "--id", "40")]))
        self.assertEqual(self.run_dispatch(f'hl.dsp.window.alter_zorder({win}, mode = "top" }})'), ("ok", []))
        self.assertNotEqual(self.run_dispatch(f'hl.dsp.window.alter_zorder({win}, mode = "bottom" }})')[0], "ok")
        tags = lambda: next(c["tags"] for c in self.view().clients() if c["address"] == "0x28")
        self.assertEqual(self.run_dispatch(f'hl.dsp.window.tag({win}, tag = "+pop" }})'), ("ok", []))
        self.assertEqual(tags(), ["pop"])
        self.run_dispatch("tagwindow other address:0x28")
        self.assertEqual(tags(), ["other", "pop"])
        self.run_dispatch("tagwindow other address:0x28")
        self.run_dispatch(f'hl.dsp.window.tag({win}, tag = "-pop" }})')
        self.assertEqual(tags(), [])

    def test_special_workspace_hides_and_summons_windows(self):
        hide = lambda wid: ("request", {"Action": {"HideWindow": {"id": wid}}})
        # Sending the focused window to the scratchpad hides it.
        self.assertEqual(self.run_dispatch('hl.dsp.window.move({ workspace = "special:scratchpad", follow = false })'),
                         ("ok", [hide(31)]))
        self.hide(31)
        self.assertEqual(self.view().clients()[0]["workspace"], {"id": -99, "name": "special:scratchpad"})
        self.assertEqual(next(w for w in self.view().workspaces() if w["id"] == 1)["windows"], 1)
        self.assertEqual(self.run_dispatch("movetoworkspacesilent special:scratchpad,address:0x28")[1], [hide(40)])
        self.hide(40)
        self.assertNotIn(1013, [w["id"] for w in self.view().workspaces()], "a hidden window doesn't keep a workspace listed")
        # Toggling shows both on the focused workspace; the one elsewhere is moved, which shows it.
        # They share an overlay in the middle of the screen: 60% by 85% of it.
        def shaped(wid, x):
            return [("action", "set-window-width", "--id", wid, "29.75%"), ("action", "set-window-height", "--id", wid, "85%"),
                    ("action", "move-floating-window", "--id", wid, "-x", x, "-y", "7.5%")]
        calls = self.run_dispatch('hl.dsp.workspace.toggle_special("scratchpad")')[1]
        self.assertEqual(calls, shaped("31", "20%") + [
            ("request", {"Action": {"ShowWindow": {"id": 31}}}),
            ("request", {"Action": {"MoveWindowToWorkspace": {"window_id": 40, "reference": {"Id": 1}, "focus": False}}}),
            *shaped("40", "50.25%"),
            ("action", "focus-window", "--id", "40")])
        self.hide(31, False)
        self.hide(40, False)
        self.state.windows[40]["workspace_id"] = 1
        # Toggling again hides them.
        self.assertEqual(self.run_dispatch("togglespecialworkspace scratchpad")[1], [hide(31), hide(40)])
        # A window sent to an ordinary workspace has left the scratchpad.
        self.run_dispatch("movetoworkspacesilent 2,address:0x1f")
        self.assertEqual(self.state.special, {40: "scratchpad"})
        self.assertEqual(self.commands.misses, {})

    def test_a_window_found_hidden_after_a_restart_stays_on_the_scratchpad(self):
        self.state.features = {"hide-window"}
        self.hide(31)
        self.run_dispatch("togglespecialworkspace scratchpad")  # nobody remembers hiding it
        self.hide(31, False)
        self.assertEqual(self.state.special, {31: "scratchpad"})
        self.assertEqual(self.run_dispatch("togglespecialworkspace scratchpad")[1][-1],
                         ("request", {"Action": {"HideWindow": {"id": 31}}}))

    def test_special_workspace_dims_what_is_behind_it(self):
        dim = lambda wid, amount=0.6: ("request", {"Action": {"SetWindowDimBehind": {"id": wid, "amount": amount}}})
        self.state.features = {"hide-window", "dim-behind"}
        self.run_dispatch("movetoworkspacesilent special:scratchpad,address:0x1f")
        self.hide(31)
        calls = self.run_dispatch("togglespecialworkspace scratchpad")[1]
        self.assertEqual(calls[0], dim(31), "before it shows")
        self.hide(31, False)
        # Out of the scratchpad, it dims nothing.
        self.assertIn(dim(31, 0), self.run_dispatch("movetoworkspacesilent 2,address:0x1f")[1])
        # A window that goes there and stays in view dims at once.
        self.assertIn(dim(40), self.run_dispatch("movetoworkspace special:scratchpad,address:0x28")[1])
        # niri without the patch is asked for nothing it doesn't know.
        self.state.features = {"hide-window"}
        self.assertNotIn("SetWindowDimBehind", str(self.run_dispatch("togglespecialworkspace scratchpad")[1]))

    def test_quake_console_is_seeded_and_shaped(self):
        self.assertEqual(self.run_dispatch("togglespecialworkspace qconsole")[1],
                         [("action", "spawn-sh", "--", "omarchy-agent --pick")])
        self.commands.window_opened({"id": 50})
        self.assertEqual(self.state.special, {50: "qconsole"})
        self.assertEqual(self.niri.calls[1:], [
            ("action", "move-window-to-floating", "--id", "50"),
            ("action", "set-window-width", "--id", "50", "1080"),
            ("action", "set-window-height", "--id", "50", "540"),
            ("action", "move-floating-window", "--id", "50", "-x", "420", "-y", "0")])
        self.commands.window_opened({"id": 51})
        self.assertEqual(self.state.special, {50: "qconsole"}, "only the first window is the console's")
        self.assertEqual(self.run_dispatch("togglespecialworkspace scratchpad"), ("ok", []))

    def test_untranslated_requests_are_logged_once_each_kind(self):
        self.assertEqual(self.commands.handle("j/layers"), "unknown request")
        self.assertEqual(self.run_dispatch("lockgroups")[0], "not supported under niri")
        self.assertEqual(self.run_dispatch("lockgroups")[0], "not supported under niri")
        self.assertEqual(self.run_dispatch("workspace special:x")[0], "workspace selector special:x")
        self.assertEqual(self.commands.handle("j/getoption general:gaps_out"), "no such option")
        self.assertEqual(json.loads(self.commands.handle("j/getoption animations:enabled"))["int"], 1)
        self.assertEqual(len(self.logged), 4, "getoption is asked routinely and isn't logged")
        self.assertTrue(all("hyprctl (niri-on-omarchy)" in line for line in self.logged))
        self.assertEqual(self.commands.misses,
                         {"layers": 1, "dispatch lockgroups": 2, "dispatch workspace": 1})
        self.assertEqual(self.niri.calls, [])

    def test_niri_refusing_is_reported(self):
        def refuse(*args):
            raise NiriError("no such output")
        self.niri.action = refuse
        self.assertEqual(self.commands.handle("/dispatch focusmonitor HDMI-1"), "niri: no such output")


if __name__ == "__main__":
    unittest.main()
