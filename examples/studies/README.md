# 五组可复查的对照实验

[离线实验看板](https://github.com/fangyunok/eval-platform/raw/refs/heads/main/reports/explorer.html)下载后可直接用浏览器打开。在本地工作台运行 `python -m eval_platform --studies --db studies.sqlite3`，用同一批记录复核。两个界面的数据相同，独立看板还支持最低通过率和 P95 延迟，工作台则支持持久化、新版本导入与原始结果导出。

| 目录 | 每行的单位和通过条件 | 原先 → 现在 | 修正 | 回退 |
| --- | --- | ---: | ---: | ---: |
| [agent-dialogue](agent-dialogue) | 某个目标在一种提问方式和竞争条件下，提交结果满足全部条件或正确拒绝 | 89 → 105 / 108 | 16 | 0 |
| [agent-benchmark](agent-benchmark) | 一个售后任务的三次故障测试均通过 | 4 → 11 / 12 | 7 | 0 |
| [mtbench](mtbench) | 一个模型对在一道题一轮中的判决符合人工多数意见 | 562 → 573 / 745 | 38 | 27 |
| [retrieval-top1](retrieval-top1) | 一次查询的目标排在首位 | 7 → 16 / 60 | 13 | 4 |
| [retrieval-top5](retrieval-top5) | 同一批查询的目标进入前五 | 19 → 26 / 60 | 7 | 0 |

不同实验的分母和通过规则不同。前两组为脚本和规则策略，耗时和费用来自模拟器。裁判比较取自历史判分，每轮有两个显示顺序。后两组共享相同问题，检索只观察到前五名。不能将五组的分子分母加总为一个分数。

## 来源与处理

- [Agent Benchmark](https://github.com/fangyunok/agent-benchmark/tree/59aac755e54206fdfdca9f9cceef1c386fe4cd0f/reports) 的两对报告原样复制。会议室策略改变下单时机，售后策略改变写入重试行为。售后每个任务的费用取三次之和，延迟取其中最大值。
- [LLM Judge Eval](https://github.com/fangyunok/llm-judge-eval/tree/67dee5722da4ad054dbb38015a1d9591ac42d25b/mtbench) 根据 [LMSYS / Zheng 等的公开 MT-Bench 数据](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments)筛选、还原答案顺序并计算与人工多数的匹配情况。这里转发两份判分结果，沿用 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。详见[数据说明与筛选统计](https://github.com/fangyunok/llm-judge-eval/blob/67dee5722da4ad054dbb38015a1d9591ac42d25b/mtbench/data/README.md)。
- [Retrieval Eval Lab](https://github.com/fangyunok/retrieval-eval-lab/blob/d7339ee117dbd900ecf0831dd19dff0c3f4f05f6/reports/report.json) 的中英文名次快照按两个截断值导出。保留查询、语言和原始排名，空名次算未命中。[原数据许可](RETRIEVAL-LICENSE)

## 固定版本复算

检出上述三个提交，将仓库与本仓库放在同一父目录。从本仓库根目录运行下列命令，脚本不联网。更新快照时应同步核对标签定义、输入来源、测试期望与说明。

```bash
python tools/sync_studies.py --agent ../agent-benchmark --judge ../llm-judge-eval --lab ../retrieval-eval-lab
python standalone/build.py --examples examples/studies --out reports/explorer.html
python -m unittest discover -s tests -v
git diff --exit-code -- examples/studies reports/explorer.html
```

[评分条件检查](../../tests/test_studies.py)使用独立的集合差定义来验证新增失败。对 1 到 3 条布尔结果枚举基线和候选的所有取值、候选行排列和从 0 到样本数的失败预算，共核对 1,640 个组合。这是有限输入上的检查。
