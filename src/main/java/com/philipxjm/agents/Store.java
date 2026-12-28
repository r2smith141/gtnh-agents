package com.philipxjm.agents;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;

import net.minecraft.inventory.Container;
import net.minecraft.inventory.Slot;
import net.minecraft.item.ItemStack;
import net.minecraft.world.World;

/**
 * A store: the chests standing about a place, and what the agents remember of them. Nothing is known of a chest till
 * one of them has had it open; what was seen then is remembered by them all (as a team tells each other), and that is
 * what says which chest to go to. The taking and the putting are done by hand, in the chest's window.
 */
final class Store {

    private Store() {}

    /** What a chest held when last it was open. */
    static final class Seen {

        final List<ItemStack> stacks = new ArrayList<>();
        int slots, free;
        /** Of drawers, each one; null for a chest. The stacks then hold as many as there are, and no slot is free: the room is for their own kinds alone. */
        Drawers.One[] drawers;
        long when;
        /** What stood there then (another thing standing there now is not what was seen). */
        net.minecraft.block.Block block;
        /** A mark of what it held then: with another mark now, somebody else has been at it, and it is not known any more. */
        int mark;

        int count(Spec what) {
            int n = 0;
            for (ItemStack st : stacks) if (what.matches(st)) n += st.stackSize;
            return n;
        }
    }

    private static final Map<String, Seen> SEEN = new LinkedHashMap<>();
    /** Where the chests remembered stand (whatever the dimension): for a quick no to "is this one of them". */
    private static final java.util.Set<Long> PLACES = new java.util.HashSet<>();

    /** A block was set where a chest is remembered: taken away, or another put in its place. What was seen there is forgotten. */
    static void changed(World w, int x, int y, int z) {
        if (!PLACES.contains(Burrow.key(x, y, z))) return;
        // (Drawers tell of a change at every thing put in or taken out, and are no half of anything: what stands west and north of them is as it was.)
        if (Drawers.is(w.getBlock(x, y, z))) {
            if (SEEN.remove(raw(w, x, y, z)) != null) dirty = true;
            return;
        }
        // (Either half of a double chest: what was seen is kept under the lesser of the two.)
        if (SEEN.remove(raw(w, x, y, z)) != null | SEEN.remove(raw(w, x - 1, y, z)) != null | SEEN.remove(raw(w, x, y, z - 1)) != null) dirty = true;
    }
    private static Spec chests, boxes;

    /** So many chests in a row that there was no way to, and a stow or fetch is over: the rest lie about the same place. */
    private static final int LOST = 6;


    /** The same without drawers: what is put down when all are full, and takes whatever comes. */
    static Spec boxes() {
        chests();
        return boxes;
    }

    /** What counts as a chest unless an order says otherwise: the game's own, whatever a mod calls a chest and keeps things in, and drawers. */
    static Spec chests() {
        if (chests == null) {
            StringBuilder sb = new StringBuilder("minecraft:chest|minecraft:trapped_chest"), drawers = new StringBuilder();
            for (Object o : net.minecraft.block.Block.blockRegistry.getKeys()) {
                String name = String.valueOf(o);
                net.minecraft.block.Block b = net.minecraft.block.Block.getBlockFromName(name);
                if (Drawers.is(b)) {
                    drawers.append('|').append(name);
                    continue;
                }
                if (b == null || name.startsWith("minecraft:") || !name.toLowerCase(java.util.Locale.ROOT).contains("chest")) continue;
                try {
                    if (b.hasTileEntity(0) && net.minecraft.item.Item.getItemFromBlock(b) != null) sb.append('|').append(name);
                } catch (Throwable t) {
                    // A block that cannot say: not a chest.
                }
            }
            boxes = new Spec(sb.toString());
            chests = new Spec(sb.append(drawers).toString());
            AgentLog.info("chests: " + chests);
        }
        return chests;
    }

    private static String raw(World w, int x, int y, int z) {
        return w.provider.dimensionId + ":" + x + ":" + y + ":" + z;
    }

