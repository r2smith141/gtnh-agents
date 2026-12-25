package com.philipxjm.agents;

import com.philipxjm.agents.sight.Sight;

import java.util.ArrayList;
import java.util.HashSet;
import java.util.Iterator;
import java.util.List;
import java.util.Map;
import java.util.Set;

import net.minecraft.block.Block;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.ItemStack;
import net.minecraft.world.World;

/** The skills a planner orders by name: each a whole errand, done by the hands in {@link Skill}. */
final class Skills {

    private Skills() {}

    /** Break one block, wherever it is: gone to (through what is in the way, if need be), broken, its drops picked up. */
    static final class Break extends Skill {

        private final int x, y, z, ticks;
        private final boolean anyhow;

        Break(int x, int y, int z, boolean anyhow, int ticks) {
            super("break");
            this.x = x;
            this.y = y;
            this.z = z;
            this.anyhow = anyhow;
            this.ticks = ticks;
        }

        @Override
        Map<String, Object> run() {
            World w = w();
            mustHaveSeen(x, y, z);
            Block b = w.getBlock(x, y, z);
            if (b.isAir(w, x, y, z)) throw new Failed("there is no block at " + x + " " + y + " " + z);
            String id = Agent.blockName(b);
            String kept = spared(x, y, z);
            if (kept != null) throw new Failed(kept + ": it is left standing. With \"built\": true it is broken, and that is for when the player asked for just this");
            if (built) grant = new int[] { x, y, z };
            Map<String, Integer> before = Inv.totals(p());
            say("going to " + id);
            Map<String, Object> r = approach(x, y, z, ticks, true);
            if (!ok(r)) return r;
            say("breaking " + id);
            r = dig(x, y, z, !anyhow, 0);
            if (!ok(r)) return r;
            collect(x + 0.5D, y + 0.5D, z + 0.5D, 4D, null, 200);
            Map<String, Object> m = Agent.yes();
            m.put("broke", id);
            m.put("gained", Inv.gained(before, Inv.totals(p())));
            return m;
        }
    }

    /** Go to a place, by breaking a way where none goes (out of a hole first, if in one). */
    static final class Travel extends Skill {

        private final Pathfinder.Goal goal;
        private final double x, z;
        private final Double y;
        private final String words;
        private final int ticks;

        Travel(Pathfinder.Goal goal, double x, Double y, double z, String words, int ticks) {
            super("goto");
            this.goal = goal;
            this.x = x;
            this.y = y;
            this.z = z;
            this.words = words;
            this.ticks = ticks;
        }

        @Override
        Map<String, Object> run() {
            // (Into a portal no way is reckoned, and none is to be broken to it.)
            Block in = y == null ? null : Sight.block(w(), Terrain.floor(x), Terrain.floor(y), Terrain.floor(z));
            if (in != null && in.getMaterial() == net.minecraft.block.material.Material.portal)
                throw new Failed(words + " is inside a portal: 'through' walks into one and out on the far side; no other order goes into it");
            say("going to " + words);
            return travel(goal, x, y, z, words, ticks);
        }
    }

    /** Hand things to a player: gone to, faced, and the things thrown at their feet. */
    static final class Give extends Skill {

        private final String to;
        private final List<Tend.Move> what;
        private final int ticks;

        Give(String to, List<Tend.Move> what, int ticks) {
            super("give");
            this.to = to;
            this.what = what;
            this.ticks = ticks;
        }

        @Override
        Map<String, Object> run() {
            int end = age + ticks;
            Map<String, Integer> before = Inv.totals(p());
            boolean any = false;
            for (Tend.Move m : what) any |= Inv.count(p(), m.what) > 0;
            if (!any) throw new Failed("carries nothing of what was to be given");
            EntityPlayerMP q = null;
            for (int tries = 0; tries < 5; tries++) {
                q = net.minecraft.server.MinecraftServer.getServer()
                    .getConfigurationManager()
                    .func_152612_a(to);
                if (q == null || q.isDead) throw new Failed("no player named " + to + " is in the world");
                if (q.dimension != p().dimension) throw new Failed(to + " is in another dimension (" + q.dimension + ")");
                if (q.getDistanceToEntity(p()) <= 3.2D && settled()) break;
                say("going to " + to);
                Map<String, Object> r = travel(Pathfinder.near(q.posX, q.posY, q.posZ, 2.4D), q.posX, q.posY, q.posZ, to, Math.max(100, end - age));
                // (They may have walked on meanwhile: gone after, a few times.)
                if (!ok(r) && tries == 4) return r;
                land();
            }
            shut();
            a.look(q.posX, q.posY + 1.2D, q.posZ);
            pause(3);
            for (Tend.Move m : what) {
                int left = m.count;
                int[] own = owns();
                for (int i = 0; i < 36 && left > 0; i++) {
                    ItemStack st = own[i] < 0 ? null : in(own[i]);
                    if (st == null || !m.what.matches(st)) continue;
                    if (st.stackSize <= left) {
                        left -= st.stackSize;
                        click(own[i], 1, 4);
                    } else {
                        for (; left > 0; left--) click(own[i], 0, 4);
                    }
                    pause();
                }
            }
            pause(4);
            Map<String, Object> m = Agent.yes();
            m.put("gave", Inv.gained(Inv.totals(p()), before));
            m.put("to", to);
            return m;
        }
    }

