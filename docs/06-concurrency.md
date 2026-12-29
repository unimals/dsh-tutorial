[上一章](05-source.md) · [目录](../README.md) · 06 / 06

# 高并发下，Agent 该等谁？

第 05 章里，你给 `read` 加了审计。现在两位用户同时提问，其中一位连续发来两条消息。模型要求先读三份文档，再修改索引，最后查一次最新结果。此时，**哪些操作可以重叠，哪些必须等，谁负责限制数量？**

把“并发数”写在纸上，旁边留一栏写它的作用范围。只写一个数字，很容易把一批工具的限制误当成整个平台的容量。

| 作用范围 | 本章对照的 DSH 行为 | 先看哪个信号 |
|---|---|---|
| 一个活跃 Agent | 同一驱动器顺序推进 Turn，不同 Agent 的异步等待可以重叠 | 最早待处理输入等了多久 |
| 原生工具的一批调用 | 明确允许并行的调用最多同时运行 10 个（默认），独占调用隔开两组 | 在途数量、完成与提交的时间差 |
| 一棵子 Agent 树 | 默认 8 个子实例名额，根不计在内 | 占用数、拒绝数、退出耗时 |
| 一次模型请求失败 | 挂载重试插件时，由提供方策略决定退避和预算 | 429 比例、每次请求的实际尝试数 |
| 多用户共用的后端 | 部署方还要根据共享配额设计准入、排队和限速 | 全局在途数、队列等待、P95 |

前四行以子模块 `a27af8b272` 为准。最后一行是部署练习。下面的实验用标准库模拟时序，既不调用真实模型，也不测 DSH 服务器的容量。

## 先跑一遍，按输出编号回来看

从仓库根目录执行。任选 Python 3.10+ 或 JDK 17+ 即可。每个入口都会依次运行实验 11–14，实验 15 单独调整负载。

```sh
python3 examples/concurrency/lab.py
java examples/concurrency/ConcurrencyLab.java
```

两份程序用事件或锁存器控制实验顺序。前四行应相同，最后一行的抖动数值会因语言的随机数实现而异。

```text
11 收件箱 A1+ B1+ B1- A1- A2+ A2-
12 完成 B C A W D
12 提交 A@0 B@0 C@0 W@1 D@1
13 清理中=拒绝 清理后=允许 子任务已取消=true
14 重试 429 退避0.482s 429 退避0.930s 200
```

## 11 · 两个用户，三条消息

