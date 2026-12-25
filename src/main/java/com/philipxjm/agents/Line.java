package com.philipxjm.agents;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.atomic.AtomicInteger;

import com.google.gson.JsonElement;
import com.google.gson.JsonNull;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

/**
 * The scripts' way in: one connection held open, on which many orders are under way at once and the world's events
 * come as they happen. One JSON object a line, both ways:
 *
 * <pre>
 *   -> {"hello": 1, "token": "..."}                       <- {"hello": 1, "version": "..."}
 *   -> {"id": 7, "order": "goto", "args": {"name": "Ada", "to": [1, 64, 2]}}
 *                                                         <- {"event": "hurt", "name": "Ada", "by": "fall", ...}
 *                                                         <- {"id": 7, "answer": {"ok": true, ...}}
 * </pre>
 *
 * The orders are those of {@link Control}, and nothing is told here that those do not tell: what finds blocks for a
 * watch is {@link Scan}, which knows only what has been seen. It listens on this machine alone, whatever the
 * config's host. What does not begin with a hello is cut off, so that a page in a browser cannot speak to it.
 */
final class Line {

    private static final int MOST_LINES = 16, MOST_ORDERS = 512, MOST_WAITING = 20000, MOST_BYTES = 1 << 20;

    private static volatile Line open;

    private final Control control;
    private final String token;
    private final ServerSocket server;
    private final List<Caller> callers = new CopyOnWriteArrayList<>();
    private final ExecutorService threads = Executors.newCachedThreadPool(r -> {
        Thread t = new Thread(r, "gtnhagents-line");
        t.setDaemon(true);
        return t;
    });

    private Line(int port, String token, Control control) throws IOException {
        this.control = control;
        this.token = token == null ? "" : token.trim();
        server = new ServerSocket(port, 16, InetAddress.getByName("127.0.0.1"));
        threads.execute(this::accept);
    }

    static void open(int port, String token, Control control) throws IOException {
        open = new Line(port, token, control);
    }

    static void shut() {
        Line l = open;
        open = null;
        WATCHES.clear();
        if (l == null) return;
        try {
            l.server.close();
        } catch (IOException e) {
            // Shut already.
        }
        for (Caller c : l.callers) c.end();
        l.threads.shutdownNow();
    }

    private void accept() {
        while (!server.isClosed()) try {
            Socket s = server.accept();
            if (callers.size() >= MOST_LINES) {
                s.close();
                continue;
            }
            s.setTcpNoDelay(true);
            Caller c = new Caller(s);
            callers.add(c);
            threads.execute(c::read);
        } catch (IOException | RuntimeException e) {
            if (!server.isClosed()) AgentLog.error("line", e);
        }
    }

    // ------------------------------------------------------------------------------------------------ events

    /** Something happened: told to whoever holds a line. (Put to words off the server's thread; what is given is not to change after.) */
    static void tell(String event, Object... pairs) {
        Line l = open;
        if (l == null || l.callers.isEmpty()) return;
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("event", event);
        for (int i = 0; i + 1 < pairs.length; i += 2) if (pairs[i + 1] != null) m.put((String) pairs[i], pairs[i + 1]);
        for (Caller c : l.callers) if (c.greeted) c.say(m);
    }

    // ------------------------------------------------------------------------------------------------ watches

    /** A kind of block an agent keeps an eye out for: told of once each, as they come to be known. */
    private static final class Watch {

        final int id;
        final String name;
        final Spec what;
        final int radius;
        final Set<Long> told = new HashSet<>();

        Watch(int id, String name, Spec what, int radius) {
            this.id = id;
            this.name = name;
            this.what = what;
            this.radius = radius;
        }
    }

    private static final int MOST_WATCHES = 64;
    /** So many blocks are told of in one event at the most; the rest in the next. */
    private static final int AT_ONCE = 32;
    /** (Touched on the server's thread, but for the shutting.) */
    private static final List<Watch> WATCHES = new CopyOnWriteArrayList<>();
    private static int lastWatch, turn, rest;

    /** One watch is looked to every fourth tick, however many there are: the server's time they take has a limit. */
    static void tick() {
        if (WATCHES.isEmpty() || --rest > 0) return;
        rest = 4;
        Watch w = WATCHES.get(turn++ % WATCHES.size());
        Agent a = null;
        for (Agent one : Agents.INSTANCE.all()) if (one.name.equals(w.name)) a = one;
        if (a == null) {
            WATCHES.remove(w);
            return;
        }
        if (!a.alive()) return;
        List<Object> fresh = new ArrayList<>();
        // (As many more as were told of already, or those farther off would stay unsaid behind them.)
        for (Scan.Hit h : Scan.find(a.player, w.what, w.radius, 0, 255, w.told.size() + AT_ONCE, false).hits) {
            if (fresh.size() >= AT_ONCE) break;
            if (w.told.add(Burrow.key(h.x, h.y, h.z))) fresh.add(h.json(a.player.worldObj));
        }
        if (w.told.size() > 20000) w.told.clear();
        if (!fresh.isEmpty()) tell("seen", "name", w.name, "watch", w.id, "what", w.what.words, "blocks", fresh);
    }

