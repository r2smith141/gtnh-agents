"""Runs the play server's script runner or scheduler from the teams' clone; shows what it says and keeps it in logs/.

  python serve.py runner | scheduler [--check]

--check only says whether the play server answers. Ctrl+C ends it, and so does stop-scheduler.cmd for the scheduler. A scheduler that
ends by itself is started again after 5 seconds; when and how it ended is in logs/scheduler.log. A click in its window, which selects text
there and stops all that writes to it, stops neither: what the window does not take in time is only in the log. Its own exit code is that
of what ended by itself, and 0 when it was told to end."""
import json, os, queue, subprocess, sys, threading, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CLONE = os.path.join(os.path.dirname(HERE), "swarm")
PORT = "25660"
AGAIN, WAIT = ("scheduler",), 5     # what is started again when it ends by itself, and after how many seconds
WHAT = {"runner": ["scripts/run.py", "--port", PORT, "serve"], "scheduler": ["-m", "scheduler", "--port", PORT, "run"]}


def window():
    """What shows a line in the window, and never waits for it: with text selected in it Windows let nobody write there, the scheduler's
    lines were not read any more, and it stood still from its next full pipe on."""
    lines = queue.Queue(1000)

    def show():
        while True:
            line = lines.get()
            try:
                print(line, flush=True)
            except (OSError, ValueError):
                pass
            lines.task_done()

    def put(line):
        try:
            lines.put_nowait(line)
        except queue.Full:
            pass

    def rest(seconds, code):
        """At the end: the last lines too, if the window takes them."""
        end = time.monotonic() + seconds
        while lines.unfinished_tasks and time.monotonic() < end:
            time.sleep(0.02)
        if lines.unfinished_tasks:
            os._exit(code)     # (Else Python would wait for the one that waits for the window.)

    threading.Thread(target=show, daemon=True).start()
    return put, rest


def answers():
    try:
        with urllib.request.urlopen("http://127.0.0.1:%s/agents" % PORT, data=b"{}", timeout=5) as r:
            return bool(json.load(r).get("ok"))
    except (OSError, ValueError):
        return False


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else ""
    if name not in WHAT:
        sys.exit(__doc__)
    if not answers():
        sys.exit("The play server does not answer on port %s: start it first." % PORT)
    if "--check" in sys.argv:
        return print("the play server answers")
    serve(name)


def serve(name):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    show, rest = window()
    halt, child = os.path.join(HERE, "logs", name + ".stop"), []
    stopped = threading.Event()     # told to end: not started again
    if os.path.exists(halt):
        os.remove(halt)             # (an old one)

    def watch():
        while not stopped.is_set():
            if os.path.exists(halt):
                stopped.set()
                for p in child:
                    p.terminate()
                try:
                    os.remove(halt)
                except OSError:
                    pass            # (Whoever wrote it has it open still: it goes at the next start.)
            time.sleep(0.5)

    threading.Thread(target=watch, daemon=True).start()
    with open(os.path.join(HERE, "logs", name + ".log"), "a", encoding="utf-8") as log:
        def say(line):
            line = time.strftime("%Y-%m-%d %H:%M:%S ") + line.rstrip()
            log.write(line + "\n")
            log.flush()
            show(line)

        while not stopped.is_set():
            p = subprocess.Popen([sys.executable, "-u", *WHAT[name]], cwd=CLONE, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
            child[:] = [p]
            if stopped.is_set():
                p.terminate()       # (told to end just as this one was started)
            say("-- %s started" % name)
            while True:
                try:
                    for line in p.stdout:
                        say(line)
                    code = p.wait()
                    break
                except KeyboardInterrupt:
                    stopped.set()   # (it got the Ctrl+C too, and ends by itself)
            again = name in AGAIN and not stopped.is_set()
            say("-- %s ended, code %s%s" % (name, code, "; started again in %d seconds, Ctrl+C to leave it" % WAIT if again else ""))
            if not again:
                break
            try:
                stopped.wait(WAIT)
            except KeyboardInterrupt:
                stopped.set()
        say("-- %s is off" % name)
    # (Told to end, it ended well, whatever the code of what was ended. A crash has a number on Windows that is too large to pass on.)
    code = 0 if stopped.is_set() else code if 0 <= code < 256 else 1
    rest(1, code)
    sys.exit(code)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
