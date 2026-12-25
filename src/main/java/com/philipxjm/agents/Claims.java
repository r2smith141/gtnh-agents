package com.philipxjm.agents;

import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.UUID;

import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.ItemStack;

/**
 * What a player does in the quest book by its buttons: a box ticked, carried things handed in, a reward claimed. The
 * book's own rules hold for each of them.
 * <p>
 * Rewards are for one agent only, the one the config names ({@code agents.claims}): each member of a party gets its
 * own, so with every agent claiming, more agents would be more things for nothing. This is where the others are
 * refused, and no order gets round it.
 */
final class Claims {

    private Claims() {}

    private static boolean bound;
    private static String failed;
    private static Object autoProp;
    private static Class<?> checkbox, choiceReward, itemReward, questReward;
    private static Method getProperty, isComplete, isUnlocked, canSubmit, canClaimBasically, canClaim, claimReward, setClaimed, detect, getTasks, getRewards, entries;
    private static Method entryValue, taskComplete, taskIgnored, taskSet, setSelection, baseStack, markDirtyParty;
    private static java.lang.reflect.Constructor<?> participants;
    private static java.lang.reflect.Field choices, items, size, allIds;

    private static void bind() {
        if (bound) return;
        if (failed != null) throw new IllegalStateException(failed);
        try {
            Class<?> quest = Class.forName("betterquesting.api.questing.IQuest"), task = Class.forName("betterquesting.api.questing.tasks.ITask");
            Class<?> info = Class.forName("betterquesting.api2.utils.ParticipantInfo"), big = Class.forName("betterquesting.api.utils.BigItemStack");
            autoProp = Class.forName("betterquesting.api.properties.NativeProps")
                .getField("AUTO_CLAIM")
                .get(null);
            getProperty = Class.forName("betterquesting.api.properties.IPropertyContainer")
                .getMethod("getProperty", Class.forName("betterquesting.api.properties.IPropertyType"));
            isComplete = quest.getMethod("isComplete", UUID.class);
            isUnlocked = quest.getMethod("isUnlocked", UUID.class);
            canSubmit = quest.getMethod("canSubmit", EntityPlayer.class);
            canClaimBasically = quest.getMethod("canClaimBasically", EntityPlayer.class);
            canClaim = quest.getMethod("canClaim", EntityPlayer.class);
            claimReward = quest.getMethod("claimReward", EntityPlayer.class);
            setClaimed = quest.getMethod("setClaimed", UUID.class, long.class);
            detect = quest.getMethod("detect", EntityPlayer.class);
            getTasks = quest.getMethod("getTasks");
            getRewards = quest.getMethod("getRewards");
            entries = Class.forName("betterquesting.api2.storage.IDatabase")
                .getMethod("getEntries");
            entryValue = Class.forName("betterquesting.api2.storage.DBEntry")
                .getMethod("getValue");
            taskComplete = task.getMethod("isComplete", UUID.class);
            taskIgnored = task.getMethod("ignored", UUID.class);
            taskSet = task.getMethod("setComplete", UUID.class);
            checkbox = Class.forName("bq_standard.tasks.TaskCheckbox");
            choiceReward = Class.forName("bq_standard.rewards.RewardChoice");
            itemReward = Class.forName("bq_standard.rewards.RewardItem");
            questReward = Class.forName("bq_standard.rewards.RewardQuestCompletion");
            choices = choiceReward.getField("choices");
            setSelection = choiceReward.getMethod("setSelection", UUID.class, int.class);
            items = itemReward.getField("items");
            size = big.getField("stackSize");
            baseStack = big.getMethod("getBaseStack");
            participants = info.getConstructor(EntityPlayer.class);
            allIds = info.getField("ALL_UUIDS");
            markDirtyParty = info.getMethod("markDirtyParty", UUID.class);
            bound = true;
        } catch (Throwable t) {
            failed = "the quest book's buttons could not be reached here (" + t + ")";
            AgentLog.info(failed);
            throw new IllegalStateException(failed);
        }
    }

    private static List<Object> values(Object database) throws Exception {
        List<Object> out = new ArrayList<>();
        for (Object e : (List<?>) entries.invoke(database)) out.add(entryValue.invoke(e));
        return out;
    }

    /** Whether an agent may have rewards: the one named in the config, spelt as it is there (another spelling is another agent). */
    static boolean may(String agent) {
        return !AgentsMod.claims.isEmpty() && AgentsMod.claims.equals(agent);
    }

    private static String things(List<?> stacks) throws Exception {
        StringBuilder s = new StringBuilder();
        for (Object o : stacks) s.append(s.length() == 0 ? "" : ", ")
            .append(size.getInt(o))
            .append(' ')
            .append(Recipes.name((ItemStack) baseStack.invoke(o)));
        return s.toString();
    }

