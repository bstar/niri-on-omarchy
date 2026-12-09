"""Run from the project root: PYTHONPATH=hyprd python3 -m unittest discover -s hyprd/tests"""

import os
import tempfile
import unittest
from unittest import mock

from noa_hyprd import niriconfig

CONFIG = """
dofile(os.getenv("NOA_TEST_DIR") .. "/more.lua")
hl.bind("SUPER + W", hl.dsp.window.close())
hl.bind("SUPER + Z", function() hl.dispatch(hl.dsp.window.close()) end)
"""


class NiriConfig(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.entry = os.path.join(self.dir.name, "hyprland.lua")
        self.more = os.path.join(self.dir.name, "more.lua")
        with open(self.entry, "w") as f:
            f.write(CONFIG)
        with open(self.more, "w") as f:
            f.write('hl.bind("SUPER + RETURN", hl.dsp.exec_cmd("kitty"))\n')
        env = {k: v for k, v in os.environ.items() if k != "NIRI_SOCKET"}
        env["NOA_TEST_DIR"] = self.dir.name
        patch = mock.patch.dict(os.environ, env, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def test_render(self):
        text, files = niriconfig.render("noa-wayland-9.1", "26.04 (x)\n+noa(pin-window)", self.entry,
                                         os.path.join(self.dir.name, "no-defaults.kdl"))
        lines = text.splitlines()
        self.assertEqual(lines[0], "// niri: 26.04 (x) +noa(pin-window)")
        self.assertIn('    HYPRLAND_INSTANCE_SIGNATURE "noa-wayland-9.1"', lines)
        self.assertIn("Mod+W repeat=false { close-window; }", text)
        self.assertIn('Mod+Return repeat=false { spawn-sh "kitty"; }', text)
        # The Lua bind calls the daemon through this project's own hyprctl.
        self.assertIn(f'{{ spawn "{niriconfig.HYPRCTL}" "dispatch" "noabind" "SUPER + Z"; }}', text)
        self.assertTrue(os.access(niriconfig.HYPRCTL, os.X_OK))
        self.assertIn(self.entry, files)
        self.assertIn(self.more, files)

    def test_a_default_niri_action_keeps_its_key(self):
        defaults = os.path.join(self.dir.name, "omarchy.kdl")
        with open(defaults, "w") as f:
            f.write('binds {\n    Mod+w { toggle-overview; }\n    Mod+Return { spawn "foot"; }\n}\n')
        self.assertEqual(niriconfig.native_keys(defaults), {"mod+w": ("Mod+w", "Toggle overview")})
        listed = []
        text, files = niriconfig.render("noa-x", "26.04", self.entry, defaults, listed=listed)
        self.assertEqual([(b["key"], b["description"]) for b in listed],
                         [("SUPER + RETURN", ""), ("SUPER + W", "Toggle overview"), ("SUPER + Z", "")])
        self.assertNotIn("{ close-window; }", text)
        self.assertIn("// left out: SUPER + W", text)
        self.assertIn('Mod+Return repeat=false { spawn-sh "kitty"; }', text)
        self.assertIn(defaults, files)
        self.assertEqual(niriconfig.key_id("Shift+Mod+Left"), niriconfig.key_id("mod+shift+left"))

    def test_problem_is_what_niri_says(self):
        niri = os.path.join(self.dir.name, "niri")
        with open(niri, "w") as f:
            f.write('#!/bin/sh\ngrep -q bad "$3" || exit 0\necho "  × no such action" >&2\nexit 1\n')
        os.chmod(niri, 0o755)
        self.assertIsNone(niriconfig.problem("binds {}\n", niri))
        self.assertEqual(niriconfig.problem("binds { Mod+X { bad; } }\n", niri), "× no such action")
        self.assertIn("can't run", niriconfig.problem("binds {}\n", os.path.join(self.dir.name, "absent")))

    def test_write_only_when_changed(self):
        path = os.path.join(self.dir.name, "state", "hyprland.kdl")
        self.assertTrue(niriconfig.write(path, "a\n"))
        self.assertFalse(niriconfig.write(path, "a\n"))
        self.assertTrue(niriconfig.write(path, "b\n"))
        with open(path) as f:
            self.assertEqual(f.read(), "b\n")
        self.assertEqual(os.listdir(os.path.dirname(path)), ["hyprland.kdl"])

    def test_stamps_tell_a_change(self):
        before = niriconfig.stamps([self.more, os.path.join(self.dir.name, "absent.lua")])
        self.assertIsNone(before[os.path.join(self.dir.name, "absent.lua")])
        with open(self.more, "a") as f:
            f.write("-- more\n")
        self.assertNotEqual(niriconfig.stamps(before), before)


if __name__ == "__main__":
    unittest.main()
