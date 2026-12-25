package com.philipxjm.agents;

import java.util.Map;
import java.util.concurrent.Callable;
import java.util.concurrent.Semaphore;

/**
 * A task written as a story rather than as a machine of states: go there, dig that, pick it up, again. Its body runs
 * on a thread of its own, but never at the same time as the server: each tick the server hands it the world and waits
 * till it hands it back ({@link #pause}), so the body reads and changes the world as freely as any code of a tick.
 * What it does over several ticks it does by the tasks there already are ({@link #sub}).
 */
abstract class Routine extends Task {

    /** Thrown through a body to end it: by a stop, a death, the agent leaving. */
    static final class Stopped extends RuntimeException {

        Stopped() {
            super("stopped", null, false, false);
        }
    }

    /** A step failed, in words for whoever asked. */
    static final class Failed extends RuntimeException {

        final Map<String, Object> answer;

        Failed(String why) {
            super(why, null, false, false);
            this.answer = Agent.no(why);
        }

        Failed(Map<String, Object> answer) {
            super(String.valueOf(answer.get("error")), null, false, false);
            this.answer = answer;
        }
    }

    private final Semaphore go = new Semaphore(0), back = new Semaphore(0);
    private Thread thread;
    private volatile boolean stopped, over;
    private Map<String, Object> result;
    private Throwable thrown;
    /** The agent whose routine this is; set at the first tick. */
    protected Agent a;
    /** What the body is at, for whoever looks in on it. */
    volatile String doing = "";

    @Override
    String doing() {
        return doing;
    }
    private Task child;

    Routine(String what) {
        super(what);
    }

    /** The story. Returns the answer; throws {@link Failed} (or an IllegalArgument/IllegalState) to end with words. */
    abstract Map<String, Object> run() throws Exception;

    @Override
    final Map<String, Object> tick(Agent agent) {
        a = agent;
        if (thread == null) {
            // (The name is the server thread's: Forge tells a side by the thread's name, and what runs here runs for
            // the server, which stands waiting on it.)
            // (With a deep stack: a block read in a chunk not loaded loads it, and a chunk's tile entities coming into
            // the world read blocks in the next one, chunk after chunk. Not so deep a one that a chain without end
            // fills the heap before it: that ends the order, and the server lives. See ChunkOwner.)
            Thread t = new Thread(null, this::body, "Server thread", 8L << 20);
            t.setDaemon(true);
            t.start();
            // (Only now: where the system gives no more threads there is none to hand the turn to, and to wait for.)
            thread = t;
        }
        hand();
        if (!over) return null;
        if (thrown != null) {
            if (thrown instanceof Failed) return ((Failed) thrown).answer;
            if (thrown instanceof IllegalArgumentException || thrown instanceof IllegalStateException) return Agent.no(thrown.getMessage());
            AgentLog.error(agent.name + " " + what, thrown);
            return Agent.no(what + " failed: " + thrown);
        }
        return result != null ? result : Agent.yes();
    }

    /** The server's side of the hand-over: let the body run, and wait for it to pause or end. */
    private void hand() {
        try {
            ChunkOwner.give(thread);
            go.release();
            back.acquireUninterruptibly();
        } finally {
            // (All the worlds there are now: one the body came to in its turn was made by its thread.)
            ChunkOwner.give(Thread.currentThread());
        }
    }

    private void body() {
        go.acquireUninterruptibly();
        try {
            if (!stopped) result = run();
        } catch (Stopped e) {
            // Ended from outside: nothing to answer.
        } catch (Throwable e) {
            thrown = e;
        } finally {
            over = true;
            back.release();
        }
    }

    // (Its part in looking for ways together: its own thread goes on for a while, with the others', the server standing.)
    private final Semaphore rest = new Semaphore(0);
    private volatile boolean thinking;
    private volatile long given;

    /** Whether it thinks beside others just now, and has not the server's turn. */
    protected final boolean thinking() {
        return thinking;
    }

    /** Wait for time to think beside the others; how long it is. */
    protected final long think() {
        settle();
        while (true) {
            Together.want(this::seek, a.think);
            pause();
            if (thinking) return given;
        }
    }

    /** Be done with thinking beside others: on in the server's turn only. */
    protected final void settle() {
        if (!thinking) return;
        thinking = false;
        rest.release();
        go.acquireUninterruptibly();
        if (stopped) throw new Stopped();
    }

    private void seek(long nanos) {
        if (over || stopped) return;
        given = nanos;
        thinking = true;
        go.release();
        rest.acquireUninterruptibly();
    }

    /** Let the world go on a tick. */
    protected final void pause() {
        back.release();
        go.acquireUninterruptibly();
        if (stopped) throw new Stopped();
    }

    protected final void pause(int ticks) {
        for (int i = 0; i < ticks; i++) pause();
    }

    /** Wait till something is so, a tick at a time; false if it was not within the ticks given. */
    protected final boolean until(int ticks, Callable<Boolean> so) throws Exception {
        for (int i = 0; i < ticks; i++) {
            if (so.call()) return true;
            pause();
        }
        return so.call();
    }

    /** Do a task to its end, and give its answer. */
    protected final Map<String, Object> sub(Task t) {
        child = t;
        try {
            while (true) {
                Map<String, Object> r;
                try {
                    r = t.tick(a);
                    t.age++;
                } catch (IllegalArgumentException | IllegalStateException e) {
                    r = Agent.no(e.getMessage());
                }
                if (r != null) return r;
                pause();
            }
        } finally {
            child = null;
            try {
                t.stop(a);
            } catch (RuntimeException e) {
                AgentLog.error(a.name + " stopping " + t.what, e);
            }
        }
    }

    /** A task done to its end that must not fail: its answer, or the routine ends with its error. */
    protected final Map<String, Object> must(Task t) {
        Map<String, Object> r = sub(t);
        if (!Boolean.TRUE.equals(r.get("ok"))) throw new Failed(r);
        return r;
    }

    static boolean ok(Map<String, Object> r) {
        return r != null && Boolean.TRUE.equals(r.get("ok"));
    }

    @Override
    final void stop(Agent agent) {
        if (thread == null || over) return;
        // Let the body unwind (its finally blocks let go of what it holds), the server waiting as on any tick.
        stopped = true;
        hand();
    }
}
