"""条款切分测试：真实合同常见编号格式。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from reviewer import split_clauses


class TestSplitClauses(unittest.TestCase):
    def test_di_tiao(self):
        text = "第一条 合同期限\n一年。\n第二条 劳动报酬\n8000 元。"
        cs = split_clauses(text)
        self.assertEqual([c["title"] for c in cs], ["第一条", "第二条"])
        self.assertIn("一年", cs[0]["body"])

    def test_yi_dunhao(self):
        text = "一、合同的类型与期限\n固定期限一年。\n二、工作内容与工作地点\n杭州。"
        cs = split_clauses(text)
        self.assertEqual([c["title"] for c in cs], ["一", "二"])
        self.assertIn("固定期限一年", cs[0]["body"])
        self.assertIn("杭州", cs[1]["body"])

    def test_arabic_numbering(self):
        text = "第1条 期限\n一年。\n第2条 工资\n8000 元。"
        cs = split_clauses(text)
        self.assertEqual([c["title"] for c in cs], ["第1条", "第2条"])

    def test_mixed_numbering(self):
        text = "第一条 甲\nx\n二、乙\ny"
        cs = split_clauses(text)
        self.assertEqual([c["title"] for c in cs], ["第一条", "二"])

    def test_no_clause_returns_empty(self):
        self.assertEqual(split_clauses("这是一份没有条款编号的文本。"), [])


if __name__ == "__main__":
    unittest.main()
