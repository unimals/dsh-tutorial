"""并发实验 11–14。事件控制先后顺序，超时仅防止实验意外挂起。"""

import asyncio
import random
from contextlib import suppress
from itertools import groupby


async def inbox_demo():
    """一条队列配一个消费者。A1 等待外部结果时，B1 仍能完成。"""
    release = asyncio.Event()
    started = asyncio.Event()
    trace = []

    async def drive(inbox):
        while (message := await inbox.get()) is not None:
            trace.append(message + "+")
            if message == "A1":
                started.set()
                await release.wait()
            trace.append(message + "-")
            if message == "B1":
                release.set()

    a, b = asyncio.Queue(), asyncio.Queue()
    workers = [asyncio.create_task(drive(q)) for q in (a, b)]
    await a.put("A1")
    await started.wait()
    await a.put("A2")
    await b.put("B1")
    for q in (a, b):
        await q.put(None)
    await asyncio.gather(*workers)
    print("11 收件箱", *trace)


async def batch_demo():
    """连续的安全调用可重叠。每次写入都要等前一组结束。"""
    limit = asyncio.Semaphore(2)
    c_done = asyncio.Event()
    finished, committed = [], []
    version = 0

    async def read(name):
        async with limit:
            # 模拟 A 的后端比 B、C 慢，不用毫秒差猜测完成顺序。
            if name == "A":
                await c_done.wait()
            finished.append(name)
            if name == "C":
                c_done.set()
            return f"{name}@{version}"

    calls = ["A", "B", "C", "W", "D"]
    for safe, group in groupby(calls, key=lambda name: name != "W"):
        if safe:
            # gather 保留输入顺序。这里整组提交，DSH 可提前提交连续的就绪结果。
            committed.extend(await asyncio.gather(*(read(name) for name in group)))
        else:
            for name in group:
                version += 1
                finished.append(name)
                committed.append(f"{name}@{version}")
    print("12 完成", *finished)
    print("12 提交", *committed)


async def capacity_demo():
    """共享一个名额。清理结束前，即使已发出取消请求，仍拒绝新申请。"""
    slots = asyncio.BoundedSemaphore(1)
    running, cleaning, finish = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def child():
        async with slots:
            try:
                running.set()
                await asyncio.Event().wait()
            finally:
                cleaning.set()
                await finish.wait()

    task = asyncio.create_task(child())
    await running.wait()
    task.cancel()
    await cleaning.wait()

    # 单事件循环，检查和申请之间没有让出控制权。真实实现用同步 reserve。
    async def try_start():
        if slots.locked():
            return "拒绝"
        async with slots:
            return "允许"

    before = await try_start()
    finish.set()
    with suppress(asyncio.CancelledError):
        await task
    after = await try_start()
    print(f"13 清理中={before} 清理后={after} 子任务已取消={str(task.cancelled()).lower()}")


async def retry(request, wait, rng, retries=2):
    """只重试模拟的 429。retries 为额外尝试数，延迟以秒计。"""
    if retries < 0:
        raise ValueError("重试次数不能为负数")
    for attempt in range(retries + 1):
        status = await request()
        if status != 429 or attempt == retries:
            return status
        delay = min(0.5 * 2**attempt, 10)
        await wait(min(10, delay * rng.uniform(0.9, 1.1)))


async def retry_demo():
    # 用虚拟时钟记录延迟，避免教程和测试等待真实的退避时间。
    responses = iter([429, 429, 200])
    events = []

    async def request():
        code = next(responses)
        events.append(str(code))
        return code

    async def wait(seconds):
        events.append(f"退避{seconds:.3f}s")

    await retry(request, wait, random.Random(7))
    print("14 重试", *events)


async def main():
    await inbox_demo()
    await batch_demo()
    await capacity_demo()
    await retry_demo()


if __name__ == "__main__":
    asyncio.run(asyncio.wait_for(main(), timeout=10))