    /**
     * Look for blocks of a kind beyond what is in sight of where the agent stands: outward from there in a widening
     * square, place after place, the ground about each looked over, till some are found or it has been as far as
     * was said.
     */
    static final class Explore extends Skill {

        private static final int STEP = 128;
        private final Spec what;
        private final int far, y0, y1, ticks;
        private final boolean exposed;
        /** A way to keep to instead of going round: {dx, dz} of length 1. */
        double[] heading;

        Explore(Spec what, int far, int y0, int y1, boolean exposed, int ticks) {
            super("explore");
            this.what = what;
            this.far = far;
            this.y0 = y0;
            this.y1 = y1;
            this.exposed = exposed;
            this.ticks = ticks;
        }

        @Override
        Map<String, Object> run() {
            int end = age + ticks;
            double sx = p().posX, sz = p().posZ;
            // The places to look from: along the heading, or ring after ring round the start (each ring begun at
            // the corner nearest to where the last one ended).
            List<double[]> places = new ArrayList<>();
            if (heading != null) {
                for (int d = STEP; d <= far; d += STEP) places.add(new double[] { sx + heading[0] * d, sz + heading[1] * d });
            } else for (int k = 1; k * STEP <= far; k++) {
                List<double[]> ring = new ArrayList<>();
                for (int i = -k; i < k; i++) ring.add(new double[] { sx + i * STEP, sz - k * STEP });
                for (int i = -k; i < k; i++) ring.add(new double[] { sx + k * STEP, sz + i * STEP });
                for (int i = k; i > -k; i--) ring.add(new double[] { sx + i * STEP, sz + k * STEP });
                for (int i = k; i > -k; i--) ring.add(new double[] { sx - k * STEP, sz + i * STEP });
                double[] last = places.isEmpty() ? new double[] { sx, sz } : places.get(places.size() - 1);
                int first = 0;
                for (int i = 1; i < ring.size(); i++) if (far2(ring.get(i), last) < far2(ring.get(first), last)) first = i;
                for (int i = 0; i < ring.size(); i++) places.add(ring.get((first + i) % ring.size()));
            }
            int looked = 0, missed = 0;
            String ended = null;
            Scan.Found f = seen();
            looked++;
            for (int i = 0; f.count == 0 && i < places.size(); i++) {
                if (age >= end) {
                    ended = "out of time";
                    break;
                }
                double[] to = places.get(i);
                snack();
                say("looking for " + what + ": going on to " + Agent.r(to[0]) + " " + Agent.r(to[1]) + " (" + (i + 1) + " of " + places.size() + " places)");
                Map<String, Object> r = travel(Pathfinder.near(to[0], null, to[1], 12D), to[0], null, to[1], Agent.r(to[0]) + " " + Agent.r(to[1]), Math.min(2400, Math.max(100, end - age)));
                land();
                // (No way to a place — the sea, a cliff: the ground is looked over from as near as it got.)
                if (!ok(r)) missed++;
                f = seen();
                looked++;
            }
            Map<String, Object> m = f.count > 0 ? Agent.yes()
                : Agent.no("no " + what + " found within " + far + " blocks of " + Agent.r(sx) + " " + Agent.r(sz) + (ended == null ? "" : " (" + ended + ")"));
            m.put("count", f.count);
            List<Object> hits = new ArrayList<>();
            for (Scan.Hit h : f.hits) hits.add(h.json(w()));
            m.put("nearest", hits);
            m.put("pos", new double[] { Agent.r(p().posX), Agent.r(p().posY), Agent.r(p().posZ) });
            m.put("from", new double[] { Agent.r(sx), Agent.r(sz) });
            m.put("lookedFrom", looked);
            if (missed > 0) m.put("note", missed + " of the places could not be come to (looked from as near as there was a way)");
            return m;
        }

        private Scan.Found seen() {
            // (A look all round takes a few seconds.)
            pause(40);
            return Scan.find(p(), what, Sight.range, y0, y1, 8, exposed);
        }

        private static double far2(double[] a, double[] b) {
            return (a[0] - b[0]) * (a[0] - b[0]) + (a[1] - b[1]) * (a[1] - b[1]);
        }
    }

    /**
     * Keep by a player: wherever they go the agent comes after, on foot (through doors, never through what is built),
     * and stands by when they stand; till it is stopped, or the time is up.
     */
    static final class Follow extends Skill {

        private final String who;
        private final double range;
        private final int ticks;

        Follow(String who, double range, int ticks) {
            super("follow");
            this.who = who;
            this.range = range;
            this.ticks = ticks;
        }

