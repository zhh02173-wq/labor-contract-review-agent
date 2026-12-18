"""项目里流转的两个核心数据结构。

"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

# 判定只有三种。缺字段不能记成「合规」，那是最典型的漏报。
Status = Literal["hit", "pass", "unknown"]

# 风险等级只有三档
Level = Literal["高", "中", "低"]

# 合同类型。决定走哪套规则，也决定「无固定期限」怎么算期限。
ContractType = Literal["固定期限", "无固定期限", "劳务派遣", "非全日制", "实习"]


@dataclass
class ContractTerms:
    """从合同里读出来的客观字段。模型负责填，读不到就填 None，不许猜。"""

    contract_type: ContractType | None = None
    duration_months: int | None = None      # 合同期限（月）。无固定期限时留 None
    probation_months: int | None = None     # 试用期（月）
    probation_count: int | None = None      # 合同里约定了几次试用期
    monthly_salary: float | None = None     # 约定月工资
    probation_salary: float | None = None   # 试用期月工资
    work_location: str | None = None        # 工作地点
    non_compete_months: int | None = None   # 竞业限制期限（月）
    non_compete_fee: float | None = None    # 竞业限制月补偿
    daily_hours: float | None = None        # 每日工作小时（非全日制用）
    weekly_hours: float | None = None       # 每周工作小时
    pay_cycle_days: int | None = None       # 工资结算周期（天）
    is_temp_position: bool | None = None    # 派遣岗位是否属于临时性岗位
    penalty_amount: float | None = None     # 违约金金额（元）
    penalty_reason: str | None = None       # 违约金对应情形：服务期 / 竞业限制 / 其他
    training_cost: float | None = None      # 专项培训费用（元）


@dataclass
class Violation:
    """一条风险项。报告的每一行就是这么一个对象。

    evidence 是先留空的：规则函数只拿到结构化字段，没有合同原文。
    原文片段由抽取阶段带出来，报告阶段填进来。
    """

    rule_id: str                            # 稳定标识，评测按它算 P/R，改名就断
    status: Status
    article: str | None = None              # 「第十九条」
    evidence: str | None = None             # 合同原文片段，报告阶段补
    severity: Level | None = None
    suggestion: str | None = None
    expected: str | None = None             # 法律要求什么
    actual: str | None = None               # 合同实际写了什么
