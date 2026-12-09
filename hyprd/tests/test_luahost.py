"""Run from the project root: PYTHONPATH=hyprd python3 -m unittest discover -s hyprd/tests"""

import os
import tempfile
import time

from noa_hyprd.luahost import LuaHost, Queries, neighbour
from test_hyprd import Harness, win

CONFIG = """
seen = {}
hl.bind("SUPER + A", function()
  local window = hl.get_active_window()
  hl.dispatch(hl.dsp.focus({ workspace = tostring(window.workspace.id + 1) }))
end)
hl.bind("SUPER + B", function() hl.dispatch(hl.dsp.group.lock()) end)
hl.bind("SUPER + C", function() error("boom") end)
hl.bind("SUPER + D", function() hl.dispatch(hl.dsp.window.close()) end)
hl.unbind("SUPER + D")
hl.bind("SUPER + R", function() hl.exec_cmd("pressed") end)
hl.bind("SUPER + R", function() hl.exec_cmd("released") end, { release = true })
hl.bind("SUPER + M", function()
  local right = hl.get_monitor("r")
  hl.exec_cmd((right and right.name or "none") .. " " .. #hl.get_windows() .. " " .. hl.get_workspace(2).monitor.name)
end)
function o_paste() hl.dispatch(hl.dsp.window.close()) end
ticks = 0
ticker = hl.timer(function()
  ticks = ticks + 1
  if ticks == 3 then ticker:set_enabled(false) end
end, { timeout = 10, type = "repeat" })
hl.bind("SUPER + T", function() hl.exec_cmd("ticks " .. ticks) end)
hl.bind("SUPER + O", function()
  hl.timer(function() hl.exec_cmd("later") end, { timeout = 20, type = "oneshot" })
end)
hl.on("window.open", function(window) hl.exec_cmd("opened " .. window.class .. " on " .. window.workspace.id) end)
hl.on("window.title", function(window) hl.dispatch(hl.dsp.window.float({ action = "on", window = window })) end)
hl.on("window.destroy", function(window) hl.exec_cmd("closed " .. window.class) end)
hl.on("window.move_to_workspace", function(window, workspace) hl.exec_cmd("moved to " .. workspace.name) end)
hl.on("monitor.added", function() hl.exec_cmd("never") end)
hl.on("hyprland.start", function() hl.exec_cmd("never") end)
print("the config may print")
os.execute("touch " .. os.getenv("NOA_TEST_CANARY"))
"""