        @Override
        Map<String, Object> run() {
            int lost = 0, legs = 0;
            String why = null;
            while (age < ticks) {
                EntityPlayerMP q = net.minecraft.server.MinecraftServer.getServer()
                    .getConfigurationManager()
                    .func_152612_a(who);
                if (q == null || q.isDead) {
                    why = who + " is not in the world any more";
                    break;
                }
                if (q.dimension != p().dimension) {
                    why = who + " went to another dimension (" + q.dimension + ")";
                    break;
                }
                double d = q.getDistanceToEntity(p());
                if (d <= range + 1D) {
                    say("by " + who);
                    lost = 0;
                    snack();
                    pause(10);
                    continue;
                }
                say("following " + who + " (" + (int) d + " blocks off)");
                // (A leg at a time, short: they walk on meanwhile, and the way is found again to where they are then.)
                Map<String, Object> r = go(Pathfinder.near(q.posX, q.posY, q.posZ, range), who, Math.min(160, Math.max(20, ticks - age)), 12000, true);
                legs++;
                if (ok(r) || q.getDistanceToEntity(p()) < d - 1D) {
                    lost = 0;
                    continue;
                }
                // No way on foot: far off, as a journey (a way broken where none goes, out in the wild); near, a wait for them to come to where a way goes.
                if (q.getDistanceToEntity(p()) > 16D) r = travel(Pathfinder.near(q.posX, q.posY, q.posZ, range), q.posX, q.posY, q.posZ, who, Math.min(1200, Math.max(20, ticks - age)));
                if (ok(r)) {
                    lost = 0;
                    continue;
                }
                if (++lost >= 6) {
                    why = "lost " + who + ": " + r.get("error");
                    break;
                }
                pause(20);
            }
            Map<String, Object> m = why == null ? Agent.yes() : Agent.no(why);
            m.put("followed", who);
            m.put("legs", legs);
            m.put("pos", new double[] { Agent.r(p().posX), Agent.r(p().posY), Agent.r(p().posZ) });
            if (why == null) m.put("note", "the time given for following is up");
            return m;
        }
    }

    /** Pick up what lies about. */
    static final class Collect extends Skill {

        private final double range;
        private final Spec only;
        private final int ticks;

        Collect(double range, Spec only, int ticks) {
            super("collect");
            this.range = range;
            this.only = only;
            this.ticks = ticks;
        }

        @Override
        Map<String, Object> run() {
            EntityPlayerMP p = p();
            Map<String, Integer> before = Inv.totals(p);
            int n = collect(p.posX, p.posY, p.posZ, range, only, ticks);
            Map<String, Object> m = Agent.yes();
            m.put("pickedUp", n);
            m.put("gained", Inv.gained(before, Inv.totals(p())));
            return m;
        }
    }

    /** Put a carried block into a cell. */
    static final class Place extends Skill {

        private final int x, y, z, side;
        private final Spec what;
        /** A cell to stand in for it, if it matters. */
        int[] from;

        Place(int x, int y, int z, Spec what, int side) {
            super("place");
            this.x = x;
            this.y = y;
            this.z = z;
            this.what = what;
            this.side = side;
        }

        @Override
        Map<String, Object> run() {
            return place(x, y, z, what, side, from);
        }
    }

    /**
     * Use what is carried on a block: gone to, the thing brought to hand (or a hand that holds nothing), and the block
     * right clicked. On water or lava it is the item that is used, looking at it (a bucket filled).
     */
    static final class Apply extends Skill {

        private int x, y, z;
        private final int side, times;
        private final Spec with;
        /** Instead of one block at a place: the nearest of a kind, one after another ('times' of them). */
        Spec on;
        int radius = 32;
        /** With 'on': only the blocks in this box ({x0, y0, z0, x1, y1, z1}), all of them unless 'times' says fewer. */
        int[] area;
        /** Clicked crouching, as with the sneak key held: a block that opens does not, and a tool does its other work. */
        boolean sneak;
        /** Clicked where GregTech's tools take the click for this side of the block (-1: wherever is in sight). */
        int toward = -1;
        private int clicked = -1;
        /** What the game said in chat to the clicks (a machine's setting changed by a tool). */
        private final List<String> told = new ArrayList<>();
        /** How long one block's approach may take (one of many: not long, the next is tried). */
        private int budget = 1200;

        Apply(int x, int y, int z, Spec with, int side, int times) {
            super("use");
            this.x = x;
            this.y = y;
            this.z = z;
            this.with = with;
            this.side = side;
            this.times = times;
        }

