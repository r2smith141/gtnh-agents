package com.philipxjm.agents;

import com.philipxjm.agents.sight.Sight;

import java.util.ArrayList;
import java.util.BitSet;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

import net.minecraft.block.Block;
import net.minecraft.block.material.Material;
import net.minecraft.entity.Entity;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.init.Blocks;
import net.minecraft.inventory.IInventory;
import net.minecraft.item.ItemStack;
import net.minecraft.tileentity.TileEntity;
import net.minecraft.tileentity.TileEntityMobSpawner;
import net.minecraft.world.IWorldAccess;
import net.minecraft.world.World;
import net.minecraft.world.chunk.Chunk;
import net.minecraft.world.chunk.storage.ExtendedBlockStorage;
import net.minecraftforge.event.world.ChunkEvent;
import net.minecraftforge.event.world.WorldEvent;

import cpw.mods.fml.common.eventhandler.SubscribeEvent;

/**
 * What somebody has built, which is not the agents' to break: a house, a workshop, a field, a pen. Nobody has to say
 * where it is; it is read off the world. Blocks of a made kind (planks, bricks, glass, fences, stairs, tilled earth,
 * whatever holds things) standing near each other are one building, and a building with signs of use in it (a door, a
 * bed, a crafting table, a chest, a machine) is a site: its blocks, the rooms inside its walls, the ground under it
 * and a few blocks about it are left as they are. No way is broken through a site, nothing is gathered out of it and
 * no pillar is left in it, unless the order says the player asked for just that. To this a player can add places by
 * word (a claim: an orchard, a wall of plain earth). What an agent itself puts down for the moment (a scaffold, its
 * crafting table) is its own to take up again, and a chest or furnace the agents put down makes no site of the place.
 */
public final class Built {

    public static final Built INSTANCE = new Built();

    private Built() {}

    /** How far from a made block its building reaches, in blocks: two made blocks so far apart twice over are one building. */
    private static final int NEAR = 3;
    /** The squares of chunks a lookup is answered from: each worked out with a margin of chunks round it. */
    private static final int TILE = 4, MARGIN = 3;
    private static final Object LOCK = new Object();

    // ---------------------------------------------------------------------------------------------- made kinds

    private static final Map<Integer, Boolean> MADE = new HashMap<>();

    /** Whether a block is of a kind that does not come of the world itself: somebody made it and put it there. */
    static boolean made(Block b, int meta) {
        if (b == Blocks.air) return false;
        int key = Block.getIdFromBlock(b) << 16 | meta & 0xFFFF;
        Boolean got = MADE.get(key);
        if (got == null) {
            boolean v;
            try {
                v = kind(b, meta);
            } catch (Throwable t) {
                v = false;
            }
            MADE.put(key, got = v);
        }
        return got;
    }

    private static boolean kind(Block b, int meta) {
        // (A torch is left in a cave by whoever passed, and a spawner is nobody's furniture.)
        if (b instanceof net.minecraft.block.BlockTorch || b instanceof net.minecraft.block.BlockMobSpawner) return false;
        if (b instanceof net.minecraft.block.BlockDoor || b instanceof net.minecraft.block.BlockTrapDoor
            || b instanceof net.minecraft.block.BlockLadder
            || b instanceof net.minecraft.block.BlockFence
            || b instanceof net.minecraft.block.BlockFenceGate
            || b instanceof net.minecraft.block.BlockWall
            || b instanceof net.minecraft.block.BlockStairs
            || b instanceof net.minecraft.block.BlockSlab
            || b instanceof net.minecraft.block.BlockPane
            || b instanceof net.minecraft.block.BlockCarpet
            || b instanceof net.minecraft.block.BlockBed
            || b instanceof net.minecraft.block.BlockWorkbench
            || b instanceof net.minecraft.block.BlockFarmland
            || b instanceof net.minecraft.block.BlockRailBase
            || b instanceof net.minecraft.block.BlockSign
            || b instanceof net.minecraft.block.BlockBookshelf
            || b instanceof net.minecraft.block.BlockCompressed
            || b instanceof net.minecraft.block.BlockHay
            || b instanceof net.minecraft.block.BlockRedstoneWire
            || b instanceof net.minecraft.block.BlockLever
            || b instanceof net.minecraft.block.BlockButton
            || b instanceof net.minecraft.block.BlockRedstoneDiode
            || b instanceof net.minecraft.block.BlockBasePressurePlate
            || b instanceof net.minecraft.block.BlockFlowerPot) return true;
        String name = String.valueOf(Block.blockRegistry.getNameForObject(b))
            .toLowerCase(java.util.Locale.ROOT);
        // (What grows in a cave is nobody's glasswork.)
        if (name.matches(".*(lichen|amethyst|vine|moss|root|dripleaf|sculk|coral|kelp|shroom|crystal).*")) return false;
        Material m = b.getMaterial();
        if (b.hasTileEntity(meta)) {
            // (What holds something is made, but for what the world itself keeps a tile for: an ore, a hive, a node.)
            return !(name.contains("blockores") || name.contains("hive") || name.contains("worldlogic") || name.contains("blockairy"));
        }
        if (m == Material.glass) return !(b instanceof net.minecraft.block.BlockGlowstone);
        if (m == Material.cloth || m == Material.iron || m == Material.anvil || m == Material.carpet || m == Material.redstoneLight || m == Material.piston || m == Material.tnt || m == Material.cake) return true;
        if (m == Material.wood) {
            if (b instanceof net.minecraft.block.BlockLog || b instanceof net.minecraft.block.BlockHugeMushroom) return false;
            try {
                return !b.isWood(null, 0, 0, 0);
            } catch (Throwable t) {
                return false; // a trunk that asks the world what it is
            }
        }
        if (m == Material.rock) {
            if (b == Blocks.cobblestone || b == Blocks.stonebrick || b == Blocks.brick_block || b == Blocks.nether_brick || b == Blocks.quartz_block) return true;
            if (b == Blocks.sandstone) return meta != 0;
            // (GregTech's stones: the first of each eight kinds is the rock as it lies, the rest are cut of it.)
            if (name.startsWith("gregtech:gt.block") && (name.contains("stones") || name.contains("granites"))) return meta % 8 != 0;
            if (name.startsWith("chisel:")) return !(meta == 0 && name.matches("chisel:(marble|limestone|andesite|diorite|granite)"));
            return name.contains("brick") || name.contains("concrete") || name.contains("casing") || name.contains("plank");
        }
        return false;
    }

    // ---------------------------------------------------------------------------------------------- an agent's own

    /** What the agents put down for the moment (a scaffold, a table to craft at): theirs to break again. */
    private static final Map<String, Block> OWN = new LinkedHashMap<>();

    private static String key(World w, int x, int y, int z) {
        return w.provider.dimensionId + ":" + x + ":" + y + ":" + z;
    }

