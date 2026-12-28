package com.philipxjm.agents;

import java.util.Collections;
import java.util.Map;
import java.util.WeakHashMap;

import net.minecraft.entity.item.EntityItem;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.entity.player.EntityPlayerMP;
import net.minecraft.item.ItemStack;
import net.minecraft.world.World;
import net.minecraftforge.event.entity.EntityJoinWorldEvent;
import net.minecraftforge.event.entity.player.EntityItemPickupEvent;
import net.minecraftforge.event.world.BlockEvent;

import cpw.mods.fml.common.eventhandler.EventPriority;
import cpw.mods.fml.common.eventhandler.SubscribeEvent;

/**
 * What falls out of a block that an agent has broken is left to that agent by the others for a while, as people who
 * work side by side would. Agents about one chest took up each other's crafting tables and ore as they stood there.
 * Players are not held to it, and nothing is kept from anybody for longer than ten seconds.
 */
public final class Drops {

    static final Drops INSTANCE = new Drops();

    /** Ticks for which a thing is left to whoever broke the block. */
    private static final int LEFT = 200;

    private static final class Owner {

        final String name;
        final long until;

        Owner(String name, long until) {
            this.name = name;
            this.until = until;
        }
    }

    /** (Asked by the agents' own threads too.) */
    private final Map<EntityItem, Owner> owners = Collections.synchronizedMap(new WeakHashMap<>());

    /** The block an agent has broken last: what comes into the world there in the same tick fell out of it. */
    private EntityPlayer digger;
    private World world;
    private int x, y, z;
    private long tick;

    private Drops() {}

    @SubscribeEvent(priority = EventPriority.LOWEST)
    public void onBreak(BlockEvent.BreakEvent event) {
        EntityPlayer p = event.getPlayer();
        digger = p instanceof EntityPlayerMP && Agents.INSTANCE.is((EntityPlayerMP) p) ? p : null;
        world = digger == null ? null : event.world;
        x = event.x;
        y = event.y;
        z = event.z;
        tick = event.world.getTotalWorldTime();
    }

    @SubscribeEvent
    public void onJoin(EntityJoinWorldEvent event) {
        if (digger == null || event.world != world || !(event.entity instanceof EntityItem) || event.world.getTotalWorldTime() != tick) return;
        EntityItem e = (EntityItem) event.entity;
        if (Math.abs(e.posX - x - 0.5D) > 1D || Math.abs(e.posY - y - 0.5D) > 1D || Math.abs(e.posZ - z - 0.5D) > 1D) return;
        owners.put(e, new Owner(digger.getCommandSenderName(), tick + LEFT));
    }

    @SubscribeEvent
    public void onPickup(EntityItemPickupEvent event) {
        if (!(event.entityPlayer instanceof EntityPlayerMP) || !Agents.INSTANCE.is((EntityPlayerMP) event.entityPlayer) || !anothers(event.item, event.entityPlayer)) return;
        Owner o = owners.get(event.item);
        ItemStack st = event.item.getEntityItem();
        if (o == null || st == null) return;
        // (Who is dead, gone or has no room for it will not come for it.)
        for (Agent a : Agents.INSTANCE.all()) if (a.name.equals(o.name) && a.player.isEntityAlive() && a.player.dimension == event.entityPlayer.dimension && Inv.room(a.player, st) > 0) event.setCanceled(true);
    }

    /**
     * Whether a thing that lies about is still left to another agent, whose block it fell out of. (Asked of the time alone:
     * `collect` leaves it the full ten seconds, though its owner be dead or gone. Whoever walks over it has it at once then.)
     */
    static boolean anothers(EntityItem e, EntityPlayer p) {
        Owner o = INSTANCE.owners.get(e);
        return o != null && !o.name.equals(p.getCommandSenderName()) && e.worldObj.getTotalWorldTime() < o.until;
    }
}