    /** A quest's rewards in words, as the book shows them to anyone; what there is to choose from is numbered. */
    static List<Object> rewards(Object quest) {
        List<Object> out = new ArrayList<>();
        try {
            bind();
            for (Object r : values(getRewards.invoke(quest))) {
                if (itemReward.isInstance(r)) out.add(things((List<?>) items.get(r)));
                else if (choiceReward.isInstance(r)) {
                    StringBuilder s = new StringBuilder("one of:");
                    int i = 0;
                    for (Object o : (List<?>) choices.get(r)) s.append(i == 0 ? " " : ", ")
                        .append(i++)
                        .append(" = ")
                        .append(things(java.util.Collections.singletonList(o)));
                    out.add(s.toString());
                } else out.add("(" + r.getClass()
                    .getSimpleName()
                    .replaceFirst("^Reward", "")
                    .toLowerCase(java.util.Locale.ROOT) + ")");
            }
        } catch (Throwable t) {
            out.add("(not told: " + t + ")");
        }
        return out;
    }

    private static Map.Entry<UUID, Object> open(EntityPlayerMP p, String id) throws Exception {
        Map.Entry<UUID, Object> q = Quests.find(id);
        UUID who = p.getUniqueID();
        if ((Boolean) isComplete.invoke(q.getValue(), who) && !(Boolean) canSubmit.invoke(q.getValue(), p)) throw new IllegalStateException("that quest is done already");
        if (!(Boolean) isUnlocked.invoke(q.getValue(), who)) throw new IllegalStateException("that quest is locked: others come first ('quests' with its id tells which)");
        return q;
    }

    private static Map<String, Object> progress(Map.Entry<UUID, Object> q, UUID who) throws Exception {
        int done = 0, all = 0;
        for (Object t : values(getTasks.invoke(q.getValue()))) {
            if ((Boolean) taskIgnored.invoke(t, who)) continue;
            all++;
            if ((Boolean) taskComplete.invoke(t, who)) done++;
        }
        Map<String, Object> m = Agent.yes();
        m.put("quest", Quests.title(q.getValue()));
        m.put("tasks", done + " of " + all + " done");
        if (done == all) m.put("note", "the book marks the quest itself as done within some seconds");
        return m;
    }

    private static RuntimeException told(InvocationTargetException e) {
        return new IllegalStateException("the quest book: " + e.getCause());
    }

    /** The boxes of a quest ticked, for the whole party as the book does it. */
    static Map<String, Object> tick(Agent a, String id) throws Exception {
        bind();
        try {
            Map.Entry<UUID, Object> q = open(a.player, id);
            Object party = participants.newInstance(a.player);
            int boxes = 0;
            for (Object t : values(getTasks.invoke(q.getValue()))) {
                if (!checkbox.isInstance(t)) continue;
                boxes++;
                for (Object u : (List<?>) allIds.get(party)) taskSet.invoke(t, u);
            }
            if (boxes == 0) return Agent.no("that quest has no box to tick: 'quests' with its id tells what it wants");
            markDirtyParty.invoke(party, q.getKey());
            AgentLog.info(a.name + " ticked quest " + Quests.id(q.getKey()) + " " + Quests.title(q.getValue()));
            return progress(q, a.player.getUniqueID());
        } catch (InvocationTargetException e) {
            throw told(e);
        }
    }

    /** The book's button "detect / submit": what the quest takes is taken out of what the agent carries. */
    static Map<String, Object> handIn(Agent a, String id) throws Exception {
        bind();
        if (a.task != null) throw new IllegalStateException("busy: " + a.task.what + " (stop it first)");
        try {
            Map.Entry<UUID, Object> q = open(a.player, id);
            Map<String, Integer> before = carried(a.player);
            detect.invoke(q.getValue(), a.player);
            a.player.inventoryContainer.detectAndSendChanges();
            Map<String, Integer> after = carried(a.player);
            List<Object> taken = new ArrayList<>();
            for (Map.Entry<String, Integer> e : before.entrySet()) {
                int gone = e.getValue() - after.getOrDefault(e.getKey(), 0);
                if (gone > 0) taken.add(gone + " " + e.getKey());
            }
            AgentLog.info(a.name + " handed in for quest " + Quests.id(q.getKey()) + " " + Quests.title(q.getValue()) + ": " + taken);
            Map<String, Object> m = progress(q, a.player.getUniqueID());
            m.put("taken", taken);
            return m;
        } catch (InvocationTargetException e) {
            throw told(e);
        }
    }

