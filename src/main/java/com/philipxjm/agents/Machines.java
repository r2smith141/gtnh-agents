package com.philipxjm.agents;

import java.lang.reflect.Field;
import java.util.ArrayList;
import java.util.Collection;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TreeMap;

import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;
import net.minecraft.item.crafting.FurnaceRecipes;
import net.minecraftforge.fluids.FluidStack;
import net.minecraftforge.oredict.OreDictionary;

/**
 * What the pack's machines make: GregTech's recipe maps, read as they stand on this server (a macerator's, a
 * compressor's, an alloy smelter's), for a planner that should look a thing up rather than be told it. And the names
 * of things: every item a recipe or the ore dictionary knows of, to be found by what it is called.
 */
final class Machines {

    private Machines() {}

    /** One recipe of a machine. */
    private static final class Entry {

        String machine;
        ItemStack[] in, out;
        FluidStack[] fin, fout;
        int[] chances;
        int ticks, eut;
        /** What else a planner should know of it (a smeltery's heat, where a casting's metal comes from). */
        String note;

        Map<String, Object> json() {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("machine", machine);
            List<String> o = new ArrayList<>();
            for (int i = 0; i < out.length; i++) if (out[i] != null) {
                o.add(out[i].stackSize + " " + Recipes.name(out[i]) + (chances != null && i < chances.length && chances[i] < 10000 ? " (" + chances[i] / 100 + "% of the time)" : ""));
            }
            for (FluidStack f : fout) if (f != null && f.getFluid() != null) o.add(f.amount + " mB " + f.getFluid().getName());
            m.put("makes", o);
            List<String> t = new ArrayList<>();
            for (ItemStack st : in) if (st != null) t.add(st.stackSize == 0 ? Recipes.name(st) + " (not used up)" : st.stackSize + " " + Recipes.name(st));
            for (FluidStack f : fin) if (f != null && f.getFluid() != null) t.add(f.amount + " mB " + f.getFluid().getName());
            m.put("takes", t);
            m.put("ticks", ticks);
            m.put("eut", eut);
            if (note != null) m.put("note", note);
            return m;
        }
    }

    private static List<Entry> all;
    private static Map<Item, List<Entry>> byOut, byIn;
    private static String failed;

    private static Field field(Class<?> c, String name) throws NoSuchFieldException {
        Field f = c.getField(name);
        f.setAccessible(true);
        return f;
    }

    private static synchronized void index() {
        if (all != null) return;
        List<Entry> list = new ArrayList<>();
        Map<Item, List<Entry>> out = new HashMap<>(), in = new HashMap<>();
        try {
            Class<?> maps = Class.forName("gregtech.api.recipe.RecipeMap"), rc = Class.forName("gregtech.api.util.GTRecipe");
            Field fi = field(rc, "mInputs"), fo = field(rc, "mOutputs"), ffi = field(rc, "mFluidInputs"), ffo = field(rc, "mFluidOutputs"), fc = field(rc, "mOutputChances");
            Field fd = field(rc, "mDuration"), fe = field(rc, "mEUt"), fh = field(rc, "mHidden"), ff = field(rc, "mFakeRecipe"), fen = field(rc, "mEnabled");
            Map<?, ?> named = (Map<?, ?>) maps.getField("ALL_RECIPE_MAPS")
                .get(null);
            for (Map.Entry<?, ?> e : named.entrySet()) {
                String machine = String.valueOf(e.getKey())
                    .replaceFirst("^gt\\.recipe\\.", "");
                Collection<?> recipes = (Collection<?>) e.getValue()
                    .getClass()
                    .getMethod("getAllRecipes")
                    .invoke(e.getValue());
                for (Object r : recipes) {
                    if (fh.getBoolean(r) || ff.getBoolean(r) || !fen.getBoolean(r)) continue;
                    Entry n = new Entry();
                    n.machine = machine;
                    n.in = nonNull((ItemStack[]) fi.get(r));
                    n.out = nonNull((ItemStack[]) fo.get(r));
                    n.fin = (FluidStack[]) ffi.get(r);
                    n.fout = (FluidStack[]) ffo.get(r);
                    if (n.fin == null) n.fin = new FluidStack[0];
                    if (n.fout == null) n.fout = new FluidStack[0];
                    n.chances = (int[]) fc.get(r);
                    n.ticks = fd.getInt(r);
                    n.eut = fe.getInt(r);
                    list.add(n);
                    for (ItemStack st : n.out) if (st != null && st.getItem() != null) out.computeIfAbsent(st.getItem(), k -> new ArrayList<>())
                        .add(n);
                    for (ItemStack st : n.in) if (st != null && st.getItem() != null) in.computeIfAbsent(st.getItem(), k -> new ArrayList<>())
                        .add(n);
                }
            }
            AgentLog.info("machine recipes: " + list.size() + " read of " + named.size() + " kinds of machine");
        } catch (Throwable t) {
            failed = "GregTech's recipes could not be read here (" + t + ")";
            AgentLog.info(failed);
        }
        try {
            int n = list.size();
            tinkers(list);
            for (Entry e : list.subList(n, list.size())) {
                for (ItemStack st : e.out) if (st != null && st.getItem() != null) out.computeIfAbsent(st.getItem(), k -> new ArrayList<>())
                    .add(e);
                for (ItemStack st : e.in) if (st != null && st.getItem() != null) in.computeIfAbsent(st.getItem(), k -> new ArrayList<>())
                    .add(e);
            }
            AgentLog.info("smeltery recipes: " + (list.size() - n) + " read (melting, casting)");
        } catch (ClassNotFoundException none) {
            // No Tinkers' Construct here.
        } catch (Throwable t) {
            AgentLog.info("Tinkers' Construct's smeltery recipes could not be read here (" + t + ")");
        }
        byOut = out;
        byIn = in;
        all = list;
    }

