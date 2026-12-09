"""Run from the project root: PYTHONPATH=hyprd python3 -m unittest discover -s hyprd/tests"""

import os
import tempfile
import unittest

from noa_hyprd import binds, niri, rules
from noa_hyprd.niri import State

CONFIG = """
hl.bind("SUPER + W", hl.dsp.window.close(), { description = "Close" })
hl.bind("SUPER + code:10", hl.dsp.focus({ workspace = "1" }))
hl.bind("SUPER + RETURN", hl.dsp.exec_cmd("kitty"), { description = "Terminal" })
hl.bind("SUPER + G", hl.dsp.group.lock())
hl.bind("SUPER + Z", function() hl.dispatch(hl.dsp.window.close()) end)
hl.bind("SUPER + C", function() hl.dispatch(hl.dsp.send_key_state({ key = "C" })) end)
hl.bind("SUPER + F9", hl.dsp.exec_cmd("stop"), { release = true })
hl.bind("SUPER + F8", hl.dsp.exec_cmd("talk"))
hl.bind("SUPER + F8", hl.dsp.exec_cmd("hush"), { release = true, transparent = true })
hl.bind("SUPER + mouse:272", hl.dsp.window.drag(), { mouse = true })
hl.bind("SUPER + SHIFT + code:20", hl.dsp.window.resize({ x = -100, y = 0, relative = true }))
hl.bind("SUPER + X", hl.dsp.exec_cmd("gone"))
hl.unbind("SUPER + X")
hl.bind("SUPER + X", hl.dsp.window.swap({ direction = "l" }))
hl.window_rule({ match = { class = "mpv" }, float = true })
hl.on("window.open", function() end)
local f = io.open(os.getenv("NOA_TEST_CANARY"), "w")
f:write("written"); f:close()
os.remove(os.getenv("NOA_TEST_KEEP"))
os.execute("rm -f " .. os.getenv("NOA_TEST_KEEP"))
require("no.such.module")
hl.bind("SUPER + Q", hl.dsp.exec_cmd("after"))
"""


