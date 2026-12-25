package com.philipxjm.agents;

import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.SocketAddress;
import java.util.ArrayDeque;
import java.util.Deque;
import java.util.List;

import net.minecraft.network.EnumConnectionState;
import net.minecraft.network.NetworkManager;
import net.minecraft.network.Packet;
import net.minecraft.network.play.server.S02PacketChat;
import net.minecraft.network.play.server.S40PacketDisconnect;
import net.minecraft.util.ChatComponentText;
import net.minecraft.util.IChatComponent;

import cpw.mods.fml.relauncher.ReflectionHelper;
import io.netty.channel.ChannelHandlerContext;
import io.netty.channel.ChannelOutboundHandlerAdapter;
import io.netty.channel.ChannelPromise;
import io.netty.channel.embedded.EmbeddedChannel;
import io.netty.util.ReferenceCountUtil;
import io.netty.util.concurrent.GenericFutureListener;

/**
 * An agent's connection: a real {@link NetworkManager} on a channel with nobody at its other end. What the server
 * sends the agent is dropped (the agent's side of things is read off the server's own state), but for chat, which is
 * kept as what the agent heard, and a kick, which closes the connection as it would a client's. The channel is there
 * because code all over reaches for it ({@code netManager.channel().attr(...)}: FML's own, for one).
 */
final class AgentConnection extends NetworkManager {

    private static final SocketAddress NOWHERE = new InetSocketAddress(InetAddress.getLoopbackAddress(), 0);
    private static final int HEARD = 50, ANSWERS = 20;

    private volatile IChatComponent closed;
    /** The last chat lines sent to the agent, oldest first, each with its number in {@link #heardCount}'s count. */
    final Deque<String> heard = new ArrayDeque<>();
    int heardCount;
    /** While the agent clicks: the thread it clicks on, and the lines the game answers the click with. */
    private volatile Thread clicking;
    private List<String> answers;

    AgentConnection() {
        super(false);
        // (The channel's becoming active hands it to the NetworkManager: channelActive.)
        new EmbeddedChannel(new ChannelOutboundHandlerAdapter() {

            @Override
            public void write(ChannelHandlerContext ctx, Object msg, ChannelPromise promise) {
                ReferenceCountUtil.release(msg);
                promise.setSuccess();
            }
        }, this);
        if (channel() == null) throw new IllegalStateException("the agent's channel did not come up");
        setConnectionState(EnumConnectionState.PLAY);
    }

    /** A click made, with the chat lines it is answered with (to this agent) added to 'told'. */
    void click(List<String> told, Runnable click) {
        answers = told;
        clicking = Thread.currentThread();
        try {
            click.run();
        } finally {
            clicking = null;
        }
    }

    IChatComponent closedBecause() {
        return closed;
    }

    @Override
    public void scheduleOutboundPacket(Packet packet, GenericFutureListener... listeners) {
        if (packet instanceof S02PacketChat) {
            IChatComponent c = ReflectionHelper.getPrivateValue(S02PacketChat.class, (S02PacketChat) packet, "field_148919_a");
            // (Players' chat comes on threads of its own: what is sent on the click's thread before it is over is the game's word to it.)
            if (c != null && Thread.currentThread() == clicking && answers.size() < ANSWERS) {
                String line = c.getUnformattedText().replaceAll("\u00a7.", "");
                if (!answers.contains(line)) answers.add(line);
            }
            if (c != null) synchronized (heard) {
                heard.addLast(c.getUnformattedText());
                heardCount++;
                while (heard.size() > HEARD) heard.removeFirst();
            }
        } else if (packet instanceof S40PacketDisconnect) {
            IChatComponent c = ReflectionHelper.getPrivateValue(S40PacketDisconnect.class, (S40PacketDisconnect) packet, "field_149167_a");
            closeChannel(c != null ? c : new ChatComponentText("kicked"));
        }
    }

    @Override
    public void processReceivedPackets() {}

    @Override
    public SocketAddress getSocketAddress() {
        return NOWHERE;
    }

    @Override
    public void closeChannel(IChatComponent message) {
        if (closed == null) closed = message != null ? message : new ChatComponentText("closed");
    }

    @Override
    public boolean isChannelOpen() {
        return closed == null;
    }

    @Override
    public boolean isLocalChannel() {
        return false;
    }

    @Override
    public void disableAutoRead() {}
}
