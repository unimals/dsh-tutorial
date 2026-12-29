# 从一次 read 调用读懂 DeepSeek Harness

**给熟悉 Java 或 Python、第一次打开 DSH 源码的开发者。** 读完这份中文教程，你应该能解释一件具体的事：模型说“请读取 README.md”之后，谁找到了工具，谁有权拒绝，第二次请求又从哪里拿到了文件内容？

先做个预测。文件系统 A 被卸载，换成 B，同一个工具名 `read` 会读到哪份内容？昨天那次会话里的结果会跟着变吗？

> 本教程独立编写。示例使用内存文件和按规则作答的模拟模型，离线运行，不需要 API Key、Node.js 或第三方库。

## 三分钟实验

```sh
git clone https://github.com/unimals/dsh-tutorial.git
cd dsh-tutorial
python3 examples/mini-cordis/mini_cordis.py --step
```

需要 Python 3.10+。每按一次回车，观察一次工具表。第 ③ 步和第 ⑤ 步的工具表都是空的，但只有第 ③ 步的 `file_tools` 仍在等待依赖。

继续运行同一轮对话的两个版本，比较第二次模型请求里的最后一条消息。

```sh
python3 examples/mini-cordis/agent.py
python3 examples/mini-cordis/agent.py --deny
```

熟悉 Java 的读者可以先运行下面这一行。需要 JDK 17+，无需创建 Maven 项目。

```sh
java examples/java/ReadDemo.java
```

| 观察点 | 你会看到什么 | 回到哪段代码 |
|---|---|---|
| A 换成 B | 新的 `read` 返回 B 的内容 | [依赖注入和重新激活](examples/mini-cordis/mini_cordis.py#L50-L83) |
| 卸载文件工具 | `length` 先于 `read` 注销 | [Java 的资源作用域](examples/java/ReadDemo.java#L39-L47) |
| 策略拒绝 | 不执行读操作，第二次请求里仍有拒绝结果 | [模拟 Agent](examples/mini-cordis/agent.py) |
| 事后重读日志 | 已记录的结果仍是当时的内容 | [回放测试](examples/mini-cordis/test_agent.py) |

## 学习路线

| 章节 | 要回答的问题 | 建议用时 |
|---|---|---|
| [01 · DSH 是如何装起来的](docs/01-harness.md) | 为什么连 Agent Loop 也是插件？ | 8 分钟 |
| [02 · 用两种语言拆开 Cordis](docs/02-cordis.md) | 同一个插件如何等依赖、换实现、收回注册？ | 15 分钟 |
| [03 · 跟一轮对话走两步](docs/03-turn.md) | 工具调用、策略和 Session 如何协作？ | 12 分钟 |
| [04 · 论文里的时空可组合性](docs/04-paper.md) | 能撤销什么？什么条件下可以独立卸载？ | 15 分钟 |
| [05 · 带着问题读 TypeScript](docs/05-source.md) | 如何从配置查到具体实现，验证自己的判断？ | 20 分钟 |
| [06 · 高并发下，Agent 该等谁？](docs/06-concurrency.md) | 怎样同时做到会话有序、工具并行和过载保护？ | 25 分钟 |

时间有限时，先跑一个例子，再看第 05 章的“为什么找不到 read”。每章都有能在本地验证的问题和参考答案。

## 并发实验

同一批工具中，B、C 先于 A 完成，为什么历史里仍然是 A、B、C？先跑时序实验，再试 1000 个模拟请求。两种语言任选一种即可。下面的 8 表示消费者数，可换成 1 或 32。结果只反映本机模拟负载。

```sh
# Python 3.10+
python3 examples/concurrency/lab.py
python3 examples/concurrency/load.py 1000 8

# JDK 17+
java examples/concurrency/ConcurrencyLab.java
java examples/concurrency/Load.java 1000 8
```

[第 06 章](docs/06-concurrency.md) 按实验 11–15 对照收件箱、工具调度、取消与容量、429 重试和背压。每次可以花 10 分钟跟读源码、30 分钟动手、5 分钟记录自己的设计取舍。

## 对照源码

`dsh/` 是指向 [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness/tree/a27af8b2726eccfcbdbffc1c79b5100248bb81bc) 的 Git 子模块。只看网页可以直接点章节中的固定版本链接。想在 IDE 里跟读，在本仓库根目录执行：

```sh
git submodule update --init --recursive
git submodule status
```

输出应包含 `a27af8b272`。网页链接与子模块使用同一个提交。跟读期间请保留这个版本，以免行号偏移。Python 的 [Mini Cordis](examples/mini-cordis/README.md) 是直接随教程分发的示例，单独下载本仓库也能运行。

## 验证与练习

```sh
python3 -m unittest discover -s examples/mini-cordis -v
python3 -m unittest discover -s examples/concurrency -v
python3 check.py
```

前两条只运行 Python 测试。最后一条需要 Python、JDK 和已初始化的 `dsh/`，会检查运行结果、文档链接与对应源码。所有命令均从教程根目录执行，子目录 README 中的命令按其说明执行。

[开始第 01 章 →](docs/01-harness.md)
