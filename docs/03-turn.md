[上一章](02-cordis.md) · [目录](../README.md) · 03 / 06 · [下一章](04-paper.md)

# 跟一轮对话走两步

运行 [agent.py](../examples/mini-cordis/agent.py)。它直接使用上一章的 `Cordis`、`Tools` 和 `file_tools`。这里把模型换成一个确定的函数：最后一条是用户输入，就要求读文件；最后一条是工具结果，就据此回答。这样两次实验中只有权限发生改变。

```sh
python3 examples/mini-cordis/agent.py
python3 examples/mini-cordis/agent.py --deny
```

## 先数模型请求

```mermaid
sequenceDiagram
    participant U as 用户
    participant A as Agent Loop
    participant S as Session
    participant M as 模型
    participant T as 工具系统
    U->>A: 读一下 README.md
    A->>S: 写入已接纳的输入
    A->>M: 第 1 步，带上工具声明与历史
    M-->>A: 请求 read
    A->>S: 保存含工具请求的回复
    A->>T: 执行调用
    T->>S: 记录 tool/call
    alt 策略放行
      T->>T: 读取内存文件
      T->>S: 记录文件内容
    else 策略拒绝
      T->>S: 记录拒绝结果
    end
    S-->>A: 从日志派生新的历史
    A->>M: 第 2 步，包含工具结果
    M-->>A: 给出最终答复
    A->>S: 保存回复并结束本轮
```

这个例子有 **1 个 Turn、2 个 Step、1 次工具调用请求**。放行时读文件一次，拒绝时读文件零次。第二次模型请求属于同一轮，因为用户的问题还没有答完。图按真实 DSH 的协作角色绘制，Python 版由 `turn` 统一追加简化事件。

真实 DSH 的 Turn 可以有零个或多个 Step。首次输入在 `agent/pre-step` 被拒绝时，Turn 可以连一个 Step 都没有。一个 Step 可以包含多次工具调用；请求重试也可能让同一步出现多次模型尝试。因而不能靠统计 HTTP 次数来划分 Step。

## 模型提议、策略决策、工具执行

举个容易写错的 Java 对比。下面第一行会在进入策略前把文件读完，第二行把真正的调用延迟到允许之后。这里用两个假想的策略接口演示参数求值时机。

```java
checkAfterReading(allowed, tools.call("read", path));  // 入参已经求值
policy(allowed, () -> tools.call("read", path));      // 传入 Supplier
```

[Java 实验](../examples/java/ReadDemo.java#L34-L55) 的第三个文件系统一旦被调用就抛错。程序仍正常结束，因为拒绝分支从未调用 `next.get()`。Python 里的 `lambda: tools["read"](reply.path)` 起相同作用。

Cordis 把这种包装下游的机制叫 `waterfall`。下游的返回值可以沿 `next()` 返回上游。一个只记耗时的监听器应当委托给下游；负责作出拒绝决定的监听器可以短路。真正的 DSH 在 [prepare](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/tools/src/pipeline.ts#L305-L330) 中拿到的是策略决定，之后才进入执行阶段。示例把这两件事压在一个函数里。

| 你看到的名字 | 用途 | 读日志时要注意 |
|---|---|---|
| `tools/pre-execute` | 执行前的实时策略 | 可能允许、要求审批、拒绝或取消 |
| `tools/execute` | 包装执行过程 | 拒绝时工具主体可以完全没有运行 |
| `tools/post-execute` | 处理结果 | 不应据此推断所有路径都执行过工具主体 |
| `tool/call`、`tool/result` | Session 中的调用记录和结果 | 真实调用用 `callId` 配对，尤其在并行执行时 |
| `agent/assistant-stream` | 运行时增量输出 | 单个 chunk 并非独立的一条历史消息 |

注意复数 `tools/` 和单数 `tool/`。前者在上表中是实时扩展点，后者记录这次会话中发生的事实。

## 为什么打印出来的两份历史长短不同

实验先打印完整简化日志，再打印第二次模型请求看到的三条记录：

```text
user/message 请读一下 README.md
assistant/message 请求 read(README.md)
tool/result 这是一个插件化的 Agent
```

第一条告诉模型目标，第二条是它之前提出的动作，第三条提供答案所需的事实。`step/start` 可以用来统计执行步数，却没有必要作为对话文本发送。`tool/call` 已经有对应的助手请求，也不应该作为第二条请求重复发送。

这就是投影。**同一份日志，可以按不同目的还原出不同的信息。** 先在 [derive_messages](../examples/mini-cordis/agent.py#L16-L18) 看最小的筛选函数，再看真实的 [deriveMessages](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/session-store/src/index.ts#L583-L602)。后者利用当前选中的消息节点和缓存，处理经过编辑或压缩的历史。完整请求还要结合工具、请求头和上下文，见 [buildRequest](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/agent-loop/src/agent.ts#L660-L747)。

DSH 要求影响模型输入的内容可以从会话日志重建。反方向并不成立。举例说，`assistant/attempt` 可以保留一次失败尝试，方便查错，又不会凭空多出一条成功的助手消息。重新生成请求输入也不保证模型生成相同的输出。

**练习**　找出一次拒绝请求中能证明“工具主体未执行”的证据。只看 `tool/result` 够吗？

<details>
<summary>参考答案</summary>

拒绝文本只描述结果。打开 [test_agent.py](../examples/mini-cordis/test_agent.py)，看 `read.assert_not_called()`。测试还检查了拒绝结果确实进入日志。把 `policy` 中的 `call_next()` 移到权限判断之前，这个测试就会失败。实验结束后把修改恢复。

</details>

[下一章 · 论文里的时空可组合性 →](04-paper.md)
