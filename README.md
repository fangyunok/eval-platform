# Eval Platform · 本地评测工作台

[![Paired evaluation](https://github.com/fangyunok/eval-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/fangyunok/eval-platform/actions/workflows/ci.yml)

**通过率从 45% 升到 60%，为什么还要拦下这个版本？** 在 40 道电商导购题上，微调后 14 道从失败变为通过，8 道从通过变为失败。下图这道题里，基座选中 79 元的台灯，微调版本却说 89 元更便宜。按题目对照两个版本，能看出总分掩盖了哪些错误。

[复现图中实验](examples/shop) · [六家 AI 团队如何做评测](docs/field-guide.md) · [跨仓自动测试](tests/test_integrations.py)

![本地工作台展示基线与候选版本的通过率、分组变化和单条失败详情](docs/compare.png)

## 从论文到五组可复查的实验

[下载单文件离线看板](https://github.com/fangyunok/eval-platform/raw/refs/heads/main/reports/explorer.html) · [ICLR 2026 杰出论文精读](docs/iclr-2026.md) · [五组数据与许可](examples/studies) · [看板源码](standalone)

打开 HTML 即可切换数据集、比较两个版本、复核回退、调整门槛并导出报告。也可以用下面的命令将十个版本导入本地工作台。

```shell
python -m eval_platform --studies --db studies.sqlite3
```

- **多轮预订**　同样的需求一次说完和分轮给出，结果为何从 35/36 降到 19/36？在 `agent-dialogue` 按 SHARDED 分组检查提前预订的失败。
- **售后工具**　`agent-benchmark` 要求三种模拟条件都成功。候选修复 7 个任务，仍有一个任务没有处理用户临时改地址。
- **裁判校准**　`mtbench` 对齐 745 组人工多数偏好与历史 GPT-4 判分。总体多判对 11 组，但有 27 组从对变错。
- **检索**　`retrieval-top1` 和 `retrieval-top5` 共享 60 次查询。`rq-042` 从第一降到第二，在两个指标下结论不同。

## 三分钟复现

在仓库根目录运行。只需 Python 3.11+，不安装第三方包，不连接模型服务。

```shell
python -m eval_platform --showcase --db showcase.sqlite3
```

打开 [本地工作台](http://127.0.0.1:8765/)。命令会加载 3 组实验共 7 份报告。新库默认比较电商导购的 `base` 和 `sft`。点「新增失败」后搜索 `budget_lowest_008` 并展开，即可复现上图。通过数据集菜单可切换到裁判和售后实验。再次启动不会重复写入。

### 尝试本地批量打分

按 Ctrl+C 停止服务，单独执行 `python -m eval_platform`。默认数据库首次启动会批量评分 [20 条合成客服回答](examples/baseline.json)和[候选版本](examples/candidate.json)。此例用关键词检查客服回复。

1. 点「新增失败」，展开 `CS-001`。再点「售后退款」分组，可以看到同组另有一条修复，分组通过率刚好没变。
2. 把「新增失败上限」从 0 改为 1，查看门禁如何变化。这个选项只影响当前判定，不会修改原始评分。实际发布前应先固定预算。
3. 点「导出报告」，保存完整对照、逐条结果、两版指纹和门禁。页面筛选只影响浏览。要取回某个输入文件，展开「版本记录与原始数据」。

## 把三个实验放在同一张工作台上

点击「导入 JSON」并多选同一行的文件。也可以分批导入，支持同时导入多个数据集，再用下拉框切换。下载到本地的 GitHub 页面 HTML 无法导入，请使用仓库中的原始 JSON。

| 实验与来源 | 基线 → 候选 | 通过条数 | 新增失败 | 一条用例代表什么 |
| --- | --- | ---: | ---: | --- |
| [LLM Judge Eval](https://github.com/fangyunok/llm-judge-eval) | [基线](examples/paired/llm-judge-eval-baseline.json) → [候选](examples/paired/llm-judge-eval-candidate.json) | 5 → 9 / 12 | 1 | 合成裁判在多次换位中均与参考标签一致 |
| [Agent Benchmark](https://github.com/fangyunok/agent-benchmark) | [基线](examples/paired/agent-benchmark-baseline.json) → [候选](examples/paired/agent-benchmark-candidate.json) | 4 → 11 / 12 | 0 | 本地策略在三种工具执行条件下都完成任务 |
| [电商导购](https://github.com/fangyunok/ecommerce-llm-post-training) | [基座](examples/shop/base.json) → [混合](examples/shop/hybrid.json) | 18 → 34 / 40 | 2 | 已保存的导购输出通过原实验的规则检查 |

[四份固定样例的来源及版本](examples/paired)可用于离线复核。前两个仓库运行后生成的 `reports/baseline.json` 和 `reports/candidate.json` 可直接导入。不同实验的分母、任务和通过条件各有定义，只在同一个数据集内部比较。电商示例来自历史实验，混合方案含预先整理的输入。这里没有重跑在线推理。

## 把门禁接到 CI

```shell
python -m eval_platform compare examples/baseline.json examples/candidate.json --out report.json
```

默认预算为 0，上面这条命令**预期退出 1**，报告照常写入。对需要容忍一条回退的演示，可以显式传入 `--budget 1`。命令只读两个文件，不启动服务，也不写数据库。

| 退出码 | 含义 |
| ---: | --- |
| 0 | 新增失败数 ≤ 预算 |
| 1 | 新增失败数超出预算 |
| 2 | 输入格式有误、样本无法配对或读写失败 |

逐条匹配 `id` 后，比较同一条用例的两次布尔判定。新增失败是通过变失败的条数，修复数不会抵消它。通过率变化按 `100 × (修复数 − 新增失败数) / 配对数` 计算，单位为百分点。这个门禁只检查回退，即使两个版本都没有通过任何用例也可能放行。发布时还需按业务另设最低质量标准。

## 接入自己的数据

每个文件保存一个版本。下例是外部已经打好分的结果。

```json
{
  "schema_version": 1,
  "suite": "退款问答-v1",
  "version": "model-A",
  "cases": [
    {
      "id": "refund-001",
      "group": "退货期限",
      "passed": false,
      "detail": "回答漏掉了商品完好的前提",
      "latency_ms": 52,
      "cost_usd": 0.0002
    }
  ]
}
```

- `suite` 用于区分数据集和评分口径，`version` 用于区分模型、提示词或策略版本。同一组合下重复导入相同记录是安全的。内容冲突时整批回滚，避免改写历史。
- `suite`、`version`、`id`、`group` 均为 1 至 128 个可打印字符，不能有首尾空格。每版 1 至 5,000 条，每批最多 32 份、8 MiB。`passed` 必须是 JSON 布尔值，`detail` 最长 8,192 字符。拒绝重复键、重复 ID 和未声明的字段。
- `latency_ms` 与 `cost_usd` 可任选或省略。延迟取均值，费用求和，两个指标分别只统计两版都提供该字段的配对，界面同时显示覆盖条数。缺失不会按零计算。Agent 演示中的资源数值来自模拟器。
- 如需本地批量评分，在顶层增加 `"grader": "keywords"`，每行用 `answer`、`required` 和可选的 `forbidden` 替代 `passed`、`detail`。答案必须包含所有必需短语，且不含任何禁用短语。按大小写敏感的字面子串匹配，不理解否定、同义改写或数值边界。详见[演示输入](examples/candidate.json)。
- 比较失败会明确提示 ID 增删、分组变化或评分规则变更。平台不会取交集悄悄丢弃样本。外部报告的评分逻辑无法从布尔结果反推，请自行固定原始题目、评分器及版本。

## 本地接口与存储

```shell
python -m eval_platform --db experiments.sqlite3 --port 8765 --empty
```

`--empty` 仅阻止空库自动载入演示，已有记录会保留。数据默认保存在当前目录的 `evaluations.sqlite3`。需要独立实验空间时，使用新的 `--db` 路径。

| 接口 | 行为 |
| --- | --- |
| `POST /api/import` | `application/json`，传单个输入对象或对象数组，按事务写入 |
| `GET /api/runs` | 各版本的评分方式、通过数、总数及规范化结果的 SHA-256 指纹 |
| `GET /api/run?suite=...&version=...` | 导入时的原始 JSON 数据 |
| `GET /api/compare?suite=...&baseline=...&candidate=...&budget=0` | 完整比较报告，`gate.passed` 指示是否放行 |

本工具用于单用户本机实验。仅监听 `127.0.0.1`，无账号权限隔离或数据库加密。请勿公开转发端口。导入前移除密钥、客户身份信息和敏感对话，分享报告前检查逐条详情。

## 验证

```shell
python -m unittest discover -s tests -v
```

[CI](.github/workflows/ci.yml) 覆盖 Python 3.11、3.12 和 3.13。测试包含字段校验、乱序配对、同分回退、缺失成本、批量回滚、数据库重开、HTTP 接口和命令行退出码。浏览器界面使用原生 HTML、CSS、JavaScript，所有资源随仓库提供。
