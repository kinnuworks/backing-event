"""Tests for the host harness. Run from the repo root: python3 -m unittest discover -s host/tests -t host"""
import contextlib
import io
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "host"))
os.chdir(ROOT)

from backing_event import buildfile, cli, gate, report, results, runner  # noqa: E402

BASE = """[virtual=x86_64,bios] boot = {
  startup-x86
  PATH=/proc/boot procnto-smp-instr
}
[+script] .script = {
  gear &
  rearcam &
  rearview &
  waitfor /dev/screen
  media slow &
  nav &
}
"""
# The 26V283 pattern: a heavy first-boot job placed ahead of the camera chain.
BAD = BASE.replace("  gear &\n", "  gear &\n  migrate-db slow &\n")
CLEAN = BASE.replace("  nav &\n", "  nav &\n  weather &\n")


class Parse(unittest.TestCase):
    def test_reverse_to_image_uses_first_frame_after_reverse(self):
        text = "boot...\nBE camera-ready 100\nBE frame 150 0\nBE reverse 5000000000\nBE frame 5300000000 1\nBE frame 5400000000 2\n"
        b = results.parse_serial(text, 0, 1, 4.5)
        self.assertEqual(b.reverse_to_image_ms, 300.0)
        self.assertTrue(b.within_budget)

    def test_no_frame_is_missing_not_zero(self):
        b = results.parse_serial("BE reverse 10\n", 0, 1, 4.5)
        self.assertIsNone(b.reverse_to_image_ms)
        self.assertFalse(b.within_budget)

    def test_garbled_line_is_a_fault(self):
        b = results.parse_serial("BE frame notanumber\n", 0, 1, 4.5)
        self.assertEqual(len(b.faults), 1)

    def test_timing_line_after_serial_control_byte_is_read(self):
        # Seen on the QNX 8.0 console: an XON byte (0x11) ahead of the frame line.
        text = "BE camera-ready 2322032943\nBE reverse 3029314228\n\x11BE frame 3062613203 22\n"
        b = results.parse_serial(text, 1, 0, 4.15)
        self.assertAlmostEqual(b.target_reverse_to_image_ms, 33.298975)
        self.assertTrue(runner._frame_after_reverse(text))

    def test_timing_line_glued_to_other_output_is_read(self):
        text = "BE reverse 1000000\nPath=0BE frame 2000000 1\n"
        self.assertIsNotNone(results.parse_serial(text, 0, 1, 4.5).frame_ns)
        self.assertTrue(runner._frame_after_reverse(text))

    def test_wilson_matches_known_value(self):
        lo, hi = results.wilson(200, 200)
        self.assertAlmostEqual(lo, 0.9812, places=3)
        self.assertEqual(hi, 1.0)


class Reverse(unittest.TestCase):
    def test_seeded_reverse_instant_is_within_s14_2_window(self):
        for i in range(500):
            d = runner.reverse_delay(runner.SEED_BASE + i)
            self.assertGreaterEqual(d, 4.0)
            self.assertLessEqual(d, 6.0)
        self.assertEqual(runner.reverse_delay(7), runner.reverse_delay(7))


class BuildFile(unittest.TestCase):
    def test_added_line_is_found_with_its_number(self):
        chs = buildfile.changes(BASE, BAD)
        self.assertEqual([c.kind for c in chs], ["added"])
        self.assertEqual(chs[0].text, "migrate-db slow &")
        self.assertEqual(chs[0].new_line, 7)

    def test_moved_line_is_reported_as_moved(self):
        moved = BASE.replace("  rearcam &\n", "").replace("  nav &\n", "  nav &\n  rearcam &\n")
        chs = buildfile.changes(BASE, moved)
        self.assertIn("moved", [c.kind for c in chs])

    def test_apply_only_reproduces_single_change(self):
        chs = buildfile.changes(BASE, BAD)
        self.assertEqual(buildfile.apply_only(BASE, BAD, chs[0]).strip(), BAD.strip())


class Gate(unittest.TestCase):
    def mk(self, ms):
        out = []
        for i, v in enumerate(ms):
            b = results.Boot(index=i, seed=i, reverse_after_power_s=5.0)
            if v is not None:
                b.reverse_ns, b.frame_ns = 0, int(v * 1e6)
            out.append(b)
        return out

    def test_over_budget_blocks(self):
        v = gate.judge(self.mk([300, 310, 2100]))
        self.assertFalse(v.passed)

    def test_missing_image_blocks(self):
        self.assertFalse(gate.judge(self.mk([300, None])).passed)

    def test_regression_within_budget_blocks(self):
        v = gate.judge(self.mk([900] * 5), self.mk([300] * 5), tolerance_ms=100)
        self.assertFalse(v.passed)

    def test_same_timing_passes(self):
        self.assertTrue(gate.judge(self.mk([300] * 5), self.mk([300] * 5)).passed)

    def test_no_boots_never_passes(self):
        v = gate.judge([], [])
        self.assertFalse(v.passed)
        self.assertIn("no boots", " ".join(v.reasons))

    def test_report_with_no_boots_says_nothing_was_measured(self):
        page = report.render(gate.judge([], []), [], [], {})
        self.assertIn('data-verdict="blocked"', page)
        self.assertNotIn("makes the rear camera late", page)
        self.assertIn("no boots were measured", page)

    def test_cli_refuses_zero_boots(self):
        for argv in (["gate", "--target", "host/targets/selftest.json", "--base", "x", "--cand", "y",
                      "-n", "0", "--out", "z"],
                     ["run", "--target", "host/targets/selftest.json", "--image", "nope", "-n", "0", "--out", "z"]):
            with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
                cli.main(argv)
            self.assertNotEqual(e.exception.code, 0)

    def test_report_states_verdict(self):
        v = gate.judge(self.mk([300, 2500]))
        page = report.render(v, self.mk([300, 2500]), None, {})
        self.assertIn('data-verdict="blocked"', page)
        self.assertIn("FMVSS 111 budget", page)


