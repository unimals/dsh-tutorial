[目录](../README.md) · 01 / 06 · [下一章](02-cordis.md)

# DSH 是如何装起来的

假设你写了一个能读文件的 Agent。最初只需要一段循环。下面是伪代码，省略了流式响应、参数校验和异常处理。

```python
def answer(question, model, tools):
    history = [question]
    while True:
        reply = model.chat(history, tools.schemas())
        history.append(reply)
        if not reply.calls:
            return reply.text
        for call in reply.calls:
            history.append(tools.execute(call))
```

现在有三个新要求：把本地文件换成远程文件、执行前询问权限、重启后恢复昨天的对话。分别找出上面代码中受影响的位置。前两个都碰到 `execute`，第三个则改变 `history` 的来源。把这些细节全写进循环，下一次换实现就得重新检查循环的每个分支。

DeepSeek Harness（下文简称 DSH）把这些职责交给不同的组件。**Cordis 管组件如何装配与退出，DSH 定义模型、工具、会话和 Agent 之间如何协作。** 配置装配出的众多插件中，有一个负责推进循环。

## 先认清三个角色

```mermaid
flowchart LR
    A["应用入口 · CLI / Web / SDK"] --> B["Agent 注册表"]
    B --> C["Agent Loop 插件"]
    C --> D["LLM 服务"]
    C --> E["Tools 服务"]
    C --> F["Session"]
    E --> G["read 工具"]
    G --> H["文件系统服务"]
    I["权限插件"] -. "执行前检查" .-> E
    E -->|"记录调用与结果"| F
```

图中实线表示这一段调用或数据流。管理上面所有插件生命周期的 Cordis 没有画成一次业务调用。启动时它已经把所需服务提供给各个插件。

以读文件为例，只看最常见的执行路径。

| 角色 | Java 里怎样写 | Python 里怎样写 | DSH 里找什么 |
|---|---|---|---|
| 服务定义 | `interface FileSystem` | `Protocol` 或约定的方法 | 文件系统服务的接口 |
| 服务提供方 | 实现接口的类 | 满足约定的对象 | 提供 `ctx.fs` 的插件，例如 `fs-local` |
| 消费方 | 接收接口的构造器 | 接收对象的参数 | `tool-fs` 声明 `fs` 依赖并注册 `read` |

面向模型的工具还要声明名字、参数、如何展示结果。真的读取文件则要交给文件系统实现。工具可以使用不同的文件后端。指定非本地执行主机时，文件选择逻辑还会考虑该主机提供的文件接口，具体见 [tool-fs 模块说明](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/fs/tool-fs/src/index.ts#L1-L8)。

## 一次启动决定了哪些插件会相遇

运行 `dsh` 时，**profile** 选择一套应用组合。**bundle** 提供可复用的配置条目及相应代码。配置按顺序叠加，得到插件树。Cordis 再按各个插件声明的服务依赖激活它们。配置层的先后决定哪些条目留下来，依赖是否满足决定某个插件此刻能否运行。

从 Java 看，profile 有点像 Spring 的环境配置，bundle 有点像打包好的成组组件。这里还可以直接查看最终装配结果。如果你已安装对应版本的 DSH，可用 `dsh --profile web --dump-config` 检查本机组合。命令输出反映本机配置，分享前先检查其中的本地信息。离线跟读只需要查看下面两个文件。

- [base 配置](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/bundle/base/cordis.patch.yml#L566-L589) 同时列出提示词、循环和模型相关插件。找一找 `agent-loop` 这行，从这里就能看出谁负责把循环放进应用。
- [sdk-minimal 配置](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/bundle/sdk-minimal/cordis.patch.yml#L1-L54) 独立列出一棵精简插件树。看 `tool-fs` 的配置，猜猜它向模型提供哪些工具。

Python SDK 用户也会经过这套装配。它通常拉起 `dsh --profile sdk`，循环运行在 DSH 运行时里。这里写的 Python 小程序只帮助观察关键机制。见 [DSH 应用启动说明](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/docs/architecture.zh.md#L34-L40)。

## 如果我要加一个功能

| 需求 | 先看的位置 | 原因 |
|---|---|---|
| 增加一个模型可调用的工具 | `ctx.tools.register` | 注册定义后，工具系统负责参与后续请求的组装 |
| 每次执行前决定是否放行 | `tools/pre-execute` | 在进入工具主体前作出决策 |
| 只想统计运行中发生的事情 | 对应的实时事件 | 观察者可以独立装卸 |
| 重启后还要恢复的信息 | Session 事件与投影 | 纯内存监听器的状态会随进程消失 |
| 更换模型服务商 | `ctx.llm` 上的适配器 | 模型协议与推进 Turn 的职责可以分开演进 |

**练习**　如果想让某个 Agent 看不到 `read`，只在执行前拒绝它够吗？

<details>
<summary>查看答案</summary>

不够。模型能不能看到工具取决于本步组装的工具集合和声明。执行策略决定模型提出调用后能不能执行。可以从 Agent 的工具注册作用域或预设入手调整可见性，执行侧仍应保留必要的权限检查。第 03 章会把这两个时点分开。

</details>

[下一章 · 用两种语言拆开 Cordis →](02-cordis.md)
