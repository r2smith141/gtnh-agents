package com.philipxjm.agents;

import java.lang.reflect.Method;
import java.util.HashMap;
import java.util.Map;
import java.util.function.Predicate;

import net.minecraft.block.Block;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.inventory.Slot;
import net.minecraft.item.ItemStack;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.util.MovingObjectPosition;
import net.minecraft.util.Vec3;
import net.minecraft.world.IBlockAccess;
import net.minecraft.world.World;

/**
 * Drawers (Storage Drawers) as a part of the store, by the clicks a player makes at them. A drawer has no window to
 * take from: a right click on its front puts in what is in hand, a second one soon after all of that kind that is
 * carried; a left click takes one out, or a stack while crouching. A player's game tells the server of that left click
 * by a message of the mod's own, so here the thing it is told is called, for an agent whose arm reaches the front and
 * who has it in sight. What is in one is known as with a chest: once an agent has looked into its window (a crouching
 * click with an empty hand, which only shows), and till somebody else has been at it.
 * The mod is found as it stands on the server; without it there are no drawers.
 */
final class Drawers {

    private Drawers() {}

    /** One drawer of a block, as it was last seen: its kind (null: empty, for whatever comes first), how many, room for how many more. */
    static final class One {

        ItemStack kind;
        int count, room;
    }

    private static final String MOD = "com.jaquadro.minecraft.storagedrawers.";

    private static boolean looked;
    private static Class<?> block, tile, shows;
    private static Method side, turned, sealed, many, there, one, at, clicked, kindOf, countOf, roomOf;

    private static boolean here() {
        if (looked) return block != null;
        looked = true;
        try {
            Class<?> b = Class.forName(MOD + "block.BlockDrawers"), t = Class.forName(MOD + "block.tile.TileEntityDrawers"), d = Class.forName(MOD + "api.storage.IDrawer");
            side = t.getMethod("getDirection");
            turned = t.getMethod("getRotation");
            sealed = t.getMethod("isSealed");
            many = t.getMethod("getDrawerCount");
            there = t.getMethod("isDrawerEnabled", int.class);
            one = t.getMethod("getDrawer", int.class);
            clicked = t.getMethod("onBlockClicked", EntityPlayer.class, int.class, float.class, float.class, float.class, boolean.class, boolean.class);
            at = b.getMethod("getDrawerSlot", int.class, int.class, float.class, float.class, float.class);
            kindOf = d.getMethod("getStoredItemPrototype");
            countOf = d.getMethod("getStoredItemCount");
            roomOf = d.getMethod("getRemainingCapacity");
            shows = Class.forName(MOD + "inventory.SlotStorage");
            tile = t;
            block = b;
        } catch (ClassNotFoundException e) {
            // Not on this server.
        } catch (ReflectiveOperationException | LinkageError e) {
            AgentLog.error("drawers are of a sort not known here, and are left alone", e);
        }
        return block != null;
    }

    private static Object call(Method m, Object on, Object... with) {
        try {
            return m.invoke(on, with);
        } catch (ReflectiveOperationException e) {
            throw new IllegalStateException("the drawers' " + m.getName(), e);
        }
    }

    static boolean is(Block b) {
        return b != null && here() && block.isInstance(b);
    }

    private static TileEntity tile(IBlockAccess w, int x, int y, int z) {
        if (!is(w.getBlock(x, y, z))) return null;
        TileEntity te = w.getTileEntity(x, y, z);
        return tile.isInstance(te) ? te : null;
    }

    static boolean is(IBlockAccess w, int x, int y, int z) {
        return tile(w, x, y, z) != null;
    }

    /** Taped shut, to be carried away full: a crouching click would take the tape off. */
    static boolean taped(IBlockAccess w, int x, int y, int z) {
        TileEntity te = tile(w, x, y, z);
        return te != null && (Boolean) call(sealed, te);
    }