    /**
     * The cell a chest is known by: of the two halves of a double chest, the one of the lesser x or z (one chest, one
     * memory: either half opened shows the same things).
     */
    static int[] home(World w, int x, int y, int z) {
        net.minecraft.block.Block b = w.getBlock(x, y, z);
        if (b instanceof net.minecraft.block.BlockChest) {
            if (w.getBlock(x - 1, y, z) == b) return new int[] { x - 1, y, z };
            if (w.getBlock(x, y, z - 1) == b) return new int[] { x, y, z - 1 };
        }
        return new int[] { x, y, z };
    }

    /** The other half of a double chest known by a cell, or null. */
    private static int[] half(World w, int x, int y, int z) {
        net.minecraft.block.Block b = w.getBlock(x, y, z);
        if (b instanceof net.minecraft.block.BlockChest) {
            if (w.getBlock(x + 1, y, z) == b) return new int[] { x + 1, y, z };
            if (w.getBlock(x, y, z + 1) == b) return new int[] { x, y, z + 1 };
        }
        return null;
    }

    private static String key(World w, int x, int y, int z) {
        int[] h = home(w, x, y, z);
        return raw(w, h[0], h[1], h[2]);
    }

    static Seen seen(World w, int x, int y, int z) {
        int[] at = home(w, x, y, z);
        x = at[0];
        y = at[1];
        z = at[2];
        Seen s = SEEN.get(key(w, x, y, z));
        // (Only to forget by: what it holds now is not told to anyone till an agent has opened it again.)
        if (s != null && (s.block != w.getBlock(x, y, z) || s.mark != mark(w, x, y, z))) {
            SEEN.remove(key(w, x, y, z));
            dirty = true;
            return null;
        }
        return s;
    }

    /** A mark of what the thing at a place holds (0 for what holds nothing that can be told). */
    private static int mark(World w, int x, int y, int z) {
        int[] at = home(w, x, y, z), other = half(w, at[0], at[1], at[2]);
        int h = mark1(w, at[0], at[1], at[2]);
        if (h != 0 && other != null) h = h * 31 + mark1(w, other[0], other[1], other[2]);
        return h;
    }

    private static int mark1(World w, int x, int y, int z) {
        if (Drawers.is(w, x, y, z)) return Drawers.mark(w, x, y, z);
        net.minecraft.tileentity.TileEntity te = w.getTileEntity(x, y, z);
        if (!(te instanceof net.minecraft.inventory.IInventory)) return 0;
        net.minecraft.inventory.IInventory inv = (net.minecraft.inventory.IInventory) te;
        int h = 17 + inv.getSizeInventory();
        for (int i = 0; i < inv.getSizeInventory(); i++) {
            ItemStack st = inv.getStackInSlot(i);
            h = h * 31 + (st == null || st.getItem() == null ? 0 : Spec.key(st).hashCode() * 131 + st.stackSize + (st.hasTagCompound() ? st.getTagCompound().hashCode() : 0));
        }
        return h == 0 ? 1 : h;
    }

    /** An open window looked over: what the thing at a place holds now. */
    static void saw(Agent a, int x, int y, int z) {
        Container c = a.player.openContainer;
        if (c == null || c == a.player.inventoryContainer) return;
        if (Drawers.is(a.player.worldObj, x, y, z)) {
            sawDrawers(a.player.worldObj, x, y, z);
            return;
        }
        Seen s = new Seen();
        for (Object o : c.inventorySlots) {
            Slot slot = (Slot) o;
            if (a.mine(slot) != null) continue;
            s.slots++;
            ItemStack st = slot.getStack();
            if (st == null) s.free++;
            else s.stacks.add(st.copy());
        }
        World w = a.player.worldObj;
        int[] at = home(w, x, y, z), other = half(w, at[0], at[1], at[2]);
        s.when = w.getTotalWorldTime();
        s.block = w.getBlock(at[0], at[1], at[2]);
        s.mark = mark(w, at[0], at[1], at[2]);
        SEEN.put(raw(w, at[0], at[1], at[2]), s);
        PLACES.add(Burrow.key(at[0], at[1], at[2]));
        if (other != null) {
            PLACES.add(Burrow.key(other[0], other[1], other[2]));
            // (What was remembered of the other half by itself, before the two were one chest.)
            SEEN.remove(raw(w, other[0], other[1], other[2]));
        }
        dirty = true;
    }

