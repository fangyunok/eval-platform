# 离线实验看板

下载 [explorer.html](../reports/explorer.html)，用浏览器打开。全部对照数据、样式和脚本都在同一个文件里，不运行服务，不写入评测数据库。点击来源链接才会离开本地页面。

## 复核一个例子

选择「MT-Bench · 裁判一致性」。正序裁判与参考偏好一致的有 562 条，换位分歧判平后为 573 条。多出的 11 条来自 38 条改善与 27 条回退。点击「查看回退」，展开单条记录检查换位前后的判定。点「⇄」交换两个版本，改善数与回退数也会交换。

默认门禁允许 0 条回退，候选通过率下限为 0%。阈值取等时通过。更改阈值会重新检查整个数据集，筛选只影响逐例列表。导出的 JSON 包含当前版本顺序、全部配对记录、分组汇总、来源及门禁结果。刷新页面会恢复默认设置。

## 重建

在仓库根目录运行，Python 3.11+，只用标准库。

```sh
python standalone/build.py --examples examples/studies --out reports/explorer.html
python -m unittest discover -s standalone -v
```

构建器逐组读取 `baseline.json` 和 `candidate.json`，校验版本不同、用例 ID 唯一且集合一致、分组不变。通过率按该实验中的配对记录计算。差值以百分点（pp）表示，在舍入显示前计算。两侧用量字段都完整时才展示总成本和最近秩 P95 延迟。

| 数据集 | 通过条件与范围 |
| --- | --- |
| agent-dialogue | 按会议室预订试验评分，模拟策略、延迟和成本。多场景共享任务 |
| agent-benchmark | 同一售后任务的三种环境都通过。延迟按每个任务最慢一次汇总，成本累计三次 |
| mtbench | 与筛选后的人工偏好一致。仅复核公开历史记录 |
| retrieval-top1 / retrieval-top5 | 同一批历史查询，分别检查首位、前五位是否命中 |

人工偏好来自 [LMSYS · MT-Bench Human Judgments](https://huggingface.co/datasets/lmsys/mt_bench_human_judgments)（[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)），经筛选、配对与标签转换。检索数据来自 [Retrieval Eval Lab](https://github.com/fangyunok/retrieval-eval-lab)，保留[原许可](../examples/studies/RETRIEVAL-LICENSE)。各组的任务定义和分母不同，请分别解读。

## 可选浏览器测试

```sh
npm install --no-save --ignore-scripts playwright@1.56.1
npx playwright install chromium
node standalone/browser.cjs reports/explorer.html
```

测试在 1280 px 和 390 px 宽度下断网打开报告，检查版本互换、搜索、翻页、分组、门禁和导出，并检测是否发出外部请求。
