"""用模拟响应和虚拟时钟验证重试预算、取消和不可重试错误。"""

import asyncio
import random
import unittest
from unittest.mock import AsyncMock

from lab import retry


class RetryTests(unittest.IsolatedAsyncioTestCase):
    async def test_exhausted(self):
        request, wait = AsyncMock(return_value=429), AsyncMock()
        self.assertEqual(await retry(request, wait, random.Random(7)), 429)
        self.assertEqual(request.await_count, 3)
        self.assertEqual(wait.await_count, 2)
        for call, base in zip(wait.await_args_list, (0.5, 1.0)):
            self.assertLessEqual(abs(call.args[0] - base), base * 0.1)

    async def test_permanent_error(self):
        request, wait = AsyncMock(return_value=400), AsyncMock()
        self.assertEqual(await retry(request, wait, random.Random(7)), 400)
        wait.assert_not_awaited()

    async def test_cancel_during_backoff(self):
        request = AsyncMock(return_value=429)
        wait = AsyncMock(side_effect=asyncio.CancelledError)
        with self.assertRaises(asyncio.CancelledError):
            await retry(request, wait, random.Random(7))
        request.assert_awaited_once()