        /** Each of the nearest blocks of a kind used once (water: only where it is still and open above). */
        private Map<String, Object> each() {
            World w = w();
            Map<String, Integer> before = Inv.totals(p());
            Set<Long> skip = new HashSet<>();
            int done = 0;
            String why = null;
            List<int[]> used = new ArrayList<>();
            List<String> failed = new ArrayList<>();
            int missed = 0, kept = 0;
            budget = 400;
            while (done < times) {
                if (with != null && Inv.count(p(), with) == 0) {
                    why = done == 0 ? "carries no " + with : null;
                    break;
                }
                Scan.Hit h = null;
                List<Scan.Hit> hits;
                if (area == null) hits = Scan.find(p(), on, radius, 0, 255, 600 + skip.size(), true).hits;
                else {
                    // A field: every block of the kind in the box, the nearest to where the agent now stands first.
                    double cx = (area[0] + area[3] + 1) / 2D, cz = (area[2] + area[5] + 1) / 2D;
                    int r = Math.min(96, Math.max(area[3] - area[0], area[5] - area[2]) / 2 + 2);
                    hits = new ArrayList<>();
                    for (Scan.Hit c : Scan.find(w, cx, area[1], cz, on, r, area[1], area[4], 4096, false).hits) {
                        if (c.x < area[0] || c.x > area[3] || c.z < area[2] || c.z > area[5]) continue;
                        double dx = c.x + 0.5D - p().posX, dy = c.y - p().posY, dz = c.z + 0.5D - p().posZ;
                        hits.add(new Scan.Hit(c.x, c.y, c.z, c.block, c.meta, Math.sqrt(dx * dx + dy * dy + dz * dz)));
                    }
                    java.util.Collections.sort(hits);
                }
                for (Scan.Hit c : hits) {
                    if (skip.contains(Burrow.key(c.x, c.y, c.z))) continue;
                    // (A liquid: a source, open above. What flows in where one was taken fills no bucket.)
                    if (c.block.getMaterial()
                        .isLiquid() && (!w.isAirBlock(c.x, c.y + 1, c.z) || w.getBlockMetadata(c.x, c.y, c.z) != 0)) continue;
                    // (Nor the water somebody led to a field or keeps in a basin, unless that was asked for.)
                    if (c.block.getMaterial()
                        .isLiquid() && area == null && spared(c.x, c.y, c.z) != null) {
                        skip.add(Burrow.key(c.x, c.y, c.z));
                        kept++;
                        continue;
                    }
                    h = c;
                    break;
                }
                if (h == null) {
                    // (A field is done when every block of the kind in it has been used.)
                    if (area != null && done > 0 && failed.isEmpty()) break;
                    why = area != null ? (done == 0 && failed.isEmpty() ? "no " + on + " in the area" : missed + " of the " + on + " in the area could not be used")
                        : "no more " + on + " within " + radius + " blocks" + (missed == 0 ? "" : " that could be used (" + missed + " could not)")
                            + (kept == 0 ? "" : "; " + kept + " were left where somebody has built (theirs: taken only with \"built\": true, when the player asked)");
                    break;
                }
                skip.add(Burrow.key(h.x, h.y, h.z));
                x = h.x;
                y = h.y;
                z = h.z;
                Map<String, Integer> was = Inv.totals(p());
                String stood = look(w, x, y, z) + look(w, x, y + 1, z);
                String not = null;
                try {
                    top = true;
                    Map<String, Object> r = one(1);
                    // (Something came of it: a thing gained or spent, or the block or what is on it another now.)
                    if (!ok(r)) not = String.valueOf(r.get("error"));
                    else if (Inv.totals(p())
                        .equals(was) && stood.equals(look(w, x, y, z) + look(w, x, y + 1, z))) not = "nothing came of it";
                } catch (Failed e) {
                    not = String.valueOf(e.answer.get("error"));
                }
                if (not != null) {
                    missed++;
                    if (failed.size() < 6) failed.add(h.x + " " + h.y + " " + h.z + ": " + not);
                    continue;
                }
                done++;
                used.add(new int[] { h.x, h.y, h.z });
            }
            Map<String, Integer> now = Inv.totals(p());
            Map<String, Object> m = why == null ? Agent.yes() : Agent.no(why);
            m.put("times", done);
            m.put("at", used);
            if (!failed.isEmpty()) m.put("failed", failed);
            if (!told.isEmpty()) m.put("told", told);
            m.put("gained", Inv.gained(before, now));
            m.put("lost", Inv.gained(now, before));
            return m;
        }

        @Override
        Map<String, Object> run() {
            return on != null ? each() : one(times);
        }

        /** With 'on': the top of the block is clicked where it is in sight (seed goes on the top of tilled earth). */
        private boolean top;

        /** A stack as it stands: what it is, how many, how worn. */
        private static String stamp(ItemStack st) {
            return st == null ? "-" : Spec.key(st) + "x" + st.stackSize + (st.hasTagCompound() ? st.getTagCompound().toString() : "") + " ";
        }

        private static String look(World w, int x, int y, int z) {
            return Agent.blockName(w.getBlock(x, y, z)) + "@" + w.getBlockMetadata(x, y, z) + (w.getTileEntity(x, y, z) == null ? " " : "+ ");
        }

