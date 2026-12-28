package com.philipxjm.agents;

import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.IdentityHashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;
import net.minecraft.item.crafting.CraftingManager;
import net.minecraft.item.crafting.FurnaceRecipes;
import net.minecraft.item.crafting.IRecipe;
import net.minecraft.item.crafting.ShapedRecipes;
import net.minecraft.item.crafting.ShapelessRecipes;
import net.minecraftforge.oredict.OreDictionary;
import net.minecraftforge.oredict.ShapedOreRecipe;
import net.minecraftforge.oredict.ShapelessOreRecipe;

import cpw.mods.fml.relauncher.ReflectionHelper;

/**
 * What the server's own recipe book says: the crafting recipes as grids of what each cell takes, read from the game's
 * list as it stands (so a pack's changes are in it and nothing is written down here), and a solver that says how a
 * thing is made from what is carried, through the things between, or what is missing.
 */
final class Recipes {

    static final int ANY = OreDictionary.WILDCARD_VALUE;
    /** How many recipes deep a thing is made through things between. */
    static final int DEPTH = 4;

    private Recipes() {}

    /** One recipe: what comes out, and what each cell of its grid takes (null, a stack, or a list of stacks). */
    static final class Entry {

        IRecipe recipe;
        ItemStack out;
        /** The grid's width and height; 0 for a recipe that takes its things in any places. */
        int w, h;
        Object[] in;
        /** Its place among all. */
        int no;

        int cells() {
            int n = 0;
            for (Object o : in) if (o != null) n++;
            return n;
        }

        /** Whether it can be laid out in a grid so many cells a side. */
        boolean fits(int grid) {
            if (w == 0) return cells() <= grid * grid;
            // (A recipe written three wide with its right and bottom empty lies as well in the corner of a small grid.)
            for (int i = 0; i < in.length; i++) if (in[i] != null && (i % w >= grid || i / w >= grid)) return false;
            return true;
        }

        /** The cells that are used up, for each thing made: what a recipe costs, to choose between two. */
        double cost() {
            int n = 0;
            for (Object o : in) if (o != null && !tool(first(o))) n++;
            return (n + 0.01D * cells()) / Math.max(1, out.stackSize);
        }

        Map<String, Object> json() {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("makes", Agent.stack(out));
            m.put("grid", w > 0 ? w + "x" + h : "any places");
            if (tool(out)) m.put("tool", true);
            List<Object> cells = new ArrayList<>();
            for (Object o : in) cells.add(o == null ? null : name(o));
            m.put("takes", cells);
            if (!fits(2)) m.put("table", true);
            return m;
        }
    }

    private static List<Entry> all;
    private static Map<Item, List<Entry>> byItem;
    private static Map<Object, String> oreNames;
    private static int unread;
    /** Each recipe under what it makes, and each of a recipe's cells (one list for all cells that take the same) under what it takes. */
    private static Lookup.File<Entry> made;
    private static Lookup.File<List<Entry>> taken;
    /** The furnace's recipes in the order the game has them, under what comes out and under what goes in; and how many there were. */
    private static Lookup.File<ItemStack[]> smelted, burnt;
    private static int smelts;
    private static Pieces listing;

    private static synchronized void index() {
        if (all == null) listing().go(0);
    }

    /** Listing them all, in pieces. What was begun is gone on with. */
    private static Pieces listing() {
        if (listing != null) return listing;
        List<Entry> list = new ArrayList<>();
        Map<Item, List<Entry>> by = new HashMap<>();
        Lookup.File<Entry> makes = new Lookup.File<>();
        return listing = Pieces.line(Pieces.each(() -> (List<?>) CraftingManager.getInstance()
            .getRecipeList(), o -> {
                Entry e = null;
                try {
                    e = read((IRecipe) o);
                } catch (RuntimeException x) {
                    // A recipe of a kind not known here.
                }
                if (e == null) {
                    unread++;
                    return;
                }
                e.no = list.size();
                list.add(e);
                by.computeIfAbsent(e.out.getItem(), k -> new ArrayList<>())
                    .add(e);
                makes.under(e.out, makes.add(e));
            }), Pieces.once(() -> {
                Map<Object, String> names = new IdentityHashMap<>();
                for (String n : OreDictionary.getOreNames()) names.put(OreDictionary.getOres(n), n);
                oreNames = names;
                byItem = by;
                made = makes;
                all = list;
                AgentLog.info("recipes: " + list.size() + " read, " + unread + " of kinds not known");
            }));
    }

