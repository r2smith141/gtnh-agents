package net.minecraft.item;

public class ItemStack {

    private final Item item;
    private int damage;
    public int stackSize;

    public ItemStack(Item item, int n, int damage) {
        this.item = item;
        this.stackSize = n;
        this.damage = Math.max(0, damage);
    }

    public Item getItem() {
        return item;
    }

    public int getItemDamage() {
        return damage;
    }

    public void setItemDamage(int d) {
        damage = d;
    }

    public int getMaxStackSize() {
        return item.stack;
    }

    public boolean hasTagCompound() {
        return false;
    }

    public net.minecraft.nbt.NBTTagCompound getTagCompound() {
        return null;
    }

    public String getDisplayName() {
        return "Thing " + Item.itemRegistry.getNameForObject(item) + " " + damage;
    }

    public ItemStack copy() {
        return new ItemStack(item, stackSize, damage);
    }
}
