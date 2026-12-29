[上一章](01-harness.md) · [目录](../README.md) · 02 / 05 · [下一章](03-turn.md)

# 用两种语言拆开 Cordis

假设 `read` 是一个函数，闭包里保存着文件系统 A。管理员把全局变量 `fs` 换成 B，旧函数能自动改读 B 吗？如果它捕获的是当时传入的局部参数，它仍然引用 A。理解这个小问题，就能理解为什么框架要追踪服务依赖和注册的归属。

## Java 实验：让注册和注销成对出现

运行 `java examples/java/ReadDemo.java`。看 [register 方法](../examples/java/ReadDemo.java#L16-L27) 的返回类型。注册工具的调用方拿到一个 `Registration`，它实现了 `AutoCloseable`。这个返回值代表一次注册，关闭它就能撤回这次注册。

```java
try (var read = tools.register("read", fs::read);
     var length = tools.register("length", path -> Integer.toString(fs.read(path).length()))) {
    String result = policy(allowed, () -> tools.call("read", "README.md"));
    System.out.println(result);
}
```

第一次传入 `a::get`，第二次传入 `b::get`。两次都能注册同名的 `read`，因为第一次离开代码块时，Java 先关 `length`，再关 `read`。如果第二项注册抛错，第一项也会关闭。你在 JDBC 中管理两个资源时已经用过这个机制。

这个例子只演示**一次激活**。Java 的右花括号决定了它何时结束。真实插件要活多久可能取决于另一个组件何时被卸载。如何把这个时机交给容器？

## Python 实验：把清理栈交给每一次激活

运行 `python3 examples/mini-cordis/mini_cordis.py --step`，打开 [Mini Cordis](../examples/mini-cordis/mini_cordis.py)。建议按下面三个断点读。

### 断点一：为什么安装了却没运行

```python
app.load("file_tools", file_tools, inject=("fs", "tools"))
```

`plugins` 保存还想运行的插件定义，`active` 保存本次已经激活的实例。两个字典的差集就是等待中的插件。[_ready](../examples/mini-cordis/mini_cordis.py#L50-L55) 在安装时检查声明的依赖。只要还有一个必需服务缺席，`file_tools` 就没有资格调用 `apply`。一批插件激活后可能提供新服务，因此再检查一遍，直到没有就绪项。这段循环只在装载期间执行。

### 断点二：第一次与第二次激活有什么不同

[_activate](../examples/mini-cordis/mini_cordis.py#L57-L66) 取出当前服务，然后按参数名传入。

```python
deps = {d: self.active[d].service for d in plugin.inject}
ctx.service = plugin.apply(ctx, **deps)
```

在第 ② 步，调用相当于 `file_tools(ctx, fs=A, tools=tools)`。在第 ④ 步，函数定义相同，参数已经变成 B，创建出的 `read` 闭包自然会使用 B。替换期间，工具注册表一直存活。

### 断点三：旧闭包由谁移除

[文件工具插件](../examples/mini-cordis/mini_cordis.py#L103-L112) 调用 `ctx.effect(lambda: tools.register("read", read))`。可以把它展开为：

```python
undo = tools.register("read", read)  # 此时已经能调用工具
ctx.cleanup.callback(undo)           # 仅保存回调，没有执行 undo()
```

[unload](../examples/mini-cordis/mini_cordis.py#L68-L83) 负责两种顺序。插件之间，先停依赖者，后停提供者，避免清理期间失去需要的服务。单次激活内部，`ExitStack.close()` 让本例中登记的清理动作后进先出。只有显式卸载的定义会从 `plugins` 消失，因此单独卸载 `fs` 后，`file_tools` 还能回来。

```mermaid
stateDiagram-v2
    [*] --> Waiting: 安装时缺少 fs
    Waiting --> Active: fs 到达，注册两个工具
    Active --> Waiting: fs 离开，撤销两个注册
    Active --> [*]: 显式卸载 file_tools
    Waiting --> [*]: 显式卸载 file_tools
```

还有一个容易混淆的栈。`load` 里的 `rollback` 只负责**本次安装失败**。例如注册 `length` 时发现重名，刚刚装入的 `read` 要清掉，原有的 `length` 必须保留。安装成功时丢弃这组回滚操作，`ctx.cleanup` 仍保留到插件停用。可对照 [失败测试](../examples/mini-cordis/test_mini_cordis.py)。

## 迁移到真正的 Cordis

| 你熟悉的写法 | Cordis 对应物 | 类比止于哪里 |
|---|---|---|
| Spring 注入、Python 函数参数 | `inject` 声明，`ctx.fs` 访问 | 容器还会跟踪依赖的可用性和实现身份 |
| `ApplicationContext`、服务字典 | 插件自己的 `ctx` | 存在子上下文与隔离；同一个键可以在不同作用域解析到不同实现 |
| `AutoCloseable`、`ExitStack` | `ctx.effect` 收集撤销操作 | 真实实现支持异步任务，不能假设所有独立清理都串行完成 |
| 事件监听器 | `ctx.on` | 注册随插件退出而解除，分发方式由事件定义决定 |
| 运行中的组件实例 | `Fiber` | 一个插件定义可有多个实例，Fiber 在这里表示生命周期实例 |

真实的 [read 注册代码](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/fs/tool-fs/src/read.ts#L94-L107) 直接调用 `ctx.tools.register`。顺着 [ToolsService.register](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/core/tools/src/index.ts#L162-L193) 往下读，你会看到它已经把注册接入效果管理。Python 示例特意把这一层写在调用方，让清理动作更容易辨认。

**练习**　在 Python 例子里提前保存 `old = tools["read"]`，卸载 `fs` 后再执行 `old("README.md")`，结果如何？

<details>
<summary>答案与限制</summary>

这里仍会读到 A。注销删除的是注册表中的入口，外部变量仍持有旧闭包，内存字典也仍由闭包引用。这说明移除注册无法撤销已经泄漏的引用。需要真正阻止旧调用时，系统还要管理任务、取消信号或调用时权限。不要把玩具容器当作安全沙箱。

</details>

[下一章 · 跟一轮对话走两步 →](03-turn.md)