    /** What is in the drawers at a place, for who has looked into them, or has himself just changed what was known of them. */
    static void sawDrawers(World w, int x, int y, int z) {
        if (!Drawers.is(w, x, y, z)) return;
        Seen s = new Seen();
        s.drawers = Drawers.read(w, x, y, z);
        s.slots = s.drawers.length;
        for (Drawers.One o : s.drawers) if (o.kind != null && o.count > 0) {
            ItemStack st = o.kind.copy();
            st.stackSize = o.count;
            s.stacks.add(st);
        }
        s.when = w.getTotalWorldTime();
        s.block = w.getBlock(x, y, z);
        s.mark = mark(w, x, y, z);
        SEEN.put(raw(w, x, y, z), s);
        PLACES.add(Burrow.key(x, y, z));
        dirty = true;
    }

    // ------------------------------------------------------------------------ what was seen, kept with the world

    private static boolean dirty;
    private static int sinceSaved;

    private static java.io.File file() {
        java.io.File dir = net.minecraftforge.common.DimensionManager.getCurrentSaveRootDirectory();
        return dir == null ? null : new java.io.File(dir, "gtnhagents-store.dat");
    }

    /** What the agents remember of the chests, read back when the server starts. */
    static void load() {
        SEEN.clear();
        PLACES.clear();
        dirty = false;
        java.io.File f = file();
        if (f == null || !f.isFile()) return;
        try (java.io.FileInputStream in = new java.io.FileInputStream(f)) {
            net.minecraft.nbt.NBTTagCompound root = net.minecraft.nbt.CompressedStreamTools.readCompressed(in);
            net.minecraft.nbt.NBTTagList list = root.getTagList("chests", 10);
            for (int i = 0; i < list.tagCount(); i++) {
                net.minecraft.nbt.NBTTagCompound c = list.getCompoundTagAt(i);
                Seen s = new Seen();
                s.slots = c.getInteger("slots");
                s.free = c.getInteger("free");
                s.when = c.getLong("when");
                s.mark = c.getInteger("mark");
                s.block = net.minecraft.block.Block.getBlockFromName(c.getString("block"));
                net.minecraft.nbt.NBTTagList stacks = c.getTagList("stacks", 10);
                for (int j = 0; j < stacks.tagCount(); j++) {
                    ItemStack st = ItemStack.loadItemStackFromNBT(stacks.getCompoundTagAt(j));
                    if (st != null) s.stacks.add(st);
                }
                if (c.hasKey("drawers")) {
                    net.minecraft.nbt.NBTTagList drawers = c.getTagList("drawers", 10);
                    s.drawers = new Drawers.One[drawers.tagCount()];
                    for (int j = 0; j < s.drawers.length; j++) {
                        net.minecraft.nbt.NBTTagCompound d = drawers.getCompoundTagAt(j);
                        Drawers.One o = s.drawers[j] = new Drawers.One();
                        o.kind = d.hasKey("kind") ? ItemStack.loadItemStackFromNBT(d.getCompoundTag("kind")) : null;
                        if (o.kind == null) continue;
                        o.count = d.getInteger("count");
                        o.room = d.getInteger("room");
                        if (o.count <= 0) continue;
                        ItemStack st = o.kind.copy();
                        st.stackSize = o.count;
                        s.stacks.add(st);
                    }
                }
                String[] at = c.getString("at").split(":");
                if (s.block == null || at.length != 4) continue;
                SEEN.put(c.getString("at"), s);
                PLACES.add(Burrow.key(Integer.parseInt(at[1]), Integer.parseInt(at[2]), Integer.parseInt(at[3])));
            }
            AgentLog.info("store: " + SEEN.size() + " chests remembered");
        } catch (Throwable e) {
            AgentLog.error("reading what the chests held", e);
        }
    }

