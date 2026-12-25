#!/usr/bin/env python3
"""The game's time warped and held (Time.java): only the clock on the wall may tell the difference.

    tests/time_warp.py <server directory> [port]

Starts and stops the server by itself (run-headless.sh), twice, and plays in a new world each time (WarpTest-...); it
deletes nothing. The server has to be a spare one with online-mode=false, bound to this machine: a person joins it by
a bare connection. Forge with UniMixins is enough.
"""
import json, os, re, shutil, socket, struct, subprocess, sys, threading, time, urllib.request

server = sys.argv[1]
port = int(sys.argv[2]) if len(sys.argv) > 2 else 25680
failed, NAME = [], "Ada"


def ask(order, **q):
    req = urllib.request.Request("http://127.0.0.1:%d/%s" % (port, order), json.dumps(q).encode())
    try:
        return json.load(urllib.request.urlopen(req, timeout=90))
    except urllib.error.HTTPError as e:
        return json.load(e)


def me(order, **q):
    return ask(order, name=NAME, **q)


def console(*lines):
    with open(server + "/console.in", "a", newline="\n") as f:
        f.write("".join(l + "\n" for l in lines))
    time.sleep(0.6)


def check(what, ok, got=""):
    print(("ok    " if ok else "FAIL  ") + what + ("" if ok else "   got: " + json.dumps(got)[:600]), flush=True)
    if not ok:
        failed.append(what)


def setting(path, pattern, line):
    s = open(path, encoding="utf-8").read()
    s, n = re.subn(pattern, line, s)
    if not n:
        section = re.search(r"(?m)^time \{\n", s)
        s = s[:section.end()] + line + "\n" + s[section.end():] if section else s + "\ntime {\n%s\n}\n" % line
    open(path, "w", encoding="utf-8", newline="\n").write(s)


def start(enabled):
    world = time.strftime("WarpTest-%m%d-%H%M%S")
    setting(server + "/server.properties", r"(?m)^level-name=.*", "level-name=" + world)
    setting(server + "/config/gtnhagents.cfg", r"(?m)^ *B:enabled=.*(?=\n[^}]*I:most)", "    B:enabled=" + enabled)
    # (By its whole path: Windows would take the bash of its own Linux, which knows no /c/.)
    p = subprocess.Popen([shutil.which("bash"), "run-headless.sh"], cwd=server, env=dict(os.environ, HEAP="1G"))
    for _ in range(240):
        time.sleep(0.5)
        try:
            if ask("agents").get("ok"):
                time.sleep(5)  # (The game itself makes up for what its first ticks took too long.)
                return p
        except OSError:
            if p.poll() is not None:
                break
    sys.exit("the server did not come up: see logs/console.log")


def stop(p):
    console("stop")
    p.wait(90)


def tick():
    return ask("time")["tick"]


def pace(seconds):
    """Ticks a second, over some seconds, by the wall's clock."""
    a, t = tick(), time.time()
    time.sleep(seconds)
    return (tick() - a) / (time.time() - t)


def till_usual(seconds):
    begun = time.time()
    while time.time() - begun < seconds:
        r = ask("time")
        if r["now"] == "usual":
            return r
        time.sleep(0.05)
    return r


# ---- a person: as much of the game's protocol (1.7.10, with Forge's handshake) as it takes to stand in the world

