"""试用期上限规则的边界测试。

重点测三类值：
    刚好卡在边界（3 / 12 / 36 个月）
    边界前一格（2 / 11 / 35）
    字段缺失

跑：python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

# 让测试能 import 到 src 下的模块
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from schema import ContractTerms
from rules import (
    check_dispatch_term,
    check_illegal_penalty,
    check_non_compete_fee,
    check_non_compete_term,
    check_part_time_hours,
    check_pay_cycle,
    check_probation_limit,
    check_probation_once,
    check_probation_salary,
    check_service_penalty,
    probation_limit,
    run_rules,
)


def terms(months=None, probation=None, ctype="固定期限"):
    return ContractTerms(contract_type=ctype, duration_months=months, probation_months=probation)


class TestProbationLimit(unittest.TestCase):
    def test_below_3_months(self):
        self.assertEqual(probation_limit(terms(2)), 0)

    def test_exactly_3(self):
        self.assertEqual(probation_limit(terms(3)), 1)

    def test_below_12(self):
        self.assertEqual(probation_limit(terms(11)), 1)

    def test_exactly_12(self):
        self.assertEqual(probation_limit(terms(12)), 2)

    def test_below_36(self):
        self.assertEqual(probation_limit(terms(35)), 2)

    def test_exactly_36(self):
        self.assertEqual(probation_limit(terms(36)), 6)

    def test_open_ended(self):
        self.assertEqual(probation_limit(terms(None, ctype="无固定期限")), 6)

    def test_missing_duration(self):
        self.assertIsNone(probation_limit(terms(None)))


class TestProbationCheck(unittest.TestCase):
    def test_hit_when_over(self):
        v = check_probation_limit(terms(12, 3))
        self.assertEqual(v.status, "hit")
        self.assertEqual(v.article, "第十九条")

    def test_pass_when_equal(self):
        v = check_probation_limit(terms(12, 2))
        self.assertEqual(v.status, "pass")

    def test_under_3_months_no_probation(self):
        # 期限不满 3 个月，约定试用期就违规，且是高危
        v = check_probation_limit(terms(2, 1))
        self.assertEqual(v.status, "hit")
        self.assertEqual(v.severity, "高")

    def test_unknown_when_duration_missing(self):
        v = check_probation_limit(terms(None, 1))
        self.assertEqual(v.status, "unknown")

    def test_unknown_when_probation_missing(self):
        v = check_probation_limit(terms(12, None))
        self.assertEqual(v.status, "unknown")


class TestProbationOnce(unittest.TestCase):
    def test_once_is_ok(self):
        t = ContractTerms(probation_count=1)
        self.assertEqual(check_probation_once(t).status, "pass")

    def test_twice_is_hit(self):
        t = ContractTerms(probation_count=2)
        v = check_probation_once(t)
        self.assertEqual(v.status, "hit")
        self.assertEqual(v.article, "第十九条")

    def test_missing_count(self):
        # 没读到约定次数就不判这条，返回 None 而不是 unknown
        t = ContractTerms(probation_count=None)
        self.assertIsNone(check_probation_once(t))


class TestProbationSalary(unittest.TestCase):
    def test_just_below_floor(self):
        # 8000 的 80% 是 6400，6000 低于它
        t = ContractTerms(monthly_salary=8000, probation_salary=6000)
        v = check_probation_salary(t)
        self.assertEqual(v.status, "hit")
        self.assertEqual(v.article, "第二十条")

    def test_exactly_at_floor(self):
        # 刚好 6400，法律说「不得低于」，等于允许
        t = ContractTerms(monthly_salary=8000, probation_salary=6400)
        self.assertEqual(check_probation_salary(t).status, "pass")

    def test_above_floor(self):
        t = ContractTerms(monthly_salary=8000, probation_salary=7000)
        self.assertEqual(check_probation_salary(t).status, "pass")

    def test_missing_salary(self):
        t = ContractTerms(monthly_salary=None, probation_salary=5000)
        self.assertEqual(check_probation_salary(t).status, "unknown")

    def test_odd_amount_no_float_error(self):
        # 6666 * 0.8 = 5332.8，用 Decimal 比，不会被浮点误差带偏
        t = ContractTerms(monthly_salary=6666, probation_salary=5332.79)
        self.assertEqual(check_probation_salary(t).status, "hit")
        t2 = ContractTerms(monthly_salary=6666, probation_salary=5332.80)
        self.assertEqual(check_probation_salary(t2).status, "pass")


class TestNonCompeteTerm(unittest.TestCase):
    def test_24_months_ok(self):
        t = ContractTerms(non_compete_months=24)
        self.assertEqual(check_non_compete_term(t).status, "pass")

    def test_25_months_hit(self):
        t = ContractTerms(non_compete_months=25)
        v = check_non_compete_term(t)
        self.assertEqual(v.status, "hit")
        self.assertEqual(v.article, "第二十四条")

    def test_not_agreed_is_pass(self):
        # 没约定竞业限制是合规的，不是判不了
        t = ContractTerms(non_compete_months=None)
        self.assertEqual(check_non_compete_term(t).status, "pass")


class TestDispatchTerm(unittest.TestCase):
    def test_not_applicable(self):
        # 普通劳动合同，第 58 条不适用，返回 None 而不是 pass
        t = ContractTerms(contract_type="固定期限", duration_months=12)
        self.assertIsNone(check_dispatch_term(t))

    def test_24_months_ok(self):
        t = ContractTerms(contract_type="劳务派遣", duration_months=24)
        self.assertEqual(check_dispatch_term(t).status, "pass")

    def test_23_months_hit(self):
        t = ContractTerms(contract_type="劳务派遣", duration_months=23)
        self.assertEqual(check_dispatch_term(t).status, "hit")

    def test_missing_term(self):
        t = ContractTerms(contract_type="劳务派遣", duration_months=None)
        self.assertEqual(check_dispatch_term(t).status, "unknown")


class TestPartTimeHours(unittest.TestCase):
    def test_not_applicable(self):
        t = ContractTerms(contract_type="固定期限")
        self.assertIsNone(check_part_time_hours(t))

    def test_exactly_4_and_24(self):
        t = ContractTerms(contract_type="非全日制", daily_hours=4, weekly_hours=24)
        self.assertEqual(check_part_time_hours(t).status, "pass")

    def test_daily_over(self):
        t = ContractTerms(contract_type="非全日制", daily_hours=4.5)
        self.assertEqual(check_part_time_hours(t).status, "hit")

    def test_weekly_over(self):
        t = ContractTerms(contract_type="非全日制", weekly_hours=25)
        self.assertEqual(check_part_time_hours(t).status, "hit")

    def test_missing_hours(self):
        t = ContractTerms(contract_type="非全日制")
        self.assertEqual(check_part_time_hours(t).status, "unknown")


class TestPayCycle(unittest.TestCase):
    def test_not_applicable(self):
        t = ContractTerms(contract_type="固定期限")
        self.assertIsNone(check_pay_cycle(t))

    def test_15_days_ok(self):
        t = ContractTerms(contract_type="非全日制", pay_cycle_days=15)
        self.assertEqual(check_pay_cycle(t).status, "pass")

    def test_16_days_hit(self):
        t = ContractTerms(contract_type="非全日制", pay_cycle_days=16)
        self.assertEqual(check_pay_cycle(t).status, "hit")

    def test_missing_cycle(self):
        t = ContractTerms(contract_type="非全日制")
        self.assertEqual(check_pay_cycle(t).status, "unknown")


class TestRunRules(unittest.TestCase):
    def test_filters_pass_and_not_applicable(self):
        # 12 个月 + 2 个月试用期，合规；普通合同不触发派遣规则
        t = ContractTerms(contract_type="固定期限", duration_months=12, probation_months=2)
        self.assertEqual(run_rules(t), [])

    def test_keeps_hit(self):
        t = ContractTerms(contract_type="固定期限", duration_months=12, probation_months=3)
        out = run_rules(t)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].rule_id, "probation_over_limit")


class TestNonCompeteFee(unittest.TestCase):
    def test_not_agreed(self):
        # 没约定竞业，这条不适用
        t = ContractTerms(non_compete_months=None)
        self.assertIsNone(check_non_compete_fee(t))

    def test_agreed_but_no_fee(self):
        t = ContractTerms(non_compete_months=24, non_compete_fee=None)
        v = check_non_compete_fee(t)
        self.assertEqual(v.status, "hit")
        self.assertEqual(v.article, "第二十三条")

    def test_zero_fee_is_hit(self):
        # 写「补偿 0 元」等于没给
        t = ContractTerms(non_compete_months=24, non_compete_fee=0)
        self.assertEqual(check_non_compete_fee(t).status, "hit")

    def test_fee_agreed(self):
        t = ContractTerms(non_compete_months=24, non_compete_fee=2000)
        self.assertEqual(check_non_compete_fee(t).status, "pass")


class TestIllegalPenalty(unittest.TestCase):
    def test_no_penalty(self):
        t = ContractTerms(penalty_amount=None, penalty_reason=None)
        self.assertIsNone(check_illegal_penalty(t))

    def test_penalty_for_other_reason(self):
        t = ContractTerms(penalty_amount=20000, penalty_reason="其他")
        v = check_illegal_penalty(t)
        self.assertEqual(v.status, "hit")
        self.assertEqual(v.article, "第二十五条")

    def test_penalty_for_training_is_ok(self):
        # 服务期违约金是法定允许的情形
        t = ContractTerms(penalty_amount=20000, penalty_reason="服务期")
        self.assertEqual(check_illegal_penalty(t).status, "pass")

    def test_amount_without_reason(self):
        t = ContractTerms(penalty_amount=20000, penalty_reason=None)
        self.assertEqual(check_illegal_penalty(t).status, "unknown")


class TestServicePenalty(unittest.TestCase):
    def test_not_service_penalty(self):
        # 不是服务期违约金，这条规则不适用
        t = ContractTerms(penalty_reason="竞业限制", penalty_amount=5000, training_cost=5000)
        self.assertIsNone(check_service_penalty(t))

    def test_no_penalty(self):
        t = ContractTerms(penalty_reason=None, penalty_amount=None, training_cost=5000)
        self.assertIsNone(check_service_penalty(t))

    def test_equal_is_ok(self):
        # 违约金 = 培训费，处于上限，允许
        t = ContractTerms(penalty_reason="服务期", penalty_amount=5000, training_cost=5000)
        self.assertEqual(check_service_penalty(t).status, "pass")

    def test_over_training_cost_is_hit(self):
        t = ContractTerms(penalty_reason="服务期", penalty_amount=10000, training_cost=5000)
        v = check_service_penalty(t)
        self.assertEqual(v.status, "hit")
        self.assertEqual(v.article, "第二十二条")

    def test_missing_training_cost(self):
        t = ContractTerms(penalty_reason="服务期", penalty_amount=10000, training_cost=None)
        self.assertEqual(check_service_penalty(t).status, "unknown")


if __name__ == "__main__":
    unittest.main()
