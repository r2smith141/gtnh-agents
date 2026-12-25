package net.minecraft.world.chunk.storage;

import net.minecraft.block.Block;

public class ExtendedBlockStorage {

    public final char[] ids = new char[4096];
    public final byte[] metas = new byte[4096];

    public Block getBlockByExtId(int x, int y, int z) {
        return Block.ALL.get(ids[y << 8 | z << 4 | x]);
    }

    public int getExtBlockMetadata(int x, int y, int z) {
        return metas[y << 8 | z << 4 | x];
    }
}
