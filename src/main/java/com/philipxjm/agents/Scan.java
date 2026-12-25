package com.philipxjm.agents;

import com.philipxjm.agents.sight.Sight;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import net.minecraft.block.Block;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.ItemStack;
import net.minecraft.world.World;

/**
 * Where the blocks of a kind are, round an agent, of those the agents have seen ({@link Sight}): nothing buried, nothing
 * behind a wall no one has looked behind, and each as it was when it was last looked at.
 */
final class Scan {

    private Scan() {}

    static final class Hit implements Comparable<Hit> {

        final int x, y, z, meta;
        final Block block;
        final double far;

        Hit(int x, int y, int z, Block block, int meta, double far) {
            this.x = x;
            this.y = y;
            this.z = z;
            this.block = block;
            this.meta = meta;
            this.far = far;
        }

        @Override
        public int compareTo(Hit o) {
            return Double.compare(far, o.far);
        }

        Map<String, Object> json(World w) {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("at", new int[] { x, y, z });
            m.put("id", Agent.blockName(block));
            ItemStack st = Sight.fresh(w, x, y, z) ? Spec.stack(w, x, y, z, block) : Spec.stack(block, meta);
            m.put("meta", st != null ? st.getItemDamage() : meta);
            // (The number the block itself has, where the thing in a hand has another: how far a crop has grown.)
            if (st != null && st.getItemDamage() != meta) m.put("blockMeta", meta);
            if (st != null) m.put("label", Spec.label(st));
            m.put("distance", Agent.r(far));
            // (Part of what somebody built: not for the taking.)
            if (Built.kept(w, x, y, z) && !Built.owned(w, x, y, z)) m.put("built", true);
            return m;
        }
    }

    static final class Found {

        final List<Hit> hits = new ArrayList<>();
        /** How many there are in all (the hits are the nearest of them). */
        int count;
        int chunks, unloaded;
    }

    /** Whether a block has a side open to air or water: what could be seen of it, and come at without digging. */
    static boolean exposed(World w, int x, int y, int z) {
        return open(w, x + 1, y, z) || open(w, x - 1, y, z) || open(w, x, y + 1, z) || open(w, x, y - 1, z) || open(w, x, y, z + 1) || open(w, x, y, z - 1);
    }

    private static boolean open(World w, int x, int y, int z) {
        Block b = Sight.block(w, x, y, z);
        if (b == null) return false;
        return !b.getMaterial()
            .blocksMovement() && !b.getMaterial()
                .isLiquid()
            || b.getMaterial() == net.minecraft.block.material.Material.water;
    }

    /**
     * The blocks matching the words within a radius (a square of columns round the agent) and between two heights:
     * the nearest first, 'limit' of them at most.
     */
    static Found find(EntityPlayerMP p, Spec spec, int radius, int y0, int y1, int limit, boolean exposedOnly) {
        return find(p.worldObj, p.posX, p.posY + p.getEyeHeight(), p.posZ, spec, radius, y0, y1, limit, exposedOnly);
    }

    /** The same, but of places: none nearer than 'apart' to one listed before it, and nothing that somebody built. */
    static Found find(EntityPlayerMP p, Spec spec, int radius, int y0, int y1, int limit, boolean exposedOnly, int apart) {
        return find(p.worldObj, p.posX, p.posY + p.getEyeHeight(), p.posZ, spec, radius, y0, y1, limit, exposedOnly, apart);
    }

    /** The same about a point that need not be where anyone stands. */
    static Found find(World w, double cx0, double ey, double cz0, Spec spec, int radius, int y0, int y1, int limit, boolean exposedOnly) {
        return find(w, cx0, ey, cz0, spec, radius, y0, y1, limit, exposedOnly, 0);
    }

