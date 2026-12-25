package com.philipxjm.agents;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;
import net.minecraft.server.MinecraftServer;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import com.google.gson.JsonPrimitive;

/**
 * What each agent is at, in a few plain words, for the players' games: they show it in a bubble over the agent looked
 * at (client/TaskBubble). It is the goal of the job the agent has from the {@link Board}, and under it what its body
 * is doing just now.
 * <p>
 * It goes to the games that asked for it ({@link Wire}) and nowhere else: no order tells an agent of it.
 * <p>
 * All of it is touched on the server's thread only.
 */
final class Bubbles {

    private Bubbles() {}

    static final String WAITING = "Waiting for work";
    /** Ticks between two looks at what the agents do, and ticks without an order till one is said to wait: between two orders is no wait. */
    private static final int REST = 10, PAUSE = 40;
    private static final int LONGEST = 100;

    private static final Set<UUID> WATCHERS = new HashSet<>();
    /** What was last said of each agent. */
    private static final Map<String, String[]> LAST = new HashMap<>();
    private static String sent = "";
    private static int rest;

    static void reset() {
        WATCHERS.clear();
        LAST.clear();
        sent = "";
    }

    /** A player's game shows the bubbles: it is told now, and whenever something changes. */
    static void watch(EntityPlayerMP p) {
        if (Agents.INSTANCE.is(p)) return;
        WATCHERS.add(p.getUniqueID());
        sent = "";
    }

    static void tick() {
        if (WATCHERS.isEmpty() || --rest > 0) return;
        rest = REST;
        JsonObject o = new JsonObject();
        o.add("tasks", tasks());
        String all = o.toString();
        if (all.equals(sent)) return;
        sent = all;
        Set<UUID> here = new HashSet<>();
        for (Object e : MinecraftServer.getServer()
            .getConfigurationManager().playerEntityList) {
            EntityPlayerMP p = (EntityPlayerMP) e;
            if (!WATCHERS.contains(p.getUniqueID())) continue;
            here.add(p.getUniqueID());
            Wire.toPlayer(p, all);
        }
        WATCHERS.retainAll(here);
    }

    private static JsonObject tasks() {
        Map<String, String> goals = Board.goals();
        JsonObject all = new JsonObject();
        Set<String> names = new HashSet<>();
        for (Agent a : Agents.INSTANCE.all()) {
            names.add(a.name);
            String[] lines = lines(a, goals.get(a.name.toLowerCase(Locale.ROOT)));
            LAST.put(a.name, lines);
            JsonArray said = new JsonArray();
            for (String line : lines) said.add(new JsonPrimitive(line));
            all.add(a.name, said);
        }
        LAST.keySet()
            .retainAll(names);
        return all;
    }

    private static String[] lines(Agent a, String goal) {
        if (!a.alive()) return new String[] { "Dead, coming back" };
        Task t = a.reflex != null ? a.reflex : a.task != null && !a.task.courtesy ? a.task : null;
        String now = t == null ? null : now(t);
        if (goal != null) {
            goal = plain(goal);
            return now == null || now.equalsIgnoreCase(goal) ? new String[] { goal } : new String[] { goal, now };
        }
        if (now != null) return new String[] { now };
        String[] before = LAST.get(a.name);
        return before != null && a.idle < PAUSE ? before : new String[] { WAITING };
    }

    private static String now(Task t) {
        String doing = t.doing();
        if (doing != null && !doing.isEmpty()) return plain(doing);
        switch (t.what) {
            case "goto":
            case "walk":
                return "Walking";
            case "dig":
                return "Digging";
            case "surface":
                return "Coming up for air";
            case "unbury":
                return "Digging itself free";
            case "mire":
                return "Getting out of the mire";
            case "hold":
                return "Waiting a moment";
            case "use":
                return "Using what it holds";
            default:
                return plain(t.what);
        }
    }

    // ------------------------------------------------------------------------------------------------ plain words

    /** A thing as orders name it: "minecraft:log@1", "ore:logWood", "any:food". */
    private static final Pattern ID = Pattern.compile("([A-Za-z][\\w|]*):([A-Za-z][\\w.|/]*)(?:@(\\d+))?");
    private static final Pattern PLACE = Pattern.compile(" at -?\\d+(?:\\.\\d+)? -?\\d+(?:\\.\\d+)? -?\\d+(?:\\.\\d+)?");
    private static final Pattern FRACTION = Pattern.compile("(-?\\d+)\\.\\d+");
    private static final Pattern STEP = Pattern.compile("^\\d+ of \\d+(?: \\(round \\d+ of \\d+\\))?: [a-z_]+: ");

    /** Words made for a planner as a player would put them: things by their names, no places in numbers. */
    static String plain(String s) {
        s = STEP.matcher(s)
            .replaceFirst("");
        s = PLACE.matcher(s)
            .replaceAll("");
        s = FRACTION.matcher(s)
            .replaceAll("$1");
        Matcher m = ID.matcher(s);
        StringBuffer out = new StringBuffer();
        while (m.find()) m.appendReplacement(out, Matcher.quoteReplacement(thing(m.group(1), m.group(2), m.group(3))));
        s = m.appendTail(out)
            .toString()
            .replaceAll("\u00a7.?", "")
            .trim();
        if (s.length() > LONGEST) s = s.substring(0, LONGEST - 3)
            .trim() + "...";
        return s.isEmpty() ? s : Character.toUpperCase(s.charAt(0)) + s.substring(1);
    }

    private static String thing(String mod, String name, String damage) {
        if (mod.equals("any")) return split(name);
        if (mod.equals("ore")) {
            List<String> words = new ArrayList<>(java.util.Arrays.asList(split(name).split(" ")));
            // (The ore dictionary says "ingot iron" and "log wood".)
            if (words.size() == 2) words.add(words.remove(0));
            return String.join(" ", words);
        }
        Object item = Item.itemRegistry.getObject(mod + ":" + name);
        // (Of a kind with several sorts, none of them named, the first one's name would be wrong for the rest.)
        if (item instanceof Item && (damage != null || !((Item) item).getHasSubtypes())) try {
            String label = new ItemStack((Item) item, 1, damage == null ? 0 : Integer.parseInt(damage)).getDisplayName();
            if (label != null && !label.isEmpty()) return label;
        } catch (RuntimeException e) {
            // A mod's item that has no name for that: its id will do.
        }
        return split(name);
    }

    /** "tile.blockCopperOre2" as "block copper ore". */
    private static String split(String id) {
        return id.replaceFirst("^(?:tile|item)\\.", "")
            .replaceFirst("\\d+$", "")
            .replaceAll("(?<=[a-z0-9])(?=[A-Z])", " ")
            .replaceAll("[_.|/]+", " ")
            .trim()
            .toLowerCase(Locale.ROOT);
    }
}
