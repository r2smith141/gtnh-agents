package net.minecraft.item;

public class Item {

    public static final net.minecraft.util.RegistryNamespaced itemRegistry = new net.minecraft.util.RegistryNamespaced();
    public int stack = 64;
    public boolean container;

    public static Item getItemFromBlock(net.minecraft.block.Block b) {
        return null;
    }

    public static int getIdFromItem(Item i) {
        return System.identityHashCode(i);
    }

    public int getItemStackLimit(ItemStack st) {
        return stack;
    }

    public boolean hasContainerItem(ItemStack st) {
        return container;
    }

    public ItemStack getContainerItem(ItemStack st) {
        return st;
    }

    public boolean doesContainerItemLeaveCraftingGrid(ItemStack st) {
        return false;
    }

    public boolean isDamageable() {
        return false;
    }
}