    static void own(World w, int x, int y, int z) {
        synchronized (LOCK) {
            OWN.put(key(w, x, y, z), w.getBlock(x, y, z));
            Put p = PLACED.get(key(w, x, y, z));
            if (p != null) p.moment = true;
            if (OWN.size() > 4096) OWN.remove(OWN.keySet().iterator().next());
        }
        changed(w, x, z);
    }

    /** Whether a block is an agent's own to take up again, as far as they know: one that is gone, or another now, is so still till that is seen. */
    static boolean mine(World w, int x, int y, int z) {
        if (Sight.fresh(w, x, y, z)) return owned(w, x, y, z);
        synchronized (LOCK) {
            Block b = OWN.isEmpty() ? null : OWN.get(key(w, x, y, z)), seen = b == null ? null : Sight.block(w, x, y, z);
            return b != null && (seen == null || seen == b);
        }
    }

    /** The same by the world itself: for the survey of it. */
    static boolean owned(World w, int x, int y, int z) {
        synchronized (LOCK) {
            if (OWN.isEmpty()) return false;
            String k = key(w, x, y, z);
            Block b = OWN.get(k);
            if (b == null) return false;
            if (b == w.getBlock(x, y, z)) return true;
            OWN.remove(k);
            return false;
        }
    }

    // ---------------------------------------------------------------------------------------------- put down by agents

    /**
     * Where the agents themselves have put blocks down, kept with the world: a chest or a furnace of theirs is no
     * sign that somebody lives there (a camp by their own mine is not a house to be gone round), though it is one
     * more block of a player's building if it stands in one.
     */
    private static final Map<String, Put> PLACED = new LinkedHashMap<>();
    private static boolean placedDirty;
    private static int placedSaved;

    /** A block an agent put down. */
    private static final class Put {

        final int dim, x, y, z;
        /** What it was (null: put down before the server last started, and not seen since). */
        Block block;
        /** Not yet seen standing since it was put down: what sight has of the cell may be older than the block. */
        boolean fresh = true;
        /** Put down for the moment only (a scaffold, a table to craft at): no part of a home. */
        boolean moment;

        Put(int dim, int x, int y, int z, Block block) {
            this.dim = dim;
            this.x = x;
            this.y = y;
            this.z = z;
            this.block = block;
        }

        static Put read(String k) {
            String[] p = k.split(":");
            return p.length != 4 ? null : new Put(Integer.parseInt(p[0]), Integer.parseInt(p[1]), Integer.parseInt(p[2]), Integer.parseInt(p[3]), null);
        }
    }

    /** The list written out afresh when places have gone from it: now and then (call each tick), and with 'now' at once. */
    static void save(boolean now) {
        if (!placedDirty || !now && ++placedSaved < 6000) return;
        placedSaved = 0;
        placedDirty = false;
        java.io.File f = placedFile();
        if (f == null) return;
        synchronized (LOCK) {
            try {
                java.nio.file.Files.write(f.toPath(), PLACED.keySet(), java.nio.charset.StandardCharsets.UTF_8);
                List<String> of = new ArrayList<>();
                for (java.util.Set<String> h : HOME_CELLS.values()) of.addAll(h);
                java.nio.file.Files.write(new java.io.File(f.getParentFile(), HOMES_FILE).toPath(), of, java.nio.charset.StandardCharsets.UTF_8);
            } catch (java.io.IOException e) {
                AgentLog.error("writing what the agents put down", e);
            }
        }
    }

    private static java.io.File placedFile() {
        java.io.File dir = net.minecraftforge.common.DimensionManager.getCurrentSaveRootDirectory();
        return dir == null ? null : new java.io.File(dir, "gtnhagents-placed.txt");
    }

    @SubscribeEvent
    public void onPlace(net.minecraftforge.event.world.BlockEvent.PlaceEvent event) {
        if (event.world.isRemote || !(event.player instanceof net.minecraft.entity.player.EntityPlayerMP) || !Agents.INSTANCE.is((net.minecraft.entity.player.EntityPlayerMP) event.player)) return;
        String k = key(event.world, event.x, event.y, event.z);
        synchronized (LOCK) {
            boolean had = PLACED.put(k, new Put(event.world.provider.dimensionId, event.x, event.y, event.z, event.placedBlock)) != null;
            HOMES_OLD.add(event.world.provider.dimensionId);
            if (had) return;
            java.io.File f = placedFile();
            if (f != null) try {
                java.nio.file.Files.write(f.toPath(), java.util.Collections.singletonList(k), java.nio.charset.StandardCharsets.UTF_8, java.nio.file.StandardOpenOption.CREATE, java.nio.file.StandardOpenOption.APPEND);
            } catch (java.io.IOException e) {
                AgentLog.error("writing what the agents put down", e);
            }
        }
    }

    /** The homes in each dimension, worked out from what the agents put down and have seen of it, and when. */
    private static final Map<Integer, List<Home>> HOMES = new HashMap<>();
    private static final Map<Integer, Long> HOMES_AT = new HashMap<>();
    /** Something was put down since they were worked out. */
    private static final java.util.Set<Integer> HOMES_OLD = new java.util.HashSet<>();
    /** The blocks of the homes, as in the list of what was put down: kept by themselves, whatever that list forgets. */
    private static final Map<Integer, java.util.Set<String>> HOME_CELLS = new HashMap<>();
    private static final String HOMES_FILE = "gtnhagents-homes.txt";
    /** Kinds of block seen to hold things. */
    private static final java.util.Set<Block> KEEPS = new java.util.HashSet<>();

    private static boolean holds(Block b) {
        return b instanceof net.minecraft.block.BlockChest || b instanceof net.minecraft.block.BlockFurnace || KEEPS.contains(b);
    }

    /** Whether an agent has a cell in sight now, near enough to be sure of it. */
    private static boolean watched(World w, int x, int y, int z) {
        for (Object o : w.playerEntities) {
            if (!(o instanceof net.minecraft.entity.player.EntityPlayerMP)) continue;
            net.minecraft.entity.player.EntityPlayerMP p = (net.minecraft.entity.player.EntityPlayerMP) o;
            if (p.getDistanceSq(x + 0.5D, y + 0.5D, z + 0.5D) < 64D && Agents.INSTANCE.is(p) && Sight.inView(p, x, y, z)) return true;
        }
        return false;
    }

