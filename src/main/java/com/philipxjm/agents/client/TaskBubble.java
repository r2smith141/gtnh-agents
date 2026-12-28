package com.philipxjm.agents.client;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.FontRenderer;
import net.minecraft.client.gui.Gui;
import net.minecraft.client.renderer.entity.RenderManager;
import net.minecraft.entity.EntityLivingBase;
import net.minecraft.entity.player.EntityPlayer;
import net.minecraft.util.MathHelper;
import net.minecraft.util.MovingObjectPosition;
import net.minecraft.util.Vec3;
import net.minecraftforge.client.event.RenderWorldLastEvent;

import org.lwjgl.opengl.GL11;

import cpw.mods.fml.common.eventhandler.SubscribeEvent;

/** A small bubble over the head of the agent the player looks at: the job it has, and what it is doing for it. */
public final class TaskBubble {

    /** How far off an agent may be, in blocks, and how long the bubble stays once looked away from, in milliseconds. */
    private static final double FAR = 48D;
    private static final long STAYS = 400L;
    private static final int WIDE = 140, PAPER = 0xE8F7F5EC, EDGE = 0xFF3A3A3A, INK = 0xFF202020, FAINT = 0xFF6A6A6A;

    private int shown = -1;
    private long until;

    @SubscribeEvent
    public void onWorldDrawn(RenderWorldLastEvent event) {
        Minecraft mc = Minecraft.getMinecraft();
        Map<String, List<String>> tasks = PlayerGame.tasks;
        if (tasks == null || mc.theWorld == null || mc.renderViewEntity == null || !Minecraft.isGuiEnabled()) return;
        long now = Minecraft.getSystemTime();
        EntityPlayer at = lookedAt(mc, tasks, event.partialTicks);
        if (at != null) {
            shown = at.getEntityId();
            until = now + STAYS;
        } else if (now < until && mc.theWorld.getEntityByID(shown) instanceof EntityPlayer) at = (EntityPlayer) mc.theWorld.getEntityByID(shown);
        if (at == null) return;
        List<String> lines = tasks.get(at.getCommandSenderName());
        if (lines != null && !lines.isEmpty()) draw(mc, at, lines, event.partialTicks);
    }

    /** The nearest agent on the line of sight, with nothing solid before it. */
    private static EntityPlayer lookedAt(Minecraft mc, Map<String, List<String>> tasks, float partial) {
        EntityLivingBase self = mc.renderViewEntity;
        Vec3 eye = self.getPosition(partial), look = self.getLook(partial);
        Vec3 end = eye.addVector(look.xCoord * FAR, look.yCoord * FAR, look.zCoord * FAR);
        EntityPlayer best = null;
        double nearest = FAR;
        for (Object o : mc.theWorld.playerEntities) {
            EntityPlayer p = (EntityPlayer) o;
            if (p == self || p == mc.thePlayer || p.isInvisible() || !tasks.containsKey(p.getCommandSenderName())) continue;
            // (A body far off is a few dots wide: a little beside it is meant for it as well.)
            double room = 0.2D + 0.015D * Math.sqrt(p.getDistanceSqToEntity(self));
            MovingObjectPosition hit = p.boundingBox.expand(room, room, room)
                .calculateIntercept(eye, end);
            double d = hit == null ? FAR : eye.distanceTo(hit.hitVec);
            if (d < nearest) {
                nearest = d;
                best = p;
            }
        }
        if (best == null) return null;
        // (Leaves, glass and grass are seen through; what fills its cube is not.)
        for (double d = 0D; d < nearest; d += 0.1D) if (mc.theWorld.getBlock(MathHelper.floor_double(eye.xCoord + look.xCoord * d), MathHelper.floor_double(eye.yCoord + look.yCoord * d), MathHelper.floor_double(eye.zCoord + look.zCoord * d))
            .isOpaqueCube()) return null;
        return best;
    }

