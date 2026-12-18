# 劳动合同审查 Agent

[![CI](https://github.com/zhh02173-wq/labor-contract-review-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/zhh02173-wq/labor-contract-review-agent/actions/workflows/ci.yml)

上传一份劳动合同文本，输出风险清单：原文片段 / 违反条款 / 风险等级 / 修改建议。

> 技术演示项目，不构成法律意见。

## 它做什么

- 读入合同（当前支持纯文本 .txt）
- 模型抽取 16 个字段（期限、试用期、工资、竞业限制等）
- 纯 Python 规则引擎判定 10 类违规（可测试、可复现）
- 模型对条款做定性审查，检索《劳动合同法》作为依据
- 两路结果合并：冲突项转人工确认
- LangGraph 编排，支持中断与断点续跑

## 界面

![首页](docs/screenshots/home.png)

![补充信息](docs/screenshots/need-info.png)

![审查报告](docs/screenshots/report-refs.png)

## 架构

```
law/*.txt ── ingest ──▶ data/laws.jsonl ── build_index ──▶ data/chroma
                                                              │
合同 .txt ── extract ──▶ ContractTerms ── rules ──▶ Violation ─┤
                │                                              ├─ merge ─▶ 报告
                └── reviewer（逐条审查）──▶ review_hits ────────┘
```

## 快速开始

前置：Python 3.14+、[uv](https://docs.astral.sh/uv/)、[Ollama](https://ollama.com/)

```bash
# 1. 拉模型
ollama pull qwen2.5:7b
ollama pull qwen3-embedding:0.6b

# 2. 装依赖
uv sync

# 3. 准备语料和索引
uv run python src/ingest.py
uv run python src/build_index.py

# 4. 运行（会停在人工确认点）
uv run python src/graph.py law/测试合同-02.txt demo-1 run

# 5. 确认后继续
uv run python src/graph.py law/测试合同-02.txt demo-1 resume
```

## 网页界面

```bash
uv run python src/server.py
```

浏览器打开 <http://127.0.0.1:8000>。粘贴合同文本或上传 .txt 文件，点击「开始审查」。

页面不引用任何外部 CDN、字体、图片，断网也能用。

## Docker

先在本机装好 Ollama 并拉模型，再：

```bash
docker build -t labor-contract .
docker run --rm -p 8000:8000 labor-contract
```

打开 <http://127.0.0.1:8000>。容器通过 `host.docker.internal` 访问宿主机 Ollama，模型不在镜像里。

> GitHub Actions 已验证：镜像构建、容器启动、首页和接口冒烟测试通过。本机没有安装 Docker，所以本地没有跑过。

## 测试

```bash
uv run python -m unittest discover -s tests -v
```

75 个单元测试，覆盖规则引擎边界值、必填检查、引用校验、条款切分、网页接口（mock 模型）、LangGraph 挂起与续跑。

## 评测

```bash
uv run python src/eval.py
```

当前数字（20 份自编标注合同）：

| 指标 | 值 |
|---|---|
| 抽取字段准确率 | 298/302 = 0.99 |
| 法条引用 Hit@1 | 0.84 |
| 法条引用 Hit@3 | 0.84 |
| 规则风险 P / R | 1.00 / 1.00 |
| 定性风险 P / R | 0.43 / 0.60 |

样本小、合同是自编的，不能代表真实合同上的水平。

## 配置

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| OLLAMA_BASE | http://localhost:11434 | Ollama 服务地址 |
| LLM_MODEL | qwen2.5:7b | 抽取 / 审查模型 |
| EMBED_MODEL | qwen3-embedding:0.6b | 向量模型 |
| TOP_K | 5 | 每条条款检索几条候选法条 |
| HOST | 127.0.0.1 | 网页服务监听地址（Docker 内设为 0.0.0.0） |
| PORT | 8000 | 网页服务端口 |

## 目录

```
law/      法规原文、测试合同
src/      代码
data/     生成的数据（laws.jsonl、chroma、labeled）
docs/     计划、决策日志、评测记录
tests/    单元测试
```

## 已知限制

- 只支持《劳动合同法》一部法律
- 只支持 .txt，docx / PDF 未接入
- 范本中的 XX、____ 等占位符会被当成正常文本（例如工作地点抽成「XX街道XX号」）
- 定性风险引用条号准确率低（P=0.43）
- 检索对措辞敏感
- 不处理扫描版 PDF

## 免责声明

本系统输出由模型和规则自动生成，仅供参考，不构成法律意见。涉及法律判断请核对国家法律法规数据库并以专业法律意见为准。