    /**
     * The agents' own homes in a world, as far as the agents know: a block of theirs stands till one of them has seen
     * that it does not. (Asked of the world instead, a wall taken away behind their backs would be told of.)
     */
    static List<Home> homes(World w) {
        synchronized (LOCK) {
            int dim = w.provider.dimensionId;
            long now = w.getTotalWorldTime();
            Long at = HOMES_AT.get(dim);
            // (Looked over again when something was put down, not more than every second, and seldomer with a great many blocks to go through.)
            long wait = Math.max(HOMES_OLD.contains(dim) ? 20 : 100, PLACED.size() / 50);
            if (at != null && now >= at && now - at < wait) return HOMES.get(dim);
            List<int[]> cells = new ArrayList<>();
            for (java.util.Iterator<Put> it = PLACED.values().iterator(); it.hasNext();) {
                Put p = it.next();
                if (p.dim != dim) continue;
                Block b = Sight.block(w, p.x, p.y, p.z);
                boolean gone = false;
                if (b != null && b != Blocks.air) p.fresh = false;
                else if (!p.fresh) gone = b == Blocks.air;
                else {
                    // (What was seen there may be from before it was put down: an agent that looks at the place now knows.)
                    gone = b != null && watched(w, p.x, p.y, p.z) && w.isAirBlock(p.x, p.y, p.z);
                    b = p.block;
                }
                if (b != null && !p.fresh) {
                    if (b.hasTileEntity(Sight.meta(w, p.x, p.y, p.z)) && !KEEPS.contains(b) && Sight.fresh(w, p.x, p.y, p.z) && w.getTileEntity(p.x, p.y, p.z) instanceof IInventory) KEEPS.add(b);
                    // A chest where an agent had put earth: somebody else's.
                    if (p.block != null && b != p.block && holds(b) && !holds(p.block)) gone = true;
                    if (p.block == null) p.block = b;
                }
                if (gone) {
                    it.remove();
                    placedDirty = true;
                    changed(w, p.x, p.z);
                    continue;
                }
                if (p.moment || b != null && grows(b)) continue;
                boolean lived = b != null && (holds(b) || b instanceof net.minecraft.block.BlockWorkbench || b instanceof net.minecraft.block.BlockBed || b instanceof net.minecraft.block.BlockDoor);
                cells.add(new int[] { p.x, p.y, p.z, lived ? 1 : 0 });
            }
            List<Home> found = Home.of(cells);
            java.util.Set<String> of = new java.util.LinkedHashSet<>();
            for (Home h : found) for (int[] c : h.cells) of.add(key(w, c[0], c[1], c[2]));
            if (!of.equals(HOME_CELLS.put(dim, of))) placedDirty = true;
            HOMES.put(dim, found);
            HOMES_AT.put(dim, now);
            HOMES_OLD.remove(dim);
            return found;
        }
    }

    /** What grows is for the taking wherever it stands: a crop in the yard, a tree's leaves over the roof, tall grass. */
    private static boolean grows(Block b) {
        Material m = b.getMaterial();
        return m == Material.plants || m == Material.vine || m == Material.leaves || m == Material.cactus || m == Material.gourd;
    }

    /** The home of the agents' own a cell is in, or null. */
    private static Home homeAt(World w, int x, int y, int z) {
        if (PLACED.isEmpty()) return null;
        for (Home h : homes(w)) if (h.holds(x, y, z)) return h;
        return null;
    }

    /** Whether an agent put down what stands in a cell, as far as they know. */
    static boolean placed(World w, int x, int y, int z) {
        return !PLACED.isEmpty() && PLACED.containsKey(key(w, x, y, z));
    }

    // ---------------------------------------------------------------------------------------------- claims

    /** A place a player has said is theirs: a box, by a name. */
    static final class Claim {

        String name, by;
        int dim;
        int[] box;

        Map<String, Object> json() {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("claim", name);
            m.put("box", box);
            if (by != null) m.put("by", by);
            return m;
        }
    }

    private static final List<Claim> CLAIMS = new ArrayList<>();

    private static java.io.File claimsFile() {
        java.io.File dir = net.minecraftforge.common.DimensionManager.getCurrentSaveRootDirectory();
        return dir == null ? null : new java.io.File(dir, "gtnhagents-claims.txt");
    }

    /** The claims, read back when the server starts. */
    static void load() {
        synchronized (LOCK) {
            CLAIMS.clear();
            OWN.clear();
            SURVEYS.clear();
            TILES.clear();
            PLACED.clear();
            HOME_CELLS.clear();
            HOMES.clear();
            HOMES_AT.clear();
            HOMES_OLD.clear();
            placedDirty = false;
            java.io.File pf = placedFile();
            if (pf != null && pf.isFile()) try {
                List<String> lines = java.nio.file.Files.readAllLines(pf.toPath(), java.nio.charset.StandardCharsets.UTF_8);
                java.io.File hf = new java.io.File(pf.getParentFile(), HOMES_FILE);
                if (hf.isFile()) for (String k : java.nio.file.Files.readAllLines(hf.toPath(), java.nio.charset.StandardCharsets.UTF_8)) {
                    Put p = Put.read(k);
                    if (p != null) HOME_CELLS.computeIfAbsent(p.dim, d -> new java.util.LinkedHashSet<>()).add(k);
                }
                java.util.Set<String> of = new java.util.HashSet<>();
                for (java.util.Set<String> h : HOME_CELLS.values()) of.addAll(h);
                // (The latest of them, if there are a great many, and all that is of a home: and the file cut down to those.)
                List<String> kept = Home.latest(lines, of, 20000);
                for (String k : kept) {
                    Put p = Put.read(k);
                    if (p != null) PLACED.put(k, p);
                }
                if (lines.size() > 30000) java.nio.file.Files.write(pf.toPath(), PLACED.keySet(), java.nio.charset.StandardCharsets.UTF_8);
            } catch (Throwable e) {
                AgentLog.error("reading what the agents put down", e);
            }
            java.io.File f = claimsFile();
            if (f == null || !f.isFile()) return;
            try {
                for (String line : java.nio.file.Files.readAllLines(f.toPath(), java.nio.charset.StandardCharsets.UTF_8)) {
                    String[] p = line.split("\t");
                    if (p.length < 4) continue;
                    Claim c = new Claim();
                    c.name = p[0];
                    c.dim = Integer.parseInt(p[1]);
                    String[] n = p[2].split(",");
                    c.box = new int[6];
                    for (int i = 0; i < 6; i++) c.box[i] = Integer.parseInt(n[i]);
                    c.by = p[3].isEmpty() ? null : p[3];
                    CLAIMS.add(c);
                }
            } catch (Throwable e) {
                AgentLog.error("reading the claims", e);
            }
        }
    }

    private static void saveClaims() {
        java.io.File f = claimsFile();
        if (f == null) return;
        List<String> lines = new ArrayList<>();
        for (Claim c : CLAIMS) lines.add(c.name + "\t" + c.dim + "\t" + c.box[0] + "," + c.box[1] + "," + c.box[2] + "," + c.box[3] + "," + c.box[4] + "," + c.box[5] + "\t" + (c.by == null ? "" : c.by));
        try {
            java.nio.file.Files.write(f.toPath(), lines, java.nio.charset.StandardCharsets.UTF_8);
        } catch (java.io.IOException e) {
            AgentLog.error("writing the claims", e);
        }
    }

