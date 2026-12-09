"""shims/hyprsunset: the requests Omarchy's night light makes."""

import importlib.machinery
import importlib.util
import os
import sys
import unittest

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))), "shims", "hyprsunset")
loader = importlib.machinery.SourceFileLoader("noa_hyprsunset", PATH)
hyprsunset = importlib.util.module_from_spec(importlib.util.spec_from_loader("noa_hyprsunset", loader))
sys.dont_write_bytecode, kept = True, sys.dont_write_bytecode  # no __pycache__ on the session's PATH
loader.exec_module(hyprsunset)
sys.dont_write_bytecode = kept


class Requests(unittest.TestCase):
    def setUp(self):
        self.sunset = hyprsunset.Sunset(tinter="/usr/bin/sleep")  # runs and waits, as gammastep does
        self.addCleanup(self.sunset.stop)

    def test_temperature_starts_the_tinter_and_identity_stops_it(self):
        self.assertEqual(self.sunset.request("temperature"), "6000", "hyprsunset's default, which Omarchy reads as off")
        self.assertIsNone(self.sunset.child, "nothing tints until asked")
        self.assertEqual(self.sunset.request("temperature 4000"), "ok")
        first = self.sunset.child
        self.assertEqual(first.args[1:], ["-m", "wayland", "-O", "4000", "-b", "1.00"])
        self.assertEqual(self.sunset.request("temperature"), "4000")
        self.assertEqual(self.sunset.request("temperature 6500"), "ok")
        self.assertIsNotNone(first.poll(), "one client holds the gamma ramps at a time")
        self.assertEqual(self.sunset.request("identity"), "ok")
        self.assertIsNone(self.sunset.child)
        self.assertEqual(self.sunset.request("temperature"), "6500")

    def test_gamma_and_bad_requests(self):
        self.assertEqual(self.sunset.request("gamma 80"), "ok")
        self.assertEqual(self.sunset.child.args[-3:], ["6500", "-b", "0.80"], "dimmed without a tint")
        self.assertEqual(self.sunset.request("gamma"), "80")
        self.assertIn("invalid", self.sunset.request("temperature 50"))
        self.assertEqual(self.sunset.request("nonsense"), "invalid command")
        self.assertEqual(self.sunset.request(""), "invalid command")

    def test_without_gammastep_it_says_so(self):
        sunset = hyprsunset.Sunset(tinter="")
        sunset.tinter = None
        self.assertEqual(sunset.request("temperature 4000"), "gammastep is not installed")

    def test_socket_is_where_hyprctl_looks(self):
        self.assertEqual(hyprsunset.socket_path({"XDG_RUNTIME_DIR": "/run/user/1", "HYPRLAND_INSTANCE_SIGNATURE": "noa-x"}),
                         "/run/user/1/hypr/noa-x/.hyprsunset.sock")
        self.assertEqual(hyprsunset.socket_path({"XDG_RUNTIME_DIR": "/run/user/1"}), "/run/user/1/niri-on-omarchy/hyprsunset.sock")


if __name__ == "__main__":
    unittest.main()
