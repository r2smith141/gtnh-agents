package com.philipxjm.agents;

import java.lang.management.GarbageCollectorMXBean;
import java.lang.management.ManagementFactory;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import net.minecraft.server.MinecraftServer;
import net.minecraft.world.WorldServer;

import com.philipxjm.agents.sight.Sight;

/**
 * What a tick is spent on, and what is left of it for thinking. The agents' ways are reckoned in the time a tick has
 * over: all of them together, and never so much that the server falls behind for it, but for a little that is always
 * theirs. And a count is kept of where the time of the last ticks went, for whoever wants to know how many more agents
 * the machine bears (the order "load").
 *
 * All of it on the server's thread (or a routine's, which has the server's turn while it runs).
 */
final class Load {

    private Load() {}

    // ------------------------------------------------------------------------------------------------ the time to think

    /** Of a 50 ms tick: up to where ways are reckoned, what all of them may take at most, and what is theirs in any case. */
    static long until = 46_000_000L, most = 15_000_000L, least = 3_000_000L;
    /** Whether there is such a bound at all; without, each has its slice in every tick, whatever comes of the tick. */
    static boolean bound = true;
    /** The least worth beginning with, and the most one agent takes at a turn. */
    private static final long CRUMB = 300_000L, SLICE = 3_000_000L;
    /** Who has waited for so many ticks has a turn whatever comes of the tick. */
    static final int PATIENCE = 20;

    private static long tickBegan = System.nanoTime(), tickEnded = tickBegan, allowed, thought, beside;
    /** What was thought over the bound in the last tick; how many asked for time in this tick and in the last. */
    private static long over;
    private static int asking, askedBefore;
    /** Whose turn is first in the next tick. */
    private static int first;

    /** An agent that looks for a way: for how many ticks it was left without time for it. */
    static final class Think {

        int waited;
    }

    /** A server tick begins. */
    static void tickBegins() {
        long now = System.nanoTime();
        if (ticks > 0) done(now);
        tickBegan = tickEnded = now;
        ticks++;
    }

    /** The agents' turn in it begins. */
    static void agentsBegin(int agents) {
        share(agents);
        long gone = System.nanoTime() - tickBegan;
        // (What the agents' turn takes beside the reckoning, their eyes and bodies, comes yet: as much as of late.)
        // (And what a single step ran over in the last tick is made up for in this one.)
        allowed = Math.max(least, Math.min(most, until - gone - beside) - over);
        thought = 0L;
        askedBefore = asking;
        asking = 0;
    }

    /** And ends. */
    static void agentsEnd() {
        tickEnded = System.nanoTime();
        over = bound ? Math.max(0L, thought - allowed) : 0L;
    }

    /**
     * How long an agent may reckon now, in nanoseconds; 0: not in this tick. Those that look for a way have equal parts
     * of the time (as many are reckoned with as asked in the last tick, or in this one so far).
     */
    static long slice(Think t) {
        if (!bound) return SLICE;
        long turn = Math.min(allowed - thought, Math.max(CRUMB, allowed / Math.max(++asking, askedBefore)));
        if (turn < CRUMB) {
            if (++t.waited <= PATIENCE) return 0L;
            turn = CRUMB;
        }
        t.waited = 0;
        return Math.min(SLICE, turn);
    }

    /** All who asked for it look for their ways together ({@link Together}). */
    static void together() {
        if (!Together.on()) return;
        long at = System.nanoTime();
        Together.run(Math.max(bound ? allowed : 40_000_000L, CRUMB));
        thought(System.nanoTime() - at);
    }

    /** One's part of the time there is. */
    static long part(long all, int among) {
        return Math.min(SLICE, Math.max(CRUMB, all / Math.max(1, among)));
    }

    /** How much of a tick all the agents together may reckon, in milliseconds; 0 for no bound. */
    static void think(int millis) {
        bound = millis > 0;
        most = Math.max(1, millis) * 1_000_000L;
        least = Math.min(most, 3_000_000L);
    }

    /** How long each looks about in a tick by the config, how long at most just now, and for how long all of them together (microseconds; 0: no bound). */
    private static int given, eyes, look = 10_000;

    static void look(int millis) {
        look = millis * 1000;
    }

    /** The view-distance the server was started with: the most that may be tried. */
    private static int view;

    static int view() {
        if (view == 0) view = MinecraftServer.getServer()
            .getConfigurationManager()
            .getViewDistance();
        return view;
    }

    /** The agents look about for less time in a tick: never for more than the config gives them. */
    static void eyes(int micros) {
        eyes = micros;
    }

    /** Many agents look about for less each, and so see what is far later; none ever sees more for it. */
    private static void share(int agents) {
        if (given == 0) eyes = given = Sight.micros;
        int each = Math.min(given, eyes);
        if (look > 0 && agents > 0) each = Math.min(each, look / agents);
        Sight.micros = Math.min(given, Math.max(100, each));
    }