    private static Found find(World w, double cx0, double ey, double cz0, Spec spec, int radius, int y0, int y1, int limit, boolean exposedOnly, int apart) {
        Found out = new Found();
        final int px = Terrain.floor(cx0), pz = Terrain.floor(cz0);
        y0 = Math.max(0, y0);
        y1 = Math.min(255, y1);
        // What each kind of block is to the words: 0 not looked at yet, 1 never, 2 always, 3 ask at each place (a kind
        // that keeps what it is in a tile entity).
        // (Ids go past 4095 and kinds past 15: the pack widens both.)
        java.util.HashMap<Long, Byte> verdict = new java.util.HashMap<>();
        boolean byName = spec.byName();
        for (int cx = (px - radius) >> 4; cx <= (px + radius) >> 4; cx++) for (int cz = (pz - radius) >> 4; cz <= (pz + radius) >> 4; cz++) {
            if (!w.getChunkProvider()
                .chunkExists(cx, cz)) {
                out.unloaded++;
                continue;
            }
            out.chunks++;
            Sight.each(w, cx, cz, y0, y1, (x, y, z, b, meta) -> {
                if (Math.abs(x - px) > radius || Math.abs(z - pz) > radius) return;
                long key = (long) Block.getIdFromBlock(b) << 32 | meta & 0xFFFFFFFFL;
                Byte v = verdict.get(key);
                if (v != null && v == 1) return;
                if (v == null || v == 3) {
                    // (What is no longer as it was seen is told of as it was seen.)
                    boolean fresh = Sight.fresh(w, x, y, z), match = fresh ? spec.matches(w, x, y, z, b, meta) : spec.matches(b, meta);
                    if (v == null && fresh) verdict.put(key, b.hasTileEntity(meta) && !byName ? (byte) 3 : match ? (byte) 2 : (byte) 1);
                    if (!match) return;
                }
                if (exposedOnly && !exposed(w, x, y, z)) return;
                out.count++;
                double dx = x + 0.5D - cx0, dy = y + 0.5D - ey, dz = z + 0.5D - cz0;
                out.hits.add(new Hit(x, y, z, b, meta, Math.sqrt(dx * dx + dy * dy + dz * dz)));
            });
            // (Kept small as it goes: a search for stone would else hold a million hits.)
            // (Not of places: which of them stand is told only by all there are.)
            if (apart == 0 && out.hits.size() > 4 * limit + 4096) trim(out.hits, limit);
        }
        if (apart > 0) thin(w, out.hits, apart, limit);
        trim(out.hits, limit);
        return out;
    }

    /** The nearest 'limit' places: of all the hits, nearest first, each that is not nearer than 'apart' to one taken before it. */
    private static void thin(World w, List<Hit> hits, int apart, int limit) {
        Collections.sort(hits);
        List<Hit> kept = new ArrayList<>();
        // (By cells 'apart' wide: whatever is too near stands in the same cell or in one beside it.)
        java.util.HashMap<Long, List<Hit>> cells = new java.util.HashMap<>();
        each: for (Hit h : hits) {
            if (kept.size() >= limit) break;
            int cx = Math.floorDiv(h.x, apart), cy = Math.floorDiv(h.y, apart), cz = Math.floorDiv(h.z, apart);
            for (int i = -1; i <= 1; i++) for (int j = -1; j <= 1; j++) for (int k = -1; k <= 1; k++) {
                List<Hit> there = cells.get(cell(cx + i, cy + j, cz + k));
                if (there != null) for (Hit o : there) {
                    long dx = h.x - o.x, dy = h.y - o.y, dz = h.z - o.z;
                    if (dx * dx + dy * dy + dz * dz < (long) apart * apart) continue each;
                }
            }
            if (Built.kept(w, h.x, h.y, h.z) && !Built.owned(w, h.x, h.y, h.z)) continue;
            kept.add(h);
            cells.computeIfAbsent(cell(cx, cy, cz), c -> new ArrayList<>())
                .add(h);
        }
        hits.clear();
        hits.addAll(kept);
    }

    private static long cell(int x, int y, int z) {
        return (x & 0x3FFFFFFL) << 38 | (z & 0x3FFFFFFL) << 12 | y & 0xFFFL;
    }

    private static void trim(List<Hit> hits, int limit) {
        Collections.sort(hits);
        if (hits.size() > limit) hits.subList(limit, hits.size()).clear();
    }

    /** Whether a block is ground: something a body stands on (not a tree, a plant or a liquid). */
    private static boolean ground(World w, int x, int y, int z) {
        Block b = Sight.block(w, x, y, z);
        if (b == null || b.isAir(w, x, y, z) || b.isLeaves(w, x, y, z) || b.isWood(w, x, y, z)) return false;
        net.minecraft.block.material.Material m = b.getMaterial();
        return !m.isLiquid() && m.blocksMovement() && m != net.minecraft.block.material.Material.plants && m != net.minecraft.block.material.Material.vine;
    }

    /**
     * The ground's top block in a column for one who stands at a height. Under the sky that is the top of the column.
     * Under a roof (the Nether) the top of the column is the roof, and the ground is the floor of the room the height
     * is in: the first ground under it, or, with the height inside the rock, the floor of the nearest room over or
     * under it (the height itself where there is none within a few blocks).
     */
    static int top(World w, int x, int z, int near) {
        if (!w.provider.hasNoSky) return top(w, x, z);
        near = Math.max(1, Math.min(254, near));
        if (!ground(w, x, near, z)) {
            for (int y = near - 1; y > 0; y--) if (ground(w, x, y, z)) return y;
            return 0;
        }
        for (int d = 1; d <= 24; d++) {
            if (near + d < 255 && !ground(w, x, near + d, z)) return near + d - 1;
            if (near - d > 1 && !ground(w, x, near - d, z)) {
                for (int y = near - d - 1; y > 0; y--) if (ground(w, x, y, z)) return y;
                return 0;
            }
        }
        return near;
    }