    static Claim claim(World w, String name, int[] box, String by) {
        if (name == null || !name.matches("[A-Za-z0-9 _'-]{1,40}")) throw new IllegalArgumentException("a claim's name: 1 to 40 letters, digits or spaces");
        Claim c = new Claim();
        c.name = name.trim();
        c.dim = w.provider.dimensionId;
        c.box = new int[] { Math.min(box[0], box[3]), Math.min(box[1], box[4]), Math.min(box[2], box[5]), Math.max(box[0], box[3]), Math.max(box[1], box[4]), Math.max(box[2], box[5]) };
        if (c.box[3] - c.box[0] > 256 || c.box[5] - c.box[2] > 256) throw new IllegalArgumentException("a claim is 256 blocks a side at the most");
        c.by = by;
        synchronized (LOCK) {
            for (java.util.Iterator<Claim> it = CLAIMS.iterator(); it.hasNext();) {
                Claim o = it.next();
                if (o.dim == c.dim && o.name.equalsIgnoreCase(c.name)) it.remove();
            }
            if (CLAIMS.size() >= 64) throw new IllegalArgumentException("no more than 64 claims (give one up first)");
            CLAIMS.add(c);
            saveClaims();
        }
        return c;
    }

    static boolean unclaim(World w, String name) {
        synchronized (LOCK) {
            boolean any = false;
            for (java.util.Iterator<Claim> it = CLAIMS.iterator(); it.hasNext();) {
                Claim o = it.next();
                if (o.dim == w.provider.dimensionId && o.name.equalsIgnoreCase(name.trim())) {
                    it.remove();
                    any = true;
                }
            }
            if (any) saveClaims();
            return any;
        }
    }

    static List<Claim> claims(World w) {
        List<Claim> out = new ArrayList<>();
        synchronized (LOCK) {
            for (Claim c : CLAIMS) if (c.dim == w.provider.dimensionId) out.add(c);
        }
        return out;
    }

    private static Claim claimAt(World w, int x, int y, int z) {
        if (CLAIMS.isEmpty()) return null;
        for (Claim c : CLAIMS) if (c.dim == w.provider.dimensionId && x >= c.box[0] && x <= c.box[3] && y >= c.box[1] && y <= c.box[4] && z >= c.box[2] && z <= c.box[5]) return c;
        return null;
    }

    // ---------------------------------------------------------------------------------------------- a chunk looked over

    static final int DOOR = 1, BED = 2, TABLE = 3, HOLDS = 4, FIELD = 5;

    /** A column's made blocks are told in runs: so many to a column, a new one where nothing made stands for so many blocks. */
    private static final int RUNS = 4, SPLIT = 6;
    /** Two runs in columns near each other are of one building when no more than this lies between their heights. */
    private static final int RISE = 4;

    /** What is made in one chunk: for each column its runs of made blocks from the lowest up, and the signs of use. */
    private static final class Survey {

        final short[] lo = new short[256 * RUNS], hi = new short[256 * RUNS], n = new short[256 * RUNS];
        final byte[] runs = new byte[256];
        /** Signs of use: {x, y, z, what}. */
        final List<int[]> marks = new ArrayList<>();
        final List<int[]> spawners = new ArrayList<>();
        boolean any, field;
    }

    private static final Map<String, Survey> SURVEYS = new HashMap<>();
    private static final Survey NOTHING = new Survey();

    private static Survey survey(World w, int cx, int cz) {
        String k = w.provider.dimensionId + ":" + cx + ":" + cz;
        Survey s = SURVEYS.get(k);
        if (s != null) return s;
        if (!w.getChunkProvider()
            .chunkExists(cx, cz)) return null;
        Chunk chunk = w.getChunkFromChunkCoords(cx, cz);
        s = new Survey();
        ExtendedBlockStorage[] layers = chunk.getBlockStorageArray();
        Block last = null;
        int lastMeta = -1;
        boolean lastMade = false;
        for (int ly = 0; ly < layers.length; ly++) {
            ExtendedBlockStorage st = layers[ly];
            if (st == null || st.isEmpty()) continue;
            for (int by = 0; by < 16; by++) for (int bz = 0; bz < 16; bz++) for (int bx = 0; bx < 16; bx++) {
                Block b = st.getBlockByExtId(bx, by, bz);
                if (b == Blocks.air) continue;
                int meta = st.getExtBlockMetadata(bx, by, bz);
                if (b != last || meta != lastMeta) {
                    last = b;
                    lastMeta = meta;
                    lastMade = made(b, meta);
                }
                if (!lastMade) continue;
                int x = (cx << 4) + bx, y = (ly << 4) + by, z = (cz << 4) + bz;
                if (owned(w, x, y, z)) continue;
                // (The layers are gone through from the lowest up: a column's runs come in their order.)
                int c = bx + (bz << 4), had = s.runs[c], i = c * RUNS + had - 1;
                if (had == 0 || y - s.hi[i] > SPLIT && had < RUNS) {
                    i = c * RUNS + had;
                    s.runs[c]++;
                    s.lo[i] = (short) y;
                }
                s.hi[i] = (short) y;
                s.n[i]++;
                s.any = true;
                if (b instanceof net.minecraft.block.BlockDoor) {
                    if ((meta & 8) == 0 && !placed(w, x, y, z)) s.marks.add(new int[] { x, y, z, DOOR });
                } else if (b instanceof net.minecraft.block.BlockFenceGate) {
                    if (!placed(w, x, y, z)) s.marks.add(new int[] { x, y, z, DOOR });
                } else if (b instanceof net.minecraft.block.BlockBed) {
                    if ((meta & 8) == 0 && !placed(w, x, y, z)) s.marks.add(new int[] { x, y, z, BED });
                } else if (b instanceof net.minecraft.block.BlockWorkbench) {
                    if (!placed(w, x, y, z)) s.marks.add(new int[] { x, y, z, TABLE });
                }
                else if (b instanceof net.minecraft.block.BlockFarmland && !s.field) {
                    // (Tilled earth is somebody's field: told once a chunk, not once a block.)
                    s.field = true;
                    s.marks.add(new int[] { x, y, z, FIELD });
                }
            }
        }
        for (Object o : chunk.chunkTileEntityMap.values()) {
            TileEntity te = (TileEntity) o;
            if (te == null || te.isInvalid()) continue;
            if (te instanceof TileEntityMobSpawner) s.spawners.add(new int[] { te.xCoord, te.yCoord, te.zCoord });
            else if (te instanceof IInventory && te.yCoord >= 0 && te.yCoord < 256 && !owned(w, te.xCoord, te.yCoord, te.zCoord) && !placed(w, te.xCoord, te.yCoord, te.zCoord)
                // (By the block that stands there now: a tile entity may outlive its block by a tick.)
                && made(chunk.getBlock(te.xCoord & 15, te.yCoord, te.zCoord & 15), chunk.getBlockMetadata(te.xCoord & 15, te.yCoord, te.zCoord & 15)))
                s.marks.add(new int[] { te.xCoord, te.yCoord, te.zCoord, HOLDS });
        }
        if (!s.any && s.marks.isEmpty() && s.spawners.isEmpty()) s = NOTHING;
        if (SURVEYS.size() > 8192) {
            SURVEYS.clear();
            TILES.clear();
        }
        SURVEYS.put(k, s);
        return s;
    }

