package com.philipxjm.agents;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;
import net.minecraftforge.oredict.OreDictionary;

/**
 * Which recipes may have to do with what a planner's words say, so that a question need not go through all of them: the
 * recipes by the kinds of thing (an item and its damage) they make and take, and the kinds by their ids and ore names. It
 * only narrows down. Whoever asks puts what is found to the same test as before, and goes through everything where this
 * cannot help ("~copper ore", "any:food") or is not ready.
 * <p>
 * It is read in at the server's start, on its thread, a few milliseconds a tick: what things are called and which ore names
 * they go by is told by the mods' own code, which need not be fit for any other thread.
 */
final class Lookup {

    private Lookup() {}

    /** An item and its damage. */
    static final class Kind {

        final Item item;
        final int damage;
        /** One of them. */
        final ItemStack like;

        private Kind(ItemStack like) {
            item = like.getItem();
            damage = like.getItemDamage();
            this.like = like;
        }

        static Kind of(ItemStack st) {
            return new Kind(st);
        }

        @Override
        public boolean equals(Object o) {
            return o instanceof Kind && ((Kind) o).item == item && ((Kind) o).damage == damage;
        }

        @Override
        public int hashCode() {
            return System.identityHashCode(item) * 31 + damage;
        }
    }

    /** Things filed under the kinds they have to do with, and found again in the order they were put in. */
    static final class File<T> {

        // (Room for as many as a big pack has: it takes long to make more of it.)
        private final Map<Kind, List<Integer>> under = new HashMap<>(1 << 17);
        private final List<T> all = new ArrayList<>();

        /** The number of a thing to be filed. */
        int add(T thing) {
            all.add(thing);
            return all.size() - 1;
        }

        void under(ItemStack st, int no) {
            if (st == null || st.getItem() == null) return;
            List<Integer> of = under.computeIfAbsent(Kind.of(st), x -> new ArrayList<>(2));
            if (of.isEmpty() || of.get(of.size() - 1) != no) of.add(no);
        }

        List<T> under(Collection<Kind> kinds) {
            Set<Integer> nos = new LinkedHashSet<>();
            for (Kind k : kinds) nos.addAll(under.getOrDefault(k, Collections.emptyList()));
            List<Integer> sorted = new ArrayList<>(nos);
            Collections.sort(sorted);
            List<T> out = new ArrayList<>(sorted.size());
            for (int no : sorted) out.add(all.get(no));
            return out;
        }

        int size() {
            return all.size();
        }

        Set<Kind> kinds() {
            return under.keySet();
        }
    }

    /** The kinds by the words they go by. */
    static final class Names {

        final Map<String, Map<Integer, Kind>> byId = new HashMap<>();
        final Map<String, List<Kind>> byOre = new HashMap<>();

        void add(Kind k) {
            Map<Integer, Kind> of = byId.computeIfAbsent(String.valueOf(Item.itemRegistry.getNameForObject(k.item)), x -> new HashMap<>());
            if (of.putIfAbsent(k.damage, k) != null) return;
            for (int id : OreDictionary.getOreIDs(k.like)) byOre.computeIfAbsent(OreDictionary.getOreName(id), x -> new ArrayList<>())
                .add(k);
        }
    }

    private static Names names;
    private static Pieces work;
    private static Names coming;
    /** Goes up when something gets a new ore name: what was read of them before is no good any more. */
    private static volatile int turned;
    private static int readAt;
    private static Thread reader;
    private static final CountDownLatch ready = new CountDownLatch(1);
    private static long spent, most;

    /** The kinds the words may stand for, among all there are recipes or names for; null if that cannot be told. */
    static Set<Kind> kinds(Spec what) {
        return names == null || turned != readAt ? null : what.among(names);
    }

    /** Something was given an ore name. (While the game loads, thousands are.) */
    static void turn() {
        turned++;
    }

    /** Before a question, on the asker's own thread: wait till all is read the first time, and see to it that it is read again if it must be. */
    static void await() throws InterruptedException {
        begin();
        ready.await(90, TimeUnit.SECONDS);
    }

    /** Read it all, if that is not done or being done. */
    static synchronized void begin() {
        if (reader != null || ready.getCount() == 0 && turned == readAt) return;
        reader = new Thread(Lookup::drive, "gtnhagents-recipes");
        reader.setDaemon(true);
        reader.start();
    }

    private static void drive() {
        try {
            boolean done = false;
            while (!done) {
                try {
                    done = Agents.call(Lookup::some, 60);
                } catch (TimeoutException e) {
                    // (A server that is slow to begin. What was asked is done all the same.)
                }
                // (Not twice in a tick.)
                Thread.sleep(50);
            }
            ready.countDown();
        } catch (IllegalStateException stopped) {
            // The server is not running any more; the next one goes on with it.
            AgentLog.info("recipes: not read to the end (" + stopped + ")");
        } catch (Throwable t) {
            AgentLog.error("recipes: they are gone through one by one, for want of an index", t);
            ready.countDown();
        } finally {
            synchronized (Lookup.class) {
                reader = null;
            }
        }
    }

    /** A few milliseconds of it, on the server's thread. True when all is read. */
    private static boolean some() {
        if (work == null) {
            if (names != null && turned == readAt) return true;
            readAt = turned;
            coming = new Names();
            names = null;
            Pieces.Line line = Pieces.line(Recipes.reading(), Machines.reading());
            line.last(Pieces.once(() -> {
                for (Set<Kind> some : Recipes.kinds()) line.last(Pieces.each(() -> some, coming::add));
                for (Set<Kind> some : Machines.kinds()) line.last(Pieces.each(() -> some, coming::add));
            }));
            work = line;
        }
        long begun = System.nanoTime();
        boolean done;
        try {
            // (With no agent there to be held up it may take half of a tick.)
            done = work.go(Agents.INSTANCE.all()
                .isEmpty() ? 25000000L : 4000000L);
        } catch (RuntimeException e) {
            work = null;
            throw e;
        }
        long took = System.nanoTime() - begun;
        spent += took;
        most = Math.max(most, took);
        if (!done) return false;
        names = coming;
        coming = null;
        work = null;
        AgentLog.info("recipes: found by " + names.byId.size() + " items and " + names.byOre.size() + " ore names; " + spent / 1000000L + " ms of work in all, " + most / 1000000L + " at most in a tick");
        return true;
    }
}