    /** Written when there is something new: every minute or so (call each tick), and with 'now' at once. */
    static void save(boolean now) {
        if (!dirty || !now && ++sinceSaved < 1200) return;
        sinceSaved = 0;
        dirty = false;
        java.io.File f = file();
        if (f == null) return;
        try {
            net.minecraft.nbt.NBTTagList list = new net.minecraft.nbt.NBTTagList();
            for (Map.Entry<String, Seen> e : SEEN.entrySet()) {
                Seen s = e.getValue();
                net.minecraft.nbt.NBTTagCompound c = new net.minecraft.nbt.NBTTagCompound();
                c.setString("at", e.getKey());
                c.setInteger("slots", s.slots);
                c.setInteger("free", s.free);
                c.setLong("when", s.when);
                c.setInteger("mark", s.mark);
                c.setString("block", String.valueOf(net.minecraft.block.Block.blockRegistry.getNameForObject(s.block)));
                net.minecraft.nbt.NBTTagList stacks = new net.minecraft.nbt.NBTTagList();
                // (A stack is written with a number up to 127: so of drawers each is written with its own.)
                if (s.drawers == null) for (ItemStack st : s.stacks) stacks.appendTag(st.writeToNBT(new net.minecraft.nbt.NBTTagCompound()));
                c.setTag("stacks", stacks);
                if (s.drawers != null) {
                    net.minecraft.nbt.NBTTagList drawers = new net.minecraft.nbt.NBTTagList();
                    for (Drawers.One o : s.drawers) {
                        net.minecraft.nbt.NBTTagCompound d = new net.minecraft.nbt.NBTTagCompound();
                        if (o.kind != null) d.setTag("kind", o.kind.writeToNBT(new net.minecraft.nbt.NBTTagCompound()));
                        d.setInteger("count", o.count);
                        d.setInteger("room", o.room);
                        drawers.appendTag(d);
                    }
                    c.setTag("drawers", drawers);
                }
                list.appendTag(c);
            }
            net.minecraft.nbt.NBTTagCompound root = new net.minecraft.nbt.NBTTagCompound();
            root.setTag("chests", list);
            try (java.io.FileOutputStream out = new java.io.FileOutputStream(f)) {
                net.minecraft.nbt.CompressedStreamTools.writeCompressed(root, out);
            }
        } catch (Throwable e) {
            AgentLog.error("writing what the chests held", e);
        }
    }

    /** A look into the chests about a place: those no one has opened yet (or all of them), one after another. */
    static final class Look extends Skill {

        private final double[] near;
        private final int radius;
        private final Spec in;
        private final boolean all;

        Look(double[] near, int radius, Spec in, boolean all) {
            super("store");
            this.near = near;
            this.radius = radius;
            this.in = in;
            this.all = all;
        }

        @Override
        Map<String, Object> run() {
            World w = w();
            double[] c = near != null ? near : new double[] { p().posX, p().posY, p().posZ };
            int opened = 0;
            List<String> notes = new ArrayList<>();
            for (Scan.Hit h : about(w, c, radius, in)) {
                if (!all && seen(w, h.x, h.y, h.z) != null) continue;
                say("looking into the chest at " + h.x + " " + h.y + " " + h.z);
                try {
                    open(h.x, h.y, h.z);
                    opened++;
                    shut();
                } catch (Failed e) {
                    notes.add("the chest at " + h.x + " " + h.y + " " + h.z + ": " + e.answer.get("error"));
                }
            }
            Map<String, Object> m = told(w, c, radius, in);
            m.put("opened", opened);
            if (!notes.isEmpty()) m.put("notes", notes);
            return m;
        }
    }