    // ---------------------------------------------------------------------------------------------- sites

    /** A building in use, and what of the world goes with it. */
    static final class Site {

        int x0, y0, z0, x1, y1, z1;
        private int wide;
        private BitSet mask;
        private volatile Shown shown;
        int made;
        /** The signs of use in it: {x, y, z, what}. */
        final List<int[]> marks = new ArrayList<>();

        boolean covers(int x, int z) {
            return x >= x0 && x <= x1 && z >= z0 && z <= z1 && mask.get(x - x0 + (z - z0) * wide);
        }

        boolean holds(int x, int y, int z) {
            return y >= y0 && y <= y1 && covers(x, z);
        }

        /** How many signs of a kind have been seen in it. */
        int count(World w, int what) {
            int n = 0;
            for (int[] m : marks) if (m[3] == what && Sight.known(w, m[0], m[1], m[2])) n++;
            return n;
        }

        /** In a few words, for whoever is told it stood in the way. */
        String words(World w) {
            Shown v = Built.shown(w, this);
            List<String> has = new ArrayList<>();
            int d = count(w, DOOR), b = count(w, BED), t = count(w, TABLE), h = count(w, HOLDS);
            if (h > 0) has.add(h + (h == 1 ? " chest or machine" : " chests and machines"));
            if (d > 0) has.add(d + (d == 1 ? " door" : " doors"));
            if (t > 0) has.add(t == 1 ? "a crafting table" : t + " crafting tables");
            if (b > 0) has.add(b == 1 ? "a bed" : b + " beds");
            if (count(w, FIELD) > 0) has.add("tilled earth");
            return "what is built" + (v.any ? " from " + v.x0 + " " + v.z0 + " to " + v.x1 + " " + v.z1 : " there") + (has.isEmpty() ? "" : " (" + String.join(", ", has) + ")");
        }
    }

    private static final class Tile {

        final List<Site> sites = new ArrayList<>();
        long made;
        /** Chunks of it were not loaded when it was worked out: it is worked out again soon. */
        boolean partial;
    }

    private static final Map<String, Tile> TILES = new HashMap<>();
    private static long cleared;

    /** The sites among the chunks of a square (n a side, from chunk c0x, c0z): each building with signs of use. */
    private static Tile analyse(World w, int c0x, int c0z, int n) {
        Tile out = new Tile();
        out.made = w.getTotalWorldTime();
        final int W = n * 16, ox = c0x << 4, oz = c0z << 4;
        // The runs of made blocks in the square: {x, z, lowest, highest, how many}, those of a column chained.
        List<int[]> runs = new ArrayList<>();
        int[] first = new int[W * W];
        java.util.Arrays.fill(first, -1);
        List<Integer> next = new ArrayList<>();
        List<int[]> marks = new ArrayList<>(), spawners = new ArrayList<>();
        for (int cx = 0; cx < n; cx++) for (int cz = 0; cz < n; cz++) {
            Survey s = survey(w, c0x + cx, c0z + cz);
            if (s == null) {
                out.partial = true;
                continue;
            }
            if (s == NOTHING) continue;
            for (int c = 0; c < 256; c++) for (int r = 0; r < s.runs[c]; r++) {
                int x = (cx << 4) + (c & 15), z = (cz << 4) + (c >> 4), g = x + z * W;
                next.add(first[g]);
                first[g] = runs.size();
                runs.add(new int[] { x, z, s.lo[c * RUNS + r], s.hi[c * RUNS + r], s.n[c * RUNS + r] });
            }
            marks.addAll(s.marks);
            spawners.addAll(s.spawners);
        }
        if (runs.isEmpty() || marks.isEmpty()) return out;
        // The buildings: runs near each other, at heights that meet, are of one.
        final int[] parent = new int[runs.size()];
        for (int i = 0; i < parent.length; i++) parent[i] = i;
        for (int i = 0; i < parent.length; i++) {
            int[] a = runs.get(i);
            for (int z = Math.max(0, a[1] - 2 * NEAR); z <= Math.min(W - 1, a[1] + 2 * NEAR); z++) for (int x = Math.max(0, a[0] - 2 * NEAR); x <= Math.min(W - 1, a[0] + 2 * NEAR); x++) {
                for (int j = first[x + z * W]; j >= 0; j = next.get(j)) {
                    if (j <= i) continue;
                    int[] b = runs.get(j);
                    if (a[2] - RISE > b[3] || b[2] - RISE > a[3]) continue;
                    int ra = find(parent, i), rb = find(parent, j);
                    if (ra != rb) parent[ra] = rb;
                }
            }
        }
        Map<Integer, Site> sites = new LinkedHashMap<>();
        Map<Integer, int[]> boxes = new HashMap<>(); // {x0, z0, x1, z1, ylo, yhi, made, homely, spawner}
        for (int[] m : marks) {
            int x = m[0] - ox, z = m[2] - oz;
            if (x < 0 || z < 0 || x >= W || z >= W) continue;
            for (int j = first[x + z * W]; j >= 0; j = next.get(j)) {
                int[] b = runs.get(j);
                if (m[1] < b[2] - 1 || m[1] > b[3] + 1) continue;
                int root = find(parent, j);
                Site s = sites.get(root);
                if (s == null) {
                    sites.put(root, s = new Site());
                    boxes.put(root, new int[] { W, W, -1, -1, 255, 0, 0, 0, 0 });
                }
                s.marks.add(m);
                if (m[3] != HOLDS) boxes.get(root)[7] = 1;
                break;
            }
        }
        if (sites.isEmpty()) return out;
        for (int[] m : spawners) {
            int x = m[0] - ox, z = m[2] - oz;
            for (int dz = -2; dz <= 2; dz++) for (int dx = -2; dx <= 2; dx++) {
                if (x + dx < 0 || z + dz < 0 || x + dx >= W || z + dz >= W) continue;
                for (int j = first[x + dx + (z + dz) * W]; j >= 0; j = next.get(j)) {
                    int[] b = runs.get(j), box = boxes.get(find(parent, j));
                    if (box != null && m[1] >= b[2] - RISE && m[1] <= b[3] + RISE) box[8] = 1;
                }
            }
        }
        List<List<int[]>> of = new ArrayList<>();
        Map<Integer, List<int[]>> members = new HashMap<>();
        for (int i = 0; i < parent.length; i++) {
            int root = find(parent, i);
            int[] box = boxes.get(root);
            if (box == null) continue;
            int[] a = runs.get(i);
            box[0] = Math.min(box[0], Math.max(0, a[0] - NEAR));
            box[1] = Math.min(box[1], Math.max(0, a[1] - NEAR));
            box[2] = Math.max(box[2], Math.min(W - 1, a[0] + NEAR));
            box[3] = Math.max(box[3], Math.min(W - 1, a[1] + NEAR));
            box[4] = Math.min(box[4], a[2]);
            box[5] = Math.max(box[5], a[3]);
            box[6] += a[4];
            members.computeIfAbsent(root, k -> new ArrayList<>())
                .add(a);
        }
        for (Map.Entry<Integer, Site> e : sites.entrySet()) {
            Site s = e.getValue();
            int[] box = boxes.get(e.getKey());
            // (One chest in the wild is not a building; nor is a monsters' den, for the chest in it.)
            if (!(s.marks.size() >= 2 || box[6] >= 8 || box[7] == 1) || box[8] == 1 && box[7] == 0) continue;
            s.made = box[6];
            s.x0 = ox + box[0];
            s.z0 = oz + box[1];
            s.x1 = ox + box[2];
            s.z1 = oz + box[3];
            s.y0 = Math.max(0, box[4] - 2);
            s.y1 = Math.min(255, box[5] + 3);
            s.wide = box[2] - box[0] + 1;
            int bw = s.wide, bl = box[3] - box[1] + 1;
            // What is near a made block of it, a few columns either way.
            boolean[] in = new boolean[bw * bl];
            for (int[] a : members.get(e.getKey())) {
                for (int z = Math.max(box[1], a[1] - NEAR); z <= Math.min(box[3], a[1] + NEAR); z++) for (int x = Math.max(box[0], a[0] - NEAR); x <= Math.min(box[2], a[0] + NEAR); x++) in[x - box[0] + (z - box[1]) * bw] = true;
            }
            s.mask = shut(in, bw, bl);
            out.sites.add(s);
        }
        return out;
    }

