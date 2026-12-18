"""必填字段检查的测试。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from checks import find_missing
from schema import ContractTerms


class TestFindMissing(unittest.TestCase):
    def test_all_present(self):
        t = ContractTerms(duration_months=12, work_location="杭州", monthly_salary=8000)
        self.assertEqual(find_missing(t), [])

    def test_missing_location(self):
        t = ContractTerms(duration_months=12, work_location=None, monthly_salary=8000)
        self.assertEqual(find_missing(t), ["工作地点"])

    def test_missing_several(self):
        t = ContractTerms(duration_months=None, work_location=None, monthly_salary=None)
        self.assertEqual(find_missing(t), ["合同期限", "工作地点", "月工资"])


if __name__ == "__main__":
    unittest.main()