    /**
     * Whether a place of an open window is one that shows a drawer. It only shows: what the mouse lays into an empty
     * one is gone, for the window takes it from the hand and gives it to nobody.
     */
    static boolean shows(Slot slot) {
        return slot != null && here() && shows.isInstance(slot);
    }

    static final String SHOWS = "a drawer's window only shows what is in it, and what is laid into it there is lost: 'fetch' takes out, 'stow' puts in";

    /**
     * What is in the drawers of a block. Only for whoever has their window open, or knew it a moment ago and has taken out or
     * put in himself since.
     */
    static One[] read(World w, int x, int y, int z) {
        TileEntity te = tile(w, x, y, z);
        if (te == null) return new One[0];
        One[] all = new One[(Integer) call(many, te)];
        for (int i = 0; i < all.length; i++) {
            One o = all[i] = new One();
            Object d = (Boolean) call(there, te, i) ? call(one, te, i) : null;
            ItemStack kind = d == null ? null : (ItemStack) call(kindOf, d);
            if (kind == null || kind.getItem() == null) continue;
            o.kind = kind.copy();
            o.kind.stackSize = 1;
            o.count = (Integer) call(countOf, d);
            o.room = Math.max(0, (Integer) call(roomOf, d));
        }
        return all;
    }

    /** A mark of what they hold (as of a chest, {@link Store}: only to know by that somebody has been at them). */
    static int mark(World w, int x, int y, int z) {
        int h = 23;
        for (One o : read(w, x, y, z)) h = h * 31 + (o.kind == null ? 0 : (Spec.key(o.kind).hashCode() * 131 + o.count) * 31 + o.room + (o.kind.hasTagCompound() ? o.kind.getTagCompound().hashCode() : 0));
        return h == 0 ? 1 : h;
    }

    private static boolean same(ItemStack a, ItemStack b) {
        return a != null && b != null && a.isItemEqual(b) && ItemStack.areItemStackTagsEqual(a, b);
    }

    /** What is not put into drawers: the mod's own things. A key or an upgrade clicked on one does what it is for. */
    private static boolean theirsAlone(ItemStack st) {
        return String.valueOf(net.minecraft.item.Item.itemRegistry.getNameForObject(st.getItem()))
            .startsWith("StorageDrawers");
    }

    /** Whether one of them is known to be for a kind and has room: there it goes before all chests. */
    static boolean takes(One[] all, ItemStack kind) {
        if (kind == null || theirsAlone(kind)) return false;
        for (One o : all) if (o.room > 0 && same(o.kind, kind)) return true;
        return false;
    }

    /** Where on a front is tried, in sixteenths as a click is told: well inside each half first. */
    private static final double[] ON = { 0.25D, 0.75D, 0.5D, 0.125D, 0.875D };

    /** The places on the front of the block that are drawer i's, as parts of the block. */
    private static java.util.List<double[]> places(World w, int x, int y, int z, int i) {
        TileEntity te = tile(w, x, y, z);
        java.util.List<double[]> out = new java.util.ArrayList<>();
        if (te == null) return out;
        Block b = w.getBlock(x, y, z);
        b.setBlockBoundsBasedOnState(w, x, y, z);
        int f = (Integer) call(side, te), axis = f >> 1;
        double[] low = { b.getBlockBoundsMinY(), b.getBlockBoundsMinZ(), b.getBlockBoundsMinX() }, high = { b.getBlockBoundsMaxY(), b.getBlockBoundsMaxZ(), b.getBlockBoundsMaxX() };
        for (double u : ON) for (double v : ON) {
            double[] c = new double[3];     // (y, z, x: by axis, as the sides are numbered)
            c[axis] = (f & 1) == 1 ? high[axis] : low[axis];
            c[(axis + 1) % 3] = u;
            c[(axis + 2) % 3] = v;
            if ((Integer) call(at, b, f, call(turned, te), (float) c[2], (float) c[0], (float) c[1]) == i) out.add(new double[] { c[2], c[0], c[1] });
        }
        return out;
    }

