package com.philipxjm.agents;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Random;

import net.minecraft.item.Item;
import net.minecraft.item.ItemStack;
import net.minecraft.item.crafting.CraftingManager;
import net.minecraft.item.crafting.FurnaceRecipes;
import net.minecraft.item.crafting.ShapedRecipes;
import net.minecraft.item.crafting.ShapelessRecipes;
import net.minecraftforge.fluids.Fluid;
import net.minecraftforge.fluids.FluidStack;
import net.minecraftforge.oredict.OreDictionary;
import net.minecraftforge.oredict.ShapedOreRecipe;
import net.minecraftforge.oredict.ShapelessOreRecipe;

import gregtech.api.recipe.RecipeMap;
import gregtech.api.util.GTRecipe;

/**
 * Recipes looked up by kind against the same questions put to every recipe there is: made-up recipes in the numbers of a
 * big pack, and stand-ins for the game's classes (tests/stubs). It shows that nothing is left out or told in another
 * order, and what a question costs one way and the other; not how the pack's own items behave.
 */
public final class LookupTest {

    private static final Random R = new Random(5);
    private static final int ANY = OreDictionary.WILDCARD_VALUE;
    private static final List<Item> ITEMS = new ArrayList<>();
    private static final List<String> ORES = new ArrayList<>();
    private static final int[] SPREAD = { 1, 1, 4, 16, 16, 300 };

    /** Some items have thousands of kinds, as GregTech's have, and are in most recipes. */
    private static ItemStack thing(boolean any) {
        int i = R.nextInt(3) == 0 ? R.nextInt(6) : R.nextInt(ITEMS.size());
        return new ItemStack(ITEMS.get(i), 1 + R.nextInt(3), any && R.nextInt(8) == 0 ? ANY : i < 6 ? R.nextInt(8000) : R.nextInt(SPREAD[i % 6]));
    }

    private static Object cell() {
        return R.nextInt(3) > 0 ? thing(true) : OreDictionary.getOres(ORES.get(R.nextInt(ORES.size())));
    }

    private static void fill(int crafting, int machines) {
        for (int i = 0; i < 6000; i++) {
            Item it = i % 30 == 7 ? new net.minecraft.item.ItemFood() : new Item();
            if (i % 50 == 0) {
                it.stack = 1;
                it.container = true;
            }
            Item.itemRegistry.put((i % 9 == 0 ? "minecraft" : "mod" + i % 9) + ":thing" + i, it);
            ITEMS.add(it);
        }
        for (int i = 0; i < 4000; i++) {
            String name = (i % 4 == 0 ? "ingot" : i % 4 == 1 ? "plate" : i % 4 == 2 ? "craftingTool" : "dust") + "Stuff" + i;
            ORES.add(name);
            for (int k = i % 100 == 0 ? 400 : 1 + R.nextInt(5); k > 0; k--) OreDictionary.registerOre(name, thing(true));
        }
        List<net.minecraft.item.crafting.IRecipe> list = CraftingManager.getInstance()
            .getRecipeList();
        for (int i = 0; i < crafting; i++) {
            int n = 1 + R.nextInt(9);
            if (i % 4 == 0) {
                ItemStack[] in = new ItemStack[9];
                for (int k = 0; k < n; k++) in[k] = thing(true);
                list.add(new ShapedRecipes(3, 3, in, thing(false)));
            } else if (i % 4 == 1) {
                List<ItemStack> in = new ArrayList<>();
                for (int k = 0; k < n; k++) in.add(thing(true));
                list.add(new ShapelessRecipes(in, thing(false)));
            } else if (i % 4 == 2) {
                Object[] in = new Object[9];
                for (int k = 0; k < n; k++) in[k] = cell();
                list.add(new ShapedOreRecipe(3, 3, in, thing(false)));
            } else {
                ArrayList<Object> in = new ArrayList<>();
                for (int k = 0; k < n; k++) in.add(cell());
                list.add(new ShapelessOreRecipe(in, thing(false)));
            }
        }
        list.add(() -> thing(false));
        for (int i = 0; i < 8000; i++) FurnaceRecipes.smelting()
            .getSmeltingList()
            .put(thing(true), thing(false));
        for (int m = 0; m < 80; m++) {
            RecipeMap map = new RecipeMap();
            RecipeMap.ALL_RECIPE_MAPS.put("gt.recipe.machine" + m, map);
            for (int i = 0; i < machines / 80; i++) {
                GTRecipe r = new GTRecipe();
                r.mInputs = new ItemStack[] { thing(true), i % 3 == 0 ? null : thing(false) };
                r.mOutputs = new ItemStack[] { thing(false), i % 5 == 0 ? thing(false) : null };
                r.mFluidInputs = new FluidStack[] { new FluidStack(new Fluid("formic acid"), 100) };
                r.mDuration = R.nextInt(20) * 20;
                r.mEUt = 8 << R.nextInt(4);
                r.mHidden = i % 40 == 0;
                map.all.add(r);
            }
        }
    }

    private static List<String> questions(int n) {
        List<String> out = new ArrayList<>(Arrays.asList("ore:ingot*", "ore:nothingAtAll", "any:food", "any:fuel", "~thing 17 ", "minecraft:thing9@*", "minecraft:thing9|ore:plateStuff1|mod1:thing1@3"));
        while (out.size() < n) {
            ItemStack st = thing(false);
            String id = Item.itemRegistry.getNameForObject(st.getItem());
            out.add(R.nextInt(3) == 0 ? "ore:" + ORES.get(R.nextInt(ORES.size())) : R.nextInt(4) == 0 ? id : id + "@" + st.getItemDamage());
        }
        return out;
    }

