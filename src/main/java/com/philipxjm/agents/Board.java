package com.philipxjm.agents;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;

import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.server.MinecraftServer;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import com.google.gson.JsonPrimitive;

/**
 * What the agents have to show the players: places pinned for somebody to go and look at, and the board of jobs the
 * swarm works from. Kept with the world, and sent to every player whose game has this mod too ({@link Wire}); a
 * player without it reads of a new pin in chat.
 * <p>
 * Nothing here looks at the world: a pin is where an agent says it is, and no answer tells what stands there, so a pin
 * is no way for an agent to learn what it has not seen.
 * <p>
 * All of it is touched on the server's thread only.
 */
final class Board {

    private Board() {}

    static final int MAX_PINS = 200, MAX_JOBS = 200, MAX_OVER = 50, MOST_ARGS = 20000, MOST_DATA = 2000;
    private static final String STATUSES = "open taken blocked done dropped";

    private static final Map<String, JsonObject> PINS = new LinkedHashMap<>();
    private static final Map<String, JsonObject> JOBS = new LinkedHashMap<>();
    private static int lastId;
    /** Something changed since it was last sent and saved. */
    private static boolean changed;
    private static int rest;
    /** The players whose game has said that it shows the board. */
    private static final Set<UUID> WATCHERS = new HashSet<>();

    // ------------------------------------------------------------------------------------------------ pins

    static JsonObject pin(String by, int[] at, int dimension, String label, String note, String color) {
        label = clean(label, 40);
        if (label == null) throw new IllegalArgumentException("label: a few words for the map (40 characters at most)");
        note = clean(note, 300);
        if (at[1] < 0 || at[1] > 255 || Math.abs(at[0]) > 30000000 || Math.abs(at[2]) > 30000000) throw new IllegalArgumentException("at: outside the world");
        int rgb = color(color);
        JsonObject pin = null;
        // (The same thing pinned again is the pin it was, moved and told anew.)
        for (JsonObject p : PINS.values()) {
            JsonArray a = p.getAsJsonArray("at");
            if (p.get("dimension").getAsInt() == dimension && p.get("label").getAsString().equalsIgnoreCase(label)
                && Math.abs(a.get(0).getAsInt() - at[0]) <= 8 && Math.abs(a.get(2).getAsInt() - at[2]) <= 8) pin = p;
        }
        boolean fresh = pin == null;
        if (fresh) {
            if (PINS.size() >= MAX_PINS) throw new IllegalStateException("the map holds " + MAX_PINS + " pins: take one off first ('pins', 'unpin')");
            pin = new JsonObject();
            pin.addProperty("id", "p" + ++lastId);
            PINS.put(pin.get("id").getAsString(), pin);
        }
        pin.addProperty("label", label);
        pin.add("at", ints(at));
        pin.addProperty("dimension", dimension);
        pin.addProperty("by", by);
        put(pin, "note", note);
        pin.addProperty("color", rgb);
        pin.addProperty("time", System.currentTimeMillis());
        changed = true;
        AgentLog.info("pin " + pin);
        if (fresh) Inbox.note((String) null, by + " pinned \"" + label + "\" at " + at[0] + " " + at[1] + " " + at[2] + (dimension == 0 ? "" : " in dimension " + dimension) + (note == null ? "" : ": " + note));
        return pin;
    }

    static void unpin(String id, String who) {
        if (id == null || PINS.remove(id) == null) throw new IllegalArgumentException("no pin " + id);
        changed = true;
        AgentLog.info("pin " + id + " taken off by " + who);
    }

    static List<JsonObject> pins() {
        return new ArrayList<>(PINS.values());
    }

    // ------------------------------------------------------------------------------------------------ jobs

    /** Somebody else was first: the job does not stand as whoever asked thought ('expect'). */
    static final class Lost extends IllegalStateException {

        private static final long serialVersionUID = 1L;

        Lost(String why) {
            super(why);
        }
    }

