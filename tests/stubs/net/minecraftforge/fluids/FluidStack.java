package net.minecraftforge.fluids;

public class FluidStack {

    public int amount;
    private final Fluid fluid;

    public FluidStack(Fluid f, int amount) {
        fluid = f;
        this.amount = amount;
    }

    public Fluid getFluid() {
        return fluid;
    }
}