    /** When each agent last put something in where: a second click within half a second is a double one. */
    private static final Map<String, Long> LAST = new HashMap<>();
    private static final int DOUBLE = 10;

    /** The hands for it. */
    abstract static class Hands extends Skill {

        Hands(String what) {
            super(what);
        }

        private static String name(int x, int y, int z) {
            return "the drawers at " + x + " " + y + " " + z;
        }

        /** Come to where the front of the drawers can be clicked. */
        private void before(int x, int y, int z) {
            World w = w();
            mustHaveSeen(x, y, z);
            shut();
            if (taped(w, x, y, z)) throw new Failed(name(x, y, z) + " are taped shut");
            TileEntity te = tile(w, x, y, z);
            if (te == null) throw new Failed("there are no drawers at " + x + " " + y + " " + z);
            int f = (Integer) call(side, te);
            Map<String, Object> r = approachFace(x, y, z, f, -1, noWay < 2 ? 1200 : 600);
            if (!ok(r) && noWay < 2) r = travel(Pathfinder.reach(p(), x, y, z, false, f, -1), x + 0.5D, (double) y, z + 0.5D, "the front of " + name(x, y, z), 2400);
            if (!ok(r)) {
                noWay++;
                throw new Failed(r);
            }
            noWay = 0;
            land();
        }

        /** The eyes on drawer i of the block. */
        private MovingObjectPosition aim(int x, int y, int z, int i) {
            TileEntity te = tile(w(), x, y, z);
            if (te == null) throw new Failed("there are no drawers at " + x + " " + y + " " + z + " any more");
            String[] why = new String[1];
            MovingObjectPosition hit = Agent.front(w(), a.eye(), x, y, z, a.reach(), (Integer) call(side, te), places(w(), x, y, z, i), why);
            if (hit == null) throw new Failed("drawer " + (i + 1) + " of " + name(x, y, z) + " cannot be clicked from here: " + why[0]);
            a.look(hit.hitVec.xCoord, hit.hitVec.yCoord, hit.hitVec.zCoord);
            return hit;
        }

        /** One drawer as it is remembered, or null once somebody else has been at the block. */
        private One known(int x, int y, int z, int i) {
            Store.Seen s = Store.seen(w(), x, y, z);
            return s == null || s.drawers == null || i >= s.drawers.length ? null : s.drawers[i];
        }

        private int many(int x, int y, int z) {
            Store.Seen s = Store.seen(w(), x, y, z);
            return s == null || s.drawers == null ? 0 : s.drawers.length;
        }

        /** Take a kind out of the drawers of a block that is remembered: so many, or till no more is there or can be carried. */
        final void pull(int x, int y, int z, Spec what, int want) {
            before(x, y, z);
            int got = 0;
            for (int i = 0; i < many(x, y, z); i++) while (got < want) {
                One o = known(x, y, z, i);
                if (o == null || o.kind == null || o.count <= 0 || !what.matches(o.kind)) break;
                MovingObjectPosition hit = aim(x, y, z, i);
                pause(2);
                // (Looked at again: that was two ticks ago, and somebody else may have been at it.)
                o = known(x, y, z, i);
                TileEntity te = tile(w(), x, y, z);
                if (o == null || te == null || o.kind == null || o.count <= 0 || !what.matches(o.kind)) break;
                int most = Math.min(o.kind.getMaxStackSize(), o.count), room = Inv.room(p(), o.kind), had = carriedOf(o.kind);
                // (What there is no room for would fall down before it.)
                if (room <= 0) return;
                boolean whole = want - got >= most && room >= most, down = p().isSneaking();
                if (whole != down) Packets.entityAction(a.handler, whole ? Packets.SNEAK : Packets.UNSNEAK);
                try {
                    call(clicked, te, p(), hit.sideHit, (float) (hit.hitVec.xCoord - x), (float) (hit.hitVec.yCoord - y), (float) (hit.hitVec.zCoord - z), false, false);
                } finally {
                    if (whole != down) Packets.entityAction(a.handler, down ? Packets.SNEAK : Packets.UNSNEAK);
                }
                Packets.swing(a.handler);
                Store.sawDrawers(w(), x, y, z);
                int came = carriedOf(o.kind) - had;
                if (came <= 0) throw new Failed("a click on " + name(x, y, z) + " gave nothing: they may be somebody's own");
                got += came;
            }
        }

