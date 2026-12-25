package com.philipxjm.agents;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.server.MinecraftServer;

/**
 * How fast the game's time runs against the clock on the wall. Warped, the server runs its ticks one after another as
 * fast as was asked and it can; held, it runs none while a planner thinks. A tick is a whole tick of the server either
 * way, the same as at the usual pace, so what takes a furnace 200 ticks takes it 200 ticks: a run is counted in ticks.
 *
 * Off unless the config says so (time.enabled), and never while a person is in the world unless it says that too
 * (time.withPlayers): a person's own game runs 20 ticks a second whatever the server does.
 */
public final class Time {

    /** From the config. */
    static boolean enabled, withPlayers;
    static int most = 20;

    private static final long USUAL = 50_000_000L, SLICE = 1_000_000_000L;
    static final int LONGEST_HOLD = 60;

    /** The orders that only look: any other ends a hold, for a planner that acts has done its thinking (and none may act in no time). */
    private static final Set<String> LOOKS = new HashSet<>(
        Arrays.asList("time", "load", "agents", "state", "block", "region", "ground", "entities", "inbox", "next", "wait", "players", "made", "pins", "jobs", "quests", "recipes", "items", "find", "lab", "lab_see"));

    /** Set at the loop's first turn: the mixin is in place. */
    private static volatile boolean hooked;

    // What was asked (under the class's lock; read without it by the server's thread).
    private static volatile int warp = 1, auto = 1;
    private static volatile long warpTicks;
    private static volatile long holdUntil;
    private static volatile String ended = "";
    /** The tick (of {@link #ticks}) till which the automatic warp waits, after an agent was hurt. */
    private static volatile long calm;

    // Of the server's thread.
    /** Time the loop will ask ticks for and that is used up already, in nanoseconds. */
    private static long owed;
    private static long windowBegan, windowTicks;
    // For the answer.
    private static volatile long ticks, warped, held;
    private static volatile double pace = 20D;

    private Time() {}

    // ------------------------------------------------------------------------------------------------ the loop

    /** The server's loop wants a tick run (it asks for one for each 50 ms gone by). */
    public static void turn(MinecraftServer server) {
        hooked = true;
        if (!enabled || !server.isDedicatedServer()) {
            server.tick();
            return;
        }
        if (owed >= USUAL) {
            // (While everybody sleeps the loop asks once a round and keeps no count: nothing is owed then.)
            if (!server.worldServers[0].areAllPlayersAsleep()) {
                owed -= USUAL;
                return;
            }
            owed = 0L;
        }
        if (holding()) {
            hold(server);
            return;
        }
        if (rate() <= 1) {
            tick(server);
            return;
        }
        // A second of warp at the most, then back to the loop, which others watch (ServerUtilities' watchdog does).
        long began = System.nanoTime(), next = began, now = began;
        while (now - began < SLICE && server.isServerRunning()) {
            tick(server);
            warped++;
            if (warpTicks > 0L && --warpTicks == 0L) end("the ticks asked for are over");
            int rate = rate();
            if (rate <= 1 || holding()) break;
            now = System.nanoTime();
            // (What it cannot keep up with is let go, not made up for later.)
            next = Math.max(next + USUAL / rate, now - USUAL / rate);
            if (!rest(next - now)) break;
            now = System.nanoTime();
        }
        owed += Math.max(0L, System.nanoTime() - began - USUAL);
    }

    private static void tick(MinecraftServer server) {
        server.tick();
        ticks++;
        windowTicks++;
        long now = System.nanoTime();
        if (now - windowBegan < SLICE) return;
        pace = windowTicks * 1e9D / (now - windowBegan);
        windowBegan = now;
        windowTicks = 0L;
    }

    /** No ticks: what planners ask to see is answered, somebody joining is let in, and the console is heard. */
    private static void hold(MinecraftServer server) {
        long began = System.nanoTime();
        while (holding() && System.nanoTime() - began < SLICE && server.isServerRunning()) {
            Agents.INSTANCE.answer();
            server.func_147137_ag()
                .networkTick();
            Console.hear(server);
            if (!withPlayers && person() != null) end(person() + " joined");
            if (!rest(5_000_000L)) break;
        }
        long took = System.nanoTime() - began;
        held += took;
        owed += Math.max(0L, took - USUAL);
        windowBegan = System.nanoTime();
        windowTicks = 0L;
    }

    /** (A class of its own: a player's game has no dedicated server to name.) */
    private static final class Console {

        static void hear(MinecraftServer server) {
            ((net.minecraft.server.dedicated.DedicatedServer) server).executePendingCommands();
        }
    }

    private static boolean rest(long nanos) {
        if (nanos <= 0L) return true;
        try {
            Thread.sleep(nanos / 1_000_000L, (int) (nanos % 1_000_000L));
            return true;
        } catch (InterruptedException e) {
            Thread.currentThread()
                .interrupt();
            return false;
        }
    }

    private static boolean holding() {
        return holdUntil != 0L && holdUntil - System.nanoTime() > 0L;
    }

    /** How many times the usual pace, now. */
    private static int rate() {
        if (warp <= 1 && auto <= 1) return 1;
        String person = withPlayers ? null : person();
        if (person != null) {
            if (warp > 1) end(person + " is in the world");
            return 1;
        }
        if (warp > 1) return warp;
        if (ticks < calm) return 1;
        return Agents.INSTANCE.all()
            .isEmpty() || !idle().isEmpty() ? 1 : auto;
    }

    // ------------------------------------------------------------------------------------------------ what is asked

    /** An order comes in (on whatever thread): one that does something ends a hold. */
    static void ordered(String order, boolean looks) {
        boolean acts = !looks && !LOOKS.contains(order);
        ACTING.set(acts);
        if (acts) release("the order '" + order + "' came");
    }

