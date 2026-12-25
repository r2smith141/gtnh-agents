package com.philipxjm.agents;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.locks.ReentrantLock;
import java.util.function.Supplier;

/**
 * Ways looked for by several threads at once, while the server's own waits for them (and takes a part itself): once in a
 * tick, before the agents' turns. Since the server stands still meanwhile nothing in the world changes under a search,
 * and nobody looks about; what is found is taken up in the agents' turns, on the server's thread, as ever.
 *
 * What a search asks of the world beyond what the agents have seen goes through {@link #world}, one at a time: a block
 * may change its own bounds to answer, and the list of loaded chunks is told right to its owner alone ({@link ChunkOwner}).
 */
final class Together {

    private Together() {}

    /** One who looks for a way. */
    interface Seeker {

        /** For so long at the most (nanoseconds). On another thread than the server's. */
        void seek(long nanos);
    }

    private static final class Wish {

        final Seeker who;
        final Load.Think turn;

        Wish(Seeker who, Load.Think turn) {
            this.who = who;
            this.turn = turn;
        }
    }

    /** How many threads, the server's among them; with 1 each looks in its own turn, on the server's thread. */
    static volatile int threads = 4;

    private static List<Wish> wishes = new ArrayList<>();
    private static ExecutorService pool;
    private static int pooled;

    private static final ReentrantLock WORLD = new ReentrantLock();
    /** Whether several run just now. */
    private static volatile boolean running;
    /** Whose the list of loaded chunks is while they do. */
    private static Thread owner;

    static boolean on() {
        return threads > 1;
    }

    /** To look for a way when all do, in the next tick. Asked for anew each tick, in the server's turn. */
    static void want(Seeker who, Load.Think turn) {
        wishes.add(new Wish(who, turn));
    }

    /** Ask something of the world itself: one at a time. */
    static <T> T world(Supplier<T> what) {
        if (!running) return what.get();
        WORLD.lock();
        try {
            if (owner != Thread.currentThread()) ChunkOwner.give(owner = Thread.currentThread());
            return what.get();
        } finally {
            WORLD.unlock();
        }
    }

    /** All who asked look for their ways, and it is waited for. For so long at the most, but for the last step of each. */
    static void run(final long nanos) {
        if (wishes.isEmpty()) return;
        final List<Wish> all = wishes;
        wishes = new ArrayList<>();
        // (Who was left without time goes first.)
        all.sort((a, b) -> Integer.compare(b.turn.waited, a.turn.waited));
        final int n = Math.min(Math.max(1, threads), all.size());
        final long share = Load.part(nanos * n, all.size()), end = System.nanoTime() + nanos;
        final AtomicInteger next = new AtomicInteger();
        final CountDownLatch done = new CountDownLatch(n - 1);
        final Runnable work = () -> {
            for (int i; (i = next.getAndIncrement()) < all.size();) {
                Wish w = all.get(i);
                if (System.nanoTime() >= end && ++w.turn.waited <= Load.PATIENCE) continue;
                w.turn.waited = 0;
                try {
                    w.who.seek(share);
                } catch (Throwable e) {
                    AgentLog.error("looking for a way", e);
                }
            }
        };
        owner = Thread.currentThread();
        running = true;
        try {
            for (int i = 1; i < n; i++) hands().execute(() -> {
                try {
                    work.run();
                } finally {
                    done.countDown();
                }
            });
            work.run();
        } finally {
            boolean cut = false;
            while (true) try {
                done.await();
                break;
            } catch (InterruptedException e) {
                cut = true;
            }
            running = false;
            ChunkOwner.give(Thread.currentThread());
            if (cut) Thread.currentThread()
                .interrupt();
        }
    }

    private static ExecutorService hands() {
        if (pool == null || pooled < threads - 1) {
            if (pool != null) pool.shutdown();
            pooled = threads - 1;
            pool = Executors.newFixedThreadPool(pooled, r -> {
                // (By the server thread's name, as a routine's: Forge tells a side by it.)
                Thread t = new Thread(null, r, "Server thread", 8L << 20);
                t.setDaemon(true);
                return t;
            });
        }
        return pool;
    }
}
