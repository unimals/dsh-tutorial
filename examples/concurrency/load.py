"""固定请求总数的离线负载实验。队列满时生产者等待，不丢弃请求。"""

import argparse
import asyncio
import math
import time


async def measure(count: int, workers: int):
    queue = asyncio.Queue(maxsize=2 * workers)
    elapsed = []
    active = peak = waits = 0

    async def consume():
        nonlocal active, peak
        while (arrival := await queue.get()) is not None:
            active += 1
            peak = max(peak, active)
            try:
                await asyncio.sleep(0.003)  # 只模拟 I/O 等待
                elapsed.append(time.perf_counter() - arrival)
            finally:
                active -= 1

    consumers = [asyncio.create_task(consume()) for _ in range(workers)]
    start = time.perf_counter()
    for _ in range(count):
        arrival = time.perf_counter()
        if queue.full():
            waits += 1
        await queue.put(arrival)
    for _ in consumers:
        await queue.put(None)
    await asyncio.gather(*consumers)
    duration = time.perf_counter() - start

    elapsed.sort()
    p95 = elapsed[math.ceil(0.95 * len(elapsed)) - 1]
    print(f"完成={len(elapsed)} 并发上限={workers} 峰值={peak} 入队等待次数={waits} "
          f"吞吐={len(elapsed) / duration:.1f}次/秒 P95={p95 * 1000:.2f}ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("count", type=int, help="请求总数，1–100000")
    parser.add_argument("workers", type=int, help="消费者数量，1–64")
    args = parser.parse_args()
    if not 1 <= args.count <= 100_000 or not 1 <= args.workers <= 64:
        parser.error("请求总数应为 1–100000，消费者数量应为 1–64")
    asyncio.run(measure(args.count, args.workers))
