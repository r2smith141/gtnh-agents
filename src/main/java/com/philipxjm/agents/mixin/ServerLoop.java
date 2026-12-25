package com.philipxjm.agents.mixin;

import net.minecraft.server.MinecraftServer;

import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

import com.philipxjm.agents.Time;

/**
 * Where the server's loop runs a tick, {@link Time} is asked instead: it runs that one tick, or none, or several. With
 * the config's time.enabled off it does nothing else than run the tick. (Of the pack's mods none changes these calls;
 * should one take them first, the time orders say they cannot work, and the server runs as it would.)
 */
@Mixin(MinecraftServer.class)
public abstract class ServerLoop {

    @Redirect(method = "run", remap = false, require = 0, at = @At(value = "INVOKE", target = "Lnet/minecraft/server/MinecraftServer;tick()V", remap = true))
    private void gtnhagents$tick(MinecraftServer server) {
        Time.turn(server);
    }
}
