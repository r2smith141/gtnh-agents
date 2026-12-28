package com.philipxjm.agents;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Container;
import net.minecraft.inventory.InventoryCrafting;
import net.minecraft.inventory.Slot;
import net.minecraft.inventory.SlotCrafting;
import net.minecraft.item.ItemStack;
import net.minecraft.world.World;

/**
 * Make a thing by the crafting grid, from what is carried: the way worked out from the server's recipes (through the
 * things between: planks for the sticks for the pickaxe), each recipe laid out by a player's clicks in the agent's own
 * grid or at a crafting table (one near, one carried and put down, or one made first), and what the grid then offers
 * taken only if it is the thing meant.
 */
final class Craft extends Skill {

    private static Spec tableSpec;

    private final Spec want, using;
    private final int n;
    private int[] table;
    private boolean placed;
    private final Map<String, Integer> did = new LinkedHashMap<>();
    /** Tools that wore out in the making. */
    private final Map<String, Integer> broke = new LinkedHashMap<>();

    Craft(Spec want, int n, Spec using) {
        super("craft");
        this.want = want;
        this.n = n;
        this.using = using;
    }

    static Spec table() {
        if (tableSpec == null) tableSpec = new Spec("minecraft:crafting_table");
        return tableSpec;
    }

    @Override
    Map<String, Object> run() {
        Map<String, Integer> before = Inv.totals(p());
        int had = Inv.count(p(), want), seen = had;
        try {
            String why = null;
            // (Round after round while each gets somewhere: a tool that wears out is made anew, as often as it does.)
            for (int round = 0, stuck = 0; round < 64 && stuck < 3; round++) {
                int now = Inv.count(p(), want);
                stuck = round > 0 && now == seen ? stuck + 1 : 0;
                seen = now;
                int left = n - (Inv.count(p(), want) - had);
                if (left <= 0) break;
                say("working out how to make " + want);
                Recipes.Plan plan;
                try {
                    plan = plan(want, left, using);
                } catch (Failed f) {
                    // (What went wrong at the bench is the news, not what the count comes to after it.)
                    // (A tool that wore out in the middle of a step is what that step ran out of.)
                    if (!broke.isEmpty()) throw new Failed(f.answer.get("error") + " (worn out in the making: " + String.join(", ", broke.keySet()) + (why == null ? "" : "; " + why) + ")");
                    if (why == null) throw f;
                    throw new Failed(f.answer.get("error") + " (after a step went wrong: " + why + ")");
                }
                why = null;
                for (Recipes.Step s : plan.steps) {
                    why = make(s);
                    if (why != null) break;
                }
                // (A step that went wrong: worked out again from what is carried now.)
            }
            int made = Inv.count(p(), want) - had;
            if (made < n) throw new Failed("made " + made + " of " + n + " " + want + (why == null ? "" : ": " + why));
            Map<String, Object> m = Agent.yes();
            m.put("made", made);
            m.put("steps", did);
            if (!broke.isEmpty()) m.put("wornOut", broke);
            m.put("gained", Inv.gained(before, Inv.totals(p())));
            return m;
        } finally {
            tidy();
        }
    }

    /** The plan for a thing: in the agent's own grid if that will do, else with a table (found, put down, or made). */
    private Recipes.Plan plan(Spec what, int count, Spec with) {
        List<ItemStack> have = Recipes.carried(p());
        boolean near = table != null || tableNear() || Inv.slot(p(), table()) >= 0;
        Recipes.Plan plan = Recipes.plan(have, what, count, with, near ? 3 : 2);
        if (!plan.ok && !near) {
            Recipes.Plan big = Recipes.plan(have, what, count, with, 3);
            if (big.ok || big.fitting > plan.fitting) plan = big;
        }
        if (plan.known == 0) throw new Failed("no crafting recipe makes " + what + " (see 'recipes' for what does: it may be smelted, or made in a machine)");
        if (plan.fitting == 0) throw new Failed("no recipe for " + what + (with == null ? "" : " takes " + with));
        if (!plan.ok) throw new Failed(missing("cannot make " + count + " " + what + " from what is carried", plan));
        return plan;
    }

