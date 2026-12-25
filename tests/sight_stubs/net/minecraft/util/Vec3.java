package net.minecraft.util;

public class Vec3 {

    public double xCoord, yCoord, zCoord;

    public static Vec3 createVectorHelper(double x, double y, double z) {
        Vec3 v = new Vec3();
        v.xCoord = x;
        v.yCoord = y;
        v.zCoord = z;
        return v;
    }
}
