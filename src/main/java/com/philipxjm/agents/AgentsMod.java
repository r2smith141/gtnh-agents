package com.philipxjm.agents;

import com.philipxjm.agents.sight.Sight;

import java.io.File;

import net.minecraftforge.common.config.Configuration;

import cpw.mods.fml.common.FMLCommonHandler;
import cpw.mods.fml.common.Mod;
import cpw.mods.fml.common.event.FMLPreInitializationEvent;
import cpw.mods.fml.common.event.FMLServerStartedEvent;
import cpw.mods.fml.common.event.FMLServerStoppingEvent;

/**
 * GTNH Agents: players without an account or a client. An agent is a plain {@code EntityPlayerMP} whose connection
 * leads nowhere; the mod plays the part of its client, on the server, and holds it to what a client is held to (it
 * walks by the game's own physics, digs for as long as the block takes, reaches as far as a player's arm). It runs
 * on the server; clients without it can still join, and one that has it shows the agents' board ({@link Board}).
 */
@Mod(modid = AgentsMod.MODID, name = "GTNH Agents", version = Tags.VERSION, acceptableRemoteVersions = "*")
public class AgentsMod {

    public static final String MODID = "gtnhagents";

    static String bindHost = "127.0.0.1";
    static int port = 25620;
    static boolean httpEnabled = true;
    static String token = "";
    /** The port scripts hold a line on ({@link Line}); 0, the control API's + 1000; -1, none. */
    static int linePort = 0;
    static int maxAgents = 8;
    static boolean rejoin = true;
    /** Whether what players have built is kept from the agents' picks (see {@link Built}). */
    static boolean protect = true;
    /** Who may ask things of the agents in chat (lower case); empty: anyone. */
    static final java.util.Set<String> masters = new java.util.HashSet<>();

    /** The player whose quest party the agents belong to (see {@link Party}); empty: nobody's. */
    static String party = "";
    /** The one agent that may have quest rewards (see {@link Claims}); empty: none. */
    static String claims = "";

    static boolean mayAsk(net.minecraft.entity.player.EntityPlayerMP p) {
        if (masters.isEmpty()) return true;
        if (masters.contains(p.getCommandSenderName().toLowerCase(java.util.Locale.ROOT))) return true;
        return net.minecraft.server.MinecraftServer.getServer()
            .getConfigurationManager()
            .func_152596_g(p.getGameProfile());
    }

    @cpw.mods.fml.common.SidedProxy(clientSide = "com.philipxjm.agents.client.PlayerGame", serverSide = "com.philipxjm.agents.GameSide")
    public static GameSide side;
    /** The lab: a dimension of plots to try builds on ({@link Lab}). */
    static boolean lab = true;
    static int labDimension = 125, labPlots = 64;

    @Mod.Instance(MODID)
    public static AgentsMod instance;

    private Control http;

