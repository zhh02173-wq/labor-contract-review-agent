"""必填字段检查。

这一层不是规则，不判谁对谁错，只判断「信息够不够用」。

为什么不塞进 rules.py：规则是「拿法条比合同」，产出的是违规项。
这里是「字段齐不齐」，产出的是待补充清单。混在一起以后，
规则列表里会躺一堆不是规则的检查项，评测时也算不清账。
"""

from schema import ContractTerms

# 缺了这些就不该出结论的字段
REQUIRED = {
    "duration_months": "合同期限",
    "work_location": "工作地点",
    "monthly_salary": "月工资",
}


def missing_fields(terms: ContractTerms) -> list[str]:
    """返回缺失的必填字段英文名。网页需要用它做输入框的 key。"""
    return [field for field in REQUIRED if getattr(terms, field) is None]


def find_missing(terms: ContractTerms) -> list[str]:
    """返回缺失的必填字段中文名。空列表表示信息齐了。"""
    return [REQUIRED[field] for field in missing_fields(terms)]