class Person:

    def __init__(self, name):
        game = int(re.search(r"(?m)^server-port=(\d+)", open(server + "/server.properties").read()).group(1))
        s = self.connect(game, 1)
        self.send(0, b"")
        info = json.loads(self.string(self.read()[1])[0])
        self.mods = [(m["modid"], m["version"]) for m in info.get("modinfo", {}).get("modList", [])]
        s.close()
        self.connect(game, 2)
        self.send(0, self.text(name))
        self.reader = threading.Thread(target=self.live, daemon=True)
        self.why = None
        self.reader.start()

    def connect(self, game, then):
        self.sock = socket.create_connection(("127.0.0.1", game), 30)
        self.sock.settimeout(60)
        self.send(0, self.var(5) + self.text("127.0.0.1\0FML\0") + struct.pack(">H", game) + self.var(then))
        return self.sock

    @staticmethod
    def var(n):
        out = b""
        while True:
            out += bytes([n & 127 | (128 if n > 127 else 0)])
            n >>= 7
            if not n:
                return out

    def text(self, s):
        return self.var(len(s.encode())) + s.encode()

    @staticmethod
    def unvar(b, i=0):
        n = k = 0
        while True:
            n |= (b[i] & 127) << 7 * k
            k, i = k + 1, i + 1
            if not b[i - 1] & 128:
                return n, i

    def string(self, b, i=0):
        n, i = self.unvar(b, i)
        return b[i:i + n].decode("utf-8", "replace"), i + n

    def send(self, packet, body):
        body = self.var(packet) + body
        self.sock.sendall(self.var(len(body)) + body)

    def payload(self, channel, data):
        self.send(0x17, self.text(channel) + struct.pack(">H", len(data)) + data)

    def exactly(self, n):
        out = b""
        while len(out) < n:
            more = self.sock.recv(n - len(out))
            if not more:
                raise OSError("closed")
            out += more
        return out

    def read(self):
        head = b""
        while not head or head[-1] & 128:
            head += self.exactly(1)
        b = self.exactly(self.unvar(head)[0])
        n, i = self.unvar(b)
        return n, b[i:]

    def live(self):
        playing = False
        try:
            while True:
                n, b = self.read()
                if not playing:
                    if n == 0:
                        self.why = b[:300]
                        return
                    playing = True
                elif n == 0:
                    self.send(0, b[:4])
                elif n == 0x40:
                    self.why = self.string(b)[0]
                elif n == 0x3F:
                    channel, i = self.string(b)
                    if channel == "FML|HS":
                        kind = b[i + 2]
                        if kind == 0:
                            self.payload("FML|HS", b"\1\2")
                            self.payload("FML|HS", b"\2" + self.var(len(self.mods)) + b"".join(self.text(a) + self.text(v) for a, v in self.mods))
                        elif kind in (2, 3):
                            self.payload("FML|HS", bytes([255, kind]))
        except OSError as e:
            self.why = self.why or str(e)

    def leave(self):
        self.sock.close()


# ---- switched off (as it is unless the config says otherwise)

p = start("false")
try:
    r = ask("time")
    check("off: the order still tells the tick", r.get("ok") and r["enabled"] is False and r["tick"] >= 0, r)
    for what in ({"rate": 5, "ticks": 100, "idle": True}, {"auto": 5}, {"hold": 5}):
        r = ask("time", **what)
        check("off: refused, " + json.dumps(what), not r["ok"] and "time.enabled" in r["error"], r)
    v = pace(4)
    check("off: 20 ticks a second", 19 <= v <= 21, v)
finally:
    stop(p)

# ---- switched on