class Static(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.canary = os.path.join(cls.dir.name, "canary")
        cls.keep = os.path.join(cls.dir.name, "keep")
        entry = os.path.join(cls.dir.name, "hyprland.lua")
        for path, content in ((entry, CONFIG), (cls.keep, "keep")):
            with open(path, "w") as f:
                f.write(content)
        os.environ["NOA_TEST_CANARY"], os.environ["NOA_TEST_KEEP"] = cls.canary, cls.keep
        cls.record = binds.load(entry)
        cls.report = binds.report(cls.record, entry=entry)
        cls.by_key = {b["keys"]: b for b in cls.report["binds"]}

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def test_config_cannot_write_delete_or_run(self):
        self.assertFalse(os.path.exists(self.canary))
        self.assertTrue(os.path.exists(self.keep))
        self.assertEqual(self.record["writes"], [self.canary])

    def test_failed_module_is_reported_and_the_rest_loads(self):
        self.assertEqual([p["module"] for p in self.report["problems"]], ["no.such.module"])
        self.assertEqual(self.by_key["SUPER + Q"]["detail"], "spawn-sh -- after")

    def test_dispatchers_become_niri_actions(self):
        self.assertEqual(self.by_key["SUPER + W"]["detail"], "close-window")
        self.assertEqual(self.by_key["SUPER + RETURN"]["detail"], "spawn-sh -- kitty")
        self.assertEqual(self.by_key["SUPER + code:10"]["detail"], '{"FocusWorkspace":{"reference":{"Index":1}}}')
        self.assertEqual(self.by_key["SUPER + SHIFT + code:20"]["detail"], "set-window-width -- -100")
        self.assertTrue(self.by_key["SUPER + W"]["ready"])

    def test_unbind_removes_only_earlier_binds(self):
        self.assertEqual(self.by_key["SUPER + X"]["detail"], "swap-window-left")
        self.assertEqual(self.report["counts"]["total"], 13)

    def test_statuses(self):
        self.assertEqual(self.by_key["SUPER + G"]["status"], "missing")
        self.assertEqual(self.by_key["SUPER + Z"]["status"], "host")
        c = self.by_key["SUPER + C"]  # a function that can do nothing under niri
        self.assertEqual((c["status"], c["kdl"]), ("missing", None))
        self.assertIn("send_key_state", c["detail"])
        self.assertEqual(self.by_key["SUPER + mouse:272"]["status"], "builtin")

    def test_lost_options_are_noted(self):
        f9 = self.by_key["SUPER + F9"]
        self.assertEqual(f9["notes"], ["no 'release' binds in niri (need niri with the release-binds patch)"])
        self.assertFalse(f9["ready"])

    def test_release_binds_with_the_patched_niri(self):
        self.assertEqual(niri.features("26.04 (a587001c) +noa(hide-window,release-binds)"),
                         {"hide-window", "release-binds"})
        self.assertEqual(niri.features("26.04 (8ed0da4)"), set())
        state = State()
        state.features = {"release-binds"}
        report = binds.report(self.record, state)
        f8 = [b for b in report["binds"] if b["keys"] == "SUPER + F8"]
        self.assertEqual([(b["release"], b["notes"]) for b in f8], [(False, []), (True, [])])
        self.assertEqual(f8[1]["caveats"], ["the key is not passed on to the window"])
        text = binds.kdl(report)
        self.assertIn('Mod+F8 repeat=false { spawn-sh "talk"; }', text)
        self.assertIn('Mod+F8 release=true { spawn-sh "hush"; }', text)
        self.assertIn('Mod+F9 release=true { spawn-sh "stop"; }', text)

    def test_keys(self):
        self.assertEqual(binds.niri_key("SUPER + SHIFT + code:10"), "Mod+Shift+1")
        self.assertEqual(binds.niri_key("SUPER + RETURN"), "Mod+Return")
        self.assertEqual(binds.niri_key("SUPER + ALT + mouse_down"), "Mod+Alt+WheelScrollDown")
        self.assertEqual(binds.niri_key("XF86AudioMute"), "XF86AudioMute")
        self.assertIsNone(binds.niri_key("switch:on:Lid Switch"))
        self.assertIsNone(binds.niri_key("SUPER + code:201"))

    def test_rules_and_handlers_are_counted(self):
        self.assertEqual(self.report["rules"]["window_rule"], 1)
        self.assertEqual(self.report["rules"]["on"], 1)

    def test_kdl_keeps_what_niri_can_do(self):
        text = binds.kdl(self.report)
        self.assertIn('Mod+W hotkey-overlay-title="Close" repeat=false { close-window; }', text)
        self.assertIn('Mod+Return hotkey-overlay-title="Terminal" repeat=false { spawn-sh "kitty"; }', text)
        self.assertIn("Mod+1 repeat=false { focus-workspace 1; }", text)
        self.assertIn('Mod+Shift+Minus repeat=false { set-window-width "-100"; }', text)
        self.assertNotIn("Mod+F9", text.split("}\n")[0])
        self.assertIn('Mod+Z repeat=false { spawn "noa-hyprctl" "dispatch" "noabind" "SUPER + Z"; }', text)
        self.assertIn("// left out: SUPER + G", text)
        self.assertIn("// left out: SUPER + F9", text)

    def test_hyprctl_binds_lists_what_works(self):
        native = {"mod+w": ("Mod+W", "Overview"), "mod+r": ("Mod+R", "Switch preset column width")}
        listed = {b["key"]: b for b in binds.hypr_binds(self.report, native)}
        self.assertEqual(listed["SUPER + RETURN"]["description"], "Terminal")
        self.assertEqual(listed["SUPER + RETURN"]["modmask"], 64)
        self.assertEqual(listed["SUPER + SHIFT + code:20"]["modmask"], 65)
        self.assertEqual(listed["SUPER + RETURN"]["dispatcher"], "__lua")
        self.assertNotIn("SUPER + G", listed, "a bind niri can't do isn't promised")
        self.assertNotIn("SUPER + F9", listed)
        self.assertEqual(listed["SUPER + W"]["description"], "Overview", "a key the defaults keep says what it does here")
        self.assertEqual(listed["SUPER + R"]["description"], "Switch preset column width", "also with nothing on it in Hyprland")
        self.assertEqual(len(listed), len(binds.hypr_binds(self.report, native)), "one bind a key")
        text = binds.hypr_binds_text(list(listed.values()))
        self.assertIn("bind\n\tmodmask: 64\n\tsubmap: \n\tkey: SUPER + RETURN\n\tkeycode: 0\n\tcatchall: false\n"
                      "\tdescription: Terminal\n\tdispatcher: __lua\n\targ: \n", text)

    def test_numbered_workspace_is_bound_by_name_when_niri_has_it(self):
        state = State()
        state.apply({"WorkspacesChanged": {"workspaces": [
            {"id": 7, "idx": 1, "name": "1", "output": "DP-1", "is_active": True, "is_focused": True}]}})
        by_key = {b["keys"]: b for b in binds.report(self.record, state)["binds"]}
        self.assertEqual(by_key["SUPER + code:10"]["kdl"], 'focus-workspace "1"')


class Rules(unittest.TestCase):
    def rules(self, *tables):
        return rules.window_rules([[t] for t in tables])

    def test_effects(self):
        found, tally = self.rules({"match": {"class": "mpv"}, "float": True, "size": [600, 338], "center": True, "pin": True})
        self.assertEqual(found[0]["matches"], [{"app-id": '"^(?:mpv)$"'}])
        self.assertEqual(found[0]["lines"], ["open-floating true", "default-column-width { fixed 600; }",
                                             "default-window-height { fixed 338; }"])
        self.assertEqual(found[0]["lost"], ["pin = true"])
        self.assertEqual(tally, {"niri": {"float": 1, "size": 1}, "moot": {"center": 1}, "lost": {"pin": 1}})

    def test_idle_inhibit_with_the_patched_niri(self):
        calls = [[{"match": {"class": "steam"}, "idle_inhibit": "fullscreen"}]]
        found, tally = rules.window_rules(calls)
        self.assertEqual(found[0]["lost"], ['idle_inhibit = "fullscreen"'])
        found, tally = rules.window_rules(calls, {"idle-inhibit"})
        self.assertEqual(found[0]["lines"], ['idle-inhibit "fullscreen"'])
        self.assertEqual(tally, {"niri": {"idle_inhibit": 1}})

    def test_tag_with_an_unmatchable_earner_keeps_the_rest(self):
        found, tally = rules.window_rules([
            [{"match": {"content": "game"}, "tag": "+game"}],
            [{"match": {"class": "steam_proton"}, "tag": "+game"}],
            [{"match": {"tag": "game"}, "fullscreen": True}],
            [{"match": {"tag": "nobody"}, "fullscreen": True}],
        ])
        self.assertEqual(len(found[0]["matches"]), 1)
        self.assertEqual(found[0]["lines"], ["open-fullscreen true"])
        self.assertEqual(found[0]["lost"], ["tag game: 1 of 2 rules that set it can't be matched"])
        self.assertEqual(found[1]["lost"], ["fullscreen: no rule sets tag nobody"])

    def test_global_shortcuts_with_the_patched_niri(self):
        self.assertEqual(binds.host_env(())["NOA_HYPRD_GLOBAL_SHORTCUTS"], "0")
        self.assertEqual(binds.host_env({"global-shortcuts"})["NOA_HYPRD_GLOBAL_SHORTCUTS"], "1")
        sent = [("request", {"GlobalShortcut": {"name": "omarchy:menu.root"}})]
        self.assertEqual(binds.kdl_action(sent, {}), 'global-shortcut "omarchy:menu.root"')

    def test_an_index_is_a_number_in_the_config(self):
        # niri refuses focus-window-in-column "2"
        self.assertEqual(binds.kdl_action([("action", ["focus-window-in-column", "2"])], {}), "focus-window-in-column 2")
        self.assertEqual(binds.kdl_action([("action", ["set-column-width", "50%"])], {}), 'set-column-width "50%"')

    def test_pin_with_the_patched_niri(self):
        found, tally = rules.window_rules([[{"match": {"title": "PiP"}, "float": True, "pin": True}]], {"pin-window"})
        self.assertEqual(found[0]["lines"], ["open-floating true", "open-pinned true"])
        self.assertEqual(found[0]["lost"], [])

    def test_a_tag_becomes_what_earned_it(self):
        found, _ = self.rules(
            {"match": {"class": "calc"}, "tag": "+floating"},
            {"match": {"class": "about"}, "tag": "+floating"},
            {"match": {"class": "calc", "title": "Big"}, "tag": "-floating"},
            {"match": {"tag": "floating"}, "float": True},
        )
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["matches"], [{"app-id": '"^(?:calc)$"'}, {"app-id": '"^(?:about)$"'}])
        self.assertEqual(found[0]["excludes"], [{"app-id": '"^(?:calc)$"', "title": '"^(?:Big)$"'}])
        text = rules.window_rules_kdl(found)[0]
        self.assertIn('match app-id="^(?:calc)$"', text)
        self.assertIn('exclude app-id="^(?:calc)$" title="^(?:Big)$"', text)

    def test_a_match_niri_lacks_loses_the_rule(self):
        found, tally = self.rules({"match": {"xwayland": True}, "float": True})
        self.assertEqual(found[0]["lines"], [])
        self.assertEqual(tally, {"lost": {"float": 1}})
        self.assertEqual(rules.window_rules_kdl(found), [])

    def test_workspaces_and_outputs(self):
        lines, lost = rules.workspaces_kdl([
            [{"workspace": "1", "monitor": "DP-1", "persistent": True}],
            [{"workspace": "special:x", "gaps_in": 0}],
            [{"workspace": "1", "monitor": "DP-2", "persistent": True}],
        ])
        self.assertEqual((lines, lost), (['workspace "1" { open-on-output "DP-2"; }'], 1))
        blocks, lost = rules.outputs_kdl([
            [{"output": "", "mode": "preferred"}],
            [{"output": "DP-1", "mode": "3840x2160@143.99", "position": "2560x0", "scale": 1}],
        ])
        self.assertEqual((blocks, lost), (['output "DP-1" { mode "3840x2160"; scale 1; position x=2560 y=0; }'], 1))

    def test_output_modes_are_niris(self):
        calls = [[{"output": "DP-1", "mode": "3840x2160@143.99"}], [{"output": "DP-2", "mode": "1920x1080@75"}],
                 [{"output": "DP-3", "mode": "1920x1080@60"}]]
        modes = [{"width": 3840, "height": 2160, "refresh_rate": r} for r in (59997, 143988, 120000)]
        known = {"DP-1": {"modes": modes}, "DP-2": {"modes": [{"width": 1920, "height": 1080, "refresh_rate": 60000}]}}
        blocks, _ = rules.outputs_kdl(calls, known, own=["dp-3"])
        self.assertEqual(blocks, ['output "DP-1" { mode "3840x2160@143.988"; }', 'output "DP-2" { mode "1920x1080"; }',
                                  '// left out: output "DP-3": your niri config sets it'])


if __name__ == "__main__":
    unittest.main()
