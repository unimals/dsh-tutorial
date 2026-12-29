[上一章](04-paper.md) · [目录](../README.md) · 05 / 06 · [下一章](06-concurrency.md)

# 带着问题读 TypeScript

先选一个现象，再跟到能解释它的那一行。教程对照 DSH 提交 `a27af8b272`。网页链接直达该版本，本地用 `dsh/` 打开同一份文件。以下命令均在教程根目录执行，不需要编译 DSH。

```sh
git submodule update --init --recursive
git -C dsh rev-parse --short=10 HEAD
```

## 先认得这几种写法

| TypeScript | Java / Python 读法 |
|---|---|
| `export const inject = [...]` | 导出的插件元数据，列出要注入的服务 |
| `import type ...` | 只给类型检查器使用，不会执行该导入来安装插件 |
| `declare module ...` | 在已有类型上补充本插件声明的字段或事件，运行时注册另有代码 |
| `Promise<T>`、`await` | 类比 `CompletableFuture<T>` 的异步结果和 Python 的 `await` |
| `function*`、`yield` | 类似 Python 生成器，具体交出的值由调用方解释；在注册逻辑里常交出清理动作 |
| `decision.kind` | 像 Java 的密封类型分支或 Python 的 `match`，先看哪些分支会提前返回 |
| `for await (const chunk of stream)` | Python 的 `async for`，持续消费异步流 |

## 路线 A · 为什么找不到 read

先在仓库里运行下面的搜索。命令输出会同时告诉你“插件在哪”和“开关在哪”。

```sh
git -C dsh grep -n -e 'id: tool-fs$' -e 'read: false' -- packages/bundle/base/cordis.patch.yml packages/bundle/sdk-minimal/cordis.patch.yml
git -C dsh grep -n -e 'export const inject' -e 'resolved.read' -e 'applyReadTool' -- packages/fs/tool-fs/src/index.ts
```

