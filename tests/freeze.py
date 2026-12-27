#!/usr/bin/env python3
"""The runner when its whole process stands still for a while, as in a freeze of the PC, and when a script really hogs. Needs no server.

  python tests/freeze.py

The runner is a process of its own here, against the pretend mod, and is halted and let go on from outside."""
import asyncio
import ctypes
import os
import pathlib
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tests")]
from fakemod import World  # noqa: E402
from gtnh import body as body_module, runner as runner_module  # noqa: E402
from gtnh.line import Broken, Line  # noqa: E402

PORT, HOG = 25798, 2
failed = []


def check(what, ok, more=""):
    print(("ok      " if ok else "FAILED  ") + what + ("" if ok else f": {more}"), flush=True)
    if not ok:
        failed.append(what)


# ---- the process that is halted

def child(here):
    # (A fault in the body's own code: an endless loop under its file's name.)
    made = {}
    exec(compile("async def spin(self):\n    while True: pass\n", body_module.__file__, "exec"), made)
    body_module.Body.spin = made["spin"]

    async def main():
        w = World(speed=200)
        for n in ("Ada", "Bram"):
            w.spawn(n)
        mod = await w.serve(PORT)  # noqa: F841 (kept, or it is closed)
        r = runner_module.Runner(PORT, routines=here)
        r.HOG, r.STUCK, r.LOOK = HOG, 600, 0.2
        r.aside.look = lambda bodies: None
        loop, me = asyncio.get_running_loop(), threading.get_ident()

        def hit():
            """Thrown at the loop itself, as it waits for something to do; so at no script."""
            for _ in range(5):
                time.sleep(0.7)
                ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(me), ctypes.py_object(runner_module.Hogging))
                loop.call_soon_threadsafe(lambda: None)
            print("five were thrown", flush=True)

        async def ears():
            while True:
                if (pathlib.Path(here) / "throw").exists():
                    (pathlib.Path(here) / "throw").unlink()
                    threading.Thread(target=hit, daemon=True).start()
                await asyncio.sleep(0.1)

        ear = asyncio.create_task(ears())  # noqa: F841
        await r.serve()

    getattr(runner_module, "lasting", asyncio.run)(main())


# ---- the test

def halt(p, on):
    if os.name != "nt":
        return p.send_signal(signal.SIGSTOP if on else signal.SIGCONT)
    k, n = ctypes.WinDLL("kernel32"), ctypes.WinDLL("ntdll")
    k.OpenProcess.restype, n.NtSuspendProcess.argtypes, n.NtResumeProcess.argtypes = ctypes.c_void_p, [ctypes.c_void_p], [ctypes.c_void_p]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.OpenProcess(0x0800, False, p.pid)     # (PROCESS_SUSPEND_RESUME)
    try:
        if (n.NtSuspendProcess if on else n.NtResumeProcess)(h):
            raise OSError("could not halt the process")
    finally:
        k.CloseHandle(h)


async def main():
    here = pathlib.Path(tempfile.mkdtemp(prefix="routines-"))
    (here / "sit.py").write_text("async def run(body):\n    import asyncio\n    await asyncio.sleep(600)\n")
    (here / "quick.py").write_text("async def run(body):\n    return {'v': 1}\n")
    (here / "hog.py").write_text("async def run(body):\n    while True: pass\n")
    (here / "deep.py").write_text("import json\nasync def run(body):\n    while True: json.loads(json.dumps(list(range(500))))\n")
    (here / "beside.py").write_text("import asyncio\nasync def run(body):\n    await asyncio.gather(body.spin(), asyncio.sleep(1))\n")
    out = open(here / "out.txt", "w+", encoding="utf-8")
    p = subprocess.Popen([sys.executable, "-u", __file__, "child", str(here)], stdout=out, stderr=subprocess.STDOUT)
    says = lambda: (here / "out.txt").read_text(encoding="utf-8")  # noqa: E731
    try:
        for _ in range(100):
            await asyncio.sleep(0.1)
            if "the mod is there" in says():
                break
        line = await Line.open(PORT + 2000)

        async def go(body, routine, seconds=20):
            r = await line.order("start", body=body, routine=routine, args={})
            return await line.order("wait", run=r["run"], seconds=seconds) if r["ok"] else r

        sits = (await line.order("start", body="Bram", routine="sit"))["run"]
        n = 0
        while n < 8 and p.poll() is None:
            n += 1
            halt(p, True)
            await asyncio.sleep(HOG + 2)
            halt(p, False)
            await asyncio.sleep(0.3 * (n % 4))
        await asyncio.sleep(HOG + 1.5)
        check("stood still eight times, longer than a script may hog: the runner is there", p.poll() is None, f"it ended after {n}: " + says()[-900:])
        check("  and it threw at nobody", "Hogging" not in says(), says()[-900:])
        r = await line.order("wait", run=sits, seconds=0.1)
        check("  the script that only waited goes on", r["state"] == "running", r)
        r = await go("Ada", "quick")
        check("  and others are begun", r.get("state") == "done", r)

        for name in ("hog", "deep", "beside"):
            t = time.monotonic()
            r = await go("Ada", name)
            check(f"a script that hogs is thrown out ({name})", r["state"] == "stuck" and r["kind"] == "bug" and time.monotonic() - t < HOG + 4, (r, time.monotonic() - t))
        r = await line.order("start", body="Ada", routine="hog")
        await asyncio.sleep(0.5)
        for _ in range(3):
            halt(p, True)
            await asyncio.sleep(HOG + 1)
            halt(p, False)
            await asyncio.sleep(0.5)
        r = await line.order("wait", run=r["run"], seconds=10)
        check("  also when the process stands still meanwhile", r["state"] == "stuck" and r["kind"] == "bug", r)
        r = await line.order("wait", run=sits, seconds=0.1)
        check("  and the other script goes on", r["state"] == "running", r)

        (here / "throw").touch()
        for _ in range(80):
            await asyncio.sleep(0.1)
            if "five were thrown" in says() or p.poll() is not None:
                break
        await asyncio.sleep(1)
        check("a Hogging that hits no script does not end the runner", p.poll() is None and "on it goes" in says(), says()[-900:])
        r = await line.order("wait", run=sits, seconds=0.1)
        check("  the script that waited goes on", r["state"] == "running", r)
        r = await go("Ada", "quick")
        check("  and others are begun", r.get("state") == "done", r)
        r = await go("Ada", "hog")
        check("  and who hogs then is still thrown out", r["state"] == "stuck" and r["kind"] == "bug", r)
    except (Broken, OSError) as e:
        check("the runner answers", False, f"{e!r}: " + says()[-900:])
    finally:
        p.kill()
        p.wait()
        out.close()
        shutil.rmtree(here, ignore_errors=True)
    print("FAILED: " + "; ".join(failed) if failed else "all passed")
    return bool(failed)


if __name__ == "__main__":
    if sys.argv[1:2] == ["child"]:
        child(sys.argv[2])
    else:
        sys.exit(asyncio.run(main()))