    private static String missing(String head, Recipes.Plan plan) {
        StringBuilder sb = new StringBuilder(head).append(": missing ");
        int i = 0;
        for (Map.Entry<String, Integer> e : plan.missing.entrySet()) sb.append(i++ == 0 ? "" : ", ")
            .append(e.getValue())
            .append(" ")
            .append(e.getKey());
        for (String s : plan.tools) sb.append("; ").append(s);
        return sb.toString();
    }

    // ---------------------------------------------------------------------------------------------- the table

    private boolean tableNear() {
        EntityPlayerMP p = p();
        int y = Terrain.floor(p.posY);
        Scan.Found f = Scan.find(p, table(), 12, y - 4, y + 5, 1, false);
        if (f.hits.isEmpty()) return false;
        Scan.Hit h = f.hits.get(0);
        table = new int[] { h.x, h.y, h.z };
        return true;
    }

    /** A crafting table to work at: the one known, one near, one carried and put down, or one made and put down. */
    private void atTable() {
        World w = w();
        if (table != null && !table().matches(w, table[0], table[1], table[2], w.getBlock(table[0], table[1], table[2]), w.getBlockMetadata(table[0], table[1], table[2]))) table = null;
        if (table == null && !tableNear()) {
            if (Inv.slot(p(), table()) < 0) {
                say("making a crafting table");
                Recipes.Plan plan = Recipes.plan(Recipes.carried(p()), table(), 1, null, 2);
                if (!plan.ok) throw new Failed(missing("this takes a crafting table: none is near, none is carried, and one cannot be made", plan));
                for (Recipes.Step s : plan.steps) {
                    String why = make(s);
                    if (why != null) throw new Failed("this takes a crafting table, and making one failed: " + why);
                }
            }
            try {
                putTable();
            } catch (Failed e) {
                // (No room for one here: one seen standing farther off is gone to.)
                Scan.Found far = Scan.find(p(), table(), 64, 0, 255, 1, false);
                if (far.hits.isEmpty()) throw e;
                Scan.Hit h = far.hits.get(0);
                say("going to the crafting table at " + h.x + " " + h.y + " " + h.z);
                Map<String, Object> r = travel(Pathfinder.reach(p(), h.x, h.y, h.z), h.x + 0.5D, (double) h.y, h.z + 0.5D, "the crafting table at " + h.x + " " + h.y + " " + h.z, 2400);
                if (!ok(r)) throw new Failed(e.answer.get("error") + "; nor could the one at " + h.x + " " + h.y + " " + h.z + " be come to: " + r.get("error"));
                table = new int[] { h.x, h.y, h.z };
            }
        }
        if (ownWindow() || !(win() instanceof net.minecraft.inventory.ContainerWorkbench)) open(table[0], table[1], table[2]);
    }

    private void putTable() {
        say("putting the crafting table down");
        World w = w();
        int[] c = cell();
        String why = "no free cell on firm ground within 4 blocks of " + c[0] + " " + c[1] + " " + c[2] + " (go to open, level ground first)";
        int[] rises = { 0, -1, 1, -2, 2 };
        for (int r = 1; r <= 4; r++) for (int dy : rises) for (int dx = -r; dx <= r; dx++) for (int dz = -r; dz <= r; dz++) {
            if (Math.max(Math.abs(dx), Math.abs(dz)) != r) continue;
            int x = c[0] + dx, y = c[1] + dy, z = c[2] + dz;
            if (!gives(w, x, y, z) || w.getBlock(x, y, z)
                .getMaterial()
                .isLiquid() || !w.getBlock(x, y - 1, z)
                    .isNormalCube(w, x, y - 1, z)) continue;
            try {
                place(x, y, z, table(), -1);
                table = new int[] { x, y, z };
                placed = true;
                Built.own(w, x, y, z);
                return;
            } catch (Failed e) {
                why = String.valueOf(e.answer.get("error"));
            }
        }
        throw new Failed("the crafting table could not be put down: " + why);
    }

