#!/usr/bin/env python3
"""Run: python3 test_slots.py. Uses its own state directory."""

import os
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

SLOTS = str(Path(__file__).with_name("slots.sh"))


class Slots(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.env = {**os.environ, "T3_SLOTS_DIR": str(self.dir / "slots"), "T3_SLOTS_POLL": "0.2"}
        self.env.pop("T3_SLOTS_HELD", None)
        self.env.pop("T3_SLOTS_STALE_MIN", None)
        self.procs = []

    def tearDown(self):
        for job in (self.dir / "slots.jobs").glob("*"):
            if not (job / "exit").exists():
                self.slots("cancel", job.name)
        for proc in self.procs:
            proc.kill()
            proc.communicate()
        self.tmp.cleanup()

    def slots(self, *args, **env):
        return subprocess.run(["bash", SLOTS, *args], env={**self.env, **env}, capture_output=True, text=True, timeout=40)

    def start(self, name, script, maximum="1"):
        proc = subprocess.Popen(
            ["bash", SLOTS, "run", "r", maximum, name, "--", "bash", "-c", script],
            env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True,
        )
        self.procs.append(proc)
        return proc

    def until(self, check, what):
        end = time.time() + 15
        while time.time() < end:
            if check():
                return
            time.sleep(0.05)
        self.fail(f"timed out: {what}")

    def status(self):
        return self.slots("status", "r").stdout

    def job(self, name):
        for line in self.status().splitlines():
            if f"  {name}: " in line:
                return line.split()[1]

    def test_output_and_exit_code(self):
        done = self.slots("run", "r", "1", "a", "--", "bash", "-c", "echo out; echo err >&2; exit 7")
        self.assertEqual(done.returncode, 7)
        self.assertEqual(done.stdout, "out\nerr\n")
        self.assertNotIn("holders", self.status())

    def test_arguments_and_cwd_survive(self):
        done = subprocess.run(
            ["bash", SLOTS, "run", "r", "1", "a", "--", "printf", "%s|", "a b", "$HOME", "x\ty", ""],
            env=self.env, cwd=self.dir, capture_output=True, text=True, timeout=40)
        self.assertEqual(done.stdout, "a b|$HOME|x\ty||")

    def test_first_come_first_served_within_max(self):
        log = self.dir / "order"
        names = "abcd"
        procs = []
        for name in names:
            procs.append(self.start(name, f"echo +{name} >> {log}; sleep 0.6; echo -{name} >> {log}"))
            self.until(lambda: self.job(name), f"{name} in line")
        for proc in procs:
            self.assertEqual(proc.wait(30), 0)
        self.assertEqual(log.read_text().split(), [x + n for n in names for x in "+-"])

    def test_two_places_run_two(self):
        a = self.start("a", "sleep 2", "2")
        b = self.start("b", "sleep 2", "2")
        self.until(lambda: self.status().count("holders") == 2, "both hold")
        self.assertEqual((a.wait(20), b.wait(20)), (0, 0))

    def test_killed_caller_keeps_place_and_result(self):
        self.start("first", f"while [ ! -e {self.dir}/go ]; do sleep 0.1; done")
        self.until(lambda: "holders" in self.status(), "first holds")
        caller = self.start("second", "echo late; exit 3")
        self.until(lambda: self.job("second"), "second queued")
        job = self.job("second")
        os.killpg(caller.pid, signal.SIGKILL)
        caller.wait()
        self.assertEqual(self.job("second"), job)
        (self.dir / "go").touch()
        done = self.slots("wait", job)
        self.assertEqual((done.returncode, done.stdout), (3, "late\n"))

    def test_dead_runner_frees_place(self):
        self.start("dead", "sleep 60")
        self.until(lambda: "holders" in self.status(), "dead holds")
        self.start("waiter", "sleep 60")
        self.until(lambda: "queue" in self.status(), "waiter queued")
        for name in ("dead", "waiter"):
            pid = int((self.dir / "slots.jobs" / self.job(name) / "runner").read_text().split("\t")[0])
            os.killpg(pid, signal.SIGKILL)
        self.assertEqual(self.start("next", "echo ok").wait(15), 0)

    def test_reused_pid_is_not_the_holder(self):
        folder = self.dir / "slots/r"
        folder.mkdir(parents=True)
        (folder / "holders").write_text(f"old\t1\tnote\t{os.getpid()}\tThu Jan 1 00:00:00 1970\n")
        self.assertEqual(self.slots("acquire", "r", "1", "new").returncode, 0)

    def test_cancel_stops_job_and_frees_place(self):
        proc = self.start("a", f"sleep 60 & echo $! > {self.dir}/pid; wait")
        self.until(lambda: (self.dir / "pid").exists() and (self.dir / "pid").read_text().strip(), "job runs")
        self.assertEqual(self.slots("cancel", self.job("a")).returncode, 0)
        self.assertEqual(proc.wait(10), 143)
        with self.assertRaises(ProcessLookupError):
            os.kill(int((self.dir / "pid").read_text()), 0)
        self.assertNotIn("holders", self.status())

    def test_nested_run_does_not_deadlock(self):
        done = self.slots("run", "r", "1", "a", "--", "bash", SLOTS, "run", "r", "1", "b", "--", "echo", "in")
        self.assertEqual((done.returncode, done.stdout), (0, "in\n"))

    def test_plain_acquire_still_works(self):
        self.assertEqual(self.slots("acquire", "r", "1", "a").returncode, 0)
        self.assertEqual(self.slots("acquire", "r", "1", "b").returncode, 75)
        self.assertEqual(self.slots("acquire", "r", "1", "c").returncode, 75)
        self.assertIn("next: b", self.slots("release", "r", "a").stdout)
        self.assertEqual(self.slots("acquire", "r", "1", "c").returncode, 75)
        self.assertEqual(self.slots("acquire", "r", "1", "b").returncode, 0)

    def test_rows_from_the_old_version_are_kept(self):
        folder = self.dir / "slots/r"
        folder.mkdir(parents=True)
        (folder / "holders").write_text("old\t1\tnote\n")
        self.assertEqual(self.slots("acquire", "r", "1", "new").returncode, 75)

    def test_stale_limit_and_heartbeat(self):
        folder = self.dir / "slots/r"
        folder.mkdir(parents=True)
        (folder / "holders").write_text("old\t1\tnote\n")
        self.slots("heartbeat", "r", "old")
        self.assertEqual(self.slots("acquire", "r", "1", "new", T3_SLOTS_STALE_MIN="5").returncode, 75)
        (folder / "holders").write_text("old\t1\tnote\n")
        self.assertEqual(self.slots("acquire", "r", "1", "new", T3_SLOTS_STALE_MIN="5").returncode, 0)

    def test_parallel_acquire_never_exceeds_max(self):
        procs = [subprocess.Popen(["bash", SLOTS, "acquire", "r", "3", f"h{i}"], env=self.env, stdout=subprocess.DEVNULL) for i in range(20)]
        self.assertEqual(sorted(p.wait(30) for p in procs), [0] * 3 + [75] * 17)


if __name__ == "__main__":
    unittest.main()