class EndToEnd(unittest.TestCase):
    """Runs the real harness against the TEST DOUBLE target (host/targets/selftest.json)."""

    def gate(self, cand_text):
        d = tempfile.mkdtemp(prefix="be-test-")
        base, cand = os.path.join(d, "base.build"), os.path.join(d, "cand.build")
        with open(base, "w") as f:
            f.write(BASE)
        with open(cand, "w") as f:
            f.write(cand_text)
        out = os.path.join(d, "out")
        rc = cli.main(["gate", "--target", "host/targets/selftest.json", "--base", base, "--cand", cand,
                       "-n", "3", "--attr-n", "2", "--out", out])
        import json
        with open(os.path.join(out, "verdict.json")) as f:
            v = json.load(f)
        with open(os.path.join(out, "report.html")) as f:
            page = f.read()
        return rc, v, page

    def test_clean_change_passes(self):
        rc, v, page = self.gate(CLEAN)
        self.assertEqual(rc, 0, v)
        self.assertTrue(v["passed"])
        self.assertEqual(v["cand"]["missing"], 0)

    def test_recall_pattern_is_blocked_and_named(self):
        rc, v, page = self.gate(BAD)
        self.assertEqual(rc, 1)
        self.assertFalse(v["passed"])
        self.assertEqual(len(v["guilty"]), 1)
        self.assertIn("migrate-db slow &", v["guilty"][0]["change"])
        self.assertIn("migrate-db slow &", page)

    def test_no_frame_is_blocked(self):
        rc, v, _ = self.gate(BASE.replace("  nav &\n", "  nav &\n  no-frame &\n"))
        self.assertEqual(rc, 1)
        self.assertGreater(v["cand"]["missing"], 0)


class HostClock(unittest.TestCase):
    """Reverse-to-image is timed on the host from the moment reverse is selected, so a target
    that only notices reverse late (slow boot, gear manager not up yet) is charged for it."""

    def boot(self, text):
        d = tempfile.mkdtemp(prefix="be-test-")
        img = os.path.join(d, "image.build")
        with open(img, "w") as f:
            f.write(text)
        target = runner.load_target("host/targets/selftest.json")
        return runner.boot_once(target, img, 0, timeout_s=6)

    def test_late_gear_reader_is_charged_on_host_clock(self):
        b = self.boot(BASE.replace("  nav &\n", "  nav &\n  late-gear 1.2 &\n"))
        self.assertIsNotNone(b.host_reverse_ms)
        self.assertIsNotNone(b.host_frame_ms)
        self.assertGreaterEqual(b.reverse_to_image_ms, 900)

    def test_reverse_is_held_like_a_gear_selector(self):
        # A selector stays in reverse; a driver that starts after the first signal still sees it.
        b = self.boot(BASE.replace("  nav &\n", "  nav &\n  deaf-gear 1.0 &\n"))
        self.assertIsNotNone(b.frame_ns)
        self.assertGreaterEqual(b.reverse_to_image_ms, 600)

    def test_prompt_target_is_fast_on_host_clock(self):
        b = self.boot(BASE)
        self.assertLess(b.reverse_to_image_ms, 500)
        self.assertEqual(b.clock, "host")


class QuietHost(unittest.TestCase):
    """Software emulation slows down when the host is busy, so each boot waits for the host's
    1-minute load to drop under the target's limit and records the load it started at."""

    def test_boot_waits_for_quiet_host_and_records_load(self):
        loads = iter([30.0, 30.0, 2.5])
        waits = []
        target = dict(runner.load_target("host/targets/selftest.json"), quiet_load=8.0)
        d = tempfile.mkdtemp(prefix="be-test-")
        img = os.path.join(d, "image.build")
        with open(img, "w") as f:
            f.write(BASE)
        boots = runner.run(target, img, 1, load=lambda: next(loads), sleep=waits.append)
        self.assertEqual(len(waits), 2)
        self.assertEqual(boots[0].host_load, 2.5)

    def test_busy_host_is_recorded_after_the_wait_limit(self):
        target = dict(runner.load_target("host/targets/selftest.json"), quiet_load=8.0, quiet_wait_s=30)
        d = tempfile.mkdtemp(prefix="be-test-")
        img = os.path.join(d, "image.build")
        with open(img, "w") as f:
            f.write(BASE)
        waits = []
        boots = runner.run(target, img, 1, load=lambda: 40.0, sleep=waits.append)
        self.assertEqual(sum(waits), 30)
        self.assertEqual(boots[0].host_load, 40.0)
        self.assertIn("host_load", boots[0].to_json())


class Capture(unittest.TestCase):
    def test_beimg_block_round_trips_to_png(self):
        import base64
        from backing_event import capture
        ppm = b"P6\n2 1\n255\n" + bytes([255, 0, 0, 0, 0, 255])
        b64 = base64.b64encode(ppm).decode()
        text = "noise\n\x11BEIMG begin 2 1 5000\nBEIMG " + b64[:8] + "\nBEIMG " + b64[8:] + "\nBEIMG end\n"
        got, ns = capture.ppm_from_log(text)
        self.assertEqual(got, ppm)
        self.assertEqual(ns, 5000)
        self.assertTrue(capture.png_from_ppm(got).startswith(b"\x89PNG"))


if __name__ == "__main__":
    unittest.main()
