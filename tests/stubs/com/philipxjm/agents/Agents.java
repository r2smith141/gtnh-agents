package com.philipxjm.agents;

/** The server's thread is whoever calls `tick`. */
final class Agents {

    static final Agents INSTANCE = new Agents();
    private final java.util.Queue<java.util.concurrent.FutureTask<?>> jobs = new java.util.concurrent.ConcurrentLinkedQueue<>();
    java.util.List<Object> there = new java.util.ArrayList<>();

    java.util.Collection<Object> all() {
        return there;
    }

    static <T> T call(java.util.concurrent.Callable<T> job, int seconds) throws Exception {
        java.util.concurrent.FutureTask<T> t = new java.util.concurrent.FutureTask<>(job);
        INSTANCE.jobs.add(t);
        return t.get(seconds, java.util.concurrent.TimeUnit.SECONDS);
    }

    void tick() {
        java.util.concurrent.FutureTask<?> t;
        while ((t = jobs.poll()) != null) t.run();
    }
}