p = start("true")
try:
    v = pace(4)
    check("on, nothing asked: 20 ticks a second", 19 <= v <= 21, v)
    ask("spawn", name=NAME)
    time.sleep(2)
    x, y, z = (int(v // 1) for v in me("state")["pos"])
    # A floor in the air with a furnace on it, and a lane to walk along.
    y = 200
    for x0 in range(x - 2, x + 62, 32):
        console(*["setblock %d %d %d minecraft:stone" % (a, y - 1, b) for a in range(x0, min(x0 + 32, x + 62)) for b in range(z - 1, z + 2)])
    console("tp %s %.1f %d %.1f" % (NAME, x + 0.5, y, z + 0.5), "effect %s clear" % NAME)
    console("setblock %d %d %d minecraft:furnace 5 replace {Items:[{Slot:0b,id:4s,Count:64b,Damage:0s},{Slot:1b,id:173s,Count:9b,Damage:0s}]}" % (x - 1, y, z))
    time.sleep(1)

    def baked():
        """Ticks the furnace has burned (one block of coal: 16000), and the tick it is, read while no tick can run in between."""
        ask("time", hold=20)
        t = tick()
        f = me("block", at=[x - 1, y, z], machine=True)
        k = f.get("keeps", {})
        assert tick() == t, "a tick ran while time was held"
        ask("time", hold=0)
        burned = 16000 - k.get("BurnTime", 16001)
        # (An item takes 200 ticks: what it is at with this one goes with that.)
        assert burned < 0 or (burned - k["CookTime"]) % 200 in (0, 1, 199), f
        return t, burned, f

    t0, b0, f = baked()
    check("the furnace burns", b0 >= 0 and f.get("keeps", {}).get("BurnTime", 0) > 0, f)
    time.sleep(3)
    t1, b1, f = baked()
    check("usual pace: a tick of baking a tick (%d, %d)" % (t1 - t0, b1 - b0), t1 - t0 == b1 - b0 > 40, [t1 - t0, b1 - b0, f])
    for rate in (3, 10, 20):
        t0, b0, f = baked()
        began = time.time()
        r = ask("time", rate=rate, ticks=600, idle=True)
        check("warp %d is taken" % rate, r["ok"] and r["now"] == "warped" and r["rate"] == rate, r)
        r = till_usual(40)
        took = time.time() - began
        t1, b1, f = baked()
        check("warp %d: a tick of baking a tick (%d, %d), and it ends by itself" % (rate, t1 - t0, b1 - b0), t1 - t0 == b1 - b0 >= 600 and "over" in r.get("ended", ""), [t1 - t0, b1 - b0, r])
        print("      600 ticks in %.1f s: %.0f a second (asked for %d)" % (took, 600 / took, rate * 20))
        # (How near it comes to the pace asked for is the machine's affair, and what else runs on it.)
        check("warp %d: faster than the usual pace" % rate, 600 / took > 40, took)
    b = baked()[1]
    r = me("tend", at=[x - 1, y, z], take=[2])
    n = sum(r.get("took", {}).values())
    check("and an item is done each 200 ticks (%d in %d)" % (n, b), b // 200 <= n <= b // 200 + 1 and n >= 9, r)
    v = pace(4)
    check("after a warp: 20 ticks a second, none made up", 19 <= v <= 21, v)

    r = ask("time", rate=10, ticks=600)
    check("no warp while an agent has nothing to do", not r["ok"] and NAME in r["error"], r)
    r = ask("time", rate=10)
    check("no warp without an end", not r["ok"] and "ticks" in r["error"], r)
    r = ask("time", rate=500, ticks=10, idle=True)
    check("no more than the config allows", not r["ok"], r)

    # The body's own time: the same walk and the same dig, at the usual pace and warped by itself while she is busy.
    def walk():
        console("tp %s %.1f %d %.1f" % (NAME, x + 0.5, y, z + 0.5))
        me("look", yaw=-90, pitch=0)
        time.sleep(0.5)
        a, began = me("state")["pos"], time.time()
        r = me("hold", forward=1, ticks=200)
        took = time.time() - began
        time.sleep(0.5)
        return round(me("state")["pos"][0] - a[0], 2), took, r

    def dig():
        console("setblock %d %d %d minecraft:dirt" % (x + 1, y, z), "tp %s %.1f %d %.1f" % (NAME, x + 0.5, y, z + 0.5))
        time.sleep(0.5)
        ask("time", hold=20)
        a = tick()
        me("dig", at=[x + 1, y, z])
        ask("time", hold=20)
        n = tick() - a
        ask("time", hold=0)
        return n

    slow, digs = walk(), [dig() for _ in range(3)]
    r = ask("time", auto=10)
    check("the automatic warp is taken, and waits for her to be busy", r["ok"] and r["auto"] == 10 and r["now"] == "usual", r)
    fast, quick = walk(), [dig() for _ in range(3)]
    check("a walk of 200 ticks goes as far (%s, %s blocks) in less time (%.1f s, %.1f s)" % (slow[0], fast[0], slow[1], fast[1]), abs(slow[0] - fast[0]) < 0.05 and slow[0] > 20 and fast[1] < slow[1] / 4, [slow, fast])
    check("a block takes as many ticks to dig (%s, %s, and up to 2 between the orders)" % (digs, quick), abs(min(digs) - min(quick)) <= 2 and min(digs) > 10, [digs, quick])
    v = pace(3)
    check("the automatic warp stops with her work", 19 <= v <= 21, v)

    ask("time", auto=1)
    me("hold", ticks=6000, wait=0)
    ask("time", rate=5, ticks=20000)
    console("effect %s 7 1 0" % NAME)
    r = till_usual(5)
    check("a hurt ends a warp", "hurt" in r.get("ended", ""), r)
    ask("time", rate=5, ticks=20000)
    me("stop")
    r = till_usual(5)
    check("a task's end ends a warp", "task is over" in r.get("ended", ""), r)
    ask("time", rate=5, ticks=20000, idle=True)
    ask("tell", **{"from": "tester", "to": NAME, "text": "come here"})
    r = till_usual(5)
    check("something asked ends a warp", "asked" in r.get("ended", ""), r)

    # Held.
    r = ask("time", hold=8)
    a = r["tick"]
    time.sleep(3)
    r = me("state")
    check("held: what only looks is answered, and no tick runs", r["ok"] and tick() == a and ask("time")["now"] == "held", [a, ask("time")])
    r = me("look", yaw=0, pitch=0)
    b = ask("time")
    check("held: the first order that does something lets time go", r["ok"] and b["now"] == "usual" and "look" in b.get("ended", ""), [r, b])
    a = tick()
    ask("time", hold=3)
    began = time.time()
    till_usual(10)
    took, a, t = time.time() - began, tick(), time.time()
    time.sleep(3)
    v = (tick() - a) / (time.time() - t)
    check("held: over by itself (%.1f s), and no ticks made up for it (%.1f a second)" % (took, v), 2.5 < took < 4 and 19 <= v <= 21, [took, v])
    for order, q, ends in (("base", {}, False), ("base", {"claim": [x, y, z, x + 1, y + 1, z + 1], "as": "warptest"}, True), ("base", {"unclaim": "warptest"}, True)):
        ask("time", hold=10)
        r, now = me(order, **q), ask("time")["now"]
        check("held: %s %s %s it" % (order, list(q), "ends" if ends else "does not end"), r["ok"] and now == ("usual" if ends else "held"), [r, now])
        ask("time", hold=0)
    # An order begun before the hold, whose planner is only told how it goes meanwhile.
    told = []
    asker = threading.Thread(target=lambda: told.append(me("hold", ticks=6000, wait=2)))
    asker.start()
    time.sleep(0.7)
    ask("time", hold=10)
    asker.join()
    now = ask("time")["now"]
    check("held: another planner told that its order is running does not end it", "running" in told[0] and now == "held", [told, now])
    me("stop")
    # Two planners at once, one acting and one holding: whichever comes first, both are answered and time goes on.
    begun, good = time.time(), True
    for i in range(25):
        both = [threading.Thread(target=lambda o=o, q=q: told.append((me if o == "look" else ask)(o, **q))) for o, q in (("look", {"yaw": i, "pitch": 0}), ("time", {"hold": 3}))]
        [t.start() for t in both], [t.join() for t in both]
        good = good and told[-1]["ok"] and told[-2]["ok"]
        ask("time", hold=0)
    check("an act and a hold at once: both answered, 25 times in %.0f s" % (time.time() - begun), good and time.time() - begun < 25, told[-2:])
    r = ask("time", hold=600)
    check("no longer than a minute", not r["ok"], r)

    # A person.
    ask("time", rate=5, ticks=40000, idle=True)
    who = Person("Visitor")
    r = till_usual(30)
    check("a person joining ends a warp", "Visitor" in r.get("ended", ""), [r, str(who.why)])
    v = pace(4)
    check("with a person in the world: 20 ticks a second", 19 <= v <= 21, v)
    for what in ({"rate": 5, "ticks": 100, "idle": True}, {"auto": 5}, {"hold": 5}):
        r = ask("time", **what)
        check("with a person in the world: refused, " + json.dumps(what), not r["ok"] and "Visitor" in r["error"], r)
    who.leave()
    time.sleep(3)
    ask("time", hold=30)
    who = Person("Visitor")
    r = till_usual(25)
    check("a person joining ends a hold", "Visitor" in r.get("ended", ""), [r, str(who.why)])
    time.sleep(2)
    check("and is in the world", any(o["name"] == "Visitor" for o in ask("players")["players"]), [ask("players"), str(who.why)])
    who.leave()
    time.sleep(3)

    # The console, and the stop.
    ask("time", hold=50)
    began = time.time()
finally:
    stop(p)
check("the console's stop is heard while time is held (%.0f s)" % (time.time() - began), time.time() - began < 25, time.time() - began)

print("%d failed" % len(failed) if failed else "all ok")
sys.exit(1 if failed else 0)
