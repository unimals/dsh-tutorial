import java.util.ArrayList;
import java.util.Arrays;
import java.util.Locale;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

/** 与 load.py 同口径的本地模拟，队列容量为消费者数量的两倍。 */
public class Load {
    record Request(int index, long arrival) {}
    static final Request STOP = new Request(-1, 0);

    public static void main(String[] args) throws Exception {
        if (args.length != 2) throw new IllegalArgumentException("用法：java Load.java 请求总数 消费者数量");
        int count = Integer.parseInt(args[0]);
        int workers = Integer.parseInt(args[1]);
        if (count < 1 || count > 100_000 || workers < 1 || workers > 64) {
            throw new IllegalArgumentException("请求总数应为 1–100000，消费者数量应为 1–64");
        }
        var queue = new ArrayBlockingQueue<Request>(2 * workers);
        var active = new AtomicInteger();
        var peak = new AtomicInteger();
        var elapsed = new long[count];
        var pool = Executors.newFixedThreadPool(workers);
        var results = new ArrayList<Future<Integer>>();
        try {
            for (int i = 0; i < workers; i++) {
                results.add(pool.submit(() -> {
                    int completed = 0;
                    while (true) {
                        Request request = queue.take();
                        if (request == STOP) return completed;
                        peak.accumulateAndGet(active.incrementAndGet(), Math::max);
                        try {
                            Thread.sleep(3); // 只模拟 I/O 等待
                            elapsed[request.index()] = System.nanoTime() - request.arrival();
                            completed++;
                        } finally {
                            active.decrementAndGet();
                        }
                    }
                }));
            }

            int waits = 0;
            long start = System.nanoTime();
            for (int i = 0; i < count; i++) {
                var request = new Request(i, System.nanoTime());
                if (!queue.offer(request)) {
                    waits++;
                    queue.put(request);
                }
            }
            for (int i = 0; i < workers; i++) queue.put(STOP);
            int completed = 0;
            for (var result : results) completed += result.get();
            double seconds = (System.nanoTime() - start) / 1e9;
            Arrays.sort(elapsed);
            double p95 = elapsed[(int) Math.ceil(0.95 * count) - 1] / 1e6;
            System.out.printf(Locale.ROOT,
                    "完成=%d 并发上限=%d 峰值=%d 入队等待次数=%d 吞吐=%.1f次/秒 P95=%.2fms%n",
                    completed, workers, peak.get(), waits, completed / seconds, p95);
        } finally {
            pool.shutdownNow();
        }
    }
}