    private static void draw(Minecraft mc, EntityPlayer p, List<String> lines, float partial) {
        FontRenderer font = mc.fontRenderer;
        List<String> text = new ArrayList<>();
        int first = 0, wide = 0;
        for (int i = 0; i < lines.size(); i++) {
            text.addAll(wrapped(font, lines.get(i)));
            if (i == 0) first = text.size();
        }
        for (String s : text) wide = Math.max(wide, font.getStringWidth(s));
        int half = wide / 2 + 4, high = text.size() * 10 + 5;

        double x = p.lastTickPosX + (p.posX - p.lastTickPosX) * partial - RenderManager.renderPosX;
        double y = p.lastTickPosY + (p.posY - p.lastTickPosY) * partial - RenderManager.renderPosY;
        double z = p.lastTickPosZ + (p.posZ - p.lastTickPosZ) * partial - RenderManager.renderPosZ;
        double away = Math.sqrt(x * x + y * y + z * z);
        // (Farther off it is drawn larger, so that it can still be read.)
        float scale = 0.018F * (float) Math.max(1D, away / 7D);
        GL11.glPushMatrix();
        // (Over the name, which the game writes half a block above the head.)
        GL11.glTranslated(x, y + p.height + 0.6D, z);
        GL11.glRotatef(-RenderManager.instance.playerViewY, 0F, 1F, 0F);
        GL11.glRotatef(RenderManager.instance.playerViewX, 1F, 0F, 0F);
        GL11.glScalef(-scale, -scale, scale);
        GL11.glDisable(GL11.GL_LIGHTING);
        GL11.glDisable(GL11.GL_DEPTH_TEST);
        GL11.glDisable(GL11.GL_CULL_FACE);
        GL11.glDepthMask(false);
        int bottom = -5, top = bottom - high;
        Gui.drawRect(-half + 1, top - 1, half - 1, top, EDGE);
        Gui.drawRect(-half + 1, bottom, half - 1, bottom + 1, EDGE);
        Gui.drawRect(-half - 1, top + 1, -half, bottom - 1, EDGE);
        Gui.drawRect(half, top + 1, half + 1, bottom - 1, EDGE);
        Gui.drawRect(-half, top, -half + 1, top + 1, EDGE);
        Gui.drawRect(half - 1, top, half, top + 1, EDGE);
        Gui.drawRect(-half, bottom - 1, -half + 1, bottom, EDGE);
        Gui.drawRect(half - 1, bottom - 1, half, bottom, EDGE);
        Gui.drawRect(-half + 1, top, half - 1, bottom, PAPER);
        Gui.drawRect(-half, top + 1, -half + 1, bottom - 1, PAPER);
        Gui.drawRect(half - 1, top + 1, half, bottom - 1, PAPER);
        // The point of it, down to the name.
        for (int i = 0; i < 3; i++) {
            Gui.drawRect(-3 + i, bottom + i, 3 - i, bottom + i + 1, PAPER | 0xFF000000);
            Gui.drawRect(-4 + i, bottom + i, -3 + i, bottom + i + 1, EDGE);
            Gui.drawRect(3 - i, bottom + i, 4 - i, bottom + i + 1, EDGE);
        }
        Gui.drawRect(-1, bottom + 3, 1, bottom + 4, EDGE);
        GL11.glEnable(GL11.GL_TEXTURE_2D);
        for (int i = 0; i < text.size(); i++) font.drawString(text.get(i), -font.getStringWidth(text.get(i)) / 2, top + 3 + i * 10, i < first ? INK : FAINT);
        GL11.glDepthMask(true);
        GL11.glEnable(GL11.GL_CULL_FACE);
        GL11.glEnable(GL11.GL_DEPTH_TEST);
        GL11.glDisable(GL11.GL_BLEND);
        GL11.glColor4f(1F, 1F, 1F, 1F);
        GL11.glPopMatrix();
    }

    /** On two lines at most. */
    private static List<String> wrapped(FontRenderer font, String s) {
        List<String> out = new ArrayList<>();
        for (Object part : font.listFormattedStringToWidth(s, WIDE)) {
            if (out.size() == 2) {
                out.set(1, font.trimStringToWidth(out.get(1), WIDE - 6) + "...");
                break;
            }
            out.add((String) part);
        }
        return out;
    }
}
