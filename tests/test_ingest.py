"""阶段 1 的验收测试：锁住「98 条、编号连续、无空正文」。

跑法（不需要装 pytest）：
    python -m unittest discover -s tests -v
"""

import json
import unittest
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data" / "laws.jsonl"


def load():
    text = DATA.read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


class TestIngest(unittest.TestCase):
    def test_count(self):
        """条数对不上，说明少切或多切。"""
        self.assertEqual(len(load()), 98)

    def test_numbering(self):
        """编号必须 1..98 连续，跳号说明有引用被误当成新条。"""
        nums = [r["article_no"] for r in load()]
        self.assertEqual(nums, list(range(1, 99)))

    def test_no_empty_text(self):
        """空正文说明切在了假条号上。"""
        empty = [r["article"] for r in load() if not r["text"].strip()]
        self.assertEqual(empty, [])

    def test_has_article_19(self):
        """抽查：第十九条必须是试用期那段，不是目录或标题。"""
        rec = next(r for r in load() if r["article_no"] == 19)
        self.assertIn("试用期不得超过六个月", rec["text"])
        self.assertEqual(len(rec["text"].splitlines()), 4)


if __name__ == "__main__":
    unittest.main()