    private static Object watch(JsonObject q) throws Exception {
        if (!q.has("name") || !q.has("what")) throw new IllegalArgumentException("watch: name, what (and radius, 64 at most)");
        return Agents.call(() -> {
            Agent a = Agents.INSTANCE.get(q.get("name").getAsString());
            if (WATCHES.size() >= MOST_WATCHES) throw new IllegalStateException("no more than " + MOST_WATCHES + " watches: 'unwatch' some");
            Watch w = new Watch(++lastWatch, a.name, new Spec(q.get("what").getAsString()), Math.max(4, Math.min(64, q.has("radius") ? q.get("radius").getAsInt() : 48)));
            WATCHES.add(w);
            Map<String, Object> m = Agent.yes();
            m.put("watch", w.id);
            return m;
        }, 30);
    }

    private static Object unwatch(JsonObject q) throws Exception {
        if (!q.has("watch")) throw new IllegalArgumentException("unwatch: watch, its number");
        int id = q.get("watch").getAsInt();
        return Agents.call(() -> {
            WATCHES.removeIf(w -> w.id == id);
            return Agent.yes();
        }, 30);
    }

    // ------------------------------------------------------------------------------------------------ orders of the line's own

    private static final Set<String> OWN = new HashSet<>(java.util.Arrays.asList("watch", "unwatch", "pulse", "count"));

    private Object own(String order, JsonObject args) throws Exception {
        // (These only look. Said each time: the thread may have been at an order before that does something, see Time.)
        if (OWN.contains(order)) Time.ordered(order, true);
        switch (order) {
            case "watch":
                return watch(args);
            case "unwatch":
                return unwatch(args);
            case "pulse":
                return pulse();
            case "count":
                return count(args);
            default:
                return control.call(order, args);
        }
    }

    /** All the agents in few words (a 'state' of each would be long): for whoever looks in on many of them often. */
    private static Object pulse() throws Exception {
        return Agents.call(() -> {
            Map<String, Object> all = new LinkedHashMap<>();
            for (Agent a : Agents.INSTANCE.all()) {
                Map<String, Object> o = new LinkedHashMap<>();
                o.put("pos", new double[] { Agent.r(a.player.posX), Agent.r(a.player.posY), Agent.r(a.player.posZ) });
                o.put("dimension", a.player.dimension);
                o.put("alive", a.alive());
                o.put("health", Agent.r(a.player.getHealth()));
                o.put("food", a.player.getFoodStats().getFoodLevel());
                Task t = a.task != null && !a.task.courtesy ? a.task : null;
                o.put("task", t == null ? null : t.what);
                o.put("doing", t == null ? null : t.doing());
                o.put("carries", Inv.totals(a.player));
                o.put("free", Inv.freeSlots(a.player));
                all.put(a.name, o);
            }
            Map<String, Object> m = Agent.yes();
            m.put("agents", all);
            // (How far round an agent the world is there to be seen, in blocks.)
            m.put("view", 16 * net.minecraft.server.MinecraftServer.getServer().getConfigurationManager().getViewDistance());
            return m;
        }, 30);
    }

    /** How many of each kind named an agent carries; and with 'store', how many the chests about a place were last seen to hold. */
    private static Object count(JsonObject q) throws Exception {
        if (!q.has("name") || !q.has("what") || !q.get("what").isJsonArray()) throw new IllegalArgumentException("count: name, what (a list of kinds), and store ([x, y, z]), radius");
        List<Spec> kinds = new ArrayList<>();
        for (JsonElement e : q.getAsJsonArray("what")) kinds.add(new Spec(e.getAsString()));
        return Agents.call(() -> {
            Agent a = Agents.INSTANCE.get(q.get("name").getAsString());
            Map<String, Object> m = Agent.yes(), carried = new LinkedHashMap<>();
            for (Spec s : kinds) carried.put(s.words, Inv.count(a.player, s));
            m.put("carried", carried);
            if (!q.has("store")) return m;
            com.google.gson.JsonArray c = q.getAsJsonArray("store");
            double[] at = { c.get(0).getAsDouble(), c.get(1).getAsDouble(), c.get(2).getAsDouble() };
            int radius = q.has("radius") ? Math.max(1, Math.min(64, q.get("radius").getAsInt())) : 16, chests = 0, unopened = 0, free = 0;
            Map<String, Integer> stored = new LinkedHashMap<>();
            for (Spec s : kinds) stored.put(s.words, 0);
            for (Scan.Hit h : Store.about(a.player.worldObj, at, radius, Store.chests())) {
                chests++;
                Store.Seen seen = Store.seen(a.player.worldObj, h.x, h.y, h.z);
                if (seen == null) {
                    unopened++;
                    continue;
                }
                free += seen.free;
                for (Spec s : kinds) stored.merge(s.words, seen.count(s), Integer::sum);
            }
            m.put("stored", stored);
            m.put("chests", chests);
            m.put("unopened", unopened);
            m.put("freeSlots", free);
            return m;
        }, 30);
    }