    @Mod.EventHandler
    public void preInit(FMLPreInitializationEvent event) {
        Configuration cfg = new Configuration(new File(event.getModConfigurationDirectory(), "gtnhagents.cfg"));
        httpEnabled = cfg.getBoolean("enabled", "control", true, "Serve the control API (a planner outside the game talks to it).");
        bindHost = cfg.getString("host", "control", "127.0.0.1", "Address the control API listens on (keep it local: whoever reaches it commands the agents).");
        port = cfg.getInt("port", "control", 25620, 1, 65535, "Port of the control API.");
        token = cfg.getString("token", "control", "", "A secret every request must carry (Authorization: Bearer <token>). Empty: none asked for; set one if the port can be reached by anyone but the planner.");
        linePort = cfg.getInt("line", "control", 0, -1, 65535, "Port of the line scripts hold open (orders and events; this machine only). 0: the control API's + 1000. -1: none.");
        maxAgents = cfg.getInt("max", "agents", 8, 0, 64, "How many agents may be in the world at once.");
        Load.think(cfg.getInt("think", "agents", 15, 0, 40, "How much of a tick (50 ms) all the agents together may spend on looking for ways, on foot or dug, in milliseconds: less when the rest of the tick leaves less. Those that are looking have equal parts of it, and none waits for ever. Less, and many at once stand longer before they set out. 0: no bound."));
        Together.threads = cfg.getInt("threads", "agents", 4, 1, 16, "How many threads look for ways at once, the server's own among them, which waits for the others. 1: only the server's.");
        Load.look(cfg.getInt("look", "agents", 10, 0, 40, "How much of a tick (50 ms) all the agents together may spend on looking about, in milliseconds: with many of them each looks for less than sight.micros, and what is far is seen later. 0: no bound."));
        rejoin = cfg.getBoolean("rejoin", "agents", true, "Bring the agents that were in the world back when the server starts again.");
        for (String m : cfg.getString("masters", "agents", "", "Players the agents take tasks from in chat, by name, with commas between (operators always may). Empty: anyone on the server.").split(",")) {
            if (!m.trim().isEmpty()) masters.add(m.trim().toLowerCase(java.util.Locale.ROOT));
        }
        protect = cfg.getBoolean("protect", "agents", true, "Keep the agents from breaking what somebody has built (a house, a field, a pen: found by its doors, chests and made blocks, or claimed by word): no way is broken through it and nothing gathered out of it, unless an order says the player asked for that.");
        party = cfg.getString("party", "agents", "", "The player whose quest party (the quest book's) the agents belong to, by name: each agent that is in no party is taken into it as if invited, and shares its progress from then on (what the agent had done alone is wiped, as for anyone who joins one). One put out of the party stays out until invited again. Empty: agents join no party of themselves.")
            .trim();
        claims = cfg.getString("claims", "agents", "", "The one agent that may claim quest rewards, by its name exactly as it is spelt. Every member of a quest party gets rewards of its own, so this keeps more agents from being more things for nothing: all others are refused. Empty: no agent may.")
            .trim();
        Sight.range = cfg.getInt("range", "sight", 96, 16, 160, "How far an agent sees, in blocks (no farther than the chunks loaded about it).");
        Sight.hearing = cfg.getInt("hearing", "sight", 16, 0, 32, "How far an agent hears what lives, through walls, in blocks.");
        Sight.micros = cfg.getInt("micros", "sight", 700, 100, 5000, "How long each agent looks about in a tick, in microseconds: less, and what is far is seen later.");
        lab = cfg.getBoolean("enabled", "lab", true, "Keep a dimension of plots in which builds are tried for nothing (the lab orders). It costs nothing while it is not used.");
        labDimension = cfg.getInt("dimension", "lab", 125, 2, 10000, "The lab's dimension number; it must be one no other mod has.");
        LabLinks.also(cfg.getStringList("refused", "lab", new String[0], "What else is not let into the lab because it reaches out of its plot, beside the ender chests, wireless hatches, teleporters and the like that never are: "
            + "one id (\"mod:name\", \"mod:name@damage\"), label or class name a line, * for anything."));
        labPlots = cfg.getInt("plots", "lab", 64, 1, 1024, "How many plots there may be.");
        Time.enabled = cfg.getBoolean("enabled", "time", false, "Let planners run the game's time faster through long waits, and hold it while they think (the order 'time'). Only on a dedicated server.");
        Time.most = cfg.getInt("most", "time", 20, 1, 100, "How many times the usual pace may be asked for (the server runs what it can of it).");
        Time.withPlayers = cfg.getBoolean("withPlayers", "time", false, "Run it faster also while a person is in the world: their own game keeps its pace, so all they see speeds up about them. Off: the usual pace returns as they join.");
        if (cfg.hasChanged()) cfg.save();
        // (Chunks held for a test that a stop cut short are not asked for again.)
        net.minecraftforge.common.ForgeChunkManager.setForcedChunkLoadingCallback(this, (tickets, world) -> {
            for (net.minecraftforge.common.ForgeChunkManager.Ticket t : tickets) net.minecraftforge.common.ForgeChunkManager.releaseTicket(t);
        });
        net.minecraftforge.common.MinecraftForge.EVENT_BUS.register(Lab.INSTANCE);
        FMLCommonHandler.instance()
            .bus()
            .register(Lab.INSTANCE);
        FMLCommonHandler.instance()
            .bus()
            .register(new LabWorld.Client());
        net.minecraftforge.common.MinecraftForge.EVENT_BUS.register(Inbox.INSTANCE);
        net.minecraftforge.common.MinecraftForge.EVENT_BUS.register(Built.INSTANCE);
        // (Agents hears the server's ticks on one bus and what hurts an agent on the other.)
        net.minecraftforge.common.MinecraftForge.EVENT_BUS.register(Agents.INSTANCE);
        FMLCommonHandler.instance()
            .bus()
            .register(Agents.INSTANCE);
        Wire.open();
        side.init();
    }

    @Mod.EventHandler
    public void serverAboutToStart(cpw.mods.fml.common.event.FMLServerAboutToStartEvent event) {
        LabWorld.register();
    }

    @Mod.EventHandler
    public void serverStarting(cpw.mods.fml.common.event.FMLServerStartingEvent event) {
        if (LabWorld.on) event.registerServerCommand(new LabOrders.Command());
    }

    @Mod.EventHandler
    public void serverStopped(cpw.mods.fml.common.event.FMLServerStoppedEvent event) {
        LabWorld.unregister();
    }

    @Mod.EventHandler
    public void serverStarted(FMLServerStartedEvent event) {
        AgentLog.open();
        Agents.INSTANCE.serverStarted();
        Built.load();
        Board.load();
        Party.load();
        Claims.reset();
        Lab.INSTANCE.load();
        for (net.minecraft.world.WorldServer w : net.minecraft.server.MinecraftServer.getServer().worldServers) Built.watch(w);
        if (!httpEnabled) return;
        try {
            http = new Control(bindHost, port, token);
            Lookup.begin();
            AgentLog.info("control API on " + bindHost + ":" + port + " (MCP at /mcp" + (token.trim().isEmpty() ? "" : ", token asked for") + ")");
        } catch (Exception e) {
            AgentLog.error("control API failed to start", e);
        }
        if (http == null || linePort < 0) return;
        int at = linePort == 0 ? port + 1000 : linePort;
        try {
            Line.open(at, token, http);
            AgentLog.info("the scripts' line on 127.0.0.1:" + at);
        } catch (Exception e) {
            AgentLog.error("the scripts' line failed to open on port " + at, e);
        }
    }

    @Mod.EventHandler
    public void serverStopping(FMLServerStoppingEvent event) {
        Line.shut();
        if (http != null) http.stop();
        http = null;
        Lab.INSTANCE.stop();
        Agents.INSTANCE.serverStopping();
    }
}