    /** The columns that are 'in', and what is shut in by them (a room, a yard inside a fence): all that the outside does not reach. */
    private static BitSet shut(boolean[] in, int bw, int bl) {
        BitSet mask = new BitSet(bw * bl);
        boolean[] outside = new boolean[(bw + 2) * (bl + 2)];
        int top = 0;
        int[] q = new int[(bw + 2) * (bl + 2)];
        q[top++] = 0;
        outside[0] = true;
        while (top > 0) {
            int g = q[--top], x = g % (bw + 2), z = g / (bw + 2);
            for (int f = 0; f < 4; f++) {
                int nx = x + (f == 0 ? 1 : f == 1 ? -1 : 0), nz = z + (f == 2 ? 1 : f == 3 ? -1 : 0);
                if (nx < 0 || nz < 0 || nx >= bw + 2 || nz >= bl + 2 || outside[nx + nz * (bw + 2)]) continue;
                if (nx >= 1 && nz >= 1 && nx <= bw && nz <= bl && in[nx - 1 + (nz - 1) * bw]) continue;
                outside[nx + nz * (bw + 2)] = true;
                q[top++] = nx + nz * (bw + 2);
            }
        }
        for (int z = 0; z < bl; z++) for (int x = 0; x < bw; x++) if (!outside[x + 1 + (z + 1) * (bw + 2)]) mask.set(x + z * bw);
        return mask;
    }

    /** As much of a site as the agents have seen: what is about the made blocks of it that were, and shut in by them. */
    static final class Shown {

        int x0 = Integer.MAX_VALUE, y0 = 255, z0 = Integer.MAX_VALUE, x1 = Integer.MIN_VALUE, y1 = 0, z1 = Integer.MIN_VALUE;
        boolean any;
        /** Whether a sign of use was seen in it: without one it is some made blocks, and nobody can know them for a building in use. */
        boolean sign;
        private BitSet mask;
        private long made;

        boolean holds(Site s, int x, int y, int z) {
            return any && sign && y >= y0 && y <= y1 && s.covers(x, z) && mask.get(x - s.x0 + (z - s.z0) * s.wide);
        }
    }

    /** Whether a cell was seen to hold a made block (and not one an agent put down for the moment). */
    private static boolean madeSeen(World w, int x, int y, int z) {
        Block b = Sight.block(w, x, y, z);
        return b != null && b != Blocks.air && made(b, Sight.meta(w, x, y, z)) && !mine(w, x, y, z);
    }

    /** What is seen of a site, looked over again every second (a great one every ten: what is near is asked of besides). */
    static Shown shown(World w, Site s) {
        long now = w.getTotalWorldTime();
        int bl = s.z1 - s.z0 + 1;
        Shown v = s.shown;
        boolean sign = false;
        for (int[] m : s.marks) if (Sight.known(w, m[0], m[1], m[2])) {
            sign = true;
            break;
        }
        // (The first sign of use to be seen counts at once.)
        if (v != null && (v.sign || !sign) && now >= v.made && now - v.made < ((long) s.wide * bl * (s.y1 - s.y0 + 1) > 50000L ? 200 : 20)) return v;
        v = new Shown();
        v.made = now;
        v.sign = sign;
        boolean[] in = new boolean[s.wide * bl];
        for (int x = s.x0; x <= s.x1; x++) for (int z = s.z0; z <= s.z1; z++) {
            if (!s.covers(x, z)) continue;
            boolean here = false;
            for (int y = s.y0; y <= s.y1; y++) if (madeSeen(w, x, y, z)) {
                here = true;
                if (!v.sign && Sight.block(w, x, y, z) instanceof net.minecraft.block.BlockFarmland) v.sign = true;
                v.y0 = Math.min(v.y0, Math.max(0, y - 2));
                v.y1 = Math.max(v.y1, Math.min(255, y + 3));
            }
            if (!here) continue;
            v.any = true;
            v.x0 = Math.min(v.x0, Math.max(s.x0, x - NEAR));
            v.z0 = Math.min(v.z0, Math.max(s.z0, z - NEAR));
            v.x1 = Math.max(v.x1, Math.min(s.x1, x + NEAR));
            v.z1 = Math.max(v.z1, Math.min(s.z1, z + NEAR));
            for (int zz = Math.max(s.z0, z - NEAR); zz <= Math.min(s.z1, z + NEAR); zz++) for (int xx = Math.max(s.x0, x - NEAR); xx <= Math.min(s.x1, x + NEAR); xx++) in[xx - s.x0 + (zz - s.z0) * s.wide] = true;
        }
        v.mask = shut(in, s.wide, bl);
        s.shown = v;
        return v;
    }

    /**
     * The site a cell belongs to, as far as the agents can know: null where nothing made of it has been seen near, or
     * no sign of use in it (what lies about of itself is of made kinds too, mossy stones on a hill: a chest hidden
     * under them would make a building of them all). A house nobody has seen is neither told of nor refused for, and
     * the plain ground by it may be dug. Its own blocks are left standing all the same ({@link #wall}).
     */
    static Site seenAt(World w, int x, int y, int z) {
        Site s = at(w, x, y, z);
        if (s == null) return null;
        Shown v = shown(w, s);
        if (!v.sign) return null;
        if (v.holds(s, x, y, z)) return s;
        // (What has come in sight this very moment counts at once.)
        for (int yy = Math.max(s.y0, y - 3); yy <= Math.min(s.y1, y + 2); yy++) for (int zz = z - NEAR; zz <= z + NEAR; zz++) for (int xx = x - NEAR; xx <= x + NEAR; xx++) if (s.covers(xx, zz) && madeSeen(w, xx, yy, zz)) return s;
        return null;
    }

