[上一章](03-turn.md) · [目录](../README.md) · 04 / 05 · [下一章](05-source.md)

# 论文里的时空可组合性

Yifan Shi、Wei Zhang、Tianyi Cui 的 [A Programming Paradigm for Spatiotemporal Composability](https://arxiv.org/abs/2608.25512) 讨论的是**组件在运行期间反复加入、退出和替换时，系统怎样保持一致**。第 5 节用 Cordis 展示实现，第 5.3 节的案例是 Koishi。这里用 DSH 的文件工具做迁移练习。页码按 92 页版本标注，其他版本请按节号查找。

建议先读第 4 页的两个问题，再看第 58 页表 2。把第 02 章的 `file_tools` 放在手边，论文里不少符号可以直接翻译成你刚执行过的操作。

## 空间：一个组件对环境有什么要求

在 §3.2（约第 16–21 页）里，coeffect 描述计算对周围环境的要求。把它具体化为服务依赖，得到一个可以直接用 Python 计算的条件。第 18 页公式 (22) 的直观含义是，所需的键都能在当前环境中找到。

```python
required = {"tools", "fs"}
available = {"tools"}
print(required <= available)   # False
available.add("fs")
print(required <= available)   # True
```

| 环境变化 | 对 file_tools 的意义 | 运行时应观察到的行为 |
|---|---|---|
| 只有 tools，随后 fs 到达 | 依赖从不满足变为满足 | 可以激活 |
| fs 消失 | 依赖从满足变为不满足 | 停用，清理旧注册 |
| 多了一个无关的翻译服务 | 所需服务保持原样 | 无需重启文件工具 |

只有集合还不够。把文件服务 A 直接换成 B，键名完全没变，旧闭包却仍指向 A。翻到 [Fiber._refresh](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/vendor/cordis/src/fiber.ts#L675-L702)，看它怎样用 `impl.uid` 和修订号计算 `epoch`。缺少服务会得到 `INACTIVE`，已解析的实现身份改变也能引发重新评估。Python 例子用两次显式操作“卸载 A、加载 B”简化了这种变化。

再想一步。如果长期注入的是一个路由服务，A、B 只在路由服务内部切换，上层拿到的服务身份就可能保持不变。§6.2（第 71–72 页）讨论了这种差别。判断谁会重启之前，先说清楚依赖绑定在哪一层。

## 时间：组件离开后，哪些改变应当消失

§3.1（第 9–16 页）要求对受管状态的改变附带恢复操作。写成一个只有两项的例子：

```text
原表 {} → 注册 read → 注册 length → {read, length}
原表 {} ← 注销 read ← 注销 length ← {read, length}
```

这里的关键在于**撤销自己拥有的那一次修改**。如果另一插件同时注册了 `search`，卸载文件插件时能不能把整张工具表还原成启动前的空字典？

不能。那会把仍在使用的 `search` 一起删掉。可独立撤销的前提需要设计进操作本身。示例拒绝同名注册，注销按工具名进行；Java 版本还会核对登记的处理函数。若允许任意覆盖相同键，旧的撤销函数直接按键删除就可能误删新的实现。

在本地做一个小实验，验证保留下来的工具仍能调用：

```sh
cd examples/mini-cordis
python3 - <<'PY'
from mini_cordis import Cordis, Tools, file_tools

app, tools = Cordis(), Tools()
app.load("tools", lambda ctx: tools)
app.load("fs", lambda ctx: {"README.md": "A"})
app.load("file_tools", file_tools, ("fs", "tools"))
remove_search = tools.register("search", str.upper)
app.unload("fs")
assert set(tools) == {"search"}
print(tools["search"]("keep me"))
remove_search()
PY
cd ../..
```

你会看到 `KEEP ME`。这个实验对应论文对独立性的讨论。它只验证一个小例子，无法代替第 4 节对组合条件的论证。

## 从单个组件到整个系统

§4.3.5（第 51 页起）讨论合流性。假设最后留下相同的组件和绑定，比较两条路径：

- 路径甲先安装工具，等 A 出现，卸掉 A，再装 B。
- 路径乙从头装好 B 和工具，再激活文件插件。

对本例的观察者而言，重点是稳定后能否调用同一组工具，以及 `read` 是否都得到 B。两条路径的启动次数、调试输出和历史记录显然不同。论文讨论在给定编排输入、依赖与独立性等条件下，生命周期调度得到的稳定状态如何按可观察行为比较。不要把它推广成任意两段有副作用的代码都能随意交换。

## 把第 58 页表 2 放在源码旁

| 论文中的概念 | 直观问题 | 对照代码 |
|---|---|---|
| context，`ctx` | 组件通过什么对象访问服务、登记影响？ | [Context](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/vendor/cordis/src/context.ts#L45-L66) |
| coeffect specification，`d` | 哪些依赖要先满足？ | [文件工具的 inject](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/packages/fs/tool-fs/src/index.ts#L23-L27) |
| fiber | 哪一个运行实例正在等待或退出？ | [Fiber](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/vendor/cordis/src/fiber.ts#L219-L270) |
| effect 与 inverse | 安装动作留下了哪些清理函数？ | [effect 内部收集与逆序清理](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/vendor/cordis/src/fiber.ts#L479-L519) |
| lifecycle | 为什么退出时要先等其他组件？ | [依赖者、任务和清理动作](https://github.com/deepseek-ai/deepseek-harness/blob/a27af8b2726eccfcbdbffc1c79b5100248bb81bc/vendor/cordis/src/fiber.ts#L770-L795) |

表 2 是概念索引。这个版本的源码使用 `epoch` 等实现细节，不能逐字把论文伪代码当成 API。尤其要区分一个 effect 内部的逆序恢复与整个 Fiber 的清理调度。存在清理先后约束的资源要放进同一个有序操作里。

## 哪些事情不能自动撤销

§6.1（第 70–71 页）区分能独占并恢复的状态和已经发往外部的影响。关掉连接不等于收回已经发送的数据。注销写文件工具也不会把用户文件恢复到旧版本。要想撤回外部动作，业务可能需要提前暂存、延迟提交或设计补偿，而且补偿的效果需要单独论证。

回到首页的预测。**今天的新请求应该用新的文件服务；昨天的事实应由昨天的 Session 记录保留。** 插件生命周期管理和会话日志处理的是不同对象。这也是 DSH 能同时支持动态组件与历史回放的原因。

[下一章 · 带着问题读 TypeScript →](05-source.md)
