package net.minecraft.world.chunk;

import net.minecraft.world.chunk.storage.ExtendedBlockStorage;

public class Chunk {

    private final ExtendedBlockStorage[] all = new ExtendedBlockStorage[16];

    public ExtendedBlockStorage[] getBlockStorageArray() {
        return all;
    }

    public net.minecraft.block.Block getBlock(int x, int y, int z) {
        ExtendedBlockStorage s = all[y >> 4];
        return s == null ? net.minecraft.init.Blocks.air : s.getBlockByExtId(x, y & 15, z);
    }

    public int getBlockMetadata(int x, int y, int z) {
        ExtendedBlockStorage s = all[y >> 4];
        return s == null ? 0 : s.getExtBlockMetadata(x, y & 15, z);
    }
}