    /** A job put on the board, or (with the id of one that is there) told anew: what is null stays as it was. With 'expect' it is
     * changed only while it stands so: of two who go for one open job, one gets it.
     */
    static JsonObject job(String id, String expect, String routine, JsonObject args, String team, JsonObject data, String goal, String done, String items, int[] area, int[] at, Integer dimension, String who, String status, String note) {
        JsonObject job = null;
        if (id != null) {
            job = JOBS.get(id);
            if (job == null) throw new IllegalArgumentException("no job " + id);
            String now = job.get("status").getAsString();
            if (expect != null && !expect.equals(now)) throw new Lost("job " + id + " is " + now + (job.has("who") ? " (" + job.get("who").getAsString() + ")" : "") + ", not " + expect);
        }
        goal = clean(goal, 200);
        if (job == null && goal == null) throw new IllegalArgumentException("goal: what the job is to bring about");
        if (status != null && !(" " + STATUSES + " ").contains(" " + status + " ")) throw new IllegalArgumentException("status: one of " + STATUSES);
        String name = clean(who, 32);
        routine = clean(routine, 40);
        team = clean(team, 32);
        if (data != null && data.toString().length() > MOST_DATA) throw new IllegalArgumentException("data: " + MOST_DATA + " characters at most");
        if (args != null && args.toString().length() > MOST_ARGS) throw new IllegalArgumentException("args: " + MOST_ARGS + " characters at most");
        if (job == null) {
            int going = 0;
            for (JsonObject j : JOBS.values()) if (!over(j)) going++;
            if (going >= MAX_JOBS) throw new IllegalStateException("the board holds " + MAX_JOBS + " jobs that are not over: end some first");
            job = new JsonObject();
            job.addProperty("id", "j" + ++lastId);
            job.addProperty("status", "open");
            job.addProperty("created", System.currentTimeMillis());
            JOBS.put(job.get("id").getAsString(), job);
        }
        if (goal != null) job.addProperty("goal", goal);
        put(job, "done", clean(done, 300));
        put(job, "items", clean(items, 300));
        put(job, "routine", routine);
        put(job, "team", team);
        if (data != null) job.add("data", data);
        if (args != null) job.add("args", args);
        // (What was said of how it stood is no longer so once it stands otherwise.)
        if (status != null && !status.equals(job.get("status").getAsString())) job.remove("note");
        put(job, "note", clean(note, 300));
        if (area != null) job.add("area", ints(area));
        if (at != null) job.add("at", ints(at));
        if (dimension != null) job.addProperty("dimension", dimension);
        put(job, "who", name);
        // (Given to somebody, an open job is taken; given back, it is nobody's.)
        if (status == null && name != null && "open".equals(job.get("status").getAsString())) status = "taken";
        if (status != null) job.addProperty("status", status);
        if ("open".equals(job.get("status").getAsString())) job.remove("who");
        job.addProperty("updated", System.currentTimeMillis());
        changed = true;
        prune();
        Line.tell("job", "job", job.get("id").getAsString(), "status", job.get("status").getAsString(), "who", job.has("who") ? job.get("who").getAsString() : null, "team", job.has("team") ? job.get("team").getAsString() : null);
        // (A copy: the answer is put to words on another thread, while the job may be changed again.)
        return copy(job, true);
    }

    static List<JsonObject> jobs(String status) {
        List<JsonObject> out = new ArrayList<>();
        for (JsonObject j : JOBS.values()) if (status == null || status.equals(j.get("status").getAsString())) out.add(copy(j, true));
        return out;
    }

    /** The goal each one named is at, by the name in small letters: of several jobs taken, the one last told of. */
    static Map<String, String> goals() {
        Map<String, JsonObject> at = new java.util.HashMap<>();
        for (JsonObject j : JOBS.values()) {
            if (!"taken".equals(j.get("status").getAsString()) || !j.has("who")) continue;
            at.merge(j.get("who").getAsString().toLowerCase(java.util.Locale.ROOT), j, (a, b) -> b.get("updated").getAsLong() >= a.get("updated").getAsLong() ? b : a);
        }
        Map<String, String> out = new java.util.HashMap<>();
        at.forEach((who, j) -> out.put(who, j.get("goal").getAsString()));
        return out;
    }

    private static JsonObject copy(JsonObject job, boolean args) {
        JsonObject o = new JsonObject();
        for (Map.Entry<String, JsonElement> e : job.entrySet()) if (args || !"args".equals(e.getKey()) && !"data".equals(e.getKey())) o.add(e.getKey(), e.getValue());
        return o;
    }

    private static boolean over(JsonObject job) {
        String s = job.get("status").getAsString();
        return "done".equals(s) || "dropped".equals(s);
    }

    /** Of the jobs that are over, the latest are kept. */
    private static void prune() {
        List<JsonObject> over = new ArrayList<>();
        for (JsonObject j : JOBS.values()) if (over(j)) over.add(j);
        over.sort(java.util.Comparator.comparingLong(j -> j.get("updated").getAsLong()));
        for (int i = 0; i < over.size() - MAX_OVER; i++) JOBS.remove(over.get(i).get("id").getAsString());
    }

    // ------------------------------------------------------------------------------------------------ the players' games

    /** A player's game has said that it has this mod: it is sent the board now, and whenever it changes. */
    static void watch(EntityPlayerMP p) {
        if (Agents.INSTANCE.is(p)) return;
        WATCHERS.add(p.getUniqueID());
        Wire.toPlayer(p, snapshot());
        AgentLog.info(p.getCommandSenderName() + "'s game shows the board");
    }