    /**
     * Tinkers' Construct's smeltery, which keeps its recipes to itself: what melts to which metal and at what heat
     * ("smeltery"), and what a casting table or basin makes of a metal poured over a cast ("casting table", "casting
     * basin"), each with where its metal comes from (melted of what, or mixed of which metals).
     */
    private static void tinkers(List<Entry> list) throws Exception {
        Class<?> sm = Class.forName("tconstruct.library.crafting.Smeltery"), reg = Class.forName("tconstruct.library.TConstructRegistry");
        Class<?> wrap = Class.forName("mantle.utils.ItemMetaWrapper");
        Field wi = field(wrap, "item"), wm = field(wrap, "meta");
        Map<?, ?> melts = (Map<?, ?>) sm.getMethod("getSmeltingList")
            .invoke(null), heats = (Map<?, ?>) sm.getMethod("getTemperatureList")
                .invoke(null);
        // The hottest fuel: what melts above it cannot be melted here at all.
        String fuels = "";
        try {
            Field ff = sm.getDeclaredField("smelteryFuels");
            ff.setAccessible(true);
            StringBuilder b = new StringBuilder();
            for (Map.Entry<?, ?> e : ((Map<?, ?>) ff.get(sm.getField("instance")
                .get(null))).entrySet()) {
                Integer[] v = (Integer[]) e.getValue();
                b.append(b.length() == 0 ? "" : ", ")
                    .append(((net.minecraftforge.fluids.Fluid) e.getKey()).getName())
                    .append(' ')
                    .append(v[0])
                    .append("°");
            }
            fuels = b.toString();
        } catch (Throwable ignored) {}
        // A metal's plainest source: an ingot if one melts to it, else whatever gives the least.
        Map<String, String> source = new HashMap<>();
        Map<String, Integer> rank = new HashMap<>();
        for (Map.Entry<?, ?> e : melts.entrySet()) {
            Item item = (Item) wi.get(e.getKey());
            FluidStack f = (FluidStack) e.getValue();
            if (item == null || f == null || f.getFluid() == null) continue;
            ItemStack st = new ItemStack(item, 1, ((Number) wm.get(e.getKey())).intValue());
            Object heat = heats.get(e.getKey());
            Entry n = new Entry();
            n.machine = "smeltery";
            n.in = new ItemStack[] { st };
            n.out = new ItemStack[0];
            n.fin = new FluidStack[0];
            n.fout = new FluidStack[] { f };
            n.note = "melts at " + heat + "° in a Tinkers' smeltery" + (fuels.isEmpty() ? "" : " (its fuels: " + fuels + ")");
            list.add(n);
            String label = Spec.label(st);
            int r = (label.endsWith("Ingot") ? 0 : 1000000) + Math.abs(f.amount - 144);
            String name = f.getFluid()
                .getName();
            if (!rank.containsKey(name) || r < rank.get(name)) {
                rank.put(name, r);
                source.put(name, "1 " + Recipes.name(st) + " melts to " + f.amount + " mB at " + heat + "°");
            }
        }
        Map<String, String> mixed = new HashMap<>();
        for (Object a : (List<?>) sm.getMethod("getAlloyList")
            .invoke(null)) {
            FluidStack result = (FluidStack) a.getClass()
                .getField("result")
                .get(a);
            List<?> mixers = (List<?>) a.getClass()
                .getField("mixers")
                .get(a);
            if (result == null || result.getFluid() == null) continue;
            StringBuilder b = new StringBuilder();
            for (Object o : mixers) {
                FluidStack f = (FluidStack) o;
                if (f == null || f.getFluid() == null) continue;
                b.append(b.length() == 0 ? "" : " + ")
                    .append(f.amount)
                    .append(" mB ")
                    .append(f.getFluid()
                        .getName());
            }
            mixed.put(result.getFluid()
                .getName(), result.amount + " mB mixes itself in the smeltery of " + b);
        }
        for (String[] kind : new String[][] { { "getTableCasting", "casting table" }, { "getBasinCasting", "casting basin" } }) {
            Object casting = reg.getMethod(kind[0])
                .invoke(null);
            for (Object r : (List<?>) casting.getClass()
                .getMethod("getCastingRecipes")
                .invoke(casting)) {
                ItemStack made = (ItemStack) r.getClass()
                    .getField("output")
                    .get(r), cast = (ItemStack) r.getClass()
                        .getField("cast")
                        .get(r);
                FluidStack metal = (FluidStack) r.getClass()
                    .getField("castingMetal")
                    .get(r);
                if (made == null || made.getItem() == null || metal == null || metal.getFluid() == null) continue;
                Entry n = new Entry();
                n.machine = kind[1];
                if (cast != null && cast.getItem() != null) {
                    ItemStack c = cast.copy();
                    c.stackSize = r.getClass()
                        .getField("consumeCast")
                        .getBoolean(r) ? 1 : 0;
                    n.in = new ItemStack[] { c };
                } else n.in = new ItemStack[0];
                n.out = new ItemStack[] { made.copy() };
                n.fin = new FluidStack[] { metal };
                n.fout = new FluidStack[0];
                n.ticks = r.getClass()
                    .getField("coolTime")
                    .getInt(r);
                String name = metal.getFluid()
                    .getName(), from = source.get(name), mix = mixed.get(name);
                n.note = "the metal is poured from a smeltery's drain by a faucet onto the " + kind[1]
                    + (cast != null ? " with the cast lying on it" : " (empty)")
                    + (from != null ? "; " + from : "")
                    + (mix != null ? "; " + mix : "")
                    + (from == null && mix == null ? "; nothing is known to melt to it" : "");
                list.add(n);
            }
        }
    }

