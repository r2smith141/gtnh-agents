package com.philipxjm.agents;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.ItemStack;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.tileentity.TileEntityFurnace;

/**
 * Smelt what is carried in the furnaces standing near: shared out between those free for it, each given the fuel its
 * share takes, and what any of them has done taken out on the way. Staying ('stay') it waits by them and brings the
 * lot out; otherwise the furnaces are left burning, and a later order (with nothing to smelt) fetches what they made.
 */
final class Smelt extends Skill {

    private static Spec furnaceSpec;

    private final Spec what;
    /** What to burn; not said: coal, or with none carried, logs (never those that are to be smelted). */
    private Spec fuel;
    private final int n, radius, ticks;
    private final boolean stay;

    /** A place to go to first: the furnaces are those about it. */
    double[] near;

    Smelt(Spec what, int n, Spec fuel, int radius, boolean stay, int ticks) {
        super("smelt");
        this.what = what;
        this.n = n;
        this.fuel = fuel;
        this.radius = radius;
        this.stay = stay;
        this.ticks = ticks;
    }

    private TileEntityFurnace tile(int[] f) {
        TileEntity te = w().getTileEntity(f[0], f[1], f[2]);
        return te instanceof TileEntityFurnace ? (TileEntityFurnace) te : null;
    }

    private List<int[]> furnaces() {
        if (furnaceSpec == null) furnaceSpec = new Spec("minecraft:furnace|minecraft:lit_furnace");
        EntityPlayerMP p = p();
        int y = Terrain.floor(p.posY);
        List<int[]> out = new ArrayList<>();
        for (Scan.Hit h : Scan.find(p, furnaceSpec, radius, y - 8, y + 8, 64, false).hits) {
            int[] f = { h.x, h.y, h.z };
            if (tile(f) != null) out.add(f);
        }
        return out;
    }

    /** The furnaces in the order of a round that starts where the agent stands: each time the nearest left. */
    private List<int[]> round(List<int[]> of) {
        List<int[]> left = new ArrayList<>(of), out = new ArrayList<>();
        double x = p().posX, z = p().posZ;
        while (!left.isEmpty()) {
            int best = 0;
            double bd = Double.MAX_VALUE;
            for (int i = 0; i < left.size(); i++) {
                int[] f = left.get(i);
                double d = (f[0] + 0.5D - x) * (f[0] + 0.5D - x) + (f[2] + 0.5D - z) * (f[2] + 0.5D - z);
                if (d < bd) {
                    bd = d;
                    best = i;
                }
            }
            int[] f = left.remove(best);
            out.add(f);
            x = f[0] + 0.5D;
            z = f[2] + 0.5D;
        }
        return out;
    }

    /** Free for a kind: nothing in it, or the same going in and the same coming out. */
    private static boolean free(TileEntityFurnace t, ItemStack kind) {
        ItemStack in = t.getStackInSlot(0), out = t.getStackInSlot(2);
        return kind != null && (in == null || same(in, kind)) && (out == null || same(out, Recipes.smelted(kind)));
    }

    private static boolean same(ItemStack a, ItemStack b) {
        return a != null && b != null && a.isItemEqual(b) && ItemStack.areItemStackTagsEqual(a, b);
    }

    /** The first stack carried that the words name and a furnace makes something of. */
    /** The furnaces a long tail has been taken out of once. */
    private final java.util.Set<Long> spread = new java.util.HashSet<>();

    /** So many still to smelt in one furnace is a long wait, where another furnace stands empty. */
    private static final int TAIL = 12;

    /** The furnaces of a list, one aside, that stand empty and cold. */
    private int empties(List<int[]> of, TileEntityFurnace but) {
        int n = 0;
        for (int[] g : of) {
            TileEntityFurnace u = tile(g);
            if (u != null && u != but && u.getStackInSlot(0) == null && u.getStackInSlot(2) == null && !u.isBurning()) n++;
        }
        return n;
    }

    private ItemStack feed() {
        for (ItemStack st : p().inventory.mainInventory) if (st != null && what.matches(st) && Recipes.smelted(st) != null) return st;
        return null;
    }

    /** Whether any of the fuel named is still carried. */
    private boolean burnable() {
        for (ItemStack st : p().inventory.mainInventory) if (st != null && fuel.matches(st) && TileEntityFurnace.getItemBurnTime(st) > 0) return true;
        return false;
    }

