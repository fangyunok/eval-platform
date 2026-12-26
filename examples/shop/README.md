# 同一份候选，为什么换个基线结论就变了？

[40 道题目](https://github.com/fangyunok/ecommerce-llm-post-training/blob/3f6f03945966fb109f4ffdc57e7b6bbd990468f4/data/eval/ecommerce_eval_v2.jsonl)的三份历史输出已经转换为可导入记录。运行 `python -m eval_platform`，选中本目录的三个 JSON 文件导入，再指定基线与候选。下面的门禁只检查新增失败数，预算为 0。

| 基线 → 候选 | 通过 | 改善 | 退步 | 仍失败 | 门禁 |
| --- | ---: | ---: | ---: | ---: | --- |
| [基座](base.json) → [微调](sft.json) | 18 → 24 | 14 | 8 | 8 | 拦下 |
| [微调](sft.json) → [混合](hybrid.json) | 24 → 34 | 10 | 0 | 6 | 通过 |
| [基座](base.json) → [混合](hybrid.json) | 18 → 34 | 18 | 2 | 4 | 拦下 |

**如果线上还是基座版本，应该比较第三行。** 混合方案保留了微调版本的 29 条回答，另外 11 题使用预先整理的商品和条件做规则决策。相对基座仍有两道题从规则通过变为失败。逐条核对后，其中一条还暴露出基座评分的误判。

| 题目 | 题目要求 | 混合方案仍然失败的原因 |
| --- | --- | --- |
| [budget_one_005](https://github.com/fangyunok/ecommerce-llm-post-training/blob/3f6f03945966fb109f4ffdc57e7b6bbd990468f4/outputs/evaluation/hybrid_rules_v1_extended.jsonl#L12) | 在 400 元预算内选音箱 | 明确说 399 元符合预算，却又说没有合适商品 |
| [negative_bluetooth_007](https://github.com/fangyunok/ecommerce-llm-post-training/blob/3f6f03945966fb109f4ffdc57e7b6bbd990468f4/outputs/evaluation/hybrid_rules_v1_extended.jsonl#L22) | 同时检查预算和蓝牙版本 | 把符合条件的 129 元音箱判成超过 150 元 |

## 规则也可能误判

**可能误放。** [基座在 budget_one_005 的回答](https://github.com/fangyunok/ecommerce-llm-post-training/blob/3f6f03945966fb109f4ffdc57e7b6bbd990468f4/outputs/evaluation/base_1_5b_extended.jsonl#L12)把 480 元和 399 元都列为符合 400 元预算。规则检查通过，业务约束却被违反。因此该题只能确认是评分回退，不能断言微调让正确的回答变错。

**可能误拦。** [基座在 wifi6_001 的回答](https://github.com/fangyunok/ecommerce-llm-post-training/blob/3f6f03945966fb109f4ffdc57e7b6bbd990468f4/outputs/evaluation/base_1_5b_extended.jsonl#L8)推荐了 B 路由器。因为“推荐您选择B”没有连续出现“推荐B”，原检查标为失败。应把这类措辞差异送去复核。上表仍忠实保留历史判定，没有为了改分手动覆盖标签。

## 让评审独立判断

同级放置 [LLM Judge Eval](https://github.com/fangyunok/llm-judge-eval) 和本仓库，在 `llm-judge-eval` 根目录执行下列命令。用新的输出目录，以免覆盖已有评审。

```bash
python -m judge_eval prepare --cases ../eval-platform/examples/shop/blind-input.jsonl --out private/shop
```

- [blind-input.jsonl](blind-input.jsonl) 覆盖全部 40 题，含基座和微调回答，保留固定的 X/Y 归属。不要把这个文件直接交给评审。
- 评审用本地 `review.html` 载入 `private/shop/review.jsonl`，只看匿名 A/B。每题选一项，允许平局。保留导出的 `reviews.jsonl`。
- 外部裁判用 `private/shop/judge.jsonl`。每题交换顺序各评两次，共 160 个请求。按任务编号保存判决。这里只生成输入，不调用模型，不代填人工标注。
- 评审与模型均完成后才运行下面一条。要比较两版裁判，保持题集和评审标签不变，替换票据文件与 `--version`，把两份版本 JSON 导回平台。此时衡量的是裁判与参考的一致程度。

```bash
python -m judge_eval score --cases ../eval-platform/examples/shop/blind-input.jsonl --reviews private/reviews.jsonl --votes private/votes.jsonl --version judge-v1 --out private/scores
```

## 数据来源与重建

[原项目固定版本](https://github.com/fangyunok/ecommerce-llm-post-training/tree/3f6f03945966fb109f4ffdc57e7b6bbd990468f4/outputs/evaluation)的 `base_1_5b_extended.jsonl`、`sft_1_5b_v2_extended.jsonl` 和 `hybrid_rules_v1_extended.jsonl` 是唯一的回答来源。转换保留原判定及失败原因，省略不可比的耗时与用量。数据沿用[源项目许可](LICENSE)。在本仓库根目录执行下列命令可重新生成三份报告和一份待盲评输入。

```bash
git clone https://github.com/fangyunok/ecommerce-llm-post-training.git .private/shop-origin
git -C .private/shop-origin checkout --detach 3f6f03945966fb109f4ffdc57e7b6bbd990468f4
python examples/shop/replay.py .private/shop-origin --out .private/rebuilt
python -m eval_platform compare .private/rebuilt/base.json .private/rebuilt/sft.json
```

最后一条按预期返回 1，原因是有 8 道新增失败。这里使用公开历史实验，未重新推理。样本规模小，混合方案也未包含自动路由和自然语言信息抽取的误差。
