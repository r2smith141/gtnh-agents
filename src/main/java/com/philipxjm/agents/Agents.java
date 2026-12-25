package com.philipxjm.agents;

import com.philipxjm.agents.sight.Sight;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Queue;
import java.util.UUID;
import java.util.concurrent.Callable;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;

import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.network.NetHandlerPlayServer;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.management.ItemInWorldManager;
import net.minecraft.server.management.ServerConfigurationManager;
import net.minecraft.util.ChatComponentText;
import net.minecraft.world.WorldServer;

import com.mojang.authlib.GameProfile;

import cpw.mods.fml.common.eventhandler.SubscribeEvent;
import cpw.mods.fml.common.gameevent.PlayerEvent;
import cpw.mods.fml.common.gameevent.TickEvent;

/**
 * The agents in the world, and the one place they are run from: at the end of each server tick (where the server
 * hears its clients), what the planner asked for is done first and then every agent lives one tick.
 */
public final class Agents {

    public static final Agents INSTANCE = new Agents();

    private final Map<String, Agent> agents = new LinkedHashMap<>();
    private final Queue<Job<?>> jobs = new ConcurrentLinkedQueue<>();
    private volatile boolean running;
    /** Ticks since what was seen was last written down. */
    private int sinceKept;
    /** Set while the server stops: who leaves then is of the roster still. */
    private boolean stopping;

    private Agents() {}

    void serverStarted() {
        try {
            Sight.load(net.minecraftforge.common.DimensionManager.getCurrentSaveRootDirectory());
        } catch (java.io.IOException | RuntimeException e) {
            AgentLog.error("reading what was seen", e);
        }
        running = true;
        Time.reset();
        readRoster();
        Store.load();
        // (The agents of the last session come back of themselves, a little after the worlds are up.)
        rejoinIn = AgentsMod.rejoin && !roster.isEmpty() ? 100 : -1;
    }

    void serverStopping() {
        running = false;
        stopping = true;
        for (Agent a : new ArrayList<>(agents.values())) leave(a, "server stopping");
        stopping = false;
        Store.save(true);
        Built.save(true);
        Sight.save(true);
        Board.save();
        FutureTask<?> t;
        while ((t = jobs.poll()) != null) t.cancel(false);
    }

    /** The tasks that ended, the latest last: what a planner with many agents waits on. */
    private static final List<Map<String, Object>> FEED = new ArrayList<>();
    private static long seq;

    static void finished(Agent a, Task t, Map<String, Object> answer) {
        // (Whoever gave it that has something to think about: no more ticks run by than need to.)
        Time.end(a.name + "'s task is over: " + t.what);
        synchronized (FEED) {
            Map<String, Object> m = new java.util.LinkedHashMap<>();
            m.put("seq", ++seq);
            m.put("name", a.name);
            m.put("order", t.what);
            m.put("answer", answer);
            FEED.add(m);
            if (FEED.size() > 200) FEED.remove(0);
            FEED.notifyAll();
        }
        Line.tell("ended", "name", a.name, "order", t.what, "answer", answer);
    }

    /** The tasks that ended after the one numbered so, waited for up to so many seconds. */
    static List<Map<String, Object>> after(long n, double seconds) throws InterruptedException {
        long end = System.currentTimeMillis() + (long) (seconds * 1000D);
        synchronized (FEED) {
            while (true) {
                List<Map<String, Object>> out = new ArrayList<>();
                for (Map<String, Object> m : FEED) if ((Long) m.get("seq") > n) out.add(m);
                long left = end - System.currentTimeMillis();
                if (!out.isEmpty() || left <= 0) return out;
                FEED.wait(left);
            }
        }
    }

    static long seq() {
        synchronized (FEED) {
            return seq;
        }
    }

    /** Run a job on the server thread (at the end of a tick) and wait for what it returns. */
    static <T> T call(Callable<T> job, int seconds) throws Exception {
        if (!INSTANCE.running) throw new IllegalStateException("the server is not running");
        Job<T> task = new Job<>(job, Time.acting());
        INSTANCE.jobs.add(task);
        try {
            return task.get(seconds, TimeUnit.SECONDS);
        } catch (java.util.concurrent.ExecutionException e) {
            throw e.getCause() instanceof Exception ? (Exception) e.getCause() : e;
        }
    }

    /** Something asked from another thread, and whether it may do something in the world or only looks. */
    private static final class Job<T> extends FutureTask<T> {

        final boolean acts;

        Job(Callable<T> job, boolean acts) {
            super(job);
            this.acts = acts;
        }
    }

    /** Do what was asked from other threads. While time is held nothing is done but looking: the first that acts lets time go, and is done after the next tick. */
    void answer() {
        Job<?> t;
        while ((t = jobs.peek()) != null) {
            if (t.acts && Time.acted()) return;
            jobs.poll();
            t.run();
        }
    }

    /** What an agent took up itself, it knows of. */
    @SubscribeEvent
    public void onPickup(PlayerEvent.ItemPickupEvent event) {
        for (Agent a : agents.values()) if (a.player == event.player) a.took.add(event.pickedUp.getEntityId());
    }

