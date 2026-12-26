#!/usr/bin/env python3
"""serve.py with a window that takes nothing, as one in which text is selected: python tests/serve.py [another serve.py]"""
import os, pathlib, shutil, subprocess, sys, tempfile, time

FILE = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent / "brain" / "teams" / "serve.py")
CHILD = "import time\nfor i in range(4000): print(f'line {i} ' + 'x' * 80)\nopen(r'%s', 'w').write('through')\ntime.sleep(60)"
bad = 0


def check(what, ok, more=""):
    global bad
    bad += not ok
    print("ok " if ok else "BAD", what, "" if ok else more)


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
    run = pathlib.Path(tmp, "swarm-run")
    (run / "logs").mkdir(parents=True), pathlib.Path(tmp, "swarm").mkdir()
    shutil.copy(FILE, run / "serve.py")
    for window in "one that takes nothing", "a usual one":
        mark, log = pathlib.Path(tmp, "mark"), run / "logs" / "scheduler.log"
        mark.unlink(missing_ok=True), log.unlink(missing_ok=True)
        go = "import sys; sys.path.insert(0, r'%s'); import serve; serve.WHAT = {'scheduler': ['-c', %r]}; serve.serve('scheduler')" % (run, CHILD % mark)
        out = subprocess.PIPE if window != "a usual one" else open(pathlib.Path(tmp, "seen"), "w")
        p = subprocess.Popen([sys.executable, "-B", "-c", go], stdout=out)       # (nobody reads the pipe)
        end = time.time() + 15
        while not mark.exists() and time.time() < end:
            time.sleep(0.1)
        check(window + ": the scheduler goes on", mark.exists())
        time.sleep(0.5)
        check("  and all its lines are in the log", log.read_text(encoding="utf-8").count(" line ") == 4000, log.read_text(encoding="utf-8").count(" line "))
        (run / "logs" / "scheduler.stop").write_text("stop")
        try:
            check("  told to stop, it ends", p.wait(10) == 0)
        except subprocess.TimeoutExpired:
            check("  told to stop, it ends", False)
            p.kill()
        check("  and says so in the log", log.read_text(encoding="utf-8").rstrip().endswith("is off"))
        if out is not subprocess.PIPE:
            out.close()
            seen = pathlib.Path(tmp, "seen").read_text(encoding="utf-8", errors="replace")
            check("  the window shows the last line too", seen.rstrip().endswith("is off"), seen[-200:])
    # The runner is not started again: what it ended with is passed on, whether the window takes anything or not.
    for window, code in ("one that takes nothing", 3), ("a usual one", 3), ("a usual one", 0):
        log = run / "logs" / "runner.log"
        log.unlink(missing_ok=True)
        go = "import sys; sys.path.insert(0, r'%s'); import serve; serve.WHAT = {'runner': ['-c', %r]}; serve.serve('runner')" % (run, "for i in range(4000): print(f'line {i} ' + 'x' * 80)\nraise SystemExit(%d)" % code)
        p = subprocess.Popen([sys.executable, "-B", "-c", go], stdout=subprocess.PIPE if "nothing" in window else subprocess.DEVNULL)
        try:
            check(f"{window}: the runner ends with {code}, and so does this", p.wait(15) == code, p.returncode)
        except subprocess.TimeoutExpired:
            check(f"{window}: the runner ends with {code}, and so does this", False)
            p.kill()
        check("  with all its lines in the log", log.read_text(encoding="utf-8").count(" line ") == 4000)
print("bad:", bad)
sys.exit(bad > 0)