    /** What else is carried that would burn, for whoever chooses the fuel. */
    private String burns() {
        java.util.Set<String> kinds = new java.util.TreeSet<>();
        for (ItemStack st : p().inventory.mainInventory) if (st != null && !fuel.matches(st) && st.getMaxStackSize() > 1 && TileEntityFurnace.getItemBurnTime(st) > 0) kinds.add(Spec.key(st));
        return kinds.isEmpty() ? "" : " (carried and would burn, if named as 'fuel': " + String.join(", ", kinds) + ")";
    }

    private int carried(ItemStack kind) {
        int c = 0;
        for (ItemStack st : p().inventory.mainInventory) if (same(st, kind)) c += st.stackSize;
        return c;
    }

    @Override
    Map<String, Object> run() {
        Map<String, Integer> before = Inv.totals(p());
        if (fuel == null) {
            fuel = new Spec("minecraft:coal");
            Spec logs = new Spec("ore:logWood");
            boolean apart = true;
            for (ItemStack st : p().inventory.mainInventory) if (st != null && what != null && logs.matches(st) && what.matches(st)) apart = false;
            if (apart && !burnable() && Inv.count(p(), logs) > 0) fuel = logs;
        }
        if (near != null) {
            say("going to the furnaces");
            Map<String, Object> r = travel(Pathfinder.near(near[0], near[1], near[2], 4D), near[0], near[1], near[2], "the furnaces", 2400);
            if (!ok(r)) return r;
        }
        List<int[]> all = furnaces();
        if (all.isEmpty()) {
            // None at hand: the nearest farther off is gone to, if there is one in the country round.
            Scan.Found far = Scan.find(p(), furnaceSpec, 64, 0, 255, 1, false);
            if (far.hits.isEmpty()) throw new Failed("no furnace within 64 blocks");
            Scan.Hit h = far.hits.get(0);
            say("going to the furnace at " + h.x + " " + h.y + " " + h.z);
            Map<String, Object> r = travel(Pathfinder.reach(p(), h.x, h.y, h.z), h.x + 0.5D, (double) h.y, h.z + 0.5D, "the furnace at " + h.x + " " + h.y + " " + h.z, 2400);
            if (!ok(r)) return r;
            all = furnaces();
            if (all.isEmpty()) throw new Failed("no furnace within " + radius + " blocks");
        }
        int toLoad = 0;
        // What this order's smelting makes: that, and what its own furnaces hold, is its to take out.
        List<ItemStack> makes = new ArrayList<>();
        if (what != null) {
            if (Inv.count(p(), what) == 0) throw new Failed("carries no " + what);
            if (feed() == null) throw new Failed("a furnace makes nothing of " + what);
            for (ItemStack st : p().inventory.mainInventory) if (st != null && what.matches(st) && Recipes.smelted(st) != null) {
                toLoad += st.stackSize;
                makes.add(Recipes.smelted(st));
            }
            toLoad = Math.min(toLoad, n);
            // (What is named for the fire and carried, and does not burn: said outright, not as a want of fuel.)
            if (fuel != null && Inv.count(p(), fuel) > 0) {
                boolean burns = false;
                for (ItemStack st : p().inventory.mainInventory) if (st != null && fuel.matches(st) && TileEntityFurnace.getItemBurnTime(st) > 0) burns = true;
                if (!burns) throw new Failed("the " + fuel + " carried is no fuel: a furnace does not burn it");
            }
        }
        int loaded = 0, used = 0, idle = 0;
        boolean noFuel = false, timedOut = false;
        List<String> notes = new ArrayList<>();
        List<int[]> lit = new ArrayList<>();
        java.util.Set<Long> ours = new java.util.HashSet<>();
        // A round of the furnaces: what each has done taken out, and those free for it given their share. Staying,
        // round after round as they come free, till all of it has gone in and come out.
        while (true) {
            lit.clear();
            int was = loaded;
            Map<String, Integer> had0 = Inv.totals(p());
            List<int[]> order = round(all);
            for (int i = 0; i < order.size(); i++) {
                int[] f = order.get(i);
                TileEntityFurnace t = tile(f);
                if (t == null) continue;
                ItemStack in = t.getStackInSlot(0), out = t.getStackInSlot(2);
                ItemStack kind = loaded < toLoad && !noFuel ? feed() : null;
                // (Another's work, done or doing, in a furnace this order never used: left to them.)
                boolean take = out != null && (what == null || ours.contains(Burrow.key(f[0], f[1], f[2])));
                for (ItemStack mk : makes) if (same(out, mk)) take = true;
                if (!take && !free(t, kind)) {
                    if (in != null) lit.add(f);
                    continue;
                }
                say("at the furnace at " + f[0] + " " + f[1] + " " + f[2] + (toLoad > 0 ? " (" + loaded + " of " + toLoad + " in)" : ""));
                try {
                    open(f[0], f[1], f[2]);
                } catch (Failed e) {
                    notes.add("the furnace at " + f[0] + " " + f[1] + " " + f[2] + ": " + e.answer.get("error"));
                    continue;
                }
                if (take && in(2) != null) take(null, Tend.ALL, 2);
                // A long tail in one furnace while others stand empty (they were another's when this was loaded):
                // part of it comes out again, for the empty ones, this round or the next.
                if (stay && what != null && burnable() && ours.contains(Burrow.key(f[0], f[1], f[2])) && in(0) != null && what.matches(in(0)) && in(0).stackSize >= TAIL && !spread.contains(Burrow.key(f[0], f[1], f[2]))) {
                    int empty = empties(order, t);
                    if (empty > 0) {
                        // (Once a furnace: what will not spread, for want of fire, is not taken out again and again.)
                        spread.add(Burrow.key(f[0], f[1], f[2]));
                        int back = in(0).stackSize - in(0).stackSize / (empty + 1);
                        loaded -= take(null, back, 0);
                    }
                }
                // Free for this: nothing in it, or the same going in and the same coming out.
                if (free(t, kind)) {
                    // (The rest shared between the furnaces still to come that are free for it.)
                    int freeLeft = 1;
                    for (int j = i + 1; j < order.size(); j++) {
                        TileEntityFurnace u = tile(order.get(j));
                        if (u != null && free(u, kind) && (u.getStackInSlot(0) == null || u.getStackInSlot(0).stackSize < 64)) freeLeft++;
                    }
                    int room = 64 - (in == null ? 0 : in.stackSize), share = Math.min(room, (toLoad - loaded + freeLeft - 1) / freeLeft);
                    // (A furnace is not lit for an item or two when the rest fit one; nor for less than a piece of
                    // coal smelts, with many furnaces free: twenty things over twenty furnaces is twenty coal.)
                    if (toLoad - loaded <= room && toLoad - loaded <= 16) share = toLoad - loaded;
                    else share = Math.max(share, Math.min(room, Math.min(toLoad - loaded, 8)));
                    // No more than there is fire for.
                    int fire = (burn(t) + t.furnaceCookTime) / 200 - (in == null ? 0 : in.stackSize);
                    if (fire < share) {
                        // (This furnace's fire: it burns one kind at a time. Other fuel carried is for the next.)
                        share = Math.max(0, fire);
                        if (fire <= 0 && !burnable()) {
                            if (!noFuel) notes.add("no more fuel (" + fuel + ") is carried" + burns());
                            noFuel = true;
                        }
                    }
                    int had = carried(kind);
                    Spec one = new Spec(Spec.key(kind));
                    if (share > 0) put(one, share, 0);
                    int went = had - carried(kind);
                    loaded += went;
                    if (went > 0) {
                        if (ours.add(Burrow.key(f[0], f[1], f[2]))) used++;
                    }
                    String short_ = fuel(t);
                    if (short_ != null && !notes.contains("the furnace at " + f[0] + " " + f[1] + " " + f[2] + ": " + short_)) notes.add("the furnace at " + f[0] + " " + f[1] + " " + f[2] + ": " + short_);
                }
                shut();
                if (t.getStackInSlot(0) != null) lit.add(f);
            }
            if (!stay) break;
            // (A round that neither brought out nor put in a thing, twice over: nothing more to be done here.)
            idle = loaded == was && Inv.gained(had0, Inv.totals(p())).isEmpty() ? idle + 1 : 0;
            if (idle >= 2) {
                notes.add("nothing more could be done at the furnaces" + (Inv.freeSlots(p()) == 0 ? " (no room is left to carry what they make)" : ""));
                break;
            }
            // By the furnaces till one of this order's has done (or gone out), or one comes free for what is left.
            boolean again = false;
            while (!again) {
                if (age > ticks) {
                    timedOut = true;
                    break;
                }
                boolean more = what != null && loaded < toLoad && !noFuel && feed() != null;
                int cooking = 0, burning = 0;
                for (int[] f : all) {
                    TileEntityFurnace t = tile(f);
                    if (t == null) continue;
                    ItemStack in = t.getStackInSlot(0), out = t.getStackInSlot(2);
                    // (At it: burning, or about to light with the fuel in it.)
                    // (Ours no longer, once another has put a thing of their own in it.)
                    boolean mine = what == null || ours.contains(Burrow.key(f[0], f[1], f[2])) && (in == null || what.matches(in));
                    boolean at = in != null && (t.isBurning() || t.getStackInSlot(1) != null && TileEntityFurnace.getItemBurnTime(t.getStackInSlot(1)) > 0);
                    if (at) burning++;
                    if (at && mine) cooking++;
                    if (mine && out != null && !at) again = true;
                    if (mine && what != null && in != null && in.stackSize >= TAIL && burnable() && !spread.contains(Burrow.key(f[0], f[1], f[2])) && empties(all, t) > 0) again = true;
                    if (more && (in == null || free(t, feed()) && in.stackSize < 64)) again = true;
                }
                if (again) break;
                if (cooking == 0 && (!more || burning == 0)) break;
                say("waiting on " + (cooking > 0 ? cooking : burning) + " furnaces" + (toLoad > 0 ? " (" + loaded + " of " + toLoad + " in)" : ""));
                pause(20);
            }
            if (!again) break;
        }
        if (stay) for (int[] f : all) {
            TileEntityFurnace t = tile(f);
            if (t != null && t.getStackInSlot(0) != null && (what == null || ours.contains(Burrow.key(f[0], f[1], f[2])) && what.matches(t.getStackInSlot(0))) && !t.isBurning() && !timedOut)
                notes.add("the furnace at " + f[0] + " " + f[1] + " " + f[2] + " went out with " + t.getStackInSlot(0).stackSize + " not smelted");
        }
        if (what != null && loaded < toLoad && !noFuel && !timedOut) notes.add("only " + loaded + " of " + toLoad + " went in: the furnaces free for it are full");
        Map<String, Integer> now = Inv.totals(p());
        Map<String, Object> m = timedOut ? Agent.no("out of time, with " + lit.size() + " furnaces still at it") : Agent.yes();
        if (what != null) {
            m.put("loaded", loaded);
            m.put("furnaces", used);
            m.put("fuel", fuel.toString());
        }
        m.put("took", Inv.gained(before, now));
        if (!stay && !lit.isEmpty()) m.put("burning", lit.size());
        if (!notes.isEmpty()) m.put("notes", notes);
        if (what != null && loaded == 0) {
            m.put("ok", false);
            m.put("error", "nothing went in: " + (notes.isEmpty() ? "no furnace is free for it" : notes.get(0)));
        }
        return m;
    }

