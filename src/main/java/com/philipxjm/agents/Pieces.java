package com.philipxjm.agents;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.Deque;
import java.util.Iterator;

/** Long work cut into pieces, so that a server full of agents can do it a few milliseconds a tick. */
abstract class Pieces {

    /** Something that may throw anything: reflection does. */
    interface Job {

        void run() throws Throwable;
    }

    interface Each<T> {

        void take(T one) throws Throwable;
    }

    interface Things<T> {

        Collection<? extends T> get() throws Throwable;
    }

    /** Do one small piece. False if there was none left to do. */
    abstract boolean next() throws Throwable;

    /** Go on till so many nanoseconds are over (0: to the end). True once there is nothing left. */
    final boolean go(long nanos) {
        long begun = System.nanoTime();
        try {
            while (next()) if (nanos > 0 && System.nanoTime() - begun > nanos) return false;
        } catch (Throwable t) {
            // (Whoever can do something about it has caught it by now: see `or`.)
            throw t instanceof RuntimeException ? (RuntimeException) t : new IllegalStateException(t);
        }
        return true;
    }

    static Pieces once(Job job) {
        return new Pieces() {

            private boolean done;

            @Override
            boolean next() throws Throwable {
                if (done) return false;
                done = true;
                job.run();
                return true;
            }
        };
    }

    /** One piece for each thing there is when its turn comes. (What is added to the list meanwhile is not seen.) */
    static <T> Pieces each(Things<T> things, Each<T> how) {
        return new Pieces() {

            private Iterator<T> left;

            @Override
            boolean next() throws Throwable {
                if (left == null) {
                    left = new ArrayList<T>(things.get()).iterator();
                    return true;
                }
                if (!left.hasNext()) return false;
                how.take(left.next());
                return true;
            }
        };
    }

    /** One after the other. A piece may put more before those still to come, or after them. */
    static Line line(Pieces... all) {
        return new Line(all);
    }

    static final class Line extends Pieces {

        private final Deque<Pieces> left = new ArrayDeque<>();

        Line(Pieces... all) {
            Collections.addAll(left, all);
        }

        void first(Pieces... more) {
            for (int i = more.length - 1; i >= 0; i--) left.addFirst(more[i]);
        }

        void last(Pieces more) {
            left.addLast(more);
        }

        @Override
        boolean next() throws Throwable {
            while (!left.isEmpty()) {
                Pieces p = left.peekFirst();
                if (p.next()) return true;
                left.remove(p);
            }
            return false;
        }
    }

    /** These pieces; if one throws the rest of them is left, and `bad` is told. */
    static Pieces or(Pieces some, Each<Throwable> bad) {
        return new Pieces() {

            private boolean over;

            @Override
            boolean next() throws Throwable {
                if (over) return false;
                try {
                    return some.next();
                } catch (Throwable t) {
                    over = true;
                    bad.take(t);
                    return true;
                }
            }
        };
    }
}
