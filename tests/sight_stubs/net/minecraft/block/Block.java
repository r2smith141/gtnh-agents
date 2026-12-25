package net.minecraft.block;

import java.util.ArrayList;
import java.util.List;

import net.minecraft.block.material.Material;
import net.minecraft.util.MovingObjectPosition;
import net.minecraft.util.Vec3;
import net.minecraft.world.World;

/** A block of the made-up world: a whole cube, or, with a height, its lower part (a slab). */
public class Block {

    public static final List<Block> ALL = new ArrayList<>();
    public static final Registry blockRegistry = new Registry();
    public final int id;
    public final String name;
    private final Material material;
    private final double high;
    private final boolean tile;

    public Block(String name, Material material, double high, boolean tile) {
        id = ALL.size();
        ALL.add(this);
        this.name = name;
        this.material = material;
        this.high = high;
        this.tile = tile;
    }

    public static final class Registry {

        public Object getObject(String n) {
            for (Block b : ALL) if (b.name.equals(n)) return b;
            return null;
        }

        public String getNameForObject(Object b) {
            return ((Block) b).name;
        }
    }

    public static int getIdFromBlock(Block b) {
        return b.id;
    }

    public Material getMaterial() {
        return material;
    }

    public boolean isOpaqueCube() {
        return high == 1D && material == Material.rock;
    }

    public boolean hasTileEntity(int meta) {
        return tile;
    }

    public boolean isAir(World w, int x, int y, int z) {
        return material == Material.air;
    }

    public boolean isLeaves(World w, int x, int y, int z) {
        return material == Material.leaves;
    }

    public boolean isWood(World w, int x, int y, int z) {
        return false;
    }

    /** Whether the line from a to b comes through the box; by its near and far side on each axis. */
    public MovingObjectPosition collisionRayTrace(World w, int x, int y, int z, Vec3 a, Vec3 b) {
        double[] p = { a.xCoord, a.yCoord, a.zCoord }, d = { b.xCoord - a.xCoord, b.yCoord - a.yCoord, b.zCoord - a.zCoord }, lo = { x, y, z }, hi = { x + 1, y + high, z + 1 };
        double in = 0D, out = 1D;
        for (int i = 0; i < 3; i++) {
            if (d[i] == 0D) {
                if (p[i] < lo[i] || p[i] > hi[i]) return null;
                continue;
            }
            double s = (lo[i] - p[i]) / d[i], t = (hi[i] - p[i]) / d[i];
            in = Math.max(in, Math.min(s, t));
            out = Math.min(out, Math.max(s, t));
        }
        return in <= out ? new MovingObjectPosition() : null;
    }
}