1. 对比 [base](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/bundle/base/cordis.patch.yml#L336-L340) 和 [sdk-minimal](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/bundle/sdk-minimal/cordis.patch.yml#L47-L53)。两边都有 `tool-fs`。后者显式配置 `read: false`，同时允许 `readImage`。
2. 看 [配置默认值](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/fs/tool-fs/src/index.ts#L51-L61) 和 [apply](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/fs/tool-fs/src/index.ts#L82-L106)。`if (resolved.read)` 控制是否注册。`read_image` 还通过 `ctx.inject` 等待附件服务。配置打开与依赖到齐是两个条件。
3. 看 [applyReadTool](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/fs/tool-fs/src/read.ts#L94-L109)。真实工具要求 `file_path`，还可以指定 `offset` 与 `limit`。Python 示例直接传路径，省略了参数协议。
4. 看 [ToolsService.register](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/tools/src/index.ts#L162-L193)。有 guidance 时还要管理提示词中的工具说明。找出工具条目、说明集合与提示词段落分别在哪里登记。
5. 看 [ToolStep](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/tools/src/step.ts#L7-L45)。在模型响应期间替换同名工具，不会让旧请求悄悄调用新定义。`declares` 比较的是定义对象的身份。已经撤回的声明对应的未启动调用可能返回 `UNKNOWN_TOOL`。

这条路线解释了三个不同的故障位置：配置没有启用工具、当前 Agent 的工具集合不包含它、调用发起前定义已被撤回。执行前的权限拒绝还要沿路线 B 检查。

## 路线 B · 一次调用如何变成下一次请求

打开 `dsh/packages/core/agent-loop/src/agent.ts`，按调用关系跳读。先看成功路径，再回来看取消、重试和压缩。

| 顺序 | 入口 | 只盯住一个变化 |
|---|---|---|
| 1 | [kick 与 turn](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/agent-loop/src/agent.ts#L276-L289) | 待处理的输入如何唤醒对话循环 |
| 2 | [turn](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/agent-loop/src/agent.ts#L320-L363) | 找到 `turn/start` 与 `step/start` 之间能提前结束的分支 |
| 3 | [preStep](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/agent-loop/src/agent.ts#L291-L317) | 捕获模型选择与 `ToolStep`，组装系统提示，再经过 `agent/pre-step` |
| 4 | [step](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/agent-loop/src/agent.ts#L428-L483) | 从准备请求到提交消息，再到流式调用；观察 `firstAttempt` |
| 5 | [buildRequest](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/agent-loop/src/agent.ts#L660-L747) | 头部与上下文按需记录，`deriveMessages()` 生成历史 |
| 6 | [处理模型回复](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/agent-loop/src/agent.ts#L568-L604) | 建立助手消息，判断有没有 `tool-call`，再调用 `tools.execute` |
| 7 | [工具流水线](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/tools/src/pipeline.ts#L305-L332) | `tools/pre-execute` 返回的决定如何影响执行 |
| 8 | [批次日志](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/tools/src/batch.ts#L238-L262) | 同一调用的 `callId` 如何写入 `tool/call` 和 `tool/result` |
| 9 | [回到 turn](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/agent-loop/src/agent.ts#L374-L418) | 何时继续下一步，何时触发 `agent/turn-stopping` 并结束本轮 |
| 10 | [历史投影](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/session-store/src/index.ts#L583-L603) | 下一次请求如何读取当前消息节点并复用缓存 |

表格按阅读顺序排列。第 3 项实际在第 2 项的 `step/start` 之前执行，第 5 项位于第 4 项调用模型之前。第 8 项包含调用前记录和结果提交两个时点。想看严格时间顺序，打开 [Agent 生命周期图](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/docs/agent-lifecycle.zh.md)。

**常见误读**　搜索 `tool/result` 时也会看到 `tools/result`。打开 [事件定义](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/tools/src/events.ts#L42-L49)，后者是进程内的观察事件。查历史要从前者写入 Session 的位置接着看。

## 路线 C · 谁真正负责卸载

```sh
git -C dsh grep -n -e '_refresh()' -e '_setEpoch(' -e 'async _reload(' -e 'async _unload(' -- vendor/cordis/src/fiber.ts
```

先读 [依赖变化](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/vendor/cordis/src/fiber.ts#L675-L702)，再读 [重新加载和退出](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/vendor/cordis/src/fiber.ts#L739-L813)，最后读 [单次 effect 的实现](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/vendor/cordis/src/fiber.ts#L479-L519)。在纸上画三列：当前服务身份、依赖者状态、未执行的清理动作。每读一个分支就更新这三列。

检查自己能否解释：为什么退出提供者时，要等待消费者先退出？为什么一个 effect 中的 `reverse()` 和整个 Fiber 清理时的 `Promise.all` 可以同时存在？

<details>
<summary>参考答案</summary>

消费者清理时可能还会用到提供者。单个 effect 可以在内部按逆序执行一组有先后关系的动作。多个独立清理项则可以同时启动。依赖关系需要由所属结构表达，不能只靠注册时间猜测。

</details>

## 动手练习 · 为 read 增加审计

产品希望记录“哪个工具被请求、是否成功”，且不保存文件正文。请判断以下情况应从哪里取数据。

| 目标 | 推荐切入点 | 易错点 |
|---|---|---|
| 当前进程记录最终结果 | `tools/result`，只提取允许的字段 | 整个结果对象可能包含文件内容 |
| 事后统计一段会话 | 读取 `tool/call` 与 `tool/result` 并按对应调用关联 | 请求数不代表工具主体实际执行次数 |
| 读文件前判断权限 | `tools/pre-execute` | 事后观察无法阻止已经发生的读取 |

继续阅读 DSH 自带的 [Cordis 入门](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/docs/cordis-primer.zh.md)、[工具执行流水线](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/docs/tool-execution-pipeline.zh.md)、[Session 子系统](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/docs/subsystems/session.zh.md) 和 [无需密钥的真实工具教程](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/docs/cordis-tutorial/07-into-the-harness.zh.md)。读完后，试着用文中的 `greet` 替换你脑中的 `read`，判断哪些插件、事件和日志字段可以保持不变。

[下一章 · 高并发下，Agent 该等谁？ →](06-concurrency.md)
