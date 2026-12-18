"""Web 接口测试：不调真实模型，patch 掉 extract / review_clause。"""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient

import server
from schema import ContractTerms

client = TestClient(server.app)


class TestReviewApi(unittest.TestCase):
    def test_empty_text(self):
        r = client.post("/api/review", data={"text": "   "})
        self.assertEqual(r.status_code, 200)
        self.assertIn("error", r.json())

    def test_need_info_when_missing(self):
        terms = ContractTerms(duration_months=12, monthly_salary=8000, probation_months=2)
        with patch("server.extract", return_value=(terms, "{}")):
            r = client.post("/api/review", data={"text": "合同正文"})
        data = r.json()
        self.assertTrue(data.get("need_info"))
        self.assertEqual(data["missing_fields"], ["work_location"])
        self.assertEqual(data["missing_labels"]["work_location"], "工作地点")

    def test_answers_complete_missing(self):
        terms = ContractTerms(duration_months=12, monthly_salary=8000, probation_months=2)
        with patch("server.extract", return_value=(terms, "{}")):
            r = client.post("/api/review", data={
                "text": "合同正文",
                "answers": json.dumps({"work_location": "杭州市西湖区"}),
            })
        data = r.json()
        self.assertNotIn("need_info", data)
        self.assertEqual(data["missing"], [])
        self.assertIn("rule_hits", data)

    def test_skip_proceeds(self):
        terms = ContractTerms(duration_months=12, monthly_salary=8000, probation_months=2)
        with patch("server.extract", return_value=(terms, "{}")):
            r = client.post("/api/review", data={"text": "合同正文", "skip": "1"})
        data = r.json()
        self.assertNotIn("need_info", data)
        self.assertEqual(data["missing"], ["工作地点"])

    def test_bad_answers_json(self):
        terms = ContractTerms(duration_months=12, monthly_salary=8000)
        with patch("server.extract", return_value=(terms, "{}")):
            r = client.post("/api/review", data={"text": "合同正文", "answers": "not-json"})
        self.assertIn("error", r.json())

    def test_review_hit_has_law_refs(self):
        terms = ContractTerms(duration_months=12, monthly_salary=8000, work_location="杭州")
        fake = {
            "has_issue": True,
            "article": "第二十五条",
            "severity": "高",
            "reason": "测试理由",
            "suggestion": "测试建议",
            "_citation_valid": True,
        }
        with patch("server.extract", return_value=(terms, "{}")), \
             patch("server.split_clauses", return_value=[{"title": "第六条", "body": "第六条 测试"}]), \
             patch("server.review_clause", return_value=fake):
            r = client.post("/api/review", data={"text": "合同正文"})
        data = r.json()
        self.assertEqual(len(data["review_hits"]), 1)
        hit = data["review_hits"][0]
        self.assertEqual(hit["law_text"][:8], "除本法第二十二条")
        self.assertEqual([x["article"] for x in hit["law_refs"]], ["第二十二条", "第二十三条"])


if __name__ == "__main__":
    unittest.main()
