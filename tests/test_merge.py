"""合并层的引用硬校验测试。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from merge import find_evidence, merge
from schema import ContractTerms


def _review(article, valid):
    return {
        "clause": "第一条",
        "body": "测试条款",
        "result": {
            "has_issue": True,
            "article": article,
            "_citation_valid": valid,
            "reason": "测试",
        },
    }


class TestCitationValidation(unittest.TestCase):
    def test_invalid_citation_dropped(self):
        # 条号取不到原文 / 不在候选里 → 不进报告
        out = merge(ContractTerms(), [_review("第一百二十条", False)])
        self.assertEqual(out["review_hits"], [])

    def test_valid_citation_kept(self):
        out = merge(ContractTerms(), [_review("第三十五条", True)])
        self.assertEqual(len(out["review_hits"]), 1)


class TestFindEvidence(unittest.TestCase):
    def test_find_by_keyword(self):
        clauses = [
            {"title": "第一条", "body": "第一条 合同期限\n本合同期限一年"},
            {"title": "第六条", "body": "第六条 试用期\n本合同约定试用期三个月"},
        ]
        self.assertIn("试用期三个月", find_evidence("probation_over_limit", clauses))

    def test_unknown_rule_returns_none(self):
        self.assertIsNone(find_evidence("no_such_rule", []))


if __name__ == "__main__":
    unittest.main()