        /**
         * Put what is carried into the drawers of a block that is remembered: each kind that 'goes' into the drawer that is
         * for it, as long as there is room. Into an empty one, which is for that kind from then on, only with 'begin'.
         */
        final void push(int x, int y, int z, Predicate<ItemStack> goes, boolean begin) {
            before(x, y, z);
            for (int round = 0; round < (begin ? 2 : 1); round++) for (int i = 0; i < many(x, y, z); i++) for (int tries = 0; tries < 36; tries++) {
                One o = known(x, y, z, i);
                if (o == null || (o.kind == null) != (round == 1) || o.kind != null && o.room <= 0) break;
                int slot = -1;
                ItemStack[] inv = p().inventory.mainInventory;
                for (int s = 0; s < 36 && slot < 0; s++) if (inv[s] != null && goes.test(inv[s]) && !theirsAlone(inv[s]) && (o.kind == null ? !kept(x, y, z, inv[s]) : same(o.kind, inv[s]))) slot = s;
                if (slot < 0) break;
                ItemStack kind = inv[slot].copy();
                String key = a.name + ":" + w().provider.dimensionId + ":" + x + ":" + y + ":" + z;
                Long last = LAST.get(key);
                for (int n = 0; n < DOUBLE && last != null && Math.abs(w().getTotalWorldTime() - last) <= DOUBLE; n++) pause();
                Inv.hold(a, slot);
                aim(x, y, z, i);
                pause(2);
                int had = carriedOf(kind);
                // (All of a kind goes or none, by the words of the order: so what the second click takes along is meant to go, too.)
                if (!right(x, y, z, i, kind, true)) break;
                if (carriedOf(kind) > 0) {
                    pause(3);
                    One now = known(x, y, z, i);
                    if (now != null && same(now.kind, kind) && now.room > 0) right(x, y, z, i, kind, false);
                }
                if (LAST.size() > 256) LAST.clear();
                LAST.put(key, w().getTotalWorldTime());
                if (carriedOf(kind) >= had) throw new Failed("a click on " + name(x, y, z) + " put nothing in: they may be somebody's own");
            }
        }

        /** Whether another drawer of the block is for a kind already. */
        private boolean kept(int x, int y, int z, ItemStack kind) {
            for (int i = 0; i < many(x, y, z); i++) {
                One o = known(x, y, z, i);
                if (o != null && same(o.kind, kind)) return true;
            }
            return false;
        }

        /** A right click on drawer i, not crouching; with 'held' only if the kind is in hand. False: it was not made, as things are not as they were known to be. */
        private boolean right(int x, int y, int z, int i, ItemStack kind, boolean held) {
            EntityPlayerMP p = p();
            ItemStack hand = p.inventory.getCurrentItem();
            One o = known(x, y, z, i);
            if (o == null || o.kind != null && !same(o.kind, kind) || held && !same(hand, kind) || !held && hand != null && !same(hand, kind)) return false;
            MovingObjectPosition hit = aim(x, y, z, i);
            boolean down = p.isSneaking();
            if (down) Packets.entityAction(a.handler, Packets.UNSNEAK);
            try {
                Packets.place(a.handler, x, y, z, hit.sideHit, hand, (float) (hit.hitVec.xCoord - x), (float) (hit.hitVec.yCoord - y), (float) (hit.hitVec.zCoord - z));
            } finally {
                if (down) Packets.entityAction(a.handler, Packets.SNEAK);
            }
            Packets.swing(a.handler);
            Store.sawDrawers(w(), x, y, z);
            return true;
        }
    }
}
