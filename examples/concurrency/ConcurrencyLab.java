import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.*;

/** JDK 17+。与 lab.py 对照，观察收件箱、独占屏障和清理期间的容量。 */
public class ConcurrencyLab {
    static void await(CountDownLatch signal) throws InterruptedException {
        if (!signal.await(10, TimeUnit.SECONDS)) throw new AssertionError("等待实验信号超时");
    }

    static void inboxDemo() throws Exception {
        var a = Executors.newSingleThreadExecutor();
        var b = Executors.newSingleThreadExecutor();
        var started = new CountDownLatch(1);
        var release = new CountDownLatch(1);
        var trace = Collections.synchronizedList(new ArrayList<String>());
        try {
            var first = a.submit(() -> {
                trace.add("A1+");
                started.countDown();
                await(release);
                trace.add("A1-");
                return null;
            });
            await(started);
            var second = a.submit(() -> {
                trace.add("A2+");
                trace.add("A2-");
            });
            var other = b.submit(() -> {
                trace.add("B1+");
                trace.add("B1-");
                release.countDown();
            });
            first.get();
            second.get();
            other.get();
            System.out.println("11 收件箱 " + String.join(" ", trace));
        } finally {
            a.shutdownNow();
            b.shutdownNow();
        }
    }

    // 只有前面的结果全部提交后，才能开始写入。
    static void commit(List<Future<String>> reads, List<String> committed) throws Exception {
        for (var read : reads) committed.add(read.get());
        reads.clear();
    }

    static void batchDemo() throws Exception {
        var pool = Executors.newFixedThreadPool(2);
        var finished = Collections.synchronizedList(new ArrayList<String>());
        var committed = new ArrayList<String>();
        var reads = new ArrayList<Future<String>>();
        var cDone = new CountDownLatch(1);
        int version = 0;
        try {
            for (String name : List.of("A", "B", "C", "W", "D")) {
                if (name.equals("W")) {
                    commit(reads, committed);
                    version++;
                    finished.add(name);
                    committed.add(name + "@" + version);
                } else {
                    int snapshot = version;
                    reads.add(pool.submit(() -> {
                        if (name.equals("A")) await(cDone);
                        finished.add(name);
                        if (name.equals("C")) cDone.countDown();
                        return name + "@" + snapshot;
                    }));
                }
            }
            commit(reads, committed);
            System.out.println("12 完成 " + String.join(" ", finished));
            System.out.println("12 提交 " + String.join(" ", committed));
        } finally {
            pool.shutdownNow();
        }
    }

    static String tryStart(Semaphore slots) {
        if (!slots.tryAcquire()) return "拒绝";
        slots.release();
        return "允许";
    }

    static void capacityDemo() throws Exception {
        var slots = new Semaphore(1);
        var running = new CountDownLatch(1);
        var cleaning = new CountDownLatch(1);
        var finish = new CountDownLatch(1);
        var released = new CountDownLatch(1);
        var pool = Executors.newSingleThreadExecutor();
        try {
            var child = pool.submit(() -> {
                slots.acquire();
                try {
                    running.countDown();
                    new CountDownLatch(1).await();
                } finally {
                    cleaning.countDown();
                    await(finish);
                    slots.release();
                    released.countDown();
                }
                return null;
            });
            await(running);
            child.cancel(true);
            await(cleaning);
            String before = tryStart(slots);
            finish.countDown();
            // Future 的取消状态先于任务清理完成，不能拿它代替释放信号。
            await(released);
            System.out.println("13 清理中=" + before + " 清理后=" + tryStart(slots)
                    + " 子任务已取消=" + child.isCancelled());
        } finally {
            finish.countDown();
            pool.shutdownNow();
        }
    }

    // 模拟两次 429 和一次成功。用虚拟时间展示带抖动的退避，不请求外部 API。
    static void retryDemo() {
        var responses = List.of(429, 429, 200).iterator();
        var rng = new java.util.Random(7);
        var trace = new ArrayList<String>();
        int retries = 2;
        for (int attempt = 0; attempt <= retries; attempt++) {
            int code = responses.next();
            trace.add(Integer.toString(code));
            if (code != 429 || attempt == retries) break;
            double base = Math.min(10, 0.5 * Math.pow(2, attempt));
            double delay = Math.min(10, base * (0.9 + 0.2 * rng.nextDouble()));
            trace.add(String.format(java.util.Locale.ROOT, "退避%.3fs", delay));
        }
        System.out.println("14 重试 " + String.join(" ", trace));
    }

    public static void main(String[] args) throws Exception {
        inboxDemo();
        batchDemo();
        capacityDemo();
        retryDemo();
    }
}
