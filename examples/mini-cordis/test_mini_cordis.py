"""运行 python3 -m unittest -v 验证生命周期。"""

import io
import unittest
from contextlib import redirect_stdout

from mini_cordis import Cordis, Tools, file_tools


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        output = redirect_stdout(io.StringIO())
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)
        self.app = Cordis()

    def test_wait_replace_and_remove(self):
        app = self.app
        tools = Tools()
        app.load("file_tools", file_tools, ("fs", "tools"))
        app.load("tools", lambda ctx: tools)
        self.assertNotIn("file_tools", app.active)
        for value in ["A", "BB", "CCC"]:
            app.load("fs", lambda ctx: {"x": value})
            self.assertEqual(tools["read"]("x"), value)
            self.assertEqual(tools["length"]("x"), len(value))
            app.unload("fs")
            self.assertEqual(tools, {})
            self.assertEqual(list(app.active), ["tools"])
        app.unload("file_tools")
        app.load("fs", lambda ctx: {"x": "D"})
        self.assertEqual(tools, {})
        self.assertNotIn("file_tools", app.plugins)

    def test_cleanup_order_across_three_levels(self):
        app = self.app
        events = []

        def consumer(ctx, middle):
            ctx.effect(lambda: lambda: events.append("first"))
            ctx.effect(lambda: lambda: events.append("second"))

        app.load("leaf", consumer, ("middle",))
        app.load("middle", lambda ctx, root: ctx.effect(lambda: lambda: events.append("middle")), ("root",))
        app.load("root", lambda ctx: ctx.effect(lambda: lambda: events.append("root")))
        app.unload("root")
        self.assertEqual(events, ["second", "first", "middle", "root"])
        self.assertEqual(app.active, {})

    def test_failed_activation_reverts_only_new_effects(self):
        app = self.app
        tools = Tools()
        app.load("tools", lambda ctx: tools)
        app.load("file_tools", file_tools, ("fs", "tools"))
        undo = tools.register("length", len)
        with self.assertRaisesRegex(ValueError, "length"):
            app.load("fs", lambda ctx: {"x": "A"})
        self.assertEqual(tools, {"length": len})
        self.assertNotIn("fs", app.plugins)
        self.assertEqual(list(app.active), ["tools"])
        undo()
        app.load("fs", lambda ctx: {"x": "B"})
        self.assertEqual(tools["read"]("x"), "B")

    def test_duplicate_plugin_preserves_original(self):
        self.app.load("fs", lambda ctx: "A")
        with self.assertRaises(ValueError):
            self.app.load("fs", lambda ctx: "B")
        self.assertEqual(self.app.active["fs"].service, "A")


if __name__ == "__main__":
    unittest.main()