    private static ItemStack[] nonNull(ItemStack[] a) {
        return a == null ? new ItemStack[0] : a;
    }

    /** Why nothing is told of machines, if nothing can be. */
    static String failed() {
        index();
        return failed;
    }

    /**
     * The machines' recipes that make what the words say (or, with 'of', that take it), those of the least power
     * first; 'machine' names one kind of machine to keep to.
     */
    static List<Map<String, Object>> recipes(Spec what, boolean of, String machine, int limit) {
        index();
        List<Entry> hits = new ArrayList<>();
        Map<Item, List<Entry>> by = of ? byIn : byOut;
        String only = machine == null ? null : machine.toLowerCase(Locale.ROOT);
        Map<Item, Map<Integer, Boolean>> asked = new HashMap<>();
        java.util.Set<Entry> seen = java.util.Collections.newSetFromMap(new java.util.IdentityHashMap<>());
        for (List<Entry> es : by.values()) for (Entry e : es) {
            if (only != null && !e.machine.toLowerCase(Locale.ROOT)
                .contains(only)) continue;
            boolean hit = false;
            for (ItemStack st : of ? e.in : e.out) {
                if (st == null || st.getItem() == null) continue;
                // (A kind is asked about once: a name is slow to come by, and the same things recur in thousands of recipes.)
                Boolean is = asked.computeIfAbsent(st.getItem(), k -> new HashMap<>())
                    .get(st.getItemDamage());
                if (is == null) asked.get(st.getItem())
                    .put(st.getItemDamage(), is = what.matches(st));
                if (is) hit = true;
            }
            if (hit && seen.add(e)) hits.add(e);
        }
        hits.sort((a, b) -> a.eut != b.eut ? Integer.compare(a.eut, b.eut) : Integer.compare(a.ticks, b.ticks));
        List<Map<String, Object>> outs = new ArrayList<>();
        for (Entry e : hits) {
            if (outs.size() >= limit) break;
            outs.add(e.json());
        }
        if (hits.size() > limit) {
            Map<String, Object> more = new LinkedHashMap<>();
            more.put("more", hits.size() - limit);
            outs.add(more);
        }
        return outs;
    }