    /** Listing them if that is not done yet, and filing them by what they take: anew each time, for an ore name may have come to stand for more. */
    static synchronized Pieces reading() {
        Lookup.File<List<Entry>> takes = new Lookup.File<>();
        Lookup.File<ItemStack[]> out = new Lookup.File<>(), in = new Lookup.File<>();
        Map<Object, List<Entry>> cells = new IdentityHashMap<>();
        Map<Lookup.Kind, List<Entry>> plain = new HashMap<>();
        return Pieces.line(listing(), Pieces.each(() -> all, e -> {
            for (Object o : e.in) {
                if (o == null) continue;
                // (Thousands of recipes take any plank: the planks are gone through once for all of them.)
                List<Entry> of = o instanceof ItemStack ? plain.get(Lookup.Kind.of((ItemStack) o)) : cells.get(o);
                if (of == null) {
                    of = new ArrayList<>(2);
                    if (o instanceof ItemStack) plain.put(Lookup.Kind.of((ItemStack) o), of);
                    else cells.put(o, of);
                    int no = takes.add(of);
                    for (ItemStack alt : alternatives(o)) {
                        takes.under(alt, no);
                        // (`takes` below holds what goes by any damage for the plain thing as well.)
                        if (alt != null && alt.getItem() != null && alt.getItemDamage() == ANY) takes.under(new ItemStack(alt.getItem(), 1, 0), no);
                    }
                }
                if (of.isEmpty() || of.get(of.size() - 1) != e) of.add(e);
            }
        }), Pieces.each(() -> ((Map<?, ?>) FurnaceRecipes.smelting()
            .getSmeltingList()).entrySet(), (Map.Entry<?, ?> e) -> {
                boolean both = e.getKey() instanceof ItemStack && e.getValue() instanceof ItemStack;
                ItemStack[] io = both ? new ItemStack[] { (ItemStack) e.getKey(), (ItemStack) e.getValue() } : null;
                int o = out.add(io), i = in.add(io);
                if (!both) return;
                out.under(io[1], o);
                in.under(io[0], i);
            }), Pieces.once(() -> {
                smelts = out.size();
                taken = takes;
                smelted = out;
                burnt = in;
            }));
    }

    /** Every kind of thing they make or take. */
    static List<Set<Lookup.Kind>> kinds() {
        return java.util.Arrays.asList(made.kinds(), taken.kinds(), smelted.kinds(), burnt.kinds());
    }

    /** Whether the furnace's recipes are still those that were read. */
    private static boolean sameSmelts() {
        return FurnaceRecipes.smelting()
            .getSmeltingList()
            .size() == smelts;
    }

    private static Entry read(IRecipe r) {
        ItemStack out = r.getRecipeOutput();
        if (out == null || out.getItem() == null) return null;
        Entry e = new Entry();
        e.recipe = r;
        e.out = out;
        if (r instanceof ShapedRecipes) {
            ShapedRecipes s = (ShapedRecipes) r;
            e.w = s.recipeWidth;
            e.h = s.recipeHeight;
            e.in = s.recipeItems.clone();
        } else if (r instanceof ShapelessRecipes) {
            e.in = ((ShapelessRecipes) r).recipeItems.toArray();
        } else if (r instanceof ShapedOreRecipe) {
            ShapedOreRecipe s = (ShapedOreRecipe) r;
            e.in = s.getInput()
                .clone();
            e.w = ReflectionHelper.<Integer, ShapedOreRecipe>getPrivateValue(ShapedOreRecipe.class, s, "width");
            e.h = ReflectionHelper.<Integer, ShapedOreRecipe>getPrivateValue(ShapedOreRecipe.class, s, "height");
        } else if (r instanceof ShapelessOreRecipe) {
            e.in = ((ShapelessOreRecipe) r).getInput()
                .toArray();
        } else return null;
        if (e.w > 0 && e.in.length != e.w * e.h) return null;
        if (e.cells() == 0) return null;
        for (Object o : e.in) {
            if (o == null) continue;
            if (o instanceof ItemStack) {
                if (((ItemStack) o).getItem() == null) return null;
            } else if (o instanceof List) {
                // (An ore name nothing is registered under: a recipe that cannot be made.)
                if (((List<?>) o).isEmpty()) return null;
            } else return null;
        }
        return e;
    }