    /** So long was reckoned. */
    static void thought(long nanos) {
        thought += nanos;
        add(SEARCH, nanos);
    }

    /** The agents in the order of this tick: who has waited longest for time to think, and else another one first each time. */
    static List<Agent> turns(java.util.Collection<Agent> all) {
        List<Agent> out = new ArrayList<>(all);
        if (out.size() > 1) java.util.Collections.rotate(out, -(first++ % out.size()));
        if (first < 0) first = 0;
        out.sort((a, b) -> Integer.compare(b.think.waited, a.think.waited));
        return out;
    }

    // ------------------------------------------------------------------------------------------------ the count

    /** The orders asked for from outside; eyes; tasks (with the reckoning in them, and that by itself); bodies; chunks sent for about the bodies. */
    static final int ASKED = 0, EYES = 1, TASKS = 2, SEARCH = 3, BODIES = 4, CHUNKS = 5, AGENTS = 6;
    private static final String[] PARTS = { "asked", "eyes", "tasks", "search", "bodies", "chunks", "agents" };
    private static final int KEPT = 1200;

    private static final float[][] parts = new float[PARTS.length][KEPT];
    private static final float[] whole = new float[KEPT];
    private static final long[] now = new long[PARTS.length];
    private static long ticks, since, sinceAt, gcAt, linesAt;

    /** The number of this tick. */
    static long tick() {
        return ticks;
    }

    static void add(int part, long nanos) {
        now[part] += nanos;
    }

    private static void done(long at) {
        int i = (int) (ticks % KEPT);
        beside += (Math.max(0L, now[AGENTS] - now[SEARCH]) - beside) / 8;
        // (From its beginning to the end of the agents' turn, the last thing in it. The server's own measure, /forge tps,
        // is taken before that turn and tells nothing of what the agents cost.)
        whole[i] = (tickEnded - tickBegan) / 1e6F;
        for (int p = 0; p < now.length; p++) {
            parts[p][i] = now[p] / 1e6F;
            now[p] = 0L;
        }
        if (sinceAt == 0L) reset(at);
    }

    private static void reset(long at) {
        since = ticks;
        sinceAt = at;
        gcAt = collecting();
        linesAt = Sight.lines();
    }

    private static long collecting() {
        long ms = 0L;
        for (GarbageCollectorMXBean b : ManagementFactory.getGarbageCollectorMXBeans()) ms += Math.max(0L, b.getCollectionTime());
        return ms;
    }

    private static Map<String, Object> told(float[] all, int n) {
        float[] v = new float[n];
        double sum = 0D;
        for (int i = 0; i < n; i++) sum += v[i] = all[(int) ((ticks - 1 - i + KEPT) % KEPT)];
        Arrays.sort(v);
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("mean", n == 0 ? 0D : hundredths(sum / n));
        m.put("half", n == 0 ? 0D : hundredths(v[n / 2]));
        m.put("p95", n == 0 ? 0D : hundredths(v[Math.min(n - 1, n * 95 / 100)]));
        m.put("max", n == 0 ? 0D : hundredths(v[n - 1]));
        return m;
    }

    private static double hundredths(double v) {
        return Math.round(v * 100D) / 100D;
    }

    /** Where the time went since the count was last begun anew (the last minute of it at most, of a server in time). */
    static Map<String, Object> told(boolean anew) {
        long at = System.nanoTime(), n = ticks - since;
        Map<String, Object> m = Agent.yes();
        m.put("count", Agents.INSTANCE.all().size());
        m.put("ticks", n);
        double seconds = (at - sinceAt) / 1e9D;
        m.put("seconds", hundredths(seconds));
        m.put("tps", seconds <= 0D ? 0D : hundredths(n / seconds));
        int k = (int) Math.min(KEPT - 1, n);
        m.put("tick", told(whole, k));
        for (int p = 0; p < PARTS.length; p++) m.put(PARTS[p], told(parts[p], k));
        // (How much each has looked: a tick that costs less because less was looked at is no saving.)
        m.put("linesEach", n <= 0 || Agents.INSTANCE.all().isEmpty() ? 0D : hundredths((Sight.lines() - linesAt) / (double) n / Agents.INSTANCE.all().size()));
        Runtime r = Runtime.getRuntime();
        m.put("heapMB", (r.totalMemory() - r.freeMemory()) >> 20);
        m.put("heapMaxMB", r.maxMemory() >> 20);
        m.put("collectingMs", collecting() - gcAt);
        int chunks = 0;
        for (WorldServer w : MinecraftServer.getServer().worldServers) {
            // (Not how many things stand or live in them: that would tell of what nobody has seen.)
            chunks += w.getChunkProvider()
                .getLoadedChunkCount();
        }
        m.put("loadedChunks", chunks);
        m.put("note", "milliseconds of a tick of 50; search is part of tasks, and eyes, tasks, bodies and chunks of agents; linesEach: lines of sight cast far out, an agent a tick");
        if (anew) reset(at);
        return m;
    }
}