[Python 的队列](../examples/concurrency/lab.py#L9-L34) · [Java 的单线程执行器](../examples/concurrency/ConcurrencyLab.java#L12-L44)

`+` 表示开始，`-` 表示结束。A1 先开始，再提交 A2 和 B1。实验故意让 A1 等待 B1 释放信号。B1 能完成，说明 A 的等待没挡住 B；A2 只能在 A1 结束后启动，说明 A 的两条普通消息仍然有序。

```text
时间 →     1       2       3       4       5       6
Agent A   A1+    ··· 等待 B1 ···   A1-     A2+     A2-
Agent B           B1+     B1-
```

Java 为两个收件箱各配一个执行器，Python 用同一事件循环里的两个消费者。真实 DSH 的 [wakeDriver](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/agent-loop/src/agent.ts#L237-L259) 先检查当前阶段，已有驱动器工作时不会再启动第二个。这里的“串行”描述的是对话推进顺序，不要求每个 Agent 独占一条系统线程。

实际 [Inbox.claim](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/agent-loop/src/inbox.ts#L199-L206) 比示例的 FIFO 队列多一个区分。`followup` 提交给下一轮，`steer` 提交给下一步，`inject` 只加入上下文，不单独唤醒驱动器。开启新 Turn 时可以先接纳下一步输入，再取一条排队的普通消息。详见 [Agent 输入接口](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/agent/README.md#L62-L65)。

**带回项目**　给你的 `search_docs` 加一个可控的慢后端。在慢查询尚未完成时，同一会话再发一条普通请求，另一会话发一条快速请求。记录三次开始和结束，确认没有一把全局锁让所有用户一起等。

## 12 · 先完成的结果为什么不能先提交

[Python 的 Semaphore 和 gather](../examples/concurrency/lab.py#L37-L65) · [Java 的固定线程池和 Future](../examples/concurrency/ConcurrencyLab.java#L46-L82)

这里 A、B、C、D 是四次安全读取，W 是一次独占写入，`@0` 和 `@1` 表示所见的索引版本。并发上限为 2。先预测以下三个时刻的状态。

| 时刻 | 正在执行或刚刚完成的操作 | 可以向模型提交的结果 |
|---|---|---|
| A 等待，B 先结束 | 腾出的名额给 C | A 的结果还没到，B 先暂存 |
| C 也结束，随后 A 完成 | 三份读取结果到齐 | 依次提交 A、B、C，均对应版本 0 |
| W 完成后再启动 D | 写入推进版本 | 先提交 W，再提交读到版本 1 的 D |

这就是**独占屏障**。W 要等前面所有读取结束，后面的读取又要等 W 结束。并发上限只回答“允许几个”，屏障回答“哪些可以同时做”，有序提交再回答“历史里以什么顺序出现”。

真实代码可以分四次看：

1. [判断执行模式](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/tools/src/pipeline.ts#L164-L179)。只有 `isConcurrencySafe(args)` 明确返回 `true` 才并行。未声明或判断抛错都按独占处理。[read 的声明](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/fs/tool-fs/src/read.ts#L154-L162) 是一个实际例子。分类器只看本次参数，不能据此判断两次写入一定指向不同文件。
2. [读取配置](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/agent-loop/src/agent.ts#L589-L601)。`maxParallelToolCalls` 在每批开始前读取，[默认值为 10](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/tools/src/batch.ts#L18-L19)，[取 1 就串行](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/agent-loop/src/index.ts#L147-L163)。
3. [补充空位](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/tools/src/batch.ts#L181-L215)。执行前的准备按序进行，工具主体可以重叠。一次派发结束就能腾出名额，不用等最慢的任务。检查后续调用时碰到独占项就停止补位。
4. [按序提交](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/tools/src/batch.ts#L133-L145)。结果先写入自己的位置，只提交从当前位置起连续就绪的结果。取消时停止调度新的调用，等待已启动的工作收尾，并为跳过的调用留下有序的结果，见 [取消路径](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/tools/src/batch.ts#L211-L226)。

**简化之处**　示例提前给出了读写分类。Python 的 `gather` 等整个读组完成，Java 顺序获取 `Future`，真实 DSH 可以在连续的前缀就绪时提交。实验特意用“C 通知 A”模拟慢读取，依赖两个执行位置。不要把这段实验直接改成单槽运行，否则 A 等待的 C 没有执行机会。比较 1 和 8 的差异请用实验 15。

**思考**　两个不同 Agent 都要写同一个文件，给两次调用都标独占就够了吗？

<details>
<summary>查看答案</summary>

不够。独占约束属于该批调度。跨会话共享的文件或索引还需要在资源所有者处协调，例如按资源串行写入，或使用带期望版本的条件更新。旧版本写入失败后重新读取，再决定是否重试。

</details>

## 13 · 取消成功，为什么还不能创建下一个子 Agent

[Python 的取消与清理](../examples/concurrency/lab.py#L68-L99) · [Java 的中断与释放信号](../examples/concurrency/ConcurrencyLab.java#L84-L124)

把树的容量缩小到 1。启动子任务，占住名额。父任务发出取消请求后，让子任务停在 `finally` 中，此时再申请名额，得到“拒绝”。放行清理，等待真正结束，再申请就会成功。

Java 的 `Future.cancel(true)` 只发出中断请求并改变 Future 状态，例子额外等待 `released`。Python 的 `task.cancel()` 也需要配合 `await task` 观察退出。在生产代码中，只有确认子进程、网络流和相关工作已经停止，才能把名额交给新任务。

对照 [ActivationPool.reserve](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/subagent/subagent/src/activation.ts#L14-L39) 和 [容量规则](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/subagent/subagent/README.md#L51-L59)。同一棵树的子孙共享进程内名额，[默认上限为 8](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/subagent/subagent/src/index.ts#L163-L175)。创建中、常驻空闲和停止中的子实例都占位。满额时，新建或冷恢复会被拒绝，已有子实例可以复用。

**为什么不能永远排队？** 假设仅剩的名额正被子 Agent 占用，它又要求创建孙 Agent 并等孙 Agent 完成才退出。若孙 Agent 只能等父辈释放名额，双方就会互相等待。拒绝申请能让调用方选择复用已有实例或自己完成工作。

## 14 · 429 来了，谁应该慢下来

[Python 的可注入等待函数](../examples/concurrency/lab.py#L102-L128) · [Java 的虚拟退避](../examples/concurrency/ConcurrencyLab.java#L126-L141)

两份例子都收到 `429 → 429 → 200`。我们给出两次额外重试预算，第一次从 0.5 秒附近取值，第二次从 1 秒附近取值。两个进程不必在同一毫秒一起回来。实验只记录计划等待时间，使用固定种子方便复现。真实请求要执行可取消的等待，抖动也应避免多实例共用相同的随机序列。

查看 [llm-retry 默认策略](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/llm/llm-retry/README.md#L45-L55)。挂载该插件且未覆盖策略时，普通模式对符合条件的失败最多额外重试 5 次，指数退避范围 0.5–10 秒，抖动 10%。策略范围内有效的 `Retry-After` 可以替代本地延迟。重试仍在当前 Turn 内发生。上面的两次预算仅用于教学。

```sh
python3 -m unittest discover -s examples/concurrency -v
```

[三个测试](../examples/concurrency/test_lab.py) 分别验证持续 429 时的上限、400 不重试、退避中被取消后不再发请求。若第一轮请求已经写进外部系统但客户端超时，先查状态或使用幂等键。不要把模型请求的重试策略直接套到写工具上。

## 15 · 用 1000 个模拟请求测排队和背压

[Python 负载程序](../examples/concurrency/load.py) · [Java 负载程序](../examples/concurrency/Load.java)

两个数字参数分别是请求总数和消费者数。从仓库根目录运行以下命令，任选一种语言也可以。

```sh
for n in 1 8 32; do
  python3 examples/concurrency/load.py 1000 "$n"
  java examples/concurrency/Load.java 1000 "$n"
done
```

一个生产者按顺序尝试提交请求。队列容量为消费者数的两倍，满了就等待，消费者每次模拟约 3 毫秒 I/O。Python 用 `asyncio.Queue(maxsize=...)`，Java 用 `ArrayBlockingQueue`。这段额外的有界入口是一个部署练习，不代表 DSH 默认 Inbox 的容量。

| 输出 | 统计口径 | 你要检查的事 |
|---|---|---|
| 完成 | 真正处理完的请求数 | 是否等于 1000 |
| 峰值 | 同时进入模拟 I/O 的最多请求数 | 不超过消费者数，不把排队者算进去 |
| 入队等待次数 | 首次尝试入队时发现队列已满的次数 | 有多少次需要生产者慢下来，不等于丢弃数 |
| 吞吐 | 完成数除以从开始投递到消费者退出的秒数 | 增加并发是否还带来收益 |
| P95 | 所有耗时升序排列，取第 `ceil(0.95 × N)` 个 | 包含尝试入队到处理结束的时间，单位毫秒 |

这是受背压约束的单生产者实验。生产者卡住时，后续请求尚未尝试入队，等待时间也尚未开始计量。它无法推断 1000 个真实用户在同一时刻到达的尾延迟。消费者数变化时队列容量也跟着变。若要单独测队列长度的影响，固定消费者数，只修改容量。两种运行时的启动、计时和线程调度不同，避免用单次结果给语言排名。

**实验记录**　每个设置运行三次，记录中位吞吐、P95 和入队等待次数。尝试固定 8 个消费者，把模拟 I/O 从 3 毫秒改成 30 毫秒。如果允许的 P95 是 100 毫秒，队列还能继续加长吗？用自己的数据回答，说明超时从哪里开始计算。

## 迁移到自己的 Agent

假设 50 个独立会话都连到同一个检索服务。每个会话各有一批 10 个安全调用，理论上可以同时向下游发起 500 个请求。若后端只允许 20 个在途请求，单独设置每批上限还不能保证总量。

```mermaid
flowchart LR
    A["各 Agent 的工具批次"] --> B["按租户限额和公平排队"]
    B --> C["有界等待队列"]
    C --> D["共享的检索并发上限"]
    D --> E["检索服务"]
    C --> F["满载或过期时返回明确结果"]
```

这是给 `search_docs` 的一种设计建议。把并发预算放在所有调用都会经过的检索提供方。多个进程分别限制为 20 时，总量仍可能超出 20，需要按实例分配额度或通过共享入口统一控制。若后端还限制每分钟请求数或 token 数，另加速率预算；信号量只能约束同时在途的数量。

给自己的项目留三项验收：慢租户不会长期占满资源；排队中已取消的请求不会稍后突然执行；超时且结果未知的写入不会被自动重复。记录排队耗时、执行耗时、峰值、拒绝数和重试数，先定位瓶颈，再改上限。

[返回目录](../README.md)