    /** A player asks from their game that a pin be taken off. */
    static void dismiss(EntityPlayerMP p, String id) {
        if (!WATCHERS.contains(p.getUniqueID()) || !PINS.containsKey(id)) return;
        if (!AgentsMod.mayAsk(p)) {
            Inbox.note(p, "you are not among those the agents take tasks from (config: masters)");
            return;
        }
        unpin(id, p.getCommandSenderName());
    }

    static void tick() {
        if (rest > 0) rest--;
        if (!changed || rest > 0) return;
        changed = false;
        // (Twice a second at most, however busy the board.)
        rest = 10;
        save();
        if (WATCHERS.isEmpty()) return;
        String all = snapshot();
        Set<UUID> here = new HashSet<>();
        for (Object o : MinecraftServer.getServer()
            .getConfigurationManager().playerEntityList) {
            EntityPlayerMP p = (EntityPlayerMP) o;
            if (!WATCHERS.contains(p.getUniqueID())) continue;
            here.add(p.getUniqueID());
            Wire.toPlayer(p, all);
        }
        WATCHERS.retainAll(here);
    }

    private static String snapshot() {
        // (A job's args and data are for the scripts: the players' games are not sent them.)
        JsonObject o = whole(false);
        o.addProperty("protocol", Wire.PROTOCOL);
        return o.toString();
    }

    private static JsonObject whole(boolean args) {
        JsonObject o = new JsonObject();
        JsonArray pins = new JsonArray(), jobs = new JsonArray();
        for (JsonObject p : PINS.values()) pins.add(p);
        for (JsonObject j : JOBS.values()) jobs.add(copy(j, args));
        o.add("pins", pins);
        o.add("jobs", jobs);
        return o;
    }

    // ------------------------------------------------------------------------------------------------ kept with the world

    private static java.io.File file() {
        java.io.File dir = net.minecraftforge.common.DimensionManager.getCurrentSaveRootDirectory();
        return dir == null ? null : new java.io.File(dir, "gtnhagents-board.json");
    }

    static void load() {
        PINS.clear();
        JOBS.clear();
        WATCHERS.clear();
        lastId = 0;
        changed = false;
        java.io.File f = file();
        if (f == null || !f.isFile()) return;
        try {
            JsonObject o = new JsonParser().parse(new String(java.nio.file.Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8))
                .getAsJsonObject();
            for (JsonElement e : o.getAsJsonArray("pins")) PINS.put(e.getAsJsonObject().get("id").getAsString(), e.getAsJsonObject());
            for (JsonElement e : o.getAsJsonArray("jobs")) JOBS.put(e.getAsJsonObject().get("id").getAsString(), e.getAsJsonObject());
            lastId = o.get("lastId").getAsInt();
        } catch (Exception e) {
            AgentLog.error("reading the board", e);
            // (Kept aside, not written over by the next change.)
            f.renameTo(new java.io.File(f.getPath() + ".unread-" + System.currentTimeMillis()));
        }
    }

    static void save() {
        java.io.File f = file();
        if (f == null) return;
        JsonObject o = whole(true);
        o.addProperty("lastId", lastId);
        java.nio.file.Path tmp = new java.io.File(f.getPath() + ".new").toPath();
        try {
            java.nio.file.Files.write(tmp, o.toString().getBytes(StandardCharsets.UTF_8));
            java.nio.file.Files.move(tmp, f.toPath(), java.nio.file.StandardCopyOption.REPLACE_EXISTING);
        } catch (java.io.IOException e) {
            AgentLog.error("writing the board", e);
        }
    }

    // ------------------------------------------------------------------------------------------------ plumbing

    /** Words as they may be shown: one line, no colour codes, so long at most; null for none. */
    private static String clean(String s, int max) {
        if (s == null) return null;
        s = s.replaceAll("\u00a7.?", "")
            .replaceAll("\\p{Cntrl}+", " ")
            .trim();
        if (s.length() > max) throw new IllegalArgumentException("too long (" + max + " characters at most): " + s.substring(0, 30) + "...");
        return s.isEmpty() ? null : s;
    }

    private static void put(JsonObject o, String key, String value) {
        if (value != null) o.addProperty(key, value);
    }

    private static JsonArray ints(int[] v) {
        JsonArray a = new JsonArray();
        for (int i : v) a.add(new JsonPrimitive(i));
        return a;
    }

    private static int color(String s) {
        if (s == null) return 0xFFAA00;
        switch (s.toLowerCase(java.util.Locale.ROOT)) {
            case "red": return 0xFF4040;
            case "orange": return 0xFFAA00;
            case "yellow": return 0xFFFF40;
            case "green": return 0x40FF40;
            case "blue": return 0x5080FF;
            case "purple": return 0xC060FF;
            case "white": return 0xFFFFFF;
            default: throw new IllegalArgumentException("color: red, orange, yellow, green, blue, purple or white");
        }
    }
}
