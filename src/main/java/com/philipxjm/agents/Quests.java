package com.philipxjm.agents;

import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;

import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;
import net.minecraft.nbt.NBTTagCompound;
import net.minecraft.nbt.NBTTagList;
import net.minecraft.util.StatCollector;

/**
 * The pack's quest book (BetterQuesting), read as it stands on this server: what the game itself says to do next,
 * and what each quest wants. For a planner asked to "help with the next quest", or wondering what early game is
 * for. Read only: what is done in the book is done by {@link Claims}.
 */
final class Quests {

    private Quests() {}

    private static Map<UUID, Object> quests;
    private static Object lines;
    private static Object nameProp, descProp;
    private static Method getProperty, isComplete, isUnlocked, writeToNBT, ordered, lineName, requirements;
    private static String failed;

    @SuppressWarnings("unchecked")
    private static synchronized void bind() {
        if (quests != null || failed != null) return;
        try {
            Class<?> quest = Class.forName("betterquesting.api.questing.IQuest"), props = Class.forName("betterquesting.api.properties.NativeProps");
            Class<?> container = Class.forName("betterquesting.api.properties.IPropertyContainer"), type = Class.forName("betterquesting.api.properties.IPropertyType");
            nameProp = props.getField("NAME")
                .get(null);
            descProp = props.getField("DESC")
                .get(null);
            getProperty = container.getMethod("getProperty", type);
            isComplete = quest.getMethod("isComplete", UUID.class);
            isUnlocked = quest.getMethod("isUnlocked", UUID.class);
            requirements = quest.getMethod("getRequirements");
            writeToNBT = Class.forName("betterquesting.api2.storage.INBTSaveLoad")
                .getMethod("writeToNBT", net.minecraft.nbt.NBTBase.class);
            Class<?> ldb = Class.forName("betterquesting.questing.QuestLineDatabase");
            lines = ldb.getField("INSTANCE")
                .get(null);
            ordered = ldb.getMethod("getOrderedEntries");
            lineName = Class.forName("betterquesting.api.questing.IQuestLine")
                .getMethod("getUnlocalisedName");
            quests = (Map<UUID, Object>) Class.forName("betterquesting.questing.QuestDatabase")
                .getField("INSTANCE")
                .get(null);
        } catch (Throwable t) {
            failed = "the quest book could not be read here (" + t + ")";
            AgentLog.info(failed);
        }
    }

    private static String words(Object o) {
        if (o == null) return "";
        String s = String.valueOf(o);
        // (A name written as a key of the language file is looked up; one written out is itself.)
        if (!s.contains(" ") && StatCollector.canTranslate(s)) s = StatCollector.translateToLocal(s);
        return s.replaceAll("§.", "")
            .replace("%n", "\n")
            .trim();
    }

    private static String prop(Object holder, Object which) throws Exception {
        return words(getProperty.invoke(holder, which));
    }

    /** A quest's id as it is told: its number in hex, short (this pack's ids are small numbers written as UUIDs). */
    static String id(UUID u) {
        String hex = u.toString()
            .replace("-", "")
            .replaceFirst("^0+", "");
        return hex.isEmpty() ? "0" : hex;
    }

    /** Every quest of the book, or null where there is none. */
    static Map<UUID, Object> all() {
        bind();
        return failed == null ? quests : null;
    }

    static String title(Object quest) throws Exception {
        return prop(quest, nameProp);
    }

    /** The quest with an id as it is told. */
    static Map.Entry<UUID, Object> find(String id) {
        if (all() == null) throw new IllegalStateException(failed);
        if (id == null) throw new IllegalArgumentException("id: the quest's, as 'quests' tells it");
        String want = id.toLowerCase(Locale.ROOT)
            .replace("-", "")
            .replaceFirst("^0+", "");
        for (Map.Entry<UUID, Object> q : quests.entrySet()) if (id(q.getKey()).equals(want.isEmpty() ? "0" : want)) return q;
        throw new IllegalArgumentException("no quest with the id " + id);
    }

    /** What a quest's tasks want, in words. */
    private static List<String> wants(Object quest) {
        List<String> out = new ArrayList<>();
        try {
            NBTTagCompound tag = (NBTTagCompound) writeToNBT.invoke(quest, new NBTTagCompound());
            NBTTagList tasks = tag.getTagList("tasks", 10);
            for (int i = 0; i < tasks.tagCount(); i++) {
                NBTTagCompound t = tasks.getCompoundTagAt(i);
                String kind = t.getString("taskID")
                    .replaceFirst("^.*:", "");
                NBTTagList items = t.getTagList("requiredItems", 10);
                if (items.tagCount() == 0) {
                    out.add("(" + kind + ")");
                    continue;
                }
                boolean consume = t.getBoolean("consume");
                for (int j = 0; j < items.tagCount(); j++) {
                    NBTTagCompound it = items.getCompoundTagAt(j);
                    String ore = it.getString("OreDict");
                    Item item = (Item) Item.itemRegistry.getObject(it.getString("id"));
                    String what = !ore.isEmpty() ? "ore:" + ore : item == null ? it.getString("id") : Recipes.name(new ItemStack(item, 1, it.getInteger("Damage")));
                    out.add(it.getInteger("Count") + " " + what + ("crafting".equals(kind) ? " (crafted)" : consume ? " (handed in)" : ""));
                }
            }
        } catch (Throwable t) {
            out.add("(not told: " + t + ")");
        }
        return out;
    }