    /** The chests about a place, the nearest to it first. */
    static List<Scan.Hit> about(World w, double[] c, int radius, Spec in) {
        int y = Terrain.floor(c[1]);
        List<Scan.Hit> hits = new ArrayList<>(Scan.find(w, c[0], c[1], c[2], in, radius, y - 12, y + 12, 128, false).hits);
        Collections.sort(hits);
        // A double chest once, by its nearer half.
        java.util.Set<Long> had = new java.util.HashSet<>();
        for (java.util.Iterator<Scan.Hit> it = hits.iterator(); it.hasNext();) {
            Scan.Hit h = it.next();
            int[] at = home(w, h.x, h.y, h.z);
            if (!had.add(Burrow.key(at[0], at[1], at[2]))) it.remove();
        }
        return hits;
    }

    /** What is remembered of the chests about a place: each one's, and the sum. */
    static Map<String, Object> told(World w, double[] c, int radius, Spec in) {
        Map<String, Integer> all = new TreeMap<>();
        List<Object> each = new ArrayList<>();
        int unseen = 0, free = 0;
        for (Scan.Hit h : about(w, c, radius, in)) {
            Seen s = seen(w, h.x, h.y, h.z);
            Map<String, Object> e = new LinkedHashMap<>();
            e.put("at", new int[] { h.x, h.y, h.z });
            if (s == null) {
                unseen++;
                e.put("seen", false);
            } else {
                Map<String, Integer> has = new TreeMap<>();
                for (ItemStack st : s.stacks) {
                    String k = Spec.key(st);
                    has.merge(k, st.stackSize, Integer::sum);
                    all.merge(k, st.stackSize, Integer::sum);
                }
                e.put("free", s.free);
                e.put("holds", has);
                if (s.drawers != null) {
                    List<Object> drawers = new ArrayList<>();
                    for (Drawers.One o : s.drawers) {
                        Map<String, Object> d = new LinkedHashMap<>();
                        d.put("kind", o.kind == null ? null : Spec.key(o.kind));
                        if (o.kind != null) {
                            d.put("count", o.count);
                            d.put("room", o.room);
                        }
                        drawers.add(d);
                    }
                    e.put("drawers", drawers);
                }
                free += s.free;
            }
            each.add(e);
        }
        Map<String, Object> m = Agent.yes();
        m.put("chests", each.size());
        m.put("notOpenedYet", unseen);
        m.put("freeSlots", free);
        m.put("holds", all);
        m.put("each", each);
        return m;
    }

    /**
     * Fetch things out of the chests about a place: for each kind the chests remembered to hold it (the fullest
     * first), then those no one has opened yet; opened, and taken from, till there is enough.
     */
    static final class Fetch extends Drawers.Hands {

        private final List<Tend.Move> takes;
        private final double[] near;
        private final int radius;
        private final Spec in;

        Fetch(List<Tend.Move> takes, double[] near, int radius, Spec in) {
            super("fetch");
            this.takes = takes;
            this.near = near;
            this.radius = radius;
            this.in = in;
        }

