# 用 Python 看懂 Cordis

在本目录运行以下命令。只需要 Python 3.10 或更高版本和标准库，所有文件内容都在内存里。

```sh
python3 mini_cordis.py --step
```

按回车看下一步。去掉 `--step` 可以连续运行。用 `python3 -m unittest -v` 运行测试。

## 先看第 ③ 步和第 ⑤ 步

`file_tools` 需要 `fs` 和 `tools`。前者提供文件内容，后者保存工具。试着在每次按回车之前预测 `read` 是否还能调用。

| 操作 | file_tools 的状态 | read 的结果 |
|---|---|---|
| ① 安装 tools 和 file_tools | 等待 fs | 不可用 |
| ② 加载 fs A | 激活 | 来自 A 的内容 |
| ③ 卸载 fs | 回到等待，仍然安装 | 不可用 |
| ④ 加载 fs B | 重新激活 | 来自 B 的新内容 |
| ⑤ 卸载 file_tools | 移除安装记录 | 不可用 |
| ⑥ 将 fs B 换成 C | 仍未安装 | 不可用 |

第 ③ 步和第 ⑤ 步都会让工具消失。区别在于 `app.plugins` 是否还记得这个插件。只要它还在，下一次加载服务就会检查它的依赖。

## 用三个断点读代码

1. 在 `Cordis._activate` 的 `plugin.apply(ctx, **deps)` 处停下。当 `key == "file_tools"` 时，观察 `deps["fs"]`。第二次激活时它已经换成了 B。这里用 Python 的关键字参数注入服务，真实 Cordis 通常通过 `ctx.fs` 等属性访问服务。
2. 在 `Context.effect` 的 `undo = setup()` 处单步进入。`Tools.register` 会修改工具表，再返回一个记得工具名的闭包。此刻只保存闭包，工具仍可用。
3. 在 `Cordis.unload` 的 `cleanup.close()` 处观察顺序。先停消费者 `file_tools`，再停提供者 `fs`。在消费者内部，后注册的 `length` 先注销，先注册的 `read` 后注销。

代码里有两种 `ExitStack`。`ctx.cleanup` 活到插件停用，保存它拥有的资源清理操作。`rollback` 只活到一次 `load` 结束，如果某个插件启动失败，就撤销这次新增的激活和安装。成功时 `pop_all()` 解除回滚，插件仍保留各自的清理栈。

## 动手验证

在 `file_tools` 函数末尾加上这一行，预测它的注销次序后再运行。

```python
    ctx.effect(lambda: tools.register("upper", lambda path: read(path).upper()))
```

第 ③ 步应该按 `upper → length → read` 的顺序注销。框架只会执行登记过的清理动作，无法自动逆转任意外部操作。

## 简化范围

这个例子演示同一 Python 进程中插件函数的安装、激活、停用和移除。插件名同时是服务名，按单线程同步执行。循环依赖会一直等待，假设清理函数不会抛异常且插件不会嵌套调用加载器。未实现模块文件热更新、异步生命周期、作用域隔离或完整的 Cordis API。