    private static int find(int[] parent, int i) {
        while (parent[i] != i) {
            parent[i] = parent[parent[i]];
            i = parent[i];
        }
        return i;
    }

    private static int tile(int chunk) {
        return Math.floorDiv(chunk, TILE);
    }

    /** The site a cell belongs to, or null. */
    static Site at(World w, int x, int y, int z) {
        if (!AgentsMod.protect) return null;
        synchronized (LOCK) {
            long now = w.getTotalWorldTime();
            // (A safety against whatever changes the world without saying so: all of it looked over afresh now and then.)
            if (now - cleared > 1200 || now < cleared) {
                cleared = now;
                SURVEYS.clear();
                TILES.clear();
            }
            int tx = tile(x >> 4), tz = tile(z >> 4);
            String k = w.provider.dimensionId + ":" + tx + ":" + tz;
            Tile t = TILES.get(k);
            if (t == null || t.partial && now - t.made > 40) TILES.put(k, t = analyse(w, tx * TILE - MARGIN, tz * TILE - MARGIN, TILE + 2 * MARGIN));
            for (Site s : t.sites) if (s.holds(x, y, z)) return s;
            return null;
        }
    }

    /**
     * Whether a cell holds a made block, seen, of a building no sign of use was seen in. It is not broken, lest it be a
     * house's outer wall. This much a refusal gives away: that there is such a sign somewhere behind it.
     */
    private static boolean wall(World w, int x, int y, int z) {
        return madeSeen(w, x, y, z) && at(w, x, y, z) != null;
    }

    /**
     * Why a block is not the agents' to break, in words; null if it is: it stands in a place a player has claimed, or
     * is part of a site (and is not something an agent put down for the moment).
     */
    static String guard(World w, int x, int y, int z) {
        if (!AgentsMod.protect) return null;
        if (mine(w, x, y, z)) return null;
        Home home = homeAt(w, x, y, z);
        Block seen = home == null ? null : Sight.block(w, x, y, z);
        if (home != null && (seen == null || !grows(seen))) return "the block at " + x + " " + y + " " + z + " is part of " + home.words() + " (its walls, or the ground it stands on)";
        synchronized (LOCK) {
            Claim c = claimAt(w, x, y, z);
            if (c != null) return "the block at " + x + " " + y + " " + z + " is in a place a player has claimed (\"" + c.name + "\")";
        }
        Site s = seenAt(w, x, y, z);
        if (s != null) return "the block at " + x + " " + y + " " + z + " is part of " + s.words(w);
        return wall(w, x, y, z) ? "the block at " + x + " " + y + " " + z + " was put there by somebody, and may be part of a building" : null;
    }

    /** Whether the block in a cell is spared: in a site or a claim, and not an agent's own to take up again. */
    static boolean spared(World w, int x, int y, int z) {
        return (kept(w, x, y, z) || wall(w, x, y, z)) && !mine(w, x, y, z);
    }

    /** Whether a cell is in a claim, or in what has been seen of a site (whatever stands in it). */
    static boolean kept(World w, int x, int y, int z) {
        if (!AgentsMod.protect) return false;
        return homeAt(w, x, y, z) != null || others(w, x, y, z);
    }

    /** Whether a cell is in a claim, or in what has been seen of a site: not in the agents' own home alone. */
    static boolean others(World w, int x, int y, int z) {
        if (!AgentsMod.protect) return false;
        synchronized (LOCK) {
            if (claimAt(w, x, y, z) != null) return true;
        }
        return seenAt(w, x, y, z) != null;
    }

    /** The sites about a place, looked over afresh: those any part of which is within so many blocks of it. */
    static List<Site> about(World w, double x, double z, int radius) {
        synchronized (LOCK) {
            int c0x = (Terrain.floor(x) - radius - 16) >> 4, c0z = (Terrain.floor(z) - radius - 16) >> 4;
            int n = Math.min(16, ((Terrain.floor(x) + radius + 16) >> 4) - c0x + 1);
            for (int cx = 0; cx < n; cx++) for (int cz = 0; cz < n; cz++) SURVEYS.remove(w.provider.dimensionId + ":" + (c0x + cx) + ":" + (c0z + cz));
            Tile t = analyse(w, c0x, c0z, n);
            List<Site> out = new ArrayList<>();
            for (Site s : t.sites) if (s.x1 >= x - radius && s.x0 <= x + radius && s.z1 >= z - radius && s.z0 <= z + radius) out.add(s);
            return out;
        }
    }

    // ---------------------------------------------------------------------------------------------- the world changing

    /** A block changed: what was known of its chunk is looked over again, if the change is to what is made. */
    private static void changed(World w, int x, int y, int z) {
        if (!w.blockExists(x, y, z)) return;
        synchronized (LOCK) {
            if (SURVEYS.isEmpty() && TILES.isEmpty()) return;
            Survey s = SURVEYS.get(w.provider.dimensionId + ":" + (x >> 4) + ":" + (z >> 4));
            if (s == null) return; // (nothing is known of the chunk, and so nothing was made of it)
            int c = (x & 15) + ((z & 15) << 4);
            boolean was = false;
            for (int r = 0; r < s.runs[c]; r++) was |= y >= s.lo[c * RUNS + r] && y <= s.hi[c * RUNS + r];
            if (!was && !made(w.getBlock(x, y, z), w.getBlockMetadata(x, y, z))) return;
        }
        changed(w, x, z);
    }

    private static void changed(World w, int x, int z) {
        synchronized (LOCK) {
            int cx = x >> 4, cz = z >> 4, dim = w.provider.dimensionId;
            SURVEYS.remove(dim + ":" + cx + ":" + cz);
            if (TILES.isEmpty()) return;
            for (int tx = tile(cx - MARGIN); tx <= tile(cx + MARGIN); tx++) for (int tz = tile(cz - MARGIN); tz <= tile(cz + MARGIN); tz++) TILES.remove(dim + ":" + tx + ":" + tz);
        }
    }

    private static final java.util.Set<World> WATCHED = java.util.Collections.newSetFromMap(new java.util.WeakHashMap<World, Boolean>());

