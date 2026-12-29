"""验证读操作次数和日志投影，避免仅靠输出判断策略是否生效。"""

import unittest
from unittest.mock import Mock

from agent import Event, derive_messages, turn
from mini_cordis import Tools


class TurnTests(unittest.TestCase):
    def test_replay_uses_captured_result(self):
        read = Mock(return_value="版本 A")
        log = turn(Tools(read=read), allowed=True)
        read.return_value = "版本 B"
        second = log.index(Event("step/start", "2"))
        messages = derive_messages(log[:second + 1])
        self.assertEqual([m.kind for m in messages], ["user/message", "assistant/message", "tool/result"])
        self.assertEqual(messages[-1].text, "版本 A")
        self.assertEqual(log[-3], Event("assistant/message", "读取结果为「版本 A」"))
        read.assert_called_once_with("README.md")

    def test_denial_skips_file_but_records_result(self):
        read = Mock()
        log = turn(Tools(read=read), allowed=False)
        read.assert_not_called()
        self.assertIn(Event("tool/result", "拒绝访问 README.md"), log)
        self.assertEqual([e.text for e in log if e.kind == "step/start"], ["1", "2"])
        self.assertEqual(log[-1], Event("turn/end"))