    private static String told(String q) {
        Spec what = new Spec(q);
        StringBuilder b = new StringBuilder();
        for (boolean of : new boolean[] { false, true }) {
            b.append(Machines.recipes(what, of, null, 2000));
            b.append(Machines.recipes(what, of, "machine7", 40));
            for (Recipes.Entry e : of ? Recipes.taking(what) : Recipes.making(what)) b.append(e.no)
                .append(e.json());
        }
        for (ItemStack[] io : Recipes.smelting(what)) b.append(Recipes.name(io[0]))
            .append(Recipes.name(io[1]));
        ItemStack burnt = Recipes.burnt(what);
        b.append(burnt == null ? "-" : Recipes.name(burnt));
        b.append(Machines.matching(what, 2000));
        return b.toString();
    }

    private static List<String> all(List<String> questions, String how) {
        List<String> out = new ArrayList<>();
        long begun = System.nanoTime();
        for (String q : questions) out.add(told(q));
        System.out.printf("%s: %.2f ms a question (all sorts of it)%n", how, (System.nanoTime() - begun) / 1e6 / questions.size());
        return out;
    }

    /** What the scheduler asks: the first forty that make a thing it knows the id or an ore name of. */
    private static void plain(List<String> questions, String how) {
        long begun = System.nanoTime(), most = 0;
        for (String q : questions.subList(7, questions.size())) {
            long one = System.nanoTime();
            Spec what = new Spec(q);
            Machines.recipes(what, false, null, 40);
            List<Recipes.Entry> made = Recipes.making(what);
            for (Recipes.Entry e : made.subList(0, Math.min(40, made.size()))) e.json();
            Recipes.smelting(what);
            most = Math.max(most, System.nanoTime() - one);
        }
        System.out.printf("%s, what makes a thing, the first 40: %.2f ms, %.2f at most%n", how, (System.nanoTime() - begun) / 1e6 / (questions.size() - 7), most / 1e6);
    }

    private static void same(List<String> questions, List<String> a, List<String> b) {
        int empty = 0;
        for (int i = 0; i < a.size(); i++) {
            if (!a.get(i)
                .equals(b.get(i))) throw new AssertionError("not the same for " + questions.get(i) + ":\n" + a.get(i) + "\n" + b.get(i));
            if (a.get(i)
                .length() < 20) empty++;
        }
        System.out.println("the same: " + a.size() + " questions, " + empty + " with nothing to tell");
    }

    /** The server's thread: ticks till the index is there. */
    private static void read(String what) throws Exception {
        Lookup.begin();
        long most = 0, sum = 0;
        int ticks = 0;
        for (; Lookup.kinds(new Spec("ore:x")) == null; ticks++) {
            long begun = System.nanoTime();
            Agents.INSTANCE.tick();
            long took = System.nanoTime() - begun;
            most = Math.max(most, took);
            sum += took;
            Thread.sleep(1);
            if (ticks > 200000) throw new AssertionError("never read to the end");
        }
        System.out.printf("%s: %.0f ms of work, %.1f ms at most in one tick%n", what, sum / 1e6, most / 1e6);
    }

    public static void main(String[] args) throws Exception {
        fill(Integer.parseInt(args[0]), Integer.parseInt(args[1]));
        Agents.INSTANCE.there.add("somebody");
        List<String> questions = questions(Integer.parseInt(args[2]));
        read("reading");
        List<String> quick = all(questions, "looked up");
        all(questions.subList(7, questions.size()), "looked up, of those by id or ore name");
        plain(questions, "looked up");
        Lookup.turn();
        plain(questions, "one by one");
        if (Lookup.kinds(new Spec("ore:x")) != null) throw new AssertionError("a new ore name makes the index old");
        same(questions, quick, all(questions, "one by one"));
        // Something gets another ore name: old answers would be wrong ones.
        for (int i = 0; i < 300; i++) OreDictionary.registerOre(ORES.get(R.nextInt(ORES.size())), thing(true));
        OreDictionary.registerOre("nothingAtAll", new ItemStack(ITEMS.get(0), 1, ANY));
        Lookup.turn();
        List<String> slow = all(questions, "one by one, more names");
        // (Whoever read it before has gone home by now.)
        Thread.sleep(200);
        read("reading again");
        same(questions, all(questions, "looked up, more names"), slow);
        for (Map.Entry<ItemStack, ItemStack> e : new ArrayList<>(FurnaceRecipes.smelting()
            .getSmeltingList()
            .entrySet()).subList(0, 50)) for (int damage : new int[] { e.getValue()
                .getItemDamage(), ANY }) {
                    ItemStack st = new ItemStack(e.getValue()
                        .getItem(), 1, damage);
                    List<Recipes.Entry> want = new ArrayList<>();
                    for (Recipes.Entry r : Recipes.all()) if (OreDictionary.itemMatches(st, r.out, false)) want.add(r);
                    want.sort((a, b) -> Double.compare(a.cost(), b.cost()));
                    if (!want.equals(Recipes.making(st))) throw new AssertionError("made otherwise: " + Recipes.name(st));
                }
        System.out.println("ok");
        System.exit(0);
    }
}