    /** Hear of every block that changes in a world (as the code that tells the clients does). */
    static void watch(final World w) {
        if (w == null || w.isRemote) return;
        synchronized (LOCK) {
            if (!WATCHED.add(w)) return;
        }
        w.addWorldAccess(new IWorldAccess() {

            @Override
            public void markBlockForUpdate(int x, int y, int z) {
                changed(w, x, y, z);
                Store.changed(w, x, y, z);
            }

            @Override
            public void markBlockForRenderUpdate(int x, int y, int z) {}

            @Override
            public void markBlockRangeForRenderUpdate(int x0, int y0, int z0, int x1, int y1, int z1) {}

            @Override
            public void playSound(String name, double x, double y, double z, float volume, float pitch) {}

            @Override
            public void playSoundToNearExcept(EntityPlayer p, String name, double x, double y, double z, float volume, float pitch) {}

            @Override
            public void spawnParticle(String name, double x, double y, double z, double vx, double vy, double vz) {}

            @Override
            public void onEntityCreate(Entity e) {}

            @Override
            public void onEntityDestroy(Entity e) {}

            @Override
            public void playRecord(String name, int x, int y, int z) {}

            @Override
            public void broadcastSound(int a, int x, int y, int z, int data) {}

            @Override
            public void playAuxSFX(EntityPlayer p, int type, int x, int y, int z, int data) {}

            @Override
            public void destroyBlockPartially(int breaker, int x, int y, int z, int progress) {}

            @Override
            public void onStaticEntitiesChanged() {}
        });
    }

    @SubscribeEvent
    public void onWorldLoad(WorldEvent.Load event) {
        watch(event.world);
    }

    @SubscribeEvent
    public void onChunkUnload(ChunkEvent.Unload event) {
        if (event.world.isRemote) return;
        Chunk c = event.getChunk();
        synchronized (LOCK) {
            SURVEYS.remove(event.world.provider.dimensionId + ":" + c.xPosition + ":" + c.zPosition);
        }
    }

    // ---------------------------------------------------------------------------------------------- told to a planner

    private static String label(World w, int x, int y, int z) {
        Block b = w.getBlock(x, y, z);
        ItemStack st = Spec.stack(w, x, y, z, b);
        String l = st == null ? "" : Spec.label(st);
        return l.isEmpty() ? Agent.blockName(b) : l;
    }

    /** A site as a planner is told of it: where it is, and what stands in it to be used. */
    static Map<String, Object> told(World w, Site s, double px, double py, double pz) {
        Map<String, Object> m = new LinkedHashMap<>();
        Shown v = shown(w, s);
        m.put("box", new int[] { v.x0, v.y0, v.z0, v.x1, v.y1, v.z1 });
        double dx = Math.max(0D, Math.max(v.x0 - px, px - v.x1 - 1)), dz = Math.max(0D, Math.max(v.z0 - pz, pz - v.z1 - 1));
        m.put("distance", Agent.r(Math.sqrt(dx * dx + dz * dz)));
        m.put("inside", v.holds(s, Terrain.floor(px), Terrain.floor(py), Terrain.floor(pz)));
        List<Object> chests = new ArrayList<>(), furnaces = new ArrayList<>(), beds = new ArrayList<>(), doors = new ArrayList<>();
        Map<String, List<int[]>> others = new java.util.TreeMap<>();
        for (int[] k : s.marks) {
            int[] at = { k[0], k[1], k[2] };
            Block b = w.getBlock(k[0], k[1], k[2]);
            if (k[3] == FIELD || !Sight.known(w, k[0], k[1], k[2])) continue;
            if (k[3] == DOOR) doors.add(at);
            else if (k[3] == BED) beds.add(at);
            else if (k[3] == HOLDS && Store.chests()
                .matches(w, k[0], k[1], k[2], b, w.getBlockMetadata(k[0], k[1], k[2]))) {
                    Map<String, Object> c = new LinkedHashMap<>();
                    c.put("at", at);
                    Store.Seen seen = Store.seen(w, k[0], k[1], k[2]);
                    if (seen == null) c.put("opened", false);
                    else {
                        Map<String, Integer> has = new java.util.TreeMap<>();
                        for (ItemStack st : seen.stacks) has.merge(Spec.label(st), st.stackSize, Integer::sum);
                        c.put("holds", has);
                        c.put("free", seen.free);
                    }
                    chests.add(c);
                } else if (b instanceof net.minecraft.block.BlockFurnace) furnaces.add(at);
            else others.computeIfAbsent(label(w, k[0], k[1], k[2]), x -> new ArrayList<>())
                .add(at);
        }
        m.put("chests", chests);
        if (!furnaces.isEmpty()) m.put("furnaces", furnaces);
        if (!others.isEmpty()) {
            // (Each kind of thing with a window, and where the first few of them stand.)
            Map<String, Object> o = new LinkedHashMap<>();
            for (Map.Entry<String, List<int[]>> e : others.entrySet()) {
                Map<String, Object> one = new LinkedHashMap<>();
                one.put("count", e.getValue().size());
                one.put("at", e.getValue().subList(0, Math.min(4, e.getValue().size())));
                o.put(e.getKey(), one);
                if (o.size() >= 30) break;
            }
            m.put("stations", o);
        }
        if (!beds.isEmpty()) m.put("beds", beds);
        m.put("doors", doors.size() <= 8 ? doors : doors.size());
        // The fields: tilled earth, and what grows on it.
        int tilled = 0;
        int[] f = { Integer.MAX_VALUE, 0, Integer.MAX_VALUE, Integer.MIN_VALUE, 0, Integer.MIN_VALUE };
        Map<String, int[]> crops = new java.util.TreeMap<>();
        if ((long) (s.x1 - s.x0 + 1) * (s.z1 - s.z0 + 1) * (s.y1 - s.y0 + 1) <= 600000L) for (int x = s.x0; x <= s.x1; x++) for (int z = s.z0; z <= s.z1; z++) {
            if (!s.covers(x, z) || !w.blockExists(x, 64, z)) continue;
            for (int y = s.y0; y <= s.y1; y++) {
                if (!(Sight.block(w, x, y, z) instanceof net.minecraft.block.BlockFarmland)) continue;
                tilled++;
                f[0] = Math.min(f[0], x);
                f[2] = Math.min(f[2], z);
                f[3] = Math.max(f[3], x);
                f[5] = Math.max(f[5], z);
                f[1] = f[4] = y;
                Block on = Sight.block(w, x, y + 1, z);
                if (on == null) continue;
                if (on.isAir(w, x, y + 1, z)) crops.computeIfAbsent("(bare)", k -> new int[2])[1]++;
                else {
                    int meta = Sight.meta(w, x, y + 1, z);
                    boolean ripe = on instanceof net.minecraft.block.BlockCrops && meta >= 7;
                    crops.computeIfAbsent(Agent.blockName(on), k -> new int[2])[ripe ? 0 : 1]++;
                }
            }
        }
        if (tilled > 0) {
            Map<String, Object> field = new LinkedHashMap<>();
            field.put("tilled", tilled);
            field.put("box", f);
            Map<String, Object> grows = new LinkedHashMap<>();
            for (Map.Entry<String, int[]> e : crops.entrySet()) grows.put(e.getKey(), e.getValue()[0] > 0 ? e.getValue()[0] + " ripe, " + e.getValue()[1] + " not" : e.getValue()[1]);
            field.put("grows", grows);
            m.put("field", field);
        }
        return m;
    }
}
