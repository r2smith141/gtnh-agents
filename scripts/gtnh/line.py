"""One connection held open, a JSON object a line: many orders under way at once, and events as they happen.
The mod speaks it (Line.java) and so does the runner."""
import asyncio
import itertools
import json


class Broken(ConnectionError):
    """The other end is gone; what was under way is not known to be done."""


class Line:

    def __init__(self, reader, writer):
        self._in, self._out = reader, writer
        self._ids = itertools.count(1)
        self._waiting = {}
        self._hearers = []
        self.closed = asyncio.get_running_loop().create_future()
        self.hello = None

    @classmethod
    async def open(cls, port, token="", host="127.0.0.1"):
        reader, writer = await asyncio.open_connection(host, port, limit=1 << 26)
        line = cls(reader, writer)
        line._put({"hello": 1, "token": token})
        try:
            first = await asyncio.wait_for(reader.readline(), 10)
            line.hello = json.loads(first) if first else None
        except (OSError, ValueError, asyncio.TimeoutError):
            pass
        if not isinstance(line.hello, dict) or "hello" not in line.hello:
            writer.close()
            raise Broken(f"port {port} did not say hello (a wrong token, or something else listens there)")
        line._task = asyncio.create_task(line._read())
        return line

    def _put(self, o):
        self._out.write((json.dumps(o) + "\n").encode())

    async def order(self, order, /, **args):
        """The answer, as it is (with "ok"). Orders sent together may be taken in any order."""
        if self.closed.done():
            raise Broken("the line is closed")
        n = next(self._ids)
        self._waiting[n] = f = asyncio.get_running_loop().create_future()
        try:
            self._put({"id": n, "order": order, "args": args})
            return await f
        finally:
            self._waiting.pop(n, None)

    def hear(self, fn):
        """fn(event) is called for every event; the answer takes it off again."""
        self._hearers.append(fn)
        return lambda: fn in self._hearers and self._hearers.remove(fn)

    async def event(self, want, seconds=None):
        """The next event for which want(event) is true."""
        f = asyncio.get_running_loop().create_future()
        off = self.hear(lambda e: want(e) and not f.done() and f.set_result(e))
        try:
            done, _ = await asyncio.wait({f, self.closed}, timeout=seconds, return_when=asyncio.FIRST_COMPLETED)
            if f in done:
                return f.result()
            if done:
                raise Broken("the line closed")
            raise asyncio.TimeoutError
        finally:
            off()

    async def _read(self):
        try:
            while raw := await self._in.readline():
                o = json.loads(raw)
                if "event" in o:
                    for fn in list(self._hearers):
                        try:
                            fn(o)
                        except Exception as e:
                            print("a hearer of events broke:", repr(e))
                elif (f := self._waiting.get(o.get("id"))) and not f.done():
                    f.set_result(o["answer"])
        except (OSError, ValueError):
            pass
        finally:
            if not self.closed.done():
                self.closed.set_result(None)
            for f in self._waiting.values():
                if not f.done():
                    f.set_exception(Broken("the line closed"))
            self._out.close()

    def close(self):
        self._out.close()
        self._task.cancel()