        private Map<String, Object> one(int times) {
            World w = w();
            mustHaveSeen(x, y, z);
            Block b = w.getBlock(x, y, z);
            if (b.isAir(w, x, y, z)) throw new Failed("there is no block at " + x + " " + y + " " + z);
            String id = Agent.blockName(b);
            Map<String, Integer> before = Inv.totals(p());
            say("going to " + id);
            shut();
            boolean liquid = b.getMaterial()
                .isLiquid();
            if (toward >= 0 && liquid) throw new Failed("toward: " + id + " has no sides to click");
            // (What is in hand decides where a pipe can be clicked, so it is taken up before the place to stand is sought.)
            if (toward >= 0) {
                if (with == null) freeHand();
                else if (!Inv.hold(a, with)) throw new Failed("carries no " + with);
            }
            int end = age + budget;
            Map<String, Object> r = side < 0 && toward < 0 || liquid ? approach(x, y, z, budget) : approachFace(x, y, z, side, toward, budget);
            // (No way on foot to where that face shows: to the block then, by breaking through if need be, and the click tells.)
            if (!ok(r) && side >= 0 && toward < 0 && !liquid && age < end) r = approach(x, y, z, end - age);
            if (!ok(r)) return r;
            int done = 0;
            int window = p().openContainer.windowId;
            // (Crouched only for the click: the way there is walked upright.)
            a.sneak = sneak;
            try {
                for (int i = 0; i < times; i++) {
                    if (with == null) freeHand();
                    else if (!Inv.hold(a, with)) {
                        if (i == 0) throw new Failed("carries no " + with);
                        break;
                    }
                    pause(2);
                    net.minecraft.util.MovingObjectPosition hit = top && side < 0 ? Agent.sight(w, a.eye(), x, y, z, a.reach(), 1, null) : null;
                    if (hit == null) hit = faced(x, y, z, side, toward);
                    if (hit == null && toward >= 0) throw new Failed("no place on the " + id + " at " + x + " " + y + " " + z + " that means side " + toward + " is in sight");
                    if (hit == null) throw new Failed((side < 0 ? "the " : "side " + side + " of the ") + id + " at " + x + " " + y + " " + z + " is not in sight" + (side < 0 ? "" : ": go to where it is first"));
                    clicked = hit.sideHit;
                    a.look(hit.hitVec.xCoord, hit.hitVec.yCoord, hit.hitVec.zCoord);
                    pause(2);
                    net.minecraft.item.ItemStack held = p().inventory.getCurrentItem();
                    say("using " + (held == null ? "a hand" : Spec.label(held)) + " on " + id);
                    if (b.getMaterial()
                        .isLiquid()) {
                        if (held == null) throw new Failed("nothing in hand to use on " + id);
                        a.conn.click(told, () -> Packets.useItem(a.handler, held));
                    } else {
                        int nx = x + FX[hit.sideHit], ny = y + FY[hit.sideHit], nz = z + FZ[hit.sideHit];
                        String was = stamp(held) + look(w, x, y, z) + look(w, nx, ny, nz) + p().openContainer.windowId + p().isPlayerSleeping();
                        net.minecraft.util.MovingObjectPosition on = hit;
                        a.conn.click(told, () -> Packets.place(a.handler, x, y, z, on.sideHit, held, (float) (on.hitVec.xCoord - x), (float) (on.hitVec.yCoord - y), (float) (on.hitVec.zCoord - z)));
                        // (A client's right click goes on, where the block and the thing in hand made nothing of each
                        // other, to use the thing as on nothing: so a full bucket is emptied against the face looked at.)
                        ItemStack now = p().inventory.getCurrentItem();
                        if (now != null && was.equals(stamp(now) + look(w, x, y, z) + look(w, nx, ny, nz) + p().openContainer.windowId + p().isPlayerSleeping())) a.conn.click(told, () -> Packets.useItem(a.handler, now));
                    }
                    Packets.swing(a.handler);
                    pause(4);
                    done++;
                    if (!ownWindow()) break;
                    b = w.getBlock(x, y, z);
                    if (b.isAir(w, x, y, z)) break;
                }
            } finally {
                a.sneak = false;
            }
            Map<String, Integer> now = Inv.totals(p());
            Map<String, Object> m = Agent.yes();
            m.put("times", done);
            m.put("side", clicked);
            if (toward >= 0) m.put("toward", toward);
            m.put("gained", Inv.gained(before, now));
            m.put("lost", Inv.gained(now, before));
            boolean opened = !ownWindow() && p().openContainer.windowId != window;
            m.put("opened", opened);
            if (opened) m.put("window", a.window());
            m.put("sleeping", p().isPlayerSleeping());
            if (!told.isEmpty()) m.put("told", told);
            return m;
        }
    }

    /**
     * Get a number of something out of the world: the nearest block of the kind found, gone to, broken with the best
     * tool carried, its drops picked up, and so on till there is enough (counted in what is carried of 'want', or in
     * blocks broken) or no more to be had.
     */
    static final class Gather extends Skill {

        private final Spec block, want;
        private final int n, radius, y0, y1, ticks;
        private final boolean buried;
        /** Where to look about, if not about the agent: [x, y, z]. */
        double[] near;
        /** Only logs left hanging in the air: the tops of trees cut from below. */
        boolean hanging;
        /** The uses a wearing tool is left with: the getting ends there (enough to break a way home with). */
        int spare = 10;

        Gather(Spec block, Spec want, int n, int radius, int y0, int y1, boolean buried, int ticks) {
            super("gather");
            this.block = block;
            this.want = want;
            this.n = n;
            this.radius = radius;
            this.y0 = y0;
            this.y1 = y1;
            this.buried = buried;
            this.ticks = ticks;
        }

        /** What each who gathers is after just now: [dimension, x, y, z]. The others go for something else, if there is anything. */
        private static final Map<Agent, int[]> AFTER = new java.util.concurrent.ConcurrentHashMap<>();