class Live(Harness):
    def setUp(self):
        super().setUp()
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        entry = os.path.join(self.dir.name, "hyprland.lua")
        with open(entry, "w") as f:
            f.write(CONFIG)
        self.canary = os.environ["NOA_TEST_CANARY"] = os.path.join(self.dir.name, "canary")
        self.host = LuaHost(self.commands, lambda: self.view(), entry=entry, log=self.logged.append)
        self.assertTrue(self.host.start())
        self.addCleanup(self.host.stop)
        self.commands.host = self.host

    def spawned(self):
        return [call[3] for call in self.niri.calls if call[:2] == ("action", "spawn-sh")]

    def test_function_bind_queries_and_dispatches(self):
        self.assertEqual(self.commands.handle("dispatch noabind SUPER + A"), "ok")
        self.assertEqual(self.niri.calls, [("request", {"Action": {"FocusWorkspace": {"reference": {"Id": 2}}}})])

    def test_bind_keys_are_matched_loosely(self):
        self.assertEqual(self.commands.handle("dispatch noabind super+a"), "ok")

    def test_release_bind_is_its_own_bind(self):
        self.commands.handle("dispatch noabind SUPER + R")
        self.commands.handle("dispatch noabindrelease SUPER + R")
        self.assertEqual(self.spawned(), ["pressed", "released"])

    def test_unbound_and_unknown_binds_are_refused(self):
        self.assertIn("no Lua function", self.commands.handle("dispatch noabind SUPER + D"))
        self.assertIn("no Lua function", self.commands.handle("dispatch noabind SUPER + Z"))
        self.assertEqual(self.niri.calls, [])

    def test_untranslated_dispatch_is_a_logged_miss_not_an_error(self):
        self.assertEqual(self.commands.handle("dispatch noabind SUPER + B"), "ok")
        self.assertEqual(self.commands.misses, {"dispatch hl.dsp.group.lock": 1})

    def test_lua_error_is_reported_and_the_host_lives(self):
        self.assertIn("boom", self.commands.handle("dispatch noabind SUPER + C"))
        self.assertEqual(self.commands.handle("dispatch noabind SUPER + A"), "ok")

    def test_expressions(self):
        self.assertEqual(self.commands.handle("dispatch o_paste"), "not supported under niri")  # no dot: a dispatcher name
        self.assertEqual(self.commands.handle("eval o_paste"), "ok")
        self.assertEqual(self.commands.handle("eval o_paste()"), "ok")
        self.assertEqual(self.niri.calls, [("action", "close-window"), ("action", "close-window")])
        self.assertEqual(self.commands.handle("dispatch hl.dispatch(hl.dsp.window.close())"), "ok")
        self.assertIn("eval", self.commands.handle("eval 1 +"))

    def test_queries(self):
        self.commands.handle("dispatch noabind SUPER + M")
        self.assertEqual(self.spawned(), ["HDMI-1 3 DP-1"])

    def test_config_stays_sandboxed(self):
        self.assertEqual(self.commands.handle('eval os.execute("touch " .. os.getenv("NOA_TEST_CANARY"))'), "ok")
        self.assertFalse(os.path.exists(self.canary))

    def test_timers(self):
        time.sleep(0.25)
        self.commands.handle("dispatch noabind SUPER + T")
        self.assertEqual(self.spawned(), ["ticks 3"])  # repeated until it disabled itself
        self.commands.handle("dispatch noabind SUPER + O")
        self.assertEqual(self.spawned(), ["ticks 3"])
        time.sleep(0.15)
        self.assertEqual(self.spawned(), ["ticks 3", "later"])

    def test_window_events_reach_handlers(self):
        lines = self.events({"WindowOpenedOrChanged": {"window": win(50, "calc", "Calc", 2)}})
        self.host.events(lines)
        lines = self.events({"WindowOpenedOrChanged": {"window": win(50, "calc", "Calc", 12)}})
        self.host.events(lines)
        lines = self.events({"WindowClosed": {"id": 50}})
        self.host.events(lines)
        self.assertEqual(self.spawned(), ["opened calc on 2", "moved to web", "closed calc"])

    def test_handler_passes_its_window_back(self):
        self.host.events(self.events({"WindowOpenedOrChanged": {"window": win(32, "zen", "New title", 1)}}))
        self.assertIn(("action", "move-window-to-floating", "--id", "32"), self.niri.calls)

    def test_repeated_miss_is_logged_once(self):
        for _ in range(3):
            self.commands.handle("dispatch noabind SUPER + B")
        self.assertEqual(self.commands.misses, {"dispatch hl.dsp.group.lock": 3})
        self.assertEqual(len(self.logged), 1)

    def test_monitor_and_start_events_are_not_fired(self):
        self.host.events(["monitoradded>>DP-9", "monitoraddedv2>>2,DP-9,x", "configreloaded>>"])
        self.assertEqual(self.spawned(), [])

    def test_neighbour(self):
        monitors = self.view().monitors()
        self.assertEqual(neighbour(monitors, "r")["name"], "HDMI-1")
        self.assertIsNone(neighbour(monitors, "l"))
        self.assertIsNone(neighbour(monitors, "u"))
        self.assertEqual(Queries(self.view()).answer("monitor", ["HDMI-1"])["name"], "HDMI-1")

    def test_window_queries_are_narrowed_by_what_they_ask_for(self):
        self.state.tags[31] = {"mine"}
        queries = Queries(self.view())
        everything = queries.answer("windows", [])
        self.assertEqual(len(everything), 3)
        tagged = queries.answer("windows", [{"tag": "mine"}])
        self.assertEqual([w["address"] for w in tagged], [w["address"] for w in everything if "mine" in w["tags"]])
        self.assertEqual(len(tagged), 1)
        self.assertEqual(queries.answer("windows", [{"tag": "nobody"}]), [])
        self.assertEqual(queries.answer("windows", [{"something_new": 1}]), [])
        first = everything[0]["workspace"]["id"]
        by_id = queries.answer("workspace_windows", [first])
        self.assertTrue(by_id)
        self.assertEqual(queries.answer("workspace_windows", [str(first)]), by_id)