    @SubscribeEvent
    public void onOre(net.minecraftforge.oredict.OreDictionary.OreRegisterEvent event) {
        Lookup.turn();
    }

    @SubscribeEvent
    public void onTick(TickEvent.ServerTickEvent event) {
        if (event.phase != TickEvent.Phase.END) {
            Load.tickBegins();
            return;
        }
        if (!running) return;
        long asked = System.nanoTime();
        answer();
        Load.add(Load.ASKED, System.nanoTime() - asked);
        Store.save(false);
        Built.save(false);
        if (!agents.isEmpty() && ++sinceKept >= 6000) {
            sinceKept = 0;
            Sight.save(false);
        }
        Board.tick();
        Party.tick();
        Line.tick();
        Claims.tick();
        if (rejoinIn >= 0 && rejoinIn-- == 0) for (String name : new ArrayList<>(roster)) {
            if (agents.containsKey(key(name))) continue;
            try {
                join(name, null, null);
            } catch (Throwable e) {
                AgentLog.info(name + " of the roster did not come back: " + e.getMessage());
            }
        }
        long began = System.nanoTime();
        Load.agentsBegin(agents.size());
        Load.together();
        for (Agent a : Load.turns(agents.values())) {
            try {
                if (!a.conn.isChannelOpen()) {
                    // Kicked (by a command, by a mod): gone as a client would be.
                    AgentLog.info(a.name + " kicked: " + a.conn.closedBecause().getUnformattedText());
                    agents.remove(key(a.name));
                    Line.tell("left", "name", a.name, "why", "kicked");
                    a.fail("kicked: " + a.conn.closedBecause().getUnformattedText());
                    a.handler.onDisconnect(a.conn.closedBecause());
                    continue;
                }
                a.tick();
            } catch (Throwable e) {
                AgentLog.error(a.name + " tick", e);
                a.fail("error: " + e);
            }
        }
        Load.add(Load.AGENTS, System.nanoTime() - began);
        Load.agentsEnd();
    }

    /** An account by an agent's name has logged in: the name is the account's, and the agent leaves. */
    @SubscribeEvent
    public void onLogin(PlayerEvent.PlayerLoggedInEvent event) {
        Agent a = agents.get(key(event.player.getCommandSenderName()));
        if (a != null && a.player != event.player && a.handler.playerEntity != event.player) leave(a, "an account took the name");
    }

    /** What hurts an agent is kept for whoever asks after it (and a death is told with its cause). */
    @SubscribeEvent
    public void onHurt(net.minecraftforge.event.entity.living.LivingHurtEvent event) {
        if (!(event.entityLiving instanceof EntityPlayerMP) || event.source == null) return;
        Agent a = agents.get(key(event.entityLiving.getCommandSenderName()));
        if (a == null || a.player != event.entityLiving && a.handler.playerEntity != event.entityLiving) return;
        a.hurtBy = event.source.damageType;
        a.hurtAmount = event.ammount;
        a.hurtAt = event.entityLiving.worldObj.getTotalWorldTime();
        Line.tell("hurt", "name", a.name, "by", a.hurtBy, "amount", Agent.r(a.hurtAmount), "health", Agent.r(event.entityLiving.getHealth()));
        Time.hurt(a.name + " is hurt: " + event.source.damageType);
    }

    private static String key(String name) {
        return name.toLowerCase(java.util.Locale.ROOT);
    }

    /** Something to do on the server's thread at the end of this tick, asked from another thread. */
    static void later(Runnable job) {
        if (INSTANCE.running) INSTANCE.jobs.add(new Job<>(java.util.concurrent.Executors.callable(job), false));
    }

    /** Whether a player is one of the agents. */
    boolean is(EntityPlayerMP p) {
        Agent a = agents.get(key(p.getCommandSenderName()));
        return a != null && (a.player == p || a.handler.playerEntity == p);
    }

    /** An agent's name as it is written, for a name as somebody typed it: one in the world, or one of the roster. */
    String known(String typed) {
        Agent a = agents.get(key(typed));
        if (a != null) return a.name;
        for (String n : roster) if (n.equalsIgnoreCase(typed)) return n;
        // One that was an agent of this world once (its things are kept with it) and was sent away: asked for by
        // name, it is known still, and whoever plans brings it back.
        if (!typed.matches("[A-Za-z0-9_]{3,16}")) return null;
        String was = been.get(key(typed));
        if (was == null) {
            was = "";
            java.io.File dir = net.minecraftforge.common.DimensionManager.getCurrentSaveRootDirectory();
            String[] spelt = { typed, typed.substring(0, 1).toUpperCase(java.util.Locale.ROOT) + typed.substring(1).toLowerCase(java.util.Locale.ROOT) };
            if (dir != null) for (String n : spelt) {
                UUID id = UUID.nameUUIDFromBytes(("Agent:" + n).getBytes(StandardCharsets.UTF_8));
                if (new java.io.File(new java.io.File(dir, "playerdata"), id + ".dat").isFile()) {
                    was = n;
                    break;
                }
            }
            if (been.size() > 2000) been.clear();
            been.put(key(typed), was);
        }
        return was.isEmpty() ? null : was;
    }