    /** The ticks of fire the open furnace has and the agent could give it: what burns in it, its fuel, and the fuel carried that goes with that. */
    private int burn(TileEntityFurnace t) {
        int ticks = t.furnaceBurnTime;
        ItemStack f = in(1);
        if (f != null) ticks += f.stackSize * TileEntityFurnace.getItemBurnTime(f);
        int room = f == null ? 64 : f.getMaxStackSize() - f.stackSize;
        ItemStack kind = f;
        for (ItemStack st : p().inventory.mainInventory) {
            if (st == null || !fuel.matches(st) || room <= 0) continue;
            int b = TileEntityFurnace.getItemBurnTime(st);
            if (b <= 0 || (kind != null && !same(kind, st))) continue;
            kind = st;
            int k = Math.min(room, st.stackSize);
            ticks += k * b;
            room -= k;
        }
        return ticks;
    }

    /** Give the open furnace the fuel for what is in it; null, or what is short. */
    private String fuel(TileEntityFurnace t) {
        ItemStack in = in(0);
        if (in == null) return null;
        int need = in.stackSize * 200 - t.furnaceCookTime - t.furnaceBurnTime;
        ItemStack f = in(1);
        if (f != null) need -= f.stackSize * TileEntityFurnace.getItemBurnTime(f);
        if (need <= 0) return null;
        int[] own = owns();
        Map<String, Integer> seen = new LinkedHashMap<>();
        for (int s = 0; s < 36 && need > 0; s++) {
            ItemStack st = own[s] < 0 ? null : in(own[s]);
            if (st == null || !fuel.matches(st)) continue;
            int burn = TileEntityFurnace.getItemBurnTime(st);
            if (burn <= 0 || (f != null && !same(f, st))) continue;
            int k = Math.min(st.stackSize, (need + burn - 1) / burn);
            int moved = move(own[s], 1, k);
            need -= moved * burn;
            if (moved > 0) f = in(1);
            seen.merge(Spec.label(st), moved, Integer::sum);
        }
        // (A fuel slot holds one kind: what another left in it keeps the fuel carried out.)
        boolean others = f != null && seen.isEmpty() && burnable();
        return need <= 0 ? null
            : "short of fuel for " + (need + 199) / 200 + " of the " + in.stackSize + " in it (" + (others ? "its fuel slot holds " + Spec.label(f) + ", and none of that is carried" : fuel.toString()) + ")";
    }
}