    private static Map<String, Integer> carried(EntityPlayerMP p) {
        Map<String, Integer> out = new java.util.LinkedHashMap<>();
        for (ItemStack s : p.inventory.mainInventory) if (s != null) out.merge(Recipes.name(s), s.stackSize, Integer::sum);
        return out;
    }

    /** A done quest's reward claimed; with no quest named, the quests whose rewards wait. */
    static Map<String, Object> claim(Agent a, String id, Integer choice) throws Exception {
        if (!may(a.name)) return Agent.no(a.name + " may not claim quest rewards" + (AgentsMod.claims.isEmpty() ? ": no agent may (config agents.claims)" : ": of the agents only " + AgentsMod.claims + " may"));
        bind();
        EntityPlayerMP p = a.player;
        UUID who = p.getUniqueID();
        try {
            if (id == null) {
                List<Object> waiting = new ArrayList<>();
                for (Map.Entry<UUID, Object> q : Quests.all()
                    .entrySet()) {
                    if (!(Boolean) canClaimBasically.invoke(q.getValue(), p)) continue;
                    Map<String, Object> one = new java.util.LinkedHashMap<>();
                    one.put("id", Quests.id(q.getKey()));
                    one.put("name", Quests.title(q.getValue()));
                    one.put("rewards", rewards(q.getValue()));
                    waiting.add(one);
                }
                Map<String, Object> m = Agent.yes();
                m.put("waiting", waiting);
                return m;
            }
            Map.Entry<UUID, Object> q = Quests.find(id);
            if (!(Boolean) isComplete.invoke(q.getValue(), who)) return Agent.no("that quest is not done");
            if (!(Boolean) canClaimBasically.invoke(q.getValue(), p)) return Agent.no("that quest has no reward waiting (claimed already, or it was done before " + a.name + " joined the party)");
            List<Object> got = new ArrayList<>();
            for (Object r : values(getRewards.invoke(q.getValue()))) {
                if (itemReward.isInstance(r)) got.add(things((List<?>) items.get(r)));
                if (!choiceReward.isInstance(r)) continue;
                List<?> from = (List<?>) choices.get(r);
                if (from.isEmpty()) continue;
                if (choice == null || choice < 0 || choice >= from.size()) {
                    Map<String, Object> m = Agent.no("choice: which of the rewards, 0 to " + (from.size() - 1));
                    m.put("rewards", rewards(q.getValue()));
                    return m;
                }
                setSelection.invoke(r, who, choice);
                got.add(things(java.util.Collections.singletonList(from.get(choice))));
            }
            if (!(Boolean) canClaim.invoke(q.getValue(), p)) return Agent.no("the quest book does not give that reward now");
            claimReward.invoke(q.getValue(), p);
            p.inventoryContainer.detectAndSendChanges();
            AgentLog.info(a.name + " claimed quest " + Quests.id(q.getKey()) + " " + Quests.title(q.getValue()) + ": " + got);
            Map<String, Object> m = Agent.yes();
            m.put("quest", Quests.title(q.getValue()));
            m.put("got", got);
            m.put("note", "what did not fit in the inventory lies at its feet");
            return m;
        } catch (InvocationTargetException e) {
            throw told(e);
        }
    }

    // ------------------------------------------------------------------------------------------------ rewards that come by themselves

    private static int rest, age;
    private static List<Object> paying;

    static void reset() {
        paying = null;
        rest = age = 0;
    }

    /**
     * A few quests pay without being asked, a second or more after they are done. For an agent that may have no rewards
     * they are marked as claimed before that. (Most of them give no things, but mark other quests as done: those are let be.)
     */
    static void tick() {
        if (++rest < 5) return;
        rest = 0;
        List<Agent> agents = Agents.INSTANCE.all();
        if (failed != null || agents.isEmpty()) return;
        try {
            if (!bound) {
                if (Quests.all() == null) return;
                bind();
            }
            if (paying == null || ++age >= 240) {
                age = 0;
                paying = new ArrayList<>();
                for (Object q : new ArrayList<>(Quests.all()
                    .values())) {
                    if (!(Boolean) getProperty.invoke(q, autoProp)) continue;
                    for (Object r : values(getRewards.invoke(q))) if (!questReward.isInstance(r)) {
                        paying.add(q);
                        break;
                    }
                }
            }
            for (Agent a : agents) {
                if (may(a.name)) continue;
                for (Object q : paying) if ((Boolean) canClaimBasically.invoke(q, a.player)) {
                    setClaimed.invoke(q, a.player.getUniqueID(), System.currentTimeMillis());
                    AgentLog.info(a.name + " gets no reward for " + Quests.title(q));
                }
            }
        } catch (Throwable t) {
            if (failed == null) AgentLog.error("quest rewards that come by themselves", t);
            failed = "the quest book's buttons failed (" + t + ")";
        }
    }
}
