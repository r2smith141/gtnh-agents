package net.minecraft.tileentity;

public class TileEntityFurnace {

    public static int getItemBurnTime(net.minecraft.item.ItemStack st) {
        return st.getItemDamage() % 7 == 0 ? 100 : 0;
    }
}
