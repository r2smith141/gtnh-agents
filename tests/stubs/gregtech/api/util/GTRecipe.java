package gregtech.api.util;

public class GTRecipe {

    public net.minecraft.item.ItemStack[] mInputs, mOutputs;
    public net.minecraftforge.fluids.FluidStack[] mFluidInputs, mFluidOutputs;
    public int[] mOutputChances;
    public int mDuration, mEUt;
    public boolean mHidden, mFakeRecipe, mEnabled = true;
}
