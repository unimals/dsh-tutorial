"""用 Python 3.10+ 演示 Cordis 的三个机制。直接运行，或加 --step 逐步观察。"""

import argparse
from contextlib import ExitStack
from dataclasses import dataclass
from typing import Callable

Undo = Callable[[], None]


class Context:
    """每次激活都有独立的清理栈。再次激活会得到全新的 Context。"""

    def __init__(self):
        self.service = None
        self.cleanup = ExitStack()

    def effect(self, setup: Callable[[], Undo]):
        """立即执行 setup，把它返回的撤销函数留到停用时执行。"""
        undo = setup()
        self.cleanup.callback(undo)


@dataclass
class Plugin:
    apply: Callable
    inject: tuple[str, ...]


class Cordis:
    """教学简化：插件名兼作服务名，apply 的返回值就是提供的服务。"""

    def __init__(self):
        self.plugins: dict[str, Plugin] = {}  # 已安装，可能正在等待依赖
        self.active: dict[str, Context] = {}  # 已激活，按激活先后排列

    def load(self, name, apply, inject=()):
        """安装插件，依赖刚刚满足的旧插件也有机会启动。"""
        if name in self.plugins:
            raise ValueError(f"插件 {name} 已安装，请先卸载")
        self.plugins[name] = Plugin(apply, tuple(inject))
        # 本次 load 中途失败时，撤销这一次新增的安装和激活。
        with ExitStack() as rollback:
            rollback.callback(self.plugins.pop, name)
            while ready := self._ready():
                for key in ready:
                    self._activate(key, rollback)
            rollback.pop_all()  # 安装成功，无需回滚

    def _ready(self):
        """新激活的服务可能让其他插件就绪，因此每批激活后再检查一次。"""
        return [
            key for key, plugin in self.plugins.items()
            if key not in self.active and all(d in self.active for d in plugin.inject)
        ]

    def _activate(self, key, rollback):
        plugin = self.plugins[key]
        # 依赖注入：把服务按名字传给 apply，例如 apply(ctx, fs=..., tools=...)。
        deps = {d: self.active[d].service for d in plugin.inject}
        ctx = Context()
        rollback.callback(ctx.cleanup.close)
        print(f"  激活 {key}")
        ctx.service = plugin.apply(ctx, **deps)
        self.active[key] = ctx
        rollback.callback(self.active.pop, key)

    def unload(self, name):
        """停用受影响的所有插件，只删除指定插件的安装记录。"""
        if name not in self.plugins:
            raise KeyError(name)
        # 提供者总是先于消费者激活，一次正向扫描即可找到间接依赖。
        affected = {name}
        for key in self.active:
            if affected.intersection(self.plugins[key].inject):
                affected.add(key)

        # 按激活顺序的反方向关闭，消费者清理时仍可使用提供者。
        for key in reversed(list(self.active)):
            if key in affected:
                print(f"  停用 {key}")
                self.active.pop(key).cleanup.close()
        del self.plugins[name]


# 以下是演示业务。上面的框架不需要认识文件、工具或 README。
class Tools(dict):
    """工具名映射到处理函数。每次成功注册都会返回对应的注销函数。"""

    def register(self, name, handler):
        if name in self:
            raise ValueError(f"重复注册工具 {name}")
        self[name] = handler
        print(f"    + 注册 {name}")

        def undo():
            del self[name]
            print(f"    - 注销 {name}")

        return undo


def file_tools(ctx, fs, tools):
    """两个工具共享注入的文件系统。这个插件没有手写的卸载方法。"""
    def read(path):
        return fs[path]

    def length(path):
        return len(read(path))

    ctx.effect(lambda: tools.register("read", read))
    ctx.effect(lambda: tools.register("length", length))


def demo(step=False):
    app = Cordis()
    tools = Tools()

    def show():
        waiting = [k for k in app.plugins if k not in app.active]
        print(f"  已激活 {list(app.active)}   等待 {waiting}   工具 {list(tools)}")
        if "read" in tools:
            print("  read('README.md') →", tools["read"]("README.md"))
        else:
            print("  read 不可用")
        if step:
            input("  按回车继续…")

    print("① 安装文件工具，只提供 tools，还缺 fs")
    app.load("tools", lambda ctx: tools)
    app.load("file_tools", file_tools, inject=("fs", "tools"))
    show()

    print("\n② 加载内存文件系统 A")
    app.load("fs", lambda ctx: {"README.md": "来自 A 的内容"})
    show()

    print("\n③ 只卸载 fs，观察 file_tools 的状态和注销顺序")
    app.unload("fs")
    show()

    print("\n④ 加载内存文件系统 B，仍使用服务名 fs")
    app.load("fs", lambda ctx: {"README.md": "来自 B 的新内容"})
    show()

    print("\n⑤ 显式卸载 file_tools，保留 fs 和 tools")
    app.unload("file_tools")
    show()

    print("\n⑥ 再换一次 fs。已经卸载的 file_tools 会回来吗？")
    app.unload("fs")
    app.load("fs", lambda ctx: {"README.md": "来自 C 的内容"})
    show()
    app.unload("fs")
    app.unload("tools")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--step", action="store_true", help="每一步暂停，按回车继续")
    demo(parser.parse_args().step)