    // ---------------------------------------------------------------------------------------------- reading them

    /** Every crafting recipe read. */
    static List<Entry> all() {
        index();
        return all;
    }

    /** The recipes that take what the words say in one of their cells. */
    static List<Entry> taking(Spec what) {
        index();
        List<Entry> out = new ArrayList<>();
        Set<Lookup.Kind> kinds = Lookup.kinds(what);
        List<Entry> some = all;
        if (kinds != null) {
            Set<Entry> found = new HashSet<>();
            for (List<Entry> of : taken.under(kinds)) found.addAll(of);
            some = new ArrayList<>(found);
            some.sort((a, b) -> Integer.compare(a.no, b.no));
        }
        for (Entry e : some) for (Object o : e.in) if (o != null && takes(o, what)) {
            out.add(e);
            break;
        }
        out.sort((a, b) -> Double.compare(a.cost(), b.cost()));
        return out;
    }

    /** The recipes that make what the words say, the cheapest first. */
    static List<Entry> making(Spec want) {
        index();
        List<Entry> out = new ArrayList<>();
        Set<Lookup.Kind> kinds = Lookup.kinds(want);
        for (Entry e : kinds == null ? all : made.under(kinds)) if (want.matches(e.out)) out.add(e);
        out.sort((a, b) -> Double.compare(a.cost(), b.cost()));
        return out;
    }

    /** The recipes that make a stack's kind (any kind of the item, for a stack that stands for all of them). */
    static List<Entry> making(ItemStack pattern) {
        index();
        List<Entry> of = pattern.getItemDamage() == ANY ? byItem.get(pattern.getItem()) : made.under(Collections.singleton(Lookup.Kind.of(pattern)));
        if (of == null) return Collections.emptyList();
        List<Entry> out = new ArrayList<>();
        for (Entry e : of) if (OreDictionary.itemMatches(pattern, e.out, false)) out.add(e);
        out.sort((a, b) -> Double.compare(a.cost(), b.cost()));
        return out;
    }

    /** What a furnace makes of a stack, or null. */
    static ItemStack smelted(ItemStack in) {
        return in == null ? null
            : FurnaceRecipes.smelting()
                .getSmeltingResult(in);
    }

    /** The furnace's recipes that make what the words say: each the stack that goes in and what comes out. */
    static List<ItemStack[]> smelting(Spec want) {
        List<ItemStack[]> out = new ArrayList<>();
        Set<Lookup.Kind> kinds = Lookup.kinds(want);
        if (kinds != null && sameSmelts()) {
            for (ItemStack[] io : smelted.under(kinds)) if (want.matches(io[1])) out.add(io.clone());
            return out;
        }
        for (Object o : FurnaceRecipes.smelting()
            .getSmeltingList()
            .entrySet()) {
            Map.Entry<?, ?> e = (Map.Entry<?, ?>) o;
            if (e.getKey() instanceof ItemStack && e.getValue() instanceof ItemStack && want.matches((ItemStack) e.getValue())) out.add(new ItemStack[] { (ItemStack) e.getKey(), (ItemStack) e.getValue() });
        }
        return out;
    }