    // ------------------------------------------------------------------------------------------- names of things

    private static Map<String, String> names;

    private static void know(Map<String, String> m, ItemStack st) {
        if (st == null || st.getItem() == null) return;
        if (st.getItemDamage() == OreDictionary.WILDCARD_VALUE) st = new ItemStack(st.getItem(), 1, 0);
        String key = Spec.key(st);
        if (m.containsKey(key)) return;
        String label = Spec.label(st);
        if (!label.isEmpty()) m.put(key, label);
    }

    private static synchronized Map<String, String> names() {
        if (names != null) return names;
        index();
        Map<String, String> m = new TreeMap<>();
        for (Recipes.Entry e : Recipes.all()) {
            know(m, e.out);
            for (Object o : e.in) if (o != null) for (ItemStack st : Recipes.alternatives(o)) know(m, st);
        }
        for (String n : OreDictionary.getOreNames()) for (ItemStack st : OreDictionary.getOres(n)) know(m, st);
        for (Object o : FurnaceRecipes.smelting()
            .getSmeltingList()
            .entrySet()) {
            Map.Entry<?, ?> e = (Map.Entry<?, ?>) o;
            if (e.getKey() instanceof ItemStack) know(m, (ItemStack) e.getKey());
            if (e.getValue() instanceof ItemStack) know(m, (ItemStack) e.getValue());
        }
        for (Entry e : all) {
            for (ItemStack st : e.out) know(m, st);
            for (ItemStack st : e.in) know(m, st);
        }
        names = m;
        AgentLog.info("names: " + m.size() + " kinds of thing known by name");
        return m;
    }

    /** The kinds known here that the words stand for: what goes by an ore name, whatever can be eaten. */
    static List<Map<String, Object>> matching(Spec what, int limit) {
        List<Map<String, Object>> out = new ArrayList<>();
        for (Map.Entry<String, String> e : names().entrySet()) {
            if (out.size() >= limit) break;
            int at = e.getKey()
                .lastIndexOf('@');
            Item item = (Item) Item.itemRegistry.getObject(
                e.getKey()
                    .substring(0, at));
            if (item == null || !what.matches(
                new ItemStack(
                    item,
                    1,
                    Integer.parseInt(
                        e.getKey()
                            .substring(at + 1))))) continue;
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("kind", e.getKey());
            m.put("label", e.getValue());
            out.add(m);
        }
        return out;
    }

    /** The things whose name has all the words given (or whose id has them), the shortest names first. */
    static List<Map<String, Object>> named(String like, int limit) {
        String[] words = like.toLowerCase(Locale.ROOT)
            .trim()
            .split("\\s+");
        List<String[]> hits = new ArrayList<>();
        for (Map.Entry<String, String> e : names().entrySet()) {
            String label = e.getValue()
                .toLowerCase(Locale.ROOT), key = e.getKey()
                    .toLowerCase(Locale.ROOT);
            boolean all = true;
            for (String w : words) if (!label.contains(w) && !key.contains(w)) {
                all = false;
                break;
            }
            if (!all) continue;
            // (Whole words before parts of words: "hoe" is a hoe before it is in "nachoes".)
            boolean whole = true;
            for (String w : words) if (!(" " + label + " ").contains(" " + w + " ")) whole = false;
            hits.add(new String[] { e.getKey(), e.getValue(), whole ? "0" : "1" });
        }
        hits.sort((a, b) -> !a[2].equals(b[2]) ? a[2].compareTo(b[2]) : a[1].length() != b[1].length() ? Integer.compare(a[1].length(), b[1].length()) : a[0].compareTo(b[0]));
        List<Map<String, Object>> out = new ArrayList<>();
        for (String[] h : hits) {
            if (out.size() >= limit) break;
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("kind", h[0]);
            m.put("label", h[1]);
            out.add(m);
        }
        if (hits.size() > limit) {
            Map<String, Object> more = new LinkedHashMap<>();
            more.put("more", hits.size() - limit);
            out.add(more);
        }
        return out;
    }
}
