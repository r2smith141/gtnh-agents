package com.philipxjm.agents;

import java.nio.charset.StandardCharsets;

import net.minecraft.entity.player.EntityPlayerMP;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import cpw.mods.fml.common.network.NetworkRegistry;
import cpw.mods.fml.common.network.simpleimpl.IMessage;
import cpw.mods.fml.common.network.simpleimpl.IMessageHandler;
import cpw.mods.fml.common.network.simpleimpl.MessageContext;
import cpw.mods.fml.common.network.simpleimpl.SimpleNetworkWrapper;
import cpw.mods.fml.relauncher.Side;
import io.netty.buffer.ByteBuf;

/**
 * The line between the server and a player's game that has this mod as well. The game speaks first ("hello"); only
 * then is anything sent to it, so a client without the mod is never sent what it does not know. What is said is JSON.
 */
public final class Wire {

    private Wire() {}

    public static final int PROTOCOL = 1;

    private static final SimpleNetworkWrapper LINE = NetworkRegistry.INSTANCE.newSimpleChannel(AgentsMod.MODID);

    static void open() {
        LINE.registerMessage(FromGame.class, ToServer.class, 0, Side.SERVER);
        LINE.registerMessage(FromServer.class, ToGame.class, 1, Side.CLIENT);
    }

    static void toPlayer(EntityPlayerMP p, String json) {
        ToGame m = new ToGame();
        m.json = json;
        LINE.sendTo(m, p);
    }

    /** From a player's game to the server it is on. */
    public static void toServer(JsonObject o) {
        ToServer m = new ToServer();
        m.json = o.toString();
        LINE.sendToServer(m);
    }

    public abstract static class Words implements IMessage {

        String json = "";

        /** The most that is read: a client is not to make the server hold much. */
        abstract int most();

        @Override
        public void fromBytes(ByteBuf buf) {
            int n = buf.readInt();
            if (n < 0 || n > most() || n > buf.readableBytes()) throw new IllegalArgumentException("a message of " + n + " bytes");
            byte[] b = new byte[n];
            buf.readBytes(b);
            json = new String(b, StandardCharsets.UTF_8);
        }

        @Override
        public void toBytes(ByteBuf buf) {
            byte[] b = json.getBytes(StandardCharsets.UTF_8);
            buf.writeInt(b.length);
            buf.writeBytes(b);
        }
    }

    public static final class ToServer extends Words {

        @Override
        int most() {
            return 1024;
        }
    }

    public static final class ToGame extends Words {

        @Override
        int most() {
            return 1 << 20;
        }
    }

    // (Both are called on the network's threads: what is heard is carried over to the game's own.)

    public static final class FromGame implements IMessageHandler<ToServer, IMessage> {

        @Override
        public IMessage onMessage(ToServer m, MessageContext ctx) {
            final EntityPlayerMP p = ctx.getServerHandler().playerEntity;
            final JsonObject o;
            try {
                o = new JsonParser().parse(m.json)
                    .getAsJsonObject();
                if (o.has("hello")) {
                    // (A game with an older jar does not ask for the agents' tasks, and would not know them.)
                    boolean tasks = o.has("tasks");
                    Agents.later(() -> {
                        Board.watch(p);
                        if (tasks) Bubbles.watch(p);
                    });
                }
                else if (o.has("unpin")) {
                    String id = o.get("unpin")
                        .getAsString();
                    Agents.later(() -> Board.dismiss(p, id));
                }
            } catch (RuntimeException e) {
                AgentLog.info("not understood, from " + p.getCommandSenderName() + "'s game: " + e.getMessage());
            }
            return null;
        }
    }

    public static final class FromServer implements IMessageHandler<ToGame, IMessage> {

        @Override
        public IMessage onMessage(ToGame m, MessageContext ctx) {
            AgentsMod.side.heard(m.json);
            return null;
        }
    }
}
