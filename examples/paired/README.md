# 两套固定来源的跨仓样例

两对文件分别来自 [LLM Judge Eval 的报告](https://github.com/fangyunok/llm-judge-eval/tree/042e10972bfe503dab249b8c83b2104431f1d5aa/reports)和 [Agent Benchmark 的报告](https://github.com/fangyunok/agent-benchmark/tree/b0f6ae73273041a142126ae2df1b140b5ba5f83c/reports)。只在文件名前加了仓库名。平台的[自动测试](../../tests/test_integrations.py)会一次导入这四份文件与[三份电商结果](../shop)，关闭再读取数据库，核对已知的改善、退步和持续失败。

在平台仓库根目录单独执行下面两次比较。第一条预期退出码 1，第二条预期退出码 0。

```bash
python -m eval_platform compare examples/paired/llm-judge-eval-baseline.json examples/paired/llm-judge-eval-candidate.json
python -m eval_platform compare examples/paired/agent-benchmark-baseline.json examples/paired/agent-benchmark-candidate.json
```

- 裁判每题四票都符合合成参考才算通过。`rule-02` 换位后跟着位置改选，触发 1 条新增失败。
- Agent 每个任务的三种固定环境都通过才算通过。`A03` 在两版里都没通过，不能算新增失败。每条任务的 `latency_ms` 取三种环境的最大模拟延迟，`cost_usd` 取三次模拟账单之和。平台只在两边字段齐全的记录上汇总。

演示文件使用合成场景与规则策略。真实实验应固定题集、评分器和模型配置，换用新的版本名，保留自己的原始记录。CI 只依赖这里的快照，其他仓库升级后应明确更新版本、样例与预期值。
