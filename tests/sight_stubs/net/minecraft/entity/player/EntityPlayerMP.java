package net.minecraft.entity.player;

import net.minecraft.util.AxisAlignedBB;
import net.minecraft.world.World;

public class EntityPlayerMP {

    public World worldObj;
    public double posX, posY, posZ;
    public final AxisAlignedBB boundingBox = new AxisAlignedBB();
    private final java.util.UUID id;

    public EntityPlayerMP(World w, long n) {
        worldObj = w;
        id = new java.util.UUID(7L, n);
    }

    public void to(double x, double y, double z) {
        posX = x;
        posY = y;
        posZ = z;
        boundingBox.minX = x - 0.3D;
        boundingBox.maxX = x + 0.3D;
        boundingBox.minY = y;
        boundingBox.maxY = y + 1.8D;
        boundingBox.minZ = z - 0.3D;
        boundingBox.maxZ = z + 0.3D;
    }

    public float getEyeHeight() {
        return 1.62F;
    }

    public java.util.UUID getUniqueID() {
        return id;
    }
}
