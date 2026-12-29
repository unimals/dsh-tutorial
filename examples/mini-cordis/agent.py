"""两次模型请求、一次工具调用。模型按历史作答，全部数据留在内存。"""

import argparse
from dataclasses import dataclass
from typing import Callable

from mini_cordis import Cordis, Tools, file_tools


@dataclass(frozen=True)
class Event:
    kind: str
    text: str = ""


def derive_messages(log: list[Event]) -> list[Event]:
    """只保留教学模型需要的三种事件。真实 DSH 还有系统消息等输入。"""
    return [e for e in log if e.kind in {"user/message", "assistant/message", "tool/result"}]


@dataclass(frozen=True)
class Read:
    path: str


def model(messages: list[Event]) -> Read | str:
    """用确定的规则模拟模型，第二次回答只能使用历史中的结果。"""
    last = messages[-1]
    if last.kind == "user/message":
        return Read("README.md")
    if last.kind == "tool/result":
        return f"读取结果为「{last.text}」"
    raise ValueError(f"没有预期的输入或工具结果，最后一条是 {last.kind}")


def policy(path: str, allowed: bool, call_next: Callable[[], str]) -> str:
    """只有策略放行时才调用下游。拒绝信息也会作为结果返回。"""
    if not allowed:
        return f"拒绝访问 {path}"
    return call_next()


def turn(tools: Tools, allowed: bool) -> list[Event]:
    """演示单工具的成功与拒绝路径，省略流式输出、重试和并行执行。"""
    log = [Event("turn/start")]
    for step in (1, 2):
        log.append(Event("step/start", str(step)))
        if step == 1:
            log.append(Event("user/message", "请读一下 README.md"))
        reply = model(derive_messages(log))
        if isinstance(reply, str):
            log.extend([Event("assistant/message", reply), Event("step/end"), Event("turn/end")])
            return log

        log.append(Event("assistant/message", f"请求 read({reply.path})"))
        log.append(Event("tool/call", reply.path))
        result = policy(reply.path, allowed, lambda: tools["read"](reply.path))
        log.extend([Event("tool/result", result), Event("step/end")])
    raise RuntimeError("教学模型超出了两步限制")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deny", action="store_true", help="在读文件前拒绝调用")
    args = parser.parse_args()
    tools = Tools()
    app = Cordis()
    app.load("tools", lambda ctx: tools)
    app.load("file_tools", file_tools, inject=("fs", "tools"))
    app.load("fs", lambda ctx: {"README.md": "这是一个插件化的 Agent"})
    try:
        log = turn(tools, allowed=not args.deny)
    finally:
        app.unload("fs")
        app.unload("file_tools")
        app.unload("tools")

    print("\n会话日志（按发生顺序）")
    for event in log:
        print(event.kind, event.text)
    print("\n第二次模型请求的历史（此时工具已卸载）")
    second = log.index(Event("step/start", "2"))
    for message in derive_messages(log[:second + 1]):
        print(message.kind, message.text)


if __name__ == "__main__":
    main()
