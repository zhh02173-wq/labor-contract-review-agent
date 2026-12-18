"""从合同文本里抽字段。

分工：模型只负责「读」，读不准的地方要能查出来。
所以读不到就填 null，绝对不许猜 —— 猜出来的值和真值长得一样，
出错了你根本发现不了。

跑：python src/extract.py law/测试合同-01.txt
"""

import dataclasses
import json
import os
from pathlib import Path

import requests

from schema import ContractTerms

# 都可配置：换机器、换模型、接兼容 OpenAI 的网关时不用改代码
OLLAMA_BASE = os.getenv("OLLAMA_BASE", "http://localhost:11434")
OLLAMA = f"{OLLAMA_BASE}/api/chat"
MODEL = os.getenv("LLM_MODEL", "qwen2.5:7b")

PROMPT = """你是劳动合同信息抽取器。阅读下面的合同全文，抽取指定字段。

字段定义：
- contract_type：从合同明示的类型里选：固定期限 / 无固定期限 / 劳务派遣 / 非全日制 / 实习。合同没写明类型时填 null，不要推断
- duration_months：合同期限，单位「月」，整数。用起止日期算，例：2026-03-01 到 2027-02-28 是 12 个月
- probation_months：试用期长度，单位「月」，整数。没有试用期填 0
- probation_count：合同里约定了几次试用期，整数。合同约定了试用期就填 1，没约定填 0；明确写了多次才填大于 1
- monthly_salary：转正后月工资，或合同里统称的月工资金额，数字，单位「元」。合同写「月工资 5000 元，试用期工资 5000 元」时，两个都填 5000，不要因为没写「转正后」就填 null
- probation_salary：试用期月工资金额，数字，单位「元」
- work_location：合同约定的工作地点，原文照抄
- non_compete_months：竞业限制期限，单位「月」，整数。原文写「离职后三年」就填 36
- non_compete_fee：竞业限制期间每月经济补偿金额，数字，单位「元」。明确写「无需支付」时填 null
- daily_hours：每日工作小时数，数字。合同写了每日工时才有值
- weekly_hours：每周工作小时数，数字。合同写了每周工时才有值
- pay_cycle_days：工资结算支付周期，单位「天」，整数。这是「多久结一次」，不是「每月几号发」。写「每月 15 日发放上月工资」不算结算周期，填 null
- penalty_amount：约定由劳动者承担的违约金金额，数字，单位「元」
- penalty_reason：违约金对应的情形，只能填「服务期」「竞业限制」「其他」三者之一。只有在合同约定了由劳动者承担的违约金时才填；没有违约金条款一律填 null，竞业限制条款本身不是违约金
- training_cost：用人单位提供的专项培训费用金额，数字，单位「元」。合同写了才有值

规则：
1. 合同里没有提到的字段，填 null。不要根据常识补。
2. 「没有试用期」的合同，probation_months 和 probation_count 都填 0；但 probation_salary 合同里没写就填 null。
3. 只输出一个 JSON 对象，不要任何解释文字。
4. JSON 的键必须是上面列出的全部英文名。

合同全文：
"""


def extract(text: str) -> tuple[ContractTerms, str]:
    """返回 (结构化字段, 模型原始输出)。原始输出要留着，方便对照。"""
    resp = requests.post(
        OLLAMA,
        json={
            "model": MODEL,
            "messages": [{"role": "user", "content": PROMPT + text}],
            "format": "json",
            "stream": False,
            "options": {"temperature": 0},   # 固定输出，减少跑一次一个样
        },
        timeout=600,
    )
    resp.raise_for_status()
    raw = resp.json()["message"]["content"]
    data = json.loads(raw)

    # 只保留 ContractTerms 认得的字段，模型多给的键直接丢掉
    valid = {f.name for f in dataclasses.fields(ContractTerms)}
    clean = {k: v for k, v in data.items() if k in valid}
    return ContractTerms(**clean), raw


def main() -> None:
    path = Path("law/测试合同-01.txt")
    text = path.read_text(encoding="utf-8")

    terms, raw = extract(text)
    print("=== 模型原始输出 ===")
    print(raw)
    print("\n=== 解析成 ContractTerms ===")
    for f in dataclasses.fields(terms):
        print(f"  {f.name}: {getattr(terms, f.name)}")


if __name__ == "__main__":
    main()