    /** What a furnace makes of the first thing it takes that the words name; null if there is none. */
    static ItemStack burnt(Spec of) {
        Set<Lookup.Kind> kinds = Lookup.kinds(of);
        if (kinds != null && sameSmelts()) {
            for (ItemStack[] io : burnt.under(kinds)) if (of.matches(io[0])) return io[1];
            return null;
        }
        for (Object o : FurnaceRecipes.smelting()
            .getSmeltingList()
            .entrySet()) {
            Map.Entry<?, ?> e = (Map.Entry<?, ?>) o;
            if (e.getKey() instanceof ItemStack && of.matches((ItemStack) e.getKey()) && e.getValue() instanceof ItemStack) return (ItemStack) e.getValue();
        }
        return null;
    }

    @SuppressWarnings("unchecked")
    static List<ItemStack> alternatives(Object ing) {
        return ing instanceof ItemStack ? Collections.singletonList((ItemStack) ing) : (List<ItemStack>) ing;
    }

    static ItemStack first(Object ing) {
        return alternatives(ing).get(0);
    }

    /** Whether a cell of a recipe takes a stack. */
    static boolean takes(Object ing, ItemStack st) {
        if (st == null) return false;
        if (ing instanceof ItemStack) return OreDictionary.itemMatches((ItemStack) ing, st, false);
        for (ItemStack alt : alternatives(ing)) if (OreDictionary.itemMatches(alt, st, false)) return true;
        return false;
    }

    /** Whether a cell of a recipe takes something the words name. */
    static boolean takes(Object ing, Spec spec) {
        for (ItemStack alt : alternatives(ing)) {
            if (spec.matches(alt)) return true;
            if (alt.getItemDamage() == ANY && spec.matches(new ItemStack(alt.getItem(), 1, 0))) return true;
        }
        return false;
    }

    /**
     * A thing a recipe uses and gives back in its place (a hammer, a mortar): one to a slot, and left in the grid by
     * the craft.
     */
    static boolean tool(ItemStack st) {
        try {
            Item it = st.getItem();
            ItemStack one = st.getItemDamage() == ANY ? new ItemStack(it, 1, 0) : st;
            return it.getItemStackLimit(one) == 1 && it.hasContainerItem(one) && !it.doesContainerItemLeaveCraftingGrid(one);
        } catch (RuntimeException e) {
            return false;
        }
    }

    /** What a cell takes, in words: a thing's name, or the name things of the kind go by. */
    static String name(Object ing) {
        index();
        if (ing instanceof ItemStack) return name((ItemStack) ing);
        String ore = oreNames.get(ing);
        List<ItemStack> alts = alternatives(ing);
        if (ore != null) return "ore:" + ore + " (" + name(alts.get(0)) + (alts.size() > 1 ? " or " + (alts.size() - 1) + " more" : "") + ")";
        return name(alts.get(0)) + (alts.size() > 1 ? " or " + (alts.size() - 1) + " more" : "");
    }

    static String name(ItemStack st) {
        boolean any = st.getItemDamage() == ANY;
        ItemStack one = any ? new ItemStack(st.getItem(), 1, 0) : st;
        String id = String.valueOf(Item.itemRegistry.getNameForObject(st.getItem()));
        String label = Spec.label(one);
        return (label.isEmpty() ? id : label) + " [" + id + (any ? "" : "@" + st.getItemDamage()) + "]";
    }

    // ---------------------------------------------------------------------------------------------- the solver

    /** A recipe to be made a number of times over. */
    static final class Step {

        final Entry e;
        final int crafts;

        Step(Entry e, int crafts) {
            this.e = e;
            this.crafts = crafts;
        }
    }

    /** How a thing is made from what is carried: the steps in order, or what is missing for the nearest way. */
    static final class Plan {

        final List<Step> steps = new ArrayList<>();
        final Map<String, Integer> missing = new LinkedHashMap<>();
        /** Of what is missing, that which only a tool is wanting to make, in words. */
        final List<String> tools = new ArrayList<>();
        boolean ok;
        /** Recipes there are for it at all, and those that fit the grid. */
        int known, fitting;
    }

