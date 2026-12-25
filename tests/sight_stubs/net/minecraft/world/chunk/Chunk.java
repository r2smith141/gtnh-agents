package net.minecraft.world.chunk;

import net.minecraft.world.chunk.storage.ExtendedBlockStorage;

public class Chunk {

    private final ExtendedBlockStorage[] all = new ExtendedBlockStorage[16];

    public ExtendedBlockStorage[] getBlockStorageArray() {
        return all;
    }
}
