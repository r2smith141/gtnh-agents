package net.minecraft.world;

import java.util.HashMap;
import java.util.Map;

import net.minecraft.block.Block;
import net.minecraft.init.Blocks;
import net.minecraft.world.chunk.Chunk;
import net.minecraft.world.chunk.storage.ExtendedBlockStorage;

public class World {

    public static final class Provider {

        public int dimensionId;
        public boolean hasNoSky;
    }

    public final class Chunks {

        public boolean chunkExists(int cx, int cz) {
            return chunks.containsKey(key(cx, cz));
        }
    }

    public final Provider provider = new Provider();
    public final Map<Long, Chunk> chunks = new HashMap<>();
    private final Chunks provides = new Chunks();

    public static long key(int cx, int cz) {
        return (long) cx << 32 | cz & 0xFFFFFFFFL;
    }

    public Chunks getChunkProvider() {
        return provides;
    }

    public Chunk getChunkFromChunkCoords(int cx, int cz) {
        return chunks.get(key(cx, cz));
    }

    public boolean blockExists(int x, int y, int z) {
        return y >= 0 && y < 256 && chunks.containsKey(key(x >> 4, z >> 4));
    }

    private ExtendedBlockStorage at(int x, int y, int z) {
        return y < 0 || y > 255 ? null : chunks.get(key(x >> 4, z >> 4))
            .getBlockStorageArray()[y >> 4];
    }

    public Block getBlock(int x, int y, int z) {
        ExtendedBlockStorage s = at(x, y, z);
        return s == null ? Blocks.air : s.getBlockByExtId(x & 15, y & 15, z & 15);
    }

    public int getBlockMetadata(int x, int y, int z) {
        ExtendedBlockStorage s = at(x, y, z);
        return s == null ? 0 : s.getExtBlockMetadata(x & 15, y & 15, z & 15);
    }

    public void set(int x, int y, int z, Block b, int meta) {
        Chunk c = chunks.get(key(x >> 4, z >> 4));
        if (c == null || y < 0 || y > 255) return;
        ExtendedBlockStorage[] all = c.getBlockStorageArray();
        ExtendedBlockStorage s = all[y >> 4];
        if (s == null) {
            if (b == Blocks.air) return;
            s = all[y >> 4] = new ExtendedBlockStorage();
        }
        int i = (y & 15) << 8 | (z & 15) << 4 | x & 15;
        s.ids[i] = (char) b.id;
        s.metas[i] = (byte) meta;
    }
}