        @Override
        Map<String, Object> run() {
            final World w = w();
            double[] c = near != null ? near : new double[] { p().posX, p().posY, p().posZ };
            Map<String, Integer> before = Inv.totals(p());
            List<Scan.Hit> chests = about(w, c, radius, in);
            if (chests.isEmpty()) throw new Failed("no chest within " + radius + " blocks of " + Agent.r(c[0]) + " " + Agent.r(c[1]) + " " + Agent.r(c[2]));
            List<String> notes = new ArrayList<>();
            int opened = 0;
            boolean full = false, lacks = false;
            for (final Tend.Move t : takes) {
                int got = 0, passed = notes.size();
                List<Scan.Hit> order = new ArrayList<>();
                for (Scan.Hit h : chests) {
                    Seen s = seen(w, h.x, h.y, h.z);
                    if (s == null || s.count(t.what) > 0) order.add(h);
                }
                Collections.sort(order, new Comparator<Scan.Hit>() {

                    @Override
                    public int compare(Scan.Hit a, Scan.Hit b) {
                        Seen sa = seen(w, a.x, a.y, a.z), sb = seen(w, b.x, b.y, b.z);
                        return Integer.compare(sb == null ? 0 : sb.count(t.what), sa == null ? 0 : sa.count(t.what));
                    }
                });
                for (Scan.Hit h : order) {
                    if (got >= t.count || noWay >= LOST) break;
                    say("fetching " + t.what + " from the chest at " + h.x + " " + h.y + " " + h.z + " (" + got + (t.count == Tend.ALL ? "" : " of " + t.count) + ")");
                    if (Drawers.is(w, h.x, h.y, h.z)) {
                        int had = Inv.count(p(), t.what);
                        try {
                            // (Again if somebody else was at them meanwhile: what they hold is then not known, and looked for anew.)
                            for (int tries = 0; tries < 4; tries++) {
                                if (seen(w, h.x, h.y, h.z) == null) {
                                    open(h.x, h.y, h.z);
                                    shut();
                                }
                                Seen s = seen(w, h.x, h.y, h.z);
                                int still = t.count == Tend.ALL ? Tend.ALL : t.count - got - (Inv.count(p(), t.what) - had);
                                if (still <= 0 || s != null && s.count(t.what) == 0) break;
                                if (s == null) continue;
                                if (tries == 0) opened++;
                                pull(h.x, h.y, h.z, t.what, still);
                                if (seen(w, h.x, h.y, h.z) != null) break;
                            }
                        } catch (Failed e) {
                            notes.add("the drawers at " + h.x + " " + h.y + " " + h.z + ": " + e.answer.get("error"));
                        }
                        int came = Inv.count(p(), t.what) - had;
                        got += came;
                        if (came == 0 && Inv.freeSlots(p()) == 0) {
                            full = true;
                            break;
                        }
                        continue;
                    }
                    try {
                        open(h.x, h.y, h.z);
                    } catch (Failed e) {
                        notes.add("the chest at " + h.x + " " + h.y + " " + h.z + ": " + e.answer.get("error"));
                        continue;
                    }
                    opened++;
                    int came = take(t.what, t.count == Tend.ALL ? Tend.ALL : t.count - got, -1);
                    got += came;
                    shut();
                    if (came == 0 && Inv.freeSlots(p()) == 0) {
                        full = true;
                        break;
                    }
                }
                // (A chest passed over is no failure if the others had enough; of "all" nobody knows then what is left in it.)
                if (t.count == Tend.ALL ? got == 0 || notes.size() > passed : got < t.count) lacks = true;
                if (t.count == Tend.ALL ? got == 0 : got < t.count) notes.add("got " + got + (t.count == Tend.ALL ? "" : " of " + t.count) + " " + t.what);
            }
            Map<String, Object> m = !lacks ? Agent.yes()
                : Agent.no((full ? "no room is left to carry more: " : "the chests about hold no more: ") + String.join("; ", notes));
            if (!lacks && !notes.isEmpty()) m.put("note", String.join("; ", notes));
            m.put("got", Inv.gained(before, Inv.totals(p())));
            m.put("opened", opened);
            return m;
        }
    }

    /**
     * Put what is carried away into the chests about a place: each kind into a chest remembered to hold it already,
     * then into one with room, then into one no one has opened yet.
     */
    static final class Stow extends Drawers.Hands {

        private final List<Spec> what;
        private final Spec except;
        private final double[] near;
        private final int radius;
        private final Spec in;
        /** Whether empty drawers may be begun: the order names the drawers, and what goes into them. */
        private final boolean begin;

        /** 'what' empty: all that stacks (tools, buckets and books are kept), but for 'except'. 'named': the order says itself what counts as a chest. */
        Stow(List<Spec> what, Spec except, double[] near, int radius, Spec in, boolean named) {
            super("stow");
            this.what = what;
            this.except = except;
            this.near = near;
            this.radius = radius;
            this.in = in;
            this.begin = named && !what.isEmpty();
        }

        private boolean goes(ItemStack st) {
            if (st == null) return false;
            if (except != null && except.matches(st)) return false;
            if (what.isEmpty()) return st.getMaxStackSize() > 1;
            for (Spec s : what) if (s.matches(st)) return true;
            return false;
        }

        private int left() {
            int n = 0;
            for (ItemStack st : p().inventory.mainInventory) if (goes(st)) n += st.stackSize;
            return n;
        }