    /**
     * Plan the making of n of what the words say from a list of stacks (not changed), in a grid so many cells a side;
     * 'using' (or null) names something the recipe must take, to choose between two ways.
     */
    static Plan plan(List<ItemStack> have, Spec want, int n, Spec using, int grid) {
        Plan plan = new Plan();
        List<Entry> ways = new ArrayList<>();
        for (Entry e : making(want)) {
            plan.known++;
            if (!e.fits(grid)) continue;
            if (using != null) {
                boolean with = false;
                for (Object o : e.in) if (o != null && takes(o, using)) with = true;
                if (!with) continue;
            }
            plan.fitting++;
            ways.add(e);
        }
        // (What is wanted is not what it is made of: more small piles are not had by pressing those carried into
        // a pile and breaking it up again.)
        List<ItemStack> stock = new ArrayList<>();
        for (ItemStack st : have) if (st != null && !want.matches(st)) stock.add(st);
        have = stock;
        Solver s = new Solver(grid, copy(have));
        int least = Integer.MAX_VALUE, nearest = -1;
        Entry told = null;
        // First what can be made of what is carried as it is; then through things made on the way.
        for (int depth = 0; depth <= DEPTH; depth += DEPTH) for (Entry e : ways) {
            s.sim = copy(have);
            s.steps.clear();
            Map<String, Integer> miss = new LinkedHashMap<>();
            Set<String> path = new HashSet<>();
            path.add(kind(e.out));
            if (s.attempt(e, (n + e.out.stackSize - 1) / e.out.stackSize, depth, path, miss)) {
                plan.steps.addAll(s.steps);
                plan.ok = true;
                return plan;
            }
            // What is missing is told of the way nearest to hand: the one most of whose makings are carried (gravel
            // short for flint, not the arrows another recipe would break up for it), then the one short of least.
            int cells = 0, held = 0;
            for (Object o : e.in) if (o != null) {
                cells++;
                for (ItemStack st : have) if (takes(o, st)) {
                    held++;
                    break;
                }
            }
            int near = cells == 0 ? 0 : held * 100 / cells, total = 0;
            for (int v : miss.values()) total += v;
            if (near > nearest || near == nearest && total < least) {
                nearest = near;
                least = total;
                plan.missing.clear();
                plan.missing.putAll(miss);
                told = e;
            }
        }
        if (told != null) for (Object o : told.in) if (o != null && plan.missing.containsKey(name(o))) {
            String t = wanting(o, have, grid);
            if (t != null && !plan.tools.contains(t)) plan.tools.add(t);
        }
        // No one recipe makes them all: each in turn as far as it goes (planks of two sorts of log, each by its own).
        if (ways.size() > 1 && n > 1) {
            s.sim = copy(have);
            s.steps.clear();
            int left = n;
            Map<String, Integer> scratch = new HashMap<>();
            for (int depth = 0; depth <= DEPTH && left > 0; depth += DEPTH) for (Entry e : ways) {
                if (left <= 0 || s.budget < 0) break;
                if (tool(e.out)) continue;
                Set<String> path = new HashSet<>();
                path.add(kind(e.out));
                int lo = 0, hi = (left + e.out.stackSize - 1) / e.out.stackSize;
                while (lo < hi && s.budget >= 0) {
                    int mid = (lo + hi + 1) / 2, mark = s.steps.size();
                    List<ItemStack> save = copy(s.sim);
                    if (s.attempt(e, mid, depth, path, scratch)) {
                        lo = mid;
                        s.sim = save;
                        while (s.steps.size() > mark) s.steps.remove(s.steps.size() - 1);
                    } else hi = mid - 1;
                }
                if (lo > 0 && s.attempt(e, lo, depth, path, scratch)) left -= lo * e.out.stackSize;
            }
            if (left <= 0) {
                plan.steps.addAll(s.steps);
                plan.missing.clear();
                plan.tools.clear();
                plan.ok = true;
            }
        }
        return plan;
    }