    /** First words of chat lines, and the agent each once was ("" for none): so the disk is asked once a word. */
    private final Map<String, String> been = new java.util.HashMap<>();

    // ------------------------------------------------------------------------------------------------ the roster

    /** The agents that belong to this world: those in it, and those to bring back when the server starts again. */
    private final java.util.Set<String> roster = new java.util.LinkedHashSet<>();
    private int rejoinIn = -1;

    private static java.io.File rosterFile() {
        java.io.File dir = net.minecraftforge.common.DimensionManager.getCurrentSaveRootDirectory();
        return dir == null ? null : new java.io.File(dir, "gtnhagents-roster.txt");
    }

    private void readRoster() {
        roster.clear();
        java.io.File f = rosterFile();
        if (f == null || !f.isFile()) return;
        try {
            for (String line : java.nio.file.Files.readAllLines(f.toPath(), StandardCharsets.UTF_8)) if (line.trim().matches("[A-Za-z0-9_]{3,16}")) roster.add(line.trim());
        } catch (java.io.IOException e) {
            AgentLog.error("reading the roster", e);
        }
    }

    private void writeRoster() {
        java.io.File f = rosterFile();
        if (f == null) return;
        try {
            java.nio.file.Files.write(f.toPath(), roster, StandardCharsets.UTF_8);
        } catch (java.io.IOException e) {
            AgentLog.error("writing the roster", e);
        }
    }

    List<String> roster() {
        return new ArrayList<>(roster);
    }

    Agent get(String name) {
        Agent a = name == null ? null : agents.get(key(name));
        if (a == null) throw new IllegalArgumentException("no agent named " + name);
        return a;
    }

    List<Agent> all() {
        return new ArrayList<>(agents.values());
    }

    /** An agent joins: as a player logging in does, short of the handshake nobody is there for. */
    Agent join(String name, Integer dim, double[] at) {
        if (name == null || !name.matches("[A-Za-z0-9_]{3,16}")) throw new IllegalArgumentException("a name is 3 to 16 of A-Z a-z 0-9 _");
        if (agents.containsKey(key(name))) throw new IllegalArgumentException(name + " is here already");
        if (agents.size() >= AgentsMod.maxAgents) throw new IllegalArgumentException("no more than " + AgentsMod.maxAgents + " agents (config)");
        MinecraftServer server = MinecraftServer.getServer();
        ServerConfigurationManager players = server.getConfigurationManager();
        if (players.func_152612_a(name) != null) throw new IllegalArgumentException("a player named " + name + " is online");

        // Its own id, not the one an account by that name would have: an agent's things are its own.
        UUID id = UUID.nameUUIDFromBytes(("Agent:" + name).getBytes(StandardCharsets.UTF_8));
        GameProfile profile = new GameProfile(id, name);
        // An agent is let past the whitelist, but it has to stand on it: ServerUtilities (in the pack) keeps no record of
        // a player who does not, and then throws in every server tick that finds him in the world, which ends the server.
        if (!players.func_152607_e(profile)) {
            players.func_152601_d(profile);
            AgentLog.info(name + " (" + id + ") put on the server's whitelist");
        }
        WorldServer world = server.worldServerForDimension(0);
        EntityPlayerMP player = new EntityPlayerMP(server, world, profile, new ItemInWorldManager(world));
        AgentConnection conn = new AgentConnection();
        NetHandlerPlayServer handler = new NetHandlerPlayServer(server, conn, player);
        // Reads its saved data (where it was, what it carried) or starts it at the world's spawn, puts it in the world
        // and the player list, and tells the mods a player has logged in.
        players.initializeConnectionToPlayer(conn, player, handler);
        player = handler.playerEntity;

        if (dim == null && at == null) Sight.arrive(player);
        Agent a = new Agent(name, conn, handler);
        agents.put(key(name), a);
        if (dim != null && dim != player.dimension) {
            players.transferPlayerToDimension(player, dim);
        }
        if (at != null) handler.setPlayerLocation(at[0], at[1], at[2], player.rotationYaw, player.rotationPitch);
        if (roster.add(name)) writeRoster();
        Line.tell("joined", "name", name);
        AgentLog.info(name + " joined (" + id + ") in dimension " + player.dimension + " at " + Agent.r(player.posX) + " " + Agent.r(player.posY) + " " + Agent.r(player.posZ));
        return a;
    }

    void leave(Agent a, String why) {
        if (agents.remove(key(a.name)) == null) return;
        // (Sent away, it is of the roster no more; the server stopping under it, it comes back with the server.)
        if (!stopping && roster.remove(a.name)) writeRoster();
        if (a.reflex != null) a.reflex.stop(a);
        a.fail("left: " + why);
        Line.tell("left", "name", a.name, "why", why);
        AgentLog.info(a.name + " left: " + why);
        try {
            a.handler.onDisconnect(new ChatComponentText(why));
        } catch (Throwable e) {
            AgentLog.error(a.name + " leaving", e);
        }
    }
}