    /** Whether the order this thread is at may do something. */
    private static final ThreadLocal<Boolean> ACTING = ThreadLocal.withInitial(() -> false);

    static boolean acting() {
        return ACTING.get();
    }

    /** What the order does is begun: from here on this thread only asks how it goes. */
    static void begun() {
        ACTING.set(false);
    }

    /** On the server's thread, before something is done: ends a hold that began after the order came. True if there was one. */
    static boolean acted() {
        if (!holding()) return false;
        release("an order that does something came");
        return true;
    }

    static synchronized void release(String why) {
        if (holdUntil == 0L) return;
        if (holding()) ended = why;
        holdUntil = 0L;
    }

    /** What was asked for is over: back to the usual pace (or the automatic one). */
    static synchronized void end(String why) {
        if (warp <= 1 && holdUntil == 0L) return;
        if (warp > 1 && withPlayers) Inbox.note((String) null, "time runs at its usual pace again: " + why);
        warp = 1;
        warpTicks = 0L;
        holdUntil = 0L;
        ended = why;
    }

    /** An agent is hurt: its planner gets the usual time to do something about it. */
    static void hurt(String why) {
        end(why);
        calm = ticks + 200L;
    }

    /** Nothing asked in one world goes on in the next. */
    static synchronized void reset() {
        warp = auto = 1;
        warpTicks = holdUntil = owed = 0L;
        ticks = warped = held = calm = 0L;
        ended = "";
    }

    /** All that was held up so far, in nanoseconds: who waits for a task by the clock waits that much longer. */
    static long held() {
        return held;
    }

    /** What the order "time" does, on the server's thread. */
    static synchronized Map<String, Object> ask(Integer rate, Integer forTicks, Integer automatic, Double hold, boolean idleToo) {
        boolean asked = rate != null || automatic != null || hold != null;
        if (asked) {
            if (!enabled) throw new IllegalStateException("time runs at its usual pace on this server: time.enabled is off in its config/gtnhagents.cfg");
            if (!hooked) throw new IllegalStateException("time cannot be changed here: another mod has changed the server's loop");
            if ((rate != null ? 1 : 0) + (automatic != null ? 1 : 0) + (hold != null ? 1 : 0) > 1) throw new IllegalArgumentException("one of rate, auto and hold at a time");
            String person = person();
            boolean change = rate != null && rate > 1 || automatic != null && automatic > 1 || hold != null && hold > 0D;
            // (Held, the server hears no client: a person's game would lose it.)
            if (change && person != null && (!withPlayers || hold != null)) throw new IllegalStateException(person + " is in the world: time keeps its usual pace");
        }
        if (rate != null) {
            if (rate < 1 || rate > most) throw new IllegalArgumentException("rate: 1 to " + most + " times the usual pace");
            if (rate == 1) end("asked for");
            else {
                if (forTicks == null || forTicks < 1 || forTicks > 72000) throw new IllegalArgumentException("ticks: for how many ticks to warp, 1 to 72000");
                List<String> idle = idle();
                if (!idle.isEmpty() && !idleToo) throw new IllegalStateException("with nothing to do: " + String.join(", ", idle) + ". Their planner may be thinking, and the ticks would run by. Give them work, or say idle: true");
                end("asked for");
                warp = rate;
                warpTicks = forTicks;
                ended = "";
                if (withPlayers) Inbox.note((String) null, "time runs up to " + rate + " times as fast for " + forTicks + " ticks");
            }
        }
        if (automatic != null) {
            if (automatic < 1 || automatic > most) throw new IllegalArgumentException("auto: 1 (off) to " + most + " times the usual pace");
            auto = automatic;
        }
        if (hold != null) {
            if (!(hold >= 0D && hold <= LONGEST_HOLD)) throw new IllegalArgumentException("hold: 0 to " + LONGEST_HOLD + " seconds");
            end("asked for");
            if (hold > 0D) {
                ended = "";
                holdUntil = System.nanoTime() + (long) (hold * 1e9D);
            }
        }
        Map<String, Object> m = Agent.yes();
        m.put("enabled", enabled && hooked);
        m.put("now", holding() ? "held" : rate() > 1 ? "warped" : "usual");
        m.put("rate", holding() ? 0 : rate());
        if (warpTicks > 0L) m.put("ticksLeft", warpTicks);
        m.put("auto", auto);
        if (holding()) m.put("secondsLeft", Agent.r((holdUntil - System.nanoTime()) / 1e9D));
        else if (!ended.isEmpty()) m.put("ended", ended);
        m.put("tick", MinecraftServer.getServer().worldServers[0].getTotalWorldTime());
        if (enabled) {
            m.put("ticksPerSecond", Agent.r(pace));
            Map<String, Object> since = new LinkedHashMap<>();
            since.put("ticks", ticks);
            since.put("warped", warped);
            since.put("secondsHeld", Agent.r(held / 1e9D));
            m.put("sinceStart", since);
        }
        String person = person();
        if (person != null) m.put("person", person);
        return m;
    }

    /** The agents with nothing to do. */
    private static List<String> idle() {
        List<String> out = new ArrayList<>();
        for (Agent a : Agents.INSTANCE.all()) if (a.task == null || a.task.courtesy) out.add(a.name);
        return out;
    }

    /** Somebody in the world who is no agent, or null. */
    private static String person() {
        for (Object o : MinecraftServer.getServer()
            .getConfigurationManager().playerEntityList) if (!Agents.INSTANCE.is((EntityPlayerMP) o)) return ((EntityPlayerMP) o).getCommandSenderName();
        return null;
    }
}