    // ------------------------------------------------------------------------------------------------ one who holds a line

    private final class Caller {

        private final Socket socket;
        private final BlockingQueue<Object> out = new LinkedBlockingQueue<>(MOST_WAITING);
        private final AtomicInteger under = new AtomicInteger();
        volatile boolean greeted;

        Caller(Socket socket) {
            this.socket = socket;
        }

        /** Said when its turn comes; one that does not listen is cut off rather than kept for. */
        void say(Object o) {
            if (!out.offer(o)) end();
        }

        void end() {
            callers.remove(this);
            try {
                socket.close();
            } catch (IOException e) {
                // Gone already.
            }
        }

        private void write() {
            try {
                OutputStream os = socket.getOutputStream();
                while (!socket.isClosed()) {
                    byte[] b = (Control.json(out.take()) + "\n").getBytes(StandardCharsets.UTF_8);
                    os.write(b);
                    if (out.isEmpty()) os.flush();
                }
            } catch (IOException | InterruptedException e) {
                // It hung up, or the server is stopping.
            } catch (RuntimeException e) {
                AgentLog.error("line, writing", e);
            } finally {
                end();
            }
        }

        private void read() {
            Thread me = Thread.currentThread();
            java.util.concurrent.Future<?> writer = null;
            try {
                InputStream in = new BufferedInputStream(socket.getInputStream());
                socket.setSoTimeout(5000);
                if (!greet(line(in, 1024))) return;
                socket.setSoTimeout(0);
                writer = threads.submit(this::write);
                Map<String, Object> hello = new LinkedHashMap<>();
                hello.put("hello", 1);
                hello.put("version", Tags.VERSION);
                say(hello);
                greeted = true;
                for (String s; (s = line(in, MOST_BYTES)) != null;) if (!s.trim().isEmpty()) take(s);
            } catch (IOException e) {
                // It hung up.
            } catch (RuntimeException e) {
                if (!me.isInterrupted()) AgentLog.info("line: cut off: " + e.getMessage());
            } finally {
                end();
                if (writer != null) writer.cancel(true);
            }
        }

        private boolean greet(String first) {
            if (first == null || !first.startsWith("{")) return false;
            JsonObject o = new JsonParser().parse(first).getAsJsonObject();
            if (!o.has("hello")) return false;
            if (token.isEmpty()) return true;
            String said = o.has("token") ? o.get("token").getAsString() : "";
            return MessageDigest.isEqual(token.getBytes(StandardCharsets.UTF_8), said.getBytes(StandardCharsets.UTF_8));
        }

        private void take(String s) {
            JsonObject o = new JsonParser().parse(s).getAsJsonObject();
            JsonElement id = o.has("id") ? o.get("id") : JsonNull.INSTANCE;
            String order = o.has("order") ? o.get("order").getAsString() : "";
            JsonObject args = o.has("args") && o.get("args").isJsonObject() ? o.getAsJsonObject("args") : new JsonObject();
            if (under.incrementAndGet() > MOST_ORDERS) {
                under.decrementAndGet();
                answer(id, Agent.no("no more than " + MOST_ORDERS + " orders at once on a line"));
                return;
            }
            threads.execute(() -> {
                Object out;
                try {
                    out = own(order, args);
                } catch (IllegalArgumentException | IllegalStateException e) {
                    out = Agent.no(e.getMessage());
                } catch (Throwable e) {
                    AgentLog.error("line " + order, e);
                    out = Agent.no(String.valueOf(e));
                } finally {
                    under.decrementAndGet();
                }
                answer(id, out);
            });
        }

        private void answer(JsonElement id, Object what) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("id", id);
            m.put("answer", what);
            say(m);
        }
    }

    /** One line of a stream, without its end; null when the stream is over. */
    private static String line(InputStream in, int most) throws IOException {
        ByteArrayOutputStream buf = new ByteArrayOutputStream();
        for (int b; (b = in.read()) >= 0;) {
            if (b == '\n') return new String(buf.toByteArray(), StandardCharsets.UTF_8);
            if (buf.size() >= most) throw new IllegalArgumentException("a line of more than " + most + " bytes");
            buf.write(b);
        }
        return null;
    }
}