        /** What it costs, in blocks of way, to go for what another is after: the same tree is dear, the same block dearer still. */
        private double shared(World w, Scan.Hit c) {
            double cost = 0;
            for (Map.Entry<Agent, int[]> e : AFTER.entrySet()) {
                int[] o = e.getValue();
                if (e.getKey() == a || o[0] != w.provider.dimensionId || !e.getKey().alive()) continue;
                int dy = Math.abs(o[2] - c.y);
                if (Math.max(Math.abs(o[1] - c.x), Math.abs(o[3] - c.z)) <= 2 && dy <= 8) cost = Math.max(cost, o[1] == c.x && dy == 0 && o[3] == c.z ? 200 : 32);
            }
            return cost;
        }

        /** What a log costs that hangs too high over the ground (as far as that was seen) to be reached from it: a way has to be built or dug up to it. */
        private double high(World w, Scan.Hit c) {
            int up = 0;
            for (Block b; up < 32 && (b = Sight.block(w, c.x, c.y - up - 1, c.z)) != null; up++)
                if (b.getMaterial()
                    .blocksMovement() && !b.isWood(w, c.x, c.y - up - 1, c.z) && !b.isLeaves(w, c.x, c.y - up - 1, c.z)) break;
            // (The top of the tree it stands at costs little more: from in the trunk's place, or from a block or two put under the feet.)
            if (Math.max(Math.abs(c.x + 0.5D - p().posX), Math.abs(c.z + 0.5D - p().posZ)) <= 3 && (up == 6 || Inv.count(p(), fill()) > up - 6)) return 0;
            return up <= 5 ? 0 : 20 + 10 * (up - 6);
        }

        /** Whether a log hangs: none of those it touches, on and on, stands on the ground (what is under them not known: it is not said to). */
        private static boolean hangs(World w, int x, int y, int z) {
            Set<Long> met = new HashSet<>();
            java.util.ArrayDeque<int[]> next = new java.util.ArrayDeque<>();
            next.add(new int[] { x, y, z });
            met.add(Burrow.key(x, y, z));
            while (!next.isEmpty()) {
                int[] c = next.poll();
                Block under = Sight.block(w, c[0], c[1] - 1, c[2]);
                if (under == null || met.size() > 400) return false;
                if (under.getMaterial()
                    .blocksMovement() && !under.isWood(w, c[0], c[1] - 1, c[2]) && !under.isLeaves(w, c[0], c[1] - 1, c[2])) return false;
                for (int dx = -1; dx <= 1; dx++) for (int dy = -1; dy <= 1; dy++) for (int dz = -1; dz <= 1; dz++) {
                    int a = c[0] + dx, b = c[1] + dy, d = c[2] + dz;
                    Block o = Sight.block(w, a, b, d);
                    if (o != null && o.isWood(w, a, b, d) && met.add(Burrow.key(a, b, d))) next.add(new int[] { a, b, d });
                }
            }
            return true;
        }

        @Override
        Map<String, Object> run() {
            try {
                return get();
            } finally {
                // (However it ended.)
                AFTER.remove(a);
            }
        }

