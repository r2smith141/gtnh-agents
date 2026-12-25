package com.philipxjm.agents;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.server.MinecraftServer;
import net.minecraft.util.ChatComponentText;
import net.minecraft.util.EnumChatFormatting;
import net.minecraftforge.event.ServerChatEvent;

import cpw.mods.fml.common.eventhandler.SubscribeEvent;

/**
 * What players ask of the agents in chat: a line that begins with an agent's name ("Ada, get some iron", "@Ada come
 * here") or with "agents" (for whichever of them the planner chooses) is kept here for the planner to read. The mod
 * does not understand what is asked; the planner does, and answers through the agent's own chat.
 */
public final class Inbox {

    public static final Inbox INSTANCE = new Inbox();

    /** Words that hail all the agents, or none in particular. */
    private static final String ALL = " agents agent all everyone team bots helpers ";
    private static final Pattern HAIL = Pattern.compile("^@?([A-Za-z0-9_]{3,16})\\s*[,:]?\\s+(\\S.*)$", Pattern.DOTALL);

    private static final List<Map<String, Object>> ASKS = new ArrayList<>();
    private static long seq;
    /** When a planner last asked what was said (0: never). */
    private static volatile long polled;

    private Inbox() {}

    /** Whom a line of chat hails and what it asks: {agent's name or "*", the rest}, or null if it hails none. */
    static String[] hail(String line) {
        Matcher m = HAIL.matcher(line.trim());
        if (!m.matches()) return null;
        String who = m.group(1), rest = m.group(2).trim();
        if (ALL.contains(" " + who.toLowerCase(Locale.ROOT) + " ")) return new String[] { "*", rest };
        String name = Agents.INSTANCE.known(who);
        return name == null ? null : new String[] { name, rest };
    }

    @SubscribeEvent
    public void onChat(ServerChatEvent event) {
        // (Chat is heard off the server's thread: what was said is carried over to it, and looked at there.)
        final EntityPlayerMP p = event.player;
        final String line = event.message;
        if (p == null || line == null || line.startsWith("/")) return;
        Agents.later(() -> said(p, line));
    }

    private static void said(EntityPlayerMP p, String line) {
        if (Agents.INSTANCE.is(p)) return;
        String[] to = hail(line);
        if (to == null) return;
        String from = p.getCommandSenderName();
        if (!AgentsMod.mayAsk(p)) {
            note(p, "you are not among those the agents take tasks from (config: masters)");
            return;
        }
        add(from, to[0], to[1], new double[] { p.posX, p.posY, p.posZ }, p.dimension, looking(p, 48D));
        if (System.currentTimeMillis() - polled > 120000L) note(p, "heard, but no planner is listening for tasks: start brain/agentd.py, or ask a Claude Code session to watch the inbox");
    }

    /**
     * What a player is looking at: the block their eye rests on, within a range. It is what "this chest", "that
     * tree" and "here" mean when they say so.
     */
    static Map<String, Object> looking(EntityPlayerMP p, double range) {
        try {
            double yaw = Math.toRadians(p.rotationYaw), pitch = Math.toRadians(p.rotationPitch);
            double dx = -Math.sin(yaw) * Math.cos(pitch), dy = -Math.sin(pitch), dz = Math.cos(yaw) * Math.cos(pitch);
            net.minecraft.util.Vec3 eye = net.minecraft.util.Vec3.createVectorHelper(p.posX, p.posY + p.getEyeHeight(), p.posZ);
            net.minecraft.util.MovingObjectPosition hit = p.worldObj
                .func_147447_a(net.minecraft.util.Vec3.createVectorHelper(eye.xCoord, eye.yCoord, eye.zCoord), net.minecraft.util.Vec3.createVectorHelper(eye.xCoord + dx * range, eye.yCoord + dy * range, eye.zCoord + dz * range), false, false, false);
            if (hit == null || hit.typeOfHit != net.minecraft.util.MovingObjectPosition.MovingObjectType.BLOCK) return null;
            net.minecraft.block.Block b = p.worldObj.getBlock(hit.blockX, hit.blockY, hit.blockZ);
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("at", new int[] { hit.blockX, hit.blockY, hit.blockZ });
            m.put("id", Agent.blockName(b));
            net.minecraft.item.ItemStack st = Spec.stack(p.worldObj, hit.blockX, hit.blockY, hit.blockZ, b);
            if (st != null && !Spec.label(st).isEmpty()) m.put("label", Spec.label(st));
            m.put("distance", Agent.r(eye.distanceTo(hit.hitVec)));
            return m;
        } catch (Throwable t) {
            return null;
        }
    }

    /** A line to one player from the mod itself. */
    static void note(EntityPlayerMP p, String text) {
        ChatComponentText c = new ChatComponentText("[agents] " + text);
        c.getChatStyle()
            .setColor(EnumChatFormatting.GRAY);
        p.addChatMessage(c);
    }

    /** A line to a player by name, or to all of them. How many heard it. */
    static int note(String player, String text) {
        int n = 0;
        for (Object o : MinecraftServer.getServer()
            .getConfigurationManager().playerEntityList) {
            EntityPlayerMP p = (EntityPlayerMP) o;
            if (Agents.INSTANCE.is(p) || player != null && !player.equalsIgnoreCase(p.getCommandSenderName())) continue;
            note(p, text);
            n++;
        }
        return n;
    }

    /** Something asked: by a player in chat, or told to the mod from outside (another front end, a test). */
    static Map<String, Object> add(String from, String to, String text, double[] at, Integer dimension, Map<String, Object> looking) {
        synchronized (ASKS) {
            Map<String, Object> m = new LinkedHashMap<>();
            // (Numbered by the clock, so that a planner's place in the list outlives a restart of the server.)
            seq = Math.max(seq + 1, System.currentTimeMillis());
            m.put("seq", seq);
            m.put("from", from);
            m.put("to", to);
            m.put("text", text);
            if (at != null) m.put("at", new double[] { Agent.r(at[0]), Agent.r(at[1]), Agent.r(at[2]) });
            if (dimension != null) m.put("dimension", dimension);
            if (looking != null) m.put("looking", looking);
            ASKS.add(m);
            if (ASKS.size() > 200) ASKS.remove(0);
            ASKS.notifyAll();
            Line.tell("ask", "ask", m);
            Time.end(from + " asked something");
            AgentLog.info("asked by " + from + " of " + ("*".equals(to) ? "the agents" : to) + ": " + text);
            return m;
        }
    }

    /** What was asked after the ask numbered so, waited for up to so many seconds. */
    static List<Map<String, Object>> after(long n, double seconds) throws InterruptedException {
        long end = System.currentTimeMillis() + (long) (seconds * 1000D);
        polled = end;
        synchronized (ASKS) {
            while (true) {
                List<Map<String, Object>> out = new ArrayList<>();
                for (Map<String, Object> m : ASKS) if ((Long) m.get("seq") > n) out.add(m);
                long left = end - System.currentTimeMillis();
                if (!out.isEmpty() || left <= 0) {
                    polled = System.currentTimeMillis();
                    return out;
                }
                ASKS.wait(left);
            }
        }
    }

    static long seq() {
        synchronized (ASKS) {
            return seq;
        }
    }
}