    /** The height of the ground's top block in a column: trees, plants and water looked past (0 where none was seen). */
    static int top(World w, int x, int z) {
        for (int y = Sight.down(w, x, 255, z); y > 0; y = Sight.down(w, x, y - 1, z)) if (ground(w, x, y, z)) return y;
        return 0;
    }

    /**
     * The lie of the land about a place, as one sees it looking over it: for each column the height of the ground
     * (the topmost block that is not air, leaves, a trunk or a plant), drawn as a map of rows from north to south, each
     * a string from west to east of how far the ground stands above the lowest ('0'-'9', then 'a'-'z'); '~' where
     * water lies on top, '!' where lava does, '%' where the ground is quicksand, '^' where something made stands (a block with a tile entity), '#' where
     * the ground is part of what somebody built, '?' where no ground has been seen. Under a roof (the Nether) the
     * ground is what lies under a height ('near': the floor of the cavern one stands in), not the roof's top.
     */
    static Map<String, Object> ground(World w, int cx, int cz, int r, int near) {
        boolean roof = w.provider.hasNoSky;
        int n = 2 * r + 1;
        int[][] h = new int[n][n];
        char[][] mark = new char[n][n];
        int low = 255, high = 0;
        for (int dz = 0; dz < n; dz++) for (int dx = 0; dx < n; dx++) {
            int x = cx - r + dx, z = cz - r + dz;
            h[dz][dx] = -1;
            int from = 255;
            if (roof) {
                // (Looked down on from the height asked about; where that is in the rock, from the room next over it,
                // and where there is none within a couple of dozen blocks the rock itself stands there as a wall.)
                from = Math.max(1, Math.min(254, near + 1));
                while (from < 254 && from < near + 24 && ground(w, x, from, z)) from++;
            }
            for (int y = Sight.down(w, x, from, z); y > 0; y = Sight.down(w, x, y - 1, z)) {
                Block b = Sight.block(w, x, y, z);
                if (b.isAir(w, x, y, z) || b.isLeaves(w, x, y, z) || b.isWood(w, x, y, z)) continue;
                net.minecraft.block.material.Material m = b.getMaterial();
                if (m.isLiquid()) {
                    mark[dz][dx] = m == net.minecraft.block.material.Material.lava ? '!' : '~';
                    h[dz][dx] = y;
                    break;
                }
                if (!m.blocksMovement() || m == net.minecraft.block.material.Material.plants || m == net.minecraft.block.material.Material.vine) continue;
                if (Terrain.quicksand(b, Sight.meta(w, x, y, z))) mark[dz][dx] = '%';
                else if (b.hasTileEntity(Sight.meta(w, x, y, z))) mark[dz][dx] = '^';
                else if (Built.kept(w, x, y, z)) mark[dz][dx] = '#';
                h[dz][dx] = y;
                break;
            }
            if (h[dz][dx] >= 0 && mark[dz][dx] != '~' && mark[dz][dx] != '!') {
                low = Math.min(low, h[dz][dx]);
                high = Math.max(high, h[dz][dx]);
            }
        }
        List<String> rows = new ArrayList<>();
        for (int dz = 0; dz < n; dz++) {
            StringBuilder sb = new StringBuilder();
            for (int dx = 0; dx < n; dx++) {
                int v = h[dz][dx] - low;
                if (h[dz][dx] < 0) sb.append('?');
                else if (mark[dz][dx] != 0) sb.append(mark[dz][dx]);
                else sb.append(v < 0 ? '0' : v < 10 ? (char) ('0' + v) : v < 36 ? (char) ('a' + v - 10) : '+');
            }
            rows.add(sb.toString());
        }
        Map<String, Object> m = Agent.yes();
        m.put("west", cx - r);
        m.put("north", cz - r);
        m.put("low", low);
        m.put("high", high);
        m.put("rows", rows);
        m.put("note", "rows run north to south from z " + (cz - r) + ", each west to east from x " + (cx - r) + "; a figure is the ground's top block above y " + low + " (feet stand one higher); ~ water, ! lava, ^ a chest or machine, # ground that is part of what somebody built (not to be dug or built on unasked), ? no ground seen there yet"
            + (roof ? "; under a roof: the floor under the height " + near + " in each column (the rock itself where it stands higher)" : ""));
        return m;
    }
}
