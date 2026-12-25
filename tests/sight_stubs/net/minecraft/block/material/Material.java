package net.minecraft.block.material;

public class Material {
    public static final Material air = new Material(false, false), rock = new Material(true, false), leaves = new Material(true, false), water = new Material(false, true), lava = new Material(false, true),
        glass = new Material(true, false), ice = new Material(true, false), plants = new Material(false, false), vine = new Material(false, false), web = new Material(false, false), fire = new Material(false, false), portal = new Material(false, false);
    private final boolean solid, liquid;

    Material(boolean solid, boolean liquid) {
        this.solid = solid;
        this.liquid = liquid;
    }

    public boolean blocksMovement() {
        return solid;
    }

    public boolean isLiquid() {
        return liquid;
    }
}