    private static Map<String, Object> brief(UUID id, Object quest, String line, UUID who) throws Exception {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", id(id));
        m.put("name", prop(quest, nameProp));
        if (line != null) m.put("line", line);
        m.put("state", (Boolean) isComplete.invoke(quest, who) ? "done" : (Boolean) isUnlocked.invoke(quest, who) ? "open" : "locked");
        m.put("wants", wants(quest));
        return m;
    }

    /**
     * The quest book for a player: with nothing more asked, each line's count and the quests open now; with words,
     * the quests whose name or text has them; with an id, that quest in full.
     */
    @SuppressWarnings("unchecked")
    static Map<String, Object> told(UUID who, String like, String id, int limit) {
        bind();
        if (failed != null) return Agent.no(failed);
        try {
            List<Map.Entry<UUID, Object>> ls = (List<Map.Entry<UUID, Object>>) ordered.invoke(lines);
            Map<String, Object> m = Agent.yes();
            if (id != null) {
                String want = id.toLowerCase(Locale.ROOT)
                    .replace("-", "")
                    .replaceFirst("^0+", "");
                for (Map.Entry<UUID, Object> q : quests.entrySet()) {
                    if (!id(q.getKey()).equals(want.isEmpty() ? "0" : want)) continue;
                    m.putAll(brief(q.getKey(), q.getValue(), null, who));
                    String desc = prop(q.getValue(), descProp);
                    m.put("text", desc.length() > 2400 ? desc.substring(0, 2400) + " …" : desc);
                    List<Object> needs = new ArrayList<>();
                    for (UUID r : (Iterable<UUID>) requirements.invoke(q.getValue())) {
                        Object rq = quests.get(r);
                        if (rq != null) needs.add(id(r) + " " + prop(rq, nameProp) + ((Boolean) isComplete.invoke(rq, who) ? " (done)" : " (not done)"));
                    }
                    m.put("after", needs);
                    m.put("rewards", Claims.rewards(q.getValue()));
                    return m;
                }
                return Agent.no("no quest with the id " + id);
            }
            String[] ws = like == null ? null
                : like.toLowerCase(Locale.ROOT)
                    .trim()
                    .split("\\s+");
            List<Object> outLines = new ArrayList<>(), open = new ArrayList<>(), reading = new ArrayList<>();
            int more = 0;
            for (Map.Entry<UUID, Object> l : ls) {
                String name = words(lineName.invoke(l.getValue()));
                int done = 0, total = 0, opens = 0;
                for (UUID qid : ((Map<UUID, Object>) l.getValue()).keySet()) {
                    Object q = quests.get(qid);
                    if (q == null) continue;
                    total++;
                    boolean complete = (Boolean) isComplete.invoke(q, who);
                    if (complete) done++;
                    if (ws != null) {
                        String hay = (prop(q, nameProp) + " " + prop(q, descProp)).toLowerCase(Locale.ROOT);
                        boolean all = true;
                        for (String w : ws) if (!hay.contains(w)) all = false;
                        if (!all) continue;
                    } else if (complete || !(Boolean) isUnlocked.invoke(q, who)) continue;
                    opens++;
                    // (Quests that want things before those that only want reading: the first are work to be done.)
                    Map<String, Object> b = brief(qid, q, name, who);
                    if (ws == null && String.valueOf(b.get("wants")).matches("\\[(\\(\\w+\\)(, )?)*\\]")) reading.add(b);
                    else if (open.size() < limit) open.add(b);
                    else more++;
                }
                Map<String, Object> one = new LinkedHashMap<>();
                one.put("line", name);
                one.put("done", done);
                one.put("of", total);
                if (ws == null) one.put("open", opens);
                if (ws != null || done > 0 || opens > 0) outLines.add(one);
            }
            for (Object b : reading) {
                if (open.size() < limit) open.add(b);
                else more++;
            }
            if (ws == null) m.put("lines", outLines);
            m.put(ws == null ? "open" : "quests", open);
            if (more > 0) m.put("more", more);
            return m;
        } catch (Throwable t) {
            return Agent.no("the quest book could not be read (" + t + ")");
        }
    }
}