    // ---------------------------------------------------------------------------------------------- one recipe

    private int out;
    private final List<Integer> grid = new ArrayList<>();
    private int wide;

    /** Where the open window crafts: its result slot and its grid's slots. */
    private void readGrid() {
        Container c = win();
        out = -1;
        grid.clear();
        for (int i = 0; i < c.inventorySlots.size(); i++) {
            Slot s = (Slot) c.inventorySlots.get(i);
            if (s instanceof SlotCrafting) out = i;
            else if (s.inventory instanceof InventoryCrafting) grid.add(i);
        }
        wide = (int) Math.round(Math.sqrt(grid.size()));
        if (out < 0 || wide * wide != grid.size()) throw new Failed("the open window has no crafting grid");
    }

    private void clearGrid() {
        for (int g : grid) if (in(g) != null) click(g, 0, 1);
    }

    private static boolean same(ItemStack a, ItemStack b) {
        return a.isItemEqual(b) && ItemStack.areItemStackTagsEqual(a, b);
    }

    private static boolean kind(ItemStack made, ItemStack meant) {
        return made != null && made.getItem() == meant.getItem() && (meant.getItemDamage() == Recipes.ANY || made.getItemDamage() == meant.getItemDamage() || made.isItemStackDamageable());
    }

    private int carried(ItemStack kind) {
        int n = 0;
        for (ItemStack st : p().inventory.mainInventory) if (kind(st, kind)) n += st.stackSize;
        return n;
    }

    /** One recipe, so many times over; null when done, or why not. */
    private String make(Recipes.Step step) {
        Recipes.Entry e = step.e;
        String label = Spec.label(e.out);
        if (!e.fits(2)) atTable();
        readGrid();
        if (!e.fits(wide)) {
            atTable();
            readGrid();
        }
        say("making " + step.crafts * e.out.stackSize + " " + label);
        clearGrid();
        // The cells of the grid the recipe fills, and what each takes.
        List<Integer> cells = new ArrayList<>();
        List<Object> takes = new ArrayList<>();
        if (e.w > 0) {
            for (int cy = 0; cy < e.h; cy++) for (int cx = 0; cx < e.w; cx++) if (e.in[cx + cy * e.w] != null) {
                cells.add(grid.get(cx + cy * wide));
                takes.add(e.in[cx + cy * e.w]);
            }
        } else for (Object o : e.in) if (o != null) {
            cells.add(grid.get(cells.size()));
            takes.add(o);
        }
        int left = step.crafts;
        while (left > 0) {
            int[] own = owns();
            // From which of the agent's slots each cell is filled, for the most rounds at once that there is stuff for.
            int[] from = null;
            int b = Math.min(left, 64);
            for (; b > 0 && from == null; b--) from = assign(takes, own, b);
            b++;
            if (from == null) return "ran out of what " + label + " takes";
            // The tools laid in, each with how many of its kind were carried before.
            Map<ItemStack, Integer> tools = new java.util.IdentityHashMap<>();
            for (int i = 0; i < cells.size(); i++) {
                Object ing = takes.get(i);
                ItemStack first = in(own[from[i]]);
                if (first == null) {
                    clearGrid();
                    return "ran out of what " + label + " takes";
                }
                if (Recipes.tool(first)) {
                    tools.put(first.copy(), carried(first));
                    move(own[from[i]], cells.get(i), 1);
                    continue;
                }
                ItemStack proto = first.copy();
                int need = b;
                for (int s = from[i]; s < 36 && need > 0; s++) {
                    ItemStack st = own[s] < 0 ? null : in(own[s]);
                    if (st == null || !same(st, proto) || !Recipes.takes(ing, st)) continue;
                    need -= move(own[s], cells.get(i), need);
                }
                if (need > 0) {
                    clearGrid();
                    return "could not lay out " + label;
                }
            }
            pause();
            ItemStack offered = in(out);
            if (!kind(offered, e.out)) {
                String got = offered == null ? "nothing" : Spec.label(offered);
                clearGrid();
                return "the grid laid out for " + label + " gives " + got;
            }
            int had = carried(e.out), each = offered.stackSize;
            click(out, 0, 1);
            pause();
            int made = (carried(e.out) - had) / Math.max(1, each);
            clearGrid();
            // (A tool is given back by the grid while it lasts: fewer of it than went in, and it wore out.)
            for (Map.Entry<ItemStack, Integer> t : tools.entrySet()) if (carried(t.getKey()) < t.getValue()) broke.merge(Spec.label(t.getKey()), 1, Integer::sum);
            if (made <= 0) return "no room to take " + label;
            did.merge(label, made * each, Integer::sum);
            left -= made;
            if (made < b && left > 0) {
                // (Fewer than laid out for: a tool wore out, or the room ran out. Once more with what there is.)
                if (Inv.freeSlots(p()) == 0) return "no room to take " + label;
            }
        }
        return null;
    }