    /**
     * Where only a tool is wanting to make a missing thing of what is carried (pulp of the logs, but for a mortar that
     * wore out): that, in words; or null.
     */
    private static String wanting(Object missing, List<ItemStack> have, int grid) {
        int tried = 0;
        for (ItemStack alt : alternatives(missing)) {
            if (++tried > 12) break;
            for (Entry e : making(alt)) {
                if (!e.fits(grid)) continue;
                Object tool = null, of = null;
                boolean all = true;
                for (Object ing : e.in) {
                    if (ing == null) continue;
                    boolean held = false;
                    for (ItemStack st : have) if (takes(ing, st)) held = true;
                    if (held) of = ing;
                    else if (tool == null && toolCell(ing)) tool = ing;
                    else all = false;
                }
                if (all && tool != null && of != null) return "what is carried would make " + name(alt) + ", but for a tool: " + name(tool);
            }
        }
        return null;
    }

    /** Whether a cell of a recipe asks for a tool. */
    private static boolean toolCell(Object ing) {
        String ore = ing instanceof ItemStack ? null : oreNames.get(ing);
        return ore != null && ore.startsWith("craftingTool") || !alternatives(ing).isEmpty() && tool(first(ing));
    }

    /**
     * A kind of thing on the way to another: the item and its number (the hundreds of things that are one item with
     * many numbers, a rod and the bolt cut from it, are kinds apart).
     */
    static String kind(ItemStack st) {
        return Item.getIdFromItem(st.getItem()) + "@" + st.getItemDamage();
    }

    static List<ItemStack> copy(List<ItemStack> from) {
        List<ItemStack> out = new ArrayList<>(from.size());
        for (ItemStack st : from) if (st != null) out.add(st.copy());
        return out;
    }

    static List<ItemStack> carried(EntityPlayerMP p) {
        List<ItemStack> out = new ArrayList<>();
        for (ItemStack st : p.inventory.mainInventory) if (st != null && st.getItem() != null) out.add(st);
        return out;
    }

    private static final class Solver {

        final int grid;
        int budget = 6000;
        List<ItemStack> sim;
        final List<Step> steps = new ArrayList<>();

        /** The stock at the start, and what was found of whether a thing can be come by at all (counts aside). */
        final List<ItemStack> first;
        final Map<String, Boolean> can = new HashMap<>();

        Solver(int grid, List<ItemStack> first) {
            this.grid = grid;
            this.first = first;
        }

        /**
         * Whether what a cell asks is carried, or could be made through so many recipes from things carried, whatever
         * the numbers: what cannot is not gone into again.
         */
        boolean can(Object ing, int depth) {
            for (ItemStack st : first) if (takes(ing, st)) return true;
            if (depth <= 0) return false;
            int tried = 0;
            for (ItemStack alt : alternatives(ing)) {
                if (++tried > 12) break;
                if (canMake(alt, depth)) return true;
            }
            return false;
        }

        boolean canMake(ItemStack alt, int depth) {
            String key = Item.getIdFromItem(alt.getItem()) + "@" + alt.getItemDamage() + "/" + depth;
            Boolean known = can.get(key);
            if (known != null) return known;
            // (Asked again on the way round a ring of recipes: not this way.)
            can.put(key, false);
            for (Entry e : making(alt)) {
                if (!e.fits(grid)) continue;
                boolean all = true;
                for (Object ing : e.in) if (ing != null && !can(ing, depth - 1)) {
                    all = false;
                    break;
                }
                if (all) {
                    can.put(key, true);
                    return true;
                }
            }
            return false;
        }

        boolean canAll(Entry e, int depth) {
            for (Object ing : e.in) if (ing != null && !can(ing, depth)) return false;
            return true;
        }

        /**
         * Take up to n of what a cell asks from the stock: the number got. A tool serves any number and is not
         * taken; what leaves something behind (a bucket of water its bucket) leaves it in the stock.
         */
        int take(Object ing, int n) {
            int got = 0;
            List<ItemStack> back = null;
            for (int i = 0; i < sim.size() && got < n; i++) {
                ItemStack st = sim.get(i);
                if (st.stackSize <= 0 || !takes(ing, st)) continue;
                if (tool(st)) return n;
                int k = Math.min(st.stackSize, n - got);
                Item it = st.getItem();
                if (it.hasContainerItem(st)) {
                    ItemStack c = null;
                    try {
                        c = it.getContainerItem(st);
                    } catch (RuntimeException e) {
                        // Nothing left behind, then.
                    }
                    if (c != null && c.getItem() != null) {
                        c = c.copy();
                        c.stackSize = k;
                        if (back == null) back = new ArrayList<>();
                        back.add(c);
                    }
                }
                st.stackSize -= k;
                got += k;
            }
            if (back != null) sim.addAll(back);
            return got;
        }

