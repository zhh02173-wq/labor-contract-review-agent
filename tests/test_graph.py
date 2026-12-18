"""LangGraph 编排测试：挂起、断点续跑。模型调用全部 mock。"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import graph
from langgraph.types import Command
from schema import ContractTerms


class TestGraphResume(unittest.TestCase):
    def test_interrupt_and_resume_from_new_graph(self):
        # probation_months 有值、期限缺失 → 规则返回 unknown → 触发人工确认
        terms = ContractTerms(probation_months=3)

        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "checkpoint.db"
            config = {"configurable": {"thread_id": "t-1"}}

            g1 = g2 = None
            try:
                with patch.object(graph, "DB", db), \
                     patch.object(graph, "extract", return_value=(terms, "{}")), \
                     patch.object(graph, "split_clauses", return_value=[]):
                    g1 = graph.build_graph()
                    state = g1.invoke({"text": "合同正文"}, config)
                    self.assertIn("__interrupt__", state)

                    # 新建一个图实例，用同一个 SQLite 文件和 thread_id 续跑
                    g2 = graph.build_graph()
                    state2 = g2.invoke(Command(resume="确认"), config)

                    self.assertIn("report", state2)
                    self.assertIn("本报告由系统自动生成", state2["report"])
            finally:
                # Windows 上连接不关，临时目录删不掉
                for g in (g1, g2):
                    if g is not None:
                        g.checkpointer.conn.close()


if __name__ == "__main__":
    unittest.main()
