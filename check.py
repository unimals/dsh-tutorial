"""在本地验证教程链接、子模块版本和示例输出，运行时无需网络。"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXAMPLE = "examples/mini-cordis"
UPSTREAM = "https://github.com/deepseek-ai/deepseek-harness/"


def run(*args: str) -> str:
    return subprocess.run(args, cwd=ROOT, text=True, stdout=subprocess.PIPE, check=True).stdout


def check_links():
    pin = run("git", "rev-parse", ":dsh").strip()
    if not (ROOT / "dsh/.git").exists() or run("git", "-C", "dsh", "rev-parse", "HEAD").strip() != pin:
        sys.exit("请先执行 git submodule update --init --recursive，检查 dsh 版本。")

    count = 0
    for page in [ROOT / "README.md", *ROOT.glob("docs/*.md"), *ROOT.glob("examples/*/*.md")]:
        prose = re.sub(r"```.*?```|`[^`\n]*`", "", page.read_text(encoding="utf-8"), flags=re.S)
        for link in re.findall(r"\[[^\]\n]+\]\(([^)]+)\)", prose):
            path, _, anchor = link.partition("#")
            if path.startswith(UPSTREAM):
                kind, commit, *rest = path.removeprefix(UPSTREAM).split("/", 2)
                filename = rest[0] if rest else ""
                if kind not in {"blob", "tree"} or commit != pin:
                    sys.exit(f"{page.name} 不是当前子模块版本的链接 {link}")
                target = ROOT / "dsh" / filename
            elif path.startswith("https://"):
                continue
            else:
                target = page.parent / path
            if not target.exists():
                sys.exit(f"{page.name} 找不到 {link}")
            if anchor:
                match = re.fullmatch(r"L(\d+)(?:-L(\d+))?", anchor)
                if not match:
                    sys.exit(f"{page.name} 无法识别行号 {link}")
                start, end = match.groups()
                lines = target.read_text(encoding="utf-8").splitlines()
                if not 1 <= int(start) <= int(end or start) <= len(lines):
                    sys.exit(f"{page.name} 行号越界 {link}")
            count += 1
    print(f"通过 {count} 个本地及 DSH 文件链接检查，源码版本 {pin[:10]}")


def check_examples():
    run(sys.executable, "-B", "-m", "unittest", "discover", "-s", EXAMPLE, "-v")
    demo = run(sys.executable, "-B", f"{EXAMPLE}/mini_cordis.py")
    if demo.count("read 不可用") != 4 or demo.count("注销 length\n    - 注销 read") != 2:
        sys.exit("Python 工具生命周期输出与第 02 章不一致")
    for flags, expected in [((), "这是一个插件化的 Agent"), (("--deny",), "拒绝访问 README.md")]:
        log = run(sys.executable, "-B", f"{EXAMPLE}/agent.py", *flags)
        if not log.rstrip().endswith("tool/result " + expected):
            sys.exit(f"Python 请求历史与第 03 章不一致 {flags}")
    java = run("java", "examples/java/ReadDemo.java").splitlines()
    expected = []
    for result in ["来自 A 的内容", "来自 B 的新内容", "拒绝访问 README.md"]:
        expected.extend(["+ read", "+ length", result, "- length", "- read"])
    if java != expected:
        sys.exit("Java 注册、调用或注销结果与第 02 章不一致")
    print("Python 与 Java 示例验证通过")


if __name__ == "__main__":
    check_links()
    check_examples()