    /**
     * For each cell, the first of the agent's slots holding what it takes, with enough of that same thing carried for
     * b rounds beside what the cells before it were promised; null if there is not enough for b.
     */
    private int[] assign(List<Object> takes, int[] own, int b) {
        ItemStack[] inv = p().inventory.mainInventory;
        int[] promised = new int[36], from = new int[takes.size()];
        for (int i = 0; i < takes.size(); i++) {
            Object ing = takes.get(i);
            from[i] = -1;
            for (int s = 0; s < 36 && from[i] < 0; s++) {
                ItemStack st = inv[s];
                if (st == null || own[s] < 0 || !Recipes.takes(ing, st)) continue;
                if (Recipes.tool(st)) {
                    if (promised[s] == 0) {
                        promised[s] = 1;
                        from[i] = s;
                    }
                    continue;
                }
                if (b > st.getMaxStackSize()) continue;
                // All of this same thing carried, less what is promised of it.
                int total = 0;
                for (int t = s; t < 36; t++) if (inv[t] != null && own[t] >= 0 && same(inv[t], st)) total += inv[t].stackSize - promised[t];
                if (total < b) continue;
                // (From the first stack of it with any left unpromised: one wholly promised to the cells before is
                // empty by the time this cell is filled.)
                int need = b, first = -1;
                for (int t = s; t < 36 && need > 0; t++) if (inv[t] != null && own[t] >= 0 && same(inv[t], st)) {
                    int k = Math.min(need, inv[t].stackSize - promised[t]);
                    if (k > 0 && first < 0) first = t;
                    promised[t] += k;
                    need -= k;
                }
                from[i] = first;
            }
            if (from[i] < 0) return null;
        }
        return from;
    }

    /** At the end, however it ended: nothing left in a grid, the window shut, a table that was put down taken up again. */
    private void tidy() {
        try {
            if (out >= 0) for (int g : grid) if (g < win().inventorySlots.size() && in(g) != null && ((Slot) win().inventorySlots.get(g)).inventory instanceof InventoryCrafting) Packets.click(a.handler, g, 0, 1, a.nextAction());
            if (!ownWindow()) Packets.closeWindow(a.handler);
        } catch (RuntimeException e) {
            // Tidying is a courtesy.
        }
        if (placed && table != null) {
            try {
                say("taking the crafting table up again");
                Map<String, Object> r = approach(table[0], table[1], table[2], 400);
                if (ok(r)) r = dig(table[0], table[1], table[2], false, 0);
                if (ok(r)) collect(table[0] + 0.5D, table[1] + 0.5D, table[2] + 0.5D, 3D, table(), 200);
            } catch (Failed | Stopped e) {
                // It stays where it stands.
            }
        }
    }
}