        @Override
        Map<String, Object> run() {
            final World w = w();
            double[] c = near != null ? near : new double[] { p().posX, p().posY, p().posZ };
            Map<String, Integer> before = Inv.totals(p());
            int all = left();
            if (all == 0) {
                Map<String, Object> m = Agent.yes();
                m.put("put", new LinkedHashMap<String, Integer>());
                m.put("note", "nothing of that is carried");
                return m;
            }
            List<Scan.Hit> chests = about(w, c, radius, in);
            if (chests.isEmpty()) throw new Failed("no chest within " + radius + " blocks of " + Agent.r(c[0]) + " " + Agent.r(c[1]) + " " + Agent.r(c[2]));
            // (Drawers before chests: what they are for is out of the chests' way there.)
            chests.sort(Comparator.comparing(h -> !Drawers.is(w, h.x, h.y, h.z)));
            // Three rounds: chests that hold a kind carried, chests with room, chests not opened yet.
            java.util.Set<Long> done = new java.util.HashSet<>();
            int opened = 0;
            Failed shut = null;
            // (Like to like is for the kinds a chest holds: it may yet have room for the others, in the next round.)
            for (int round = 0; round < 3 && left() > 0; round++) for (Scan.Hit h : chests) {
                if (left() == 0 || noWay >= LOST) break;
                if (done.contains(Burrow.key(h.x, h.y, h.z))) continue;
                Seen s = seen(w, h.x, h.y, h.z);
                if (Drawers.is(w, h.x, h.y, h.z)) {
                    if (round == 0 ? s == null || !drawn(s) : round == 1 || s != null) continue;
                    say("stowing in the drawers at " + h.x + " " + h.y + " " + h.z + " (" + left() + " things left)");
                    try {
                        if (s == null) {
                            done.add(Burrow.key(h.x, h.y, h.z));
                            open(h.x, h.y, h.z);
                            shut();
                            s = seen(w, h.x, h.y, h.z);
                            if (s == null || !drawn(s)) continue;
                        }
                        push(h.x, h.y, h.z, this::goes, begin);
                        opened++;
                    } catch (Failed e) {
                        shut = e;
                        if (noWay > 0) done.add(Burrow.key(h.x, h.y, h.z));
                    }
                    continue;
                }
                boolean fits;
                if (round == 0) fits = s != null && shares(s);
                else if (round == 1) fits = s != null && s.free > 0;
                else fits = s == null;
                if (!fits) continue;
                if (round > 0) done.add(Burrow.key(h.x, h.y, h.z));
                say("stowing in the chest at " + h.x + " " + h.y + " " + h.z + " (" + left() + " things left)");
                try {
                    open(h.x, h.y, h.z);
                } catch (Failed e) {
                    shut = e;
                    // (No way in this round is no way in the next.)
                    if (noWay > 0) done.add(Burrow.key(h.x, h.y, h.z));
                    continue;
                }
                opened++;
                int[] own = owns();
                // (In the first round only the kinds the chest holds: like to like.)
                for (int i = 0; i < 36; i++) {
                    if (own[i] < 0) continue;
                    ItemStack st = in(own[i]);
                    if (!goes(st)) continue;
                    if (round == 0 && !holds(seen(w, h.x, h.y, h.z), st)) continue;
                    click(own[i], 0, 1);
                }
                shut();
            }
            // (None could be come to: that is the news, not that they are full.)
            if (opened == 0 && shut != null) throw shut;
            // All of them full, and a chest carried: it is put down by one of them, and filled.
            int[] added = null;
            if (left() > 0 && noWay < LOST && Inv.slot(p(), box()) >= 0 && (added = another(chests)) != null) {
                open(added[0], added[1], added[2]);
                opened++;
                int[] own = owns();
                for (int i = 0; i < 36; i++) if (own[i] >= 0 && goes(in(own[i]))) click(own[i], 0, 1);
                shut();
            }
            int left = left();
            Map<String, Object> m = left == 0 ? Agent.yes() : Agent.no("no room in the chests about for " + left + " of the " + all + " things (" + chests.size() + " chests)" + (added == null ? ": carry a chest and it is put down beside one the agents put there, or name another place" : ""));
            m.put("put", Inv.gained(Inv.totals(p()), before));
            m.put("opened", opened);
            if (added != null) m.put("newChest", added);
            return m;
        }