        private Map<String, Object> get() {
            World w = w();
            Map<String, Integer> before = Inv.totals(p());
            int had = want == null ? 0 : Inv.count(p(), want), broken = 0, got = 0;
            Set<Long> skip = new HashSet<>();
            List<Scan.Hit> hits = new ArrayList<>();
            boolean fresh = false;
            String ended = null, lastWhy = null;
            boolean treed = false;
            int tooFar = 0;
            // Where blocks were broken: what lies against such a place needs no ground dug through to come at it.
            Set<Long> opened = new HashSet<>();
            // What stands where somebody has built is left, unless the order says the player asked for it.
            int left = 0;
            String leftWhy = null;
            if (near != null && Math.max(Math.abs(p().posX - near[0]), Math.abs(p().posZ - near[2])) > Math.max(8, radius / 2)) {
                // The place is elsewhere: first the way there (what is far is not loaded, and cannot be looked for).
                say("going to " + Agent.r(near[0]) + " " + Agent.r(near[1]) + " " + Agent.r(near[2]));
                Map<String, Object> r = travel(Pathfinder.near(near[0], null, near[2], 6D), near[0], null, near[2], "the place", Math.max(600, ticks / 2));
                if (!ok(r) && Math.max(Math.abs(p().posX - near[0]), Math.abs(p().posZ - near[2])) > radius) {
                    r.put("error", "could not come to the place: " + r.get("error"));
                    return r;
                }
            }
            while (true) {
                got = want == null ? broken : Inv.count(p(), want) - had;
                if (got >= n) break;
                snack();
                if (age > ticks) {
                    ended = "out of time";
                    break;
                }
                // (Two dozen broken and nothing of what was wanted: it does not come of these, and more of them will not bring it.)
                if (want != null && got <= 0 && broken >= 24) {
                    ended = broken + " " + block + " broken and no " + want + " came of them: they do not drop it here (or too seldom to be got so)";
                    break;
                }
                for (Iterator<Scan.Hit> it = hits.iterator(); it.hasNext();) {
                    Scan.Hit h = it.next();
                    // (What has changed unseen is taken on trust till it is looked at again.)
                    if (skip.contains(Burrow.key(h.x, h.y, h.z))
                        || !(Sight.fresh(w, h.x, h.y, h.z) ? block.matches(w, h.x, h.y, h.z, w.getBlock(h.x, h.y, h.z), w.getBlockMetadata(h.x, h.y, h.z))
                            : Sight.known(w, h.x, h.y, h.z) && block.matches(Sight.block(w, h.x, h.y, h.z), Sight.meta(w, h.x, h.y, h.z)))) it.remove();
                }
                if (hits.isEmpty()) {
                    if (fresh) {
                        ended = "no more " + block + " has been seen within " + radius + " blocks" + (skip.size() <= left ? "" : " that could be got (" + (skip.size() - left) + " could not: " + lastWhy + ")");
                        break;
                    }
                    say("looking for " + block);
                    // (A look round first, from where the last one was broken: the eyes take a moment to go over it all.)
                    if (broken > 0) pause(20);
                    Scan.Found f = near == null ? Scan.find(p(), block, radius, y0, y1, 200 + skip.size(), !buried)
                        : Scan.find(w, near[0], near[1], near[2], block, radius, y0, y1, 200 + skip.size(), !buried);
                    for (Scan.Hit h : f.hits) {
                        if (skip.contains(Burrow.key(h.x, h.y, h.z))) continue;
                        if (hanging && !hangs(w, h.x, h.y, h.z)) continue;
                        String kept = spared(h.x, h.y, h.z);
                        if (kept != null) {
                            skip.add(Burrow.key(h.x, h.y, h.z));
                            left++;
                            if (leftWhy == null) leftWhy = kept;
                            continue;
                        }
                        hits.add(h);
                    }
                    fresh = true;
                    pause();
                    continue;
                }
                // The nearest to where the agent is now.
                EntityPlayerMP p = p();
                Scan.Hit h = null;
                double best = Double.MAX_VALUE;
                for (Scan.Hit c : hits) {
                    // (What lies under much ground is dearer than what is as far off in the open: the ground has to be
                    // dug through, as far as the agent is not already down there with it.)
                    double dx = c.x + 0.5D - p.posX, dy = c.y - p.posY, dz = c.z + 0.5D - p.posZ, d = Math.sqrt(dx * dx + dy * dy * 2D + dz * dz);
                    // (Under a roof, the Nether, all lies under ground by that count: there what shows a side is in the open.)
                    // (And a trunk under its own leaves: from the top down it would have to be climbed.)
                    double cover = w.provider.hasNoSky || c.block.isWood(w, c.x, c.y, c.z) ? (Scan.exposed(w, c.x, c.y, c.z) ? 0 : 3) : Math.max(0, Scan.top(w, c.x, c.z) - c.y);
                    if (cover > 0 && (opened.contains(Burrow.key(c.x, c.y, c.z)) || opened.contains(Burrow.key(c.x + 1, c.y, c.z)) || opened.contains(Burrow.key(c.x - 1, c.y, c.z))
                        || opened.contains(Burrow.key(c.x, c.y + 1, c.z)) || opened.contains(Burrow.key(c.x, c.y - 1, c.z)) || opened.contains(Burrow.key(c.x, c.y, c.z + 1)) || opened.contains(Burrow.key(c.x, c.y, c.z - 1)))) cover = 0;
                    d += 3D * Math.min(cover, d) + shared(w, c) + (c.block.isWood(w, c.x, c.y, c.z) ? high(w, c) : 0);
                    if (d < best) {
                        best = d;
                        h = c;
                    }
                }
                hits.remove(h);
                // (What was built up to get at a treetop is taken down before the next tree.)
                if (!raised.isEmpty() && h.block.isWood(w, h.x, h.y, h.z) && Math.max(Math.abs(h.x + 0.5D - p.posX), Math.abs(h.z + 0.5D - p.posZ)) > 3) takeDown(0);
                treed = h.block.isWood(w, h.x, h.y, h.z);
                AFTER.put(a, new int[] { w.provider.dimensionId, h.x, h.y, h.z });
                String id = Agent.blockName(h.block);
                // (What nothing carried gets the drops of is not gone to: a pick worn out ends the getting here.)
                if (!Inv.best(p, h.x, h.y, h.z).harvests) {
                    skip.add(Burrow.key(h.x, h.y, h.z));
                    lastWhy = "nothing carried gets the drops of " + id + " (it wants a " + h.block.getHarvestTool(w.getBlockMetadata(h.x, h.y, h.z)) + " of level "
                        + h.block.getHarvestLevel(w.getBlockMetadata(h.x, h.y, h.z)) + ")";
                    continue;
                }
                // (Nor what has lava against it: broken, it would let the lava out on the one who broke it.)
                if (Burrow.lavaBy(w, h.x, h.y, h.z)) {
                    skip.add(Burrow.key(h.x, h.y, h.z));
                    lastWhy = "lava lies against the " + id + " at " + h.x + " " + h.y + " " + h.z + " (left standing: broken, it would let the lava out)";
                    continue;
                }
                worn = Math.max(Inv.WORN, spare);
                Inv.Tool tool = Inv.fit(p, h.x, h.y, h.z, worn);
                if (tool.slot >= 0 && spare > 0 && Inv.left(p.inventory.mainInventory[tool.slot]) <= spare) {
                    ItemStack worn = p.inventory.mainInventory[tool.slot];
                    ended = "the " + worn.getDisplayName() + " is all but worn out (" + Inv.left(worn) + " uses left in it): to be mended, or another brought";
                    break;
                }
                say("going to " + id + " at " + h.x + " " + h.y + " " + h.z + " (" + got + " of " + n + ")");
                grant = built ? new int[] { h.x, h.y, h.z } : null;
                Map<String, Object> r;
                whole = true;
                tooLong = false;
                try {
                    r = approach(h.x, h.y, h.z, 1600, true);
                } finally {
                    whole = false;
                }
                if (ok(r)) {
                    say("breaking " + id + " at " + h.x + " " + h.y + " " + h.z + " (" + got + " of " + n + ")");
                    try {
                        r = dig(h.x, h.y, h.z, true, 0);
                    } catch (Failed e) {
                        r = e.answer;
                    }
                    // (Come to a stand off the middle of its cell, a hair's breadth too far: to the middle, and once more.)
                    String slid = String.valueOf(r.get("error"));
                    if (!ok(r) && (slid.contains("is out of reach") || slid.contains("is both in sight and within")) && ok(reach(h.x, h.y, h.z, 200, 2000, !caught(w, h.x, h.y, h.z, 3)))) try {
                            r = dig(h.x, h.y, h.z, true, 0);
                        } catch (Failed e) {
                            r = e.answer;
                        }
                }
                if (!ok(r)) {
                    skip.add(Burrow.key(h.x, h.y, h.z));
                    lastWhy = String.valueOf(r.get("error"));
                    if (tooLong) {
                        // (Its neighbours are as far off; and after a few such places the rest, farther still, are not tried.)
                        for (Scan.Hit o : hits) if (Math.abs(o.x - h.x) <= 8 && Math.abs(o.y - h.y) <= 8 && Math.abs(o.z - h.z) <= 8) skip.add(Burrow.key(o.x, o.y, o.z));
                        if (++tooFar >= 3) {
                            ended = "no more " + block + " has been seen that could be got in time: " + lastWhy;
                            break;
                        }
                    }
                    continue;
                }
                broken++;
                opened.add(Burrow.key(h.x, h.y, h.z));
                fresh = false;
                tooFar = 0;
                collect(h.x + 0.5D, h.y + 0.5D, h.z + 0.5D, 4.5D, null, 200);
                // (What came to light behind it, or fell into its place, is nearer than what was found at first: a lode is
                // followed, and not left for the next one far off.)
                Sight.near(p());
                Set<Long> listed = new HashSet<>();
                for (Scan.Hit o : hits) listed.add(Burrow.key(o.x, o.y, o.z));
                double mx = near == null ? p().posX : near[0], mz = near == null ? p().posZ : near[2];
                for (Scan.Hit o : Scan.find(w, h.x + 0.5D, h.y + 0.5D, h.z + 0.5D, block, 6, Math.max(y0, h.y - 8), Math.min(y1, h.y + 8), 60, !buried).hits) {
                    long key = Burrow.key(o.x, o.y, o.z);
                    if (skip.contains(key) || listed.contains(key) || Math.abs(o.x + 0.5D - mx) > radius + 1 || Math.abs(o.z + 0.5D - mz) > radius + 1) continue;
                    if (hanging && !hangs(w, o.x, o.y, o.z) || spared(o.x, o.y, o.z) != null) continue; // (told of when all is looked over again)
                    hits.add(o);
                }
            }
            if (treed) takeDown(0);
            if (left > 0 && ended != null) ended += "; " + left + " more were left standing where somebody has built (" + leftWhy + "): taken only with \"built\": true, when the player asked for those";
            Map<String, Object> m = ended == null ? Agent.yes() : Agent.no(ended);
            m.put("got", got);
            m.put("broken", broken);
            if (left > 0) m.put("leftBuilt", left);
            m.put("gained", Inv.gained(before, Inv.totals(p())));
            return m;
        }
    }

    /**
     * Eat of what is carried till fed: each thing to eat taken in hand and eaten, the most filling first, while the
     * hunger has room for it.
     */
    static final class Eat extends Skill {

        private final Spec what;
        private final int upTo;

        Eat(Spec what, int upTo) {
            super("eat");
            this.what = what;
            this.upTo = upTo;
        }

        @Override
        Map<String, Object> run() {
            Map<String, Integer> before = Inv.totals(p());
            int was = p().getFoodStats().getFoodLevel();
            String[] why = new String[1];
            int meals = meals(what, upTo, why);
            String ended = why[0];
            Map<String, Object> m = ended == null || meals > 0 ? Agent.yes() : Agent.no(ended);
            if (ended != null && meals > 0) m.put("note", ended);
            m.put("ate", Inv.gained(Inv.totals(p()), before));
            m.put("food", p().getFoodStats().getFoodLevel());
            m.put("was", was);
            return m;
        }
    }
}