        /** Note what is wanting: of a thing so many, of a tool one, however often it is used. */
        private void lacking(Map<String, Integer> miss, Object ing, int n) {
            if (toolCell(ing)) miss.put(name(ing), 1);
            else miss.merge(name(ing), n, Integer::sum);
        }

        void add(ItemStack out, int times) {
            ItemStack st = out.copy();
            st.stackSize = out.stackSize * times;
            if (st.getItemDamage() == ANY) st.setItemDamage(0);
            sim.add(st);
        }

        /** Try a recipe so many times over on the stock: done (the stock changed, the steps written) or not (nothing changed). */
        boolean attempt(Entry e, int crafts, int depth, Set<String> path, Map<String, Integer> miss) {
            if (--budget < 0) return false;
            List<ItemStack> save = copy(sim);
            int mark = steps.size();
            boolean failed = false;
            List<Object> shortOf = null;
            List<Integer> shortBy = null;
            // What can be only one thing before what can be any of several.
            for (int pass = 0; pass < 2; pass++) for (Object ing : e.in) {
                if (ing == null || (ing instanceof ItemStack && ((ItemStack) ing).getItemDamage() != ANY) != (pass == 0)) continue;
                int need = crafts - take(ing, crafts);
                if (need > 0 && depth > 0 && can(ing, depth) && make(ing, need, depth - 1, path)) need -= take(ing, need);
                if (need > 0) {
                    // (Short, with some to start on: what the making itself leaves behind may serve the rest.)
                    if (need < crafts) {
                        if (shortOf == null) {
                            shortOf = new ArrayList<>();
                            shortBy = new ArrayList<>();
                        }
                        shortOf.add(ing);
                        shortBy.add(need);
                    } else {
                        lacking(miss, ing, need);
                        failed = true;
                    }
                }
            }
            // One bucket and eleven of water make eleven of concrete, made one by one: each making leaves the
            // bucket the water came in for the next.
            if (shortOf != null) for (int i = 0; i < shortOf.size(); i++) {
                int need = shortBy.get(i) - take(shortOf.get(i), shortBy.get(i));
                if (need > 0) {
                    lacking(miss, shortOf.get(i), need);
                    failed = true;
                }
            }
            if (failed) {
                sim = save;
                while (steps.size() > mark) steps.remove(steps.size() - 1);
                return false;
            }
            add(e.out, crafts);
            steps.add(new Step(e, crafts));
            return true;
        }

        /** Make k of what a cell asks, by any recipe for any of the things it takes. */
        boolean make(Object ing, int k, int depth, Set<String> path) {
            List<ItemStack> alts = alternatives(ing);
            Map<String, Integer> scratch = new HashMap<>();
            for (int d = 0; d <= depth; d += Math.max(1, depth)) {
                int tried = 0;
                for (ItemStack alt : alts) {
                    if (path.contains(kind(alt))) continue;
                    // (Through things between, only the first few of a long list of kinds are tried.)
                    if (d > 0 && ++tried > 8) break;
                    for (Entry e : making(alt)) {
                        if (!e.fits(grid) || !canAll(e, d)) continue;
                        // A tool is made once; what is used up, as many times as it takes.
                        int crafts = tool(e.out) ? 1 : (k + e.out.stackSize - 1) / e.out.stackSize;
                        path.add(kind(alt));
                        boolean ok = attempt(e, crafts, d, path, scratch);
                        path.remove(kind(alt));
                        if (ok) return true;
                        if (budget < 0) return false;
                    }
                }
                if (depth == 0) break;
            }
            return false;
        }
    }
}