        /**
         * A carried chest put down beside one the agents put there, where nobody's way is shut by it; where, or null.
         * (Not beside a player's: the two would be one chest. Nor in a place of theirs.)
         */
        private int[] another(List<Scan.Hit> chests) {
            World w = w();
            if (Drawers.is(net.minecraft.block.Block.getBlockFromItem(p().inventory.mainInventory[Inv.slot(p(), box())].getItem()))) return null;
            for (Scan.Hit h : chests) for (int f = 2; f < 6 && Built.placed(w, h.x, h.y, h.z); f++) {
                int x = h.x + FX[f], y = h.y, z = h.z + FZ[f];
                if (!gives(w, x, y, z) || w.getBlock(x, y, z)
                    .getMaterial()
                    .isLiquid() || !w.getBlock(x, y - 1, z)
                        .isNormalCube(w, x, y - 1, z)
                    || !w.isAirBlock(x, y + 1, z) || cuts(w, x, y, z) || Built.others(w, x, y, z) || joins(w, x, y, z)) continue;
                try {
                    if (ok(place(x, y, z, box(), -1))) return new int[] { x, y, z };
                } catch (Failed e) {
                    // The next place, then.
                }
            }
            return null;
        }

        /** Whether a chest in a cell would touch one that is not the agents' own (or may: a side of it not seen). */
        private boolean joins(World w, int x, int y, int z) {
            for (int f = 2; f < 6; f++) {
                int nx = x + FX[f], nz = z + FZ[f];
                net.minecraft.block.Block b = com.philipxjm.agents.sight.Sight.block(w, nx, y, nz);
                if (b == null || b instanceof net.minecraft.block.BlockChest && !Built.placed(w, nx, y, nz)) return true;
            }
            return false;
        }

        /** Whether a block in a cell would part the free cells round it from each other, or stand before a door. */
        private boolean cuts(World w, int x, int y, int z) {
            int[] rx = { 1, 1, 0, -1, -1, -1, 0, 1 }, rz = { 0, 1, 1, 1, 0, -1, -1, -1 };
            int parts = 0;
            for (int i = 0; i < 8; i++) {
                boolean here = free(w, x + rx[i], y, z + rz[i]), next = free(w, x + rx[(i + 1) % 8], y, z + rz[(i + 1) % 8]);
                if (here && !next) parts++;
                if (w.getBlock(x + rx[i], y, z + rz[i]) instanceof net.minecraft.block.BlockDoor) return true;
            }
            return parts > 1;
        }

        private boolean free(World w, int x, int y, int z) {
            return !w.getBlock(x, y, z)
                .getMaterial()
                .blocksMovement() && !w.getBlock(x, y + 1, z)
                    .getMaterial()
                    .blocksMovement();
        }

        /** What is put down as one more: a chest. (Drawers are not in it: where they stand is for the one who plans the store.) */
        private Spec box() {
            return in == chests() ? boxes() : in;
        }

        /** Whether one of the drawers would take something that is to go. */
        private boolean drawn(Seen s) {
            if (s.drawers == null) return false;
            for (ItemStack st : p().inventory.mainInventory) if (goes(st) && Drawers.takes(s.drawers, st)) return true;
            if (begin) for (Drawers.One o : s.drawers) if (o.kind == null) return true;
            return false;
        }

        private boolean shares(Seen s) {
            for (ItemStack st : p().inventory.mainInventory) if (goes(st) && holds(s, st)) return true;
            return false;
        }

        private boolean holds(Seen s, ItemStack kind) {
            if (s == null) return false;
            for (ItemStack st : s.stacks) if (st.isItemEqual(kind) && (st.stackSize < st.getMaxStackSize() || s.free > 0)) return true;
            return false;
        }
    }
}
