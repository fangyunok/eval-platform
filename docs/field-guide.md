# 从一次评分回退，读懂六家 AI 团队的评测方法

[打开工作台](../README.md) · [电商逐题复盘](../examples/shop) · [跨仓自动测试](../tests/test_integrations.py)

微调前，基座会把 480 元的音箱推荐给预算只有 400 元的用户。微调后，它知道 399 元没有超预算，却说没有可推荐的商品。**两份回答都有问题，原评分器却只拦住了第二份。** 如果把这条变化直接算成模型能力退步，下一轮优化可能会把第一份错误回答当成学习目标。[查看基座回答](https://github.com/fangyunok/ecommerce-llm-post-training/blob/3f6f03945966fb109f4ffdc57e7b6bbd990468f4/outputs/evaluation/base_1_5b_extended.jsonl#L12) · [查看微调回答](https://github.com/fangyunok/ecommerce-llm-post-training/blob/3f6f03945966fb109f4ffdc57e7b6bbd990468f4/outputs/evaluation/sft_1_5b_v2_extended.jsonl#L12)

这篇笔记从三个问题出发。任务本身能不能完成？打分的人或程序可靠吗？候选版本新增了哪些失败？下文只使用团队公开的工程复盘、评测文章和代码。产品团队披露的实践有明确适用范围，公开基准也只能说明该项实验的设计。公司完整的内部题库、发布阈值和评审细则无法从这些材料推断。

## 1　产品团队如何判断任务完成

**OpenAI · 内部数据智能体。** [团队复盘](https://openai.com/index/inside-our-in-house-data-agent/)介绍了怎样为重要业务问题手写参考 SQL，执行生成的查询，再结合 SQL 和返回数据评分。两条查询可以写法不同、输出同样有效。团队还把这些检查用于开发期回归和上线监测。

**在售后任务中应用。** 只检查回复里有没有“完成”，会让重复写入漏过。看 [A01 基线轨迹](https://github.com/fangyunok/agent-benchmark/blob/main/reports/baseline.traces.jsonl#L27)，地址已经改为 B，第一次写入的回执却丢了。重试时换请求号，让订单记录了两次写入。[候选轨迹](https://github.com/fangyunok/agent-benchmark/blob/main/reports/candidate.traces.jsonl#L27)保留原请求号，写入次数回到 1。判分会检查最终订单、授权、操作次数和答复。这里复用的是验证结果的思路，本例没有接入真实订单或 SQL 服务。

**Anthropic · Claude Code 与多轮任务。** [工程文章](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)讨论了从用户反馈整理任务、隔离每次运行、检查轨迹，并把成熟的能力测试纳入日常回归。对可反复尝试的任务，可以问 k 次中能否成功至少一次。对直接修改订单的任务，更关心 k 次是否次次可靠。

| 12 个合成售后任务 | 三种环境至少通过一种 | 三种环境全部通过 |
| --- | ---: | ---: |
| [旧策略](https://github.com/fangyunok/agent-benchmark/blob/main/reports/baseline.md) | 10/12 | 4/12 |
| [改进策略](https://github.com/fangyunok/agent-benchmark/blob/main/reports/candidate.md) | 11/12 | 11/12 |

两列对应 `pass@3` 与 `pass^3`。这里的三次是正常、写入前超时、写入后回执丢失这三个固定压力条件，用于比较规则策略。它们不能估计真实模型独立重试三次的成功概率。仍失败的 `A03` 涉及用户临时改地址。[正对照策略](https://github.com/fangyunok/agent-benchmark/blob/main/examples/reconcile.py)会重新确认，可通过全部 36 次尝试，证明模拟环境允许完成该任务。

## 2　怎样检验裁判

**Microsoft · Copilot Studio。** [评分器验证方法](https://www.microsoft.com/en-us/copilot/blog/copilot-studio/who-evaluates-the-evaluators-the-data-science-behind-agent-evals/)把评分器自身当作被测对象，在保留合格样本的同时，有控制地引入事实错误或信息缺失。以“确有问题”为正类，分别检查发现问题的比例和放过合格回答的比例，避免只靠总体准确率做判断。

**在裁判校准中应用。** [故障注入脚本](https://github.com/fangyunok/llm-judge-eval/blob/main/judge_eval/fixtures.py)给固定答案加入总选第一项、漏交票据、无效判决等故障。样例用 X、Y、平局三类，报告混淆矩阵和覆盖率。`rule-02` 每次都点第一项，同一顺序下表现极其稳定，交换顺序后却选中了另一份答案。即使 [候选样例](https://github.com/fangyunok/llm-judge-eval/blob/main/reports/candidate.md)的严格通过题数从 5 增到 9，这一题仍会触发门禁。票据为人为设定的测试输入，不能作为真实模型或实际人工一致率的证据。

**Google DeepMind · FACTS Grounding 公开基准。** [基准设计](https://deepmind.google/blog/facts-grounding-a-new-benchmark-for-evaluating-the-factuality-of-large-language-models/)先看回答是否充分完成请求，再看事实有没有文档依据。团队用多套裁判与人工判断核对，并区分公开集和私有保留集。

**在评分说明中应用。** [盲评说明](https://github.com/fangyunok/llm-judge-eval/blob/main/judge_eval/panel.py)让评审先查硬性要求和任务完成度，再核对数字和证据。例如“支持通话降噪”不足以证明“听歌时支持主动降噪”。工具保留单个偏好结果。当前公开样例没有独立的隐藏集，也没有进行多家模型的联合判决。正式验收应另留未用于调参的题，并限制对标签的访问。

## 3　怎样让实验既贴近工作又能复现

**字节跳动 Seed · 实际工作任务。** [Seed2.1 评测介绍](https://seed.bytedance.com/zh/blog/seed2-1-officially-released-advancing-ai-productivity)区分了公开基准、内部任务和开发者众测。代码场景邀请开发者从自己的仓库提交任务，匿名比较模型输出。公开分数和实际使用反馈回答的是不同问题。

**在电商实验中应用。** 用全部 40 组已发表的基座与微调回答准备[独立盲评](../examples/shop)，保留规则已通过的题，评审只能看到题目和匿名 A/B。只抽错题容易漏掉开头那种误放。固定题集也只代表当前实验范围。下一轮可以从获准使用且完成脱敏的业务反馈抽样，分开报告合成题、历史回答、独立人工复核的结果。仓库没有把这些历史题标作线上客户反馈。

**通义千问 · 公开复现实验。** [Qwen3 评测代码](https://github.com/QwenLM/Qwen3/blob/main/eval/README.md)分别提供生成步骤、模型输出与评分结果。保留输出便于在评分器变更后重新核算，也能排查结果变化发生在哪个环节。

**在三个仓库中应用。** 裁判仓保留匿名票据，售后仓保留动作序列与完整轨迹，工作台保存版本、逐题判定和输入指纹。[跨仓测试](../tests/test_integrations.py)会重新导入 7 份固定记录，检查已知回退有没有消失。外部结果里的 `passed` 本身不携带评分逻辑，必须另外保存题集、评分器和生成配置。指纹只能帮助识别输入变化。

### 再用三组对照检验这些做法

**先审题和裁判，再改被测对象。** OpenAI 在 [SWE-bench Verified 审计](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/)中抽查了 138 道模型未稳定通过的题目，发现有的测试过度规定实现，有的要求题面未提到的功能。这批题经过筛选，缺陷比例不能直接外推到整个题库。对应本项目的做法是同时保留规则通过和失败的答案，检查误放与误拦。

1. **换裁判规则，固定原始判决。** [MT-Bench 复评](https://github.com/fangyunok/llm-judge-eval/blob/main/mtbench/README.md)用 745 组历史 GPT-4 双向判分对齐人工多数意见。换位分歧判平后，人工平局组多判对 38 组，人工选出胜者的一组却少判对 27 组。总体差值的配对区间包含零。如果用途是选出更好的回答，优先复核这 27 组和所有换位分歧。
2. **换策略，固定用户目标和环境。** [Qwen Code 的公开版本比较](https://qwenlm.github.io/qwen-code-docs/en/evaluation/)固定模型和采样参数，同时披露任务、重复次数和执行预算。在[会议室实验](iclr-2026.md)中，解析、排序和重试保持不变。单独改变何时下单，再把补充条件的六种顺序跑完，能找出只在特定顺序下有效的修复。
3. **换评价指标，固定结果排名。** 同一批检索快照，进入前五从 19 次增至 26 次，没有从前五跌出的查询。改看首位命中，虽然总数从 7 增至 16，仍有 4 条丢了第一。只向用户展示一个结果时，应当先看这 4 条。把 `rq-042` 输入[看板](https://github.com/fangyunok/eval-platform/raw/refs/heads/main/reports/explorer.html)，切换 Hit@1 与 Hit@5，可复核第 1 名降到第 2 名如何改变判定。

[五组实验的来源、计分口径与复现命令](../examples/studies/README.md)列出了每行的单位。将上线门槛写成自动测试之前，应先确认用户任务、指标和分母一致。

## 4　发布前的决策记录

在平台仓库执行 `python -m eval_platform --showcase --db showcase.sqlite3`，打开 [本地页面](http://127.0.0.1:8765/)，选择「电商导购 v2」。固定新增失败上限为 0，分别切换三组对照。

| 对照 | 规则通过数 | 新增失败 | 该怎么处理 |
| --- | ---: | ---: | --- |
| 基座 → 微调 | 18 → 24 | 8 | 复查全部 8 题。数值筛选占 6 题，先核算金额与阈值 |
| 微调 → 混合 | 24 → 34 | 0 | 通过本项门禁，仍有 6 题持续失败，另测路由与抽取 |
| 基座 → 混合 | 18 → 34 | 2 | 若基座仍在线上，应保留这两条告警并复核 |

这里的 0 是便于演示的保守预算，业务团队应根据风险提前约定标准。混合方案有 11 题用预先整理的输入，不能直接推导端到端线上通过率。自动测试通过表示工具识别出了预期问题。被测候选能否上线还取决于问题严重程度、人工复核和真实环境表现。

### 把失败变成下一轮测试

1. **锁定对照。** 写明当前线上版本、题集和评分说明版本、采样参数、重复次数、成本口径与通过条件。不同题集分开比较。
2. **查一条失败。** 追到原始回答或工具轨迹，分别标示模型、评分器、题目、环境故障。原因待定时保留原始记录。
3. **验证评分器。** 同时准备应该通过的正常对照和只改动一个条件的错误对照。若模型和评分器同时变了，用两套评分器分别复评两份固定输出。
4. **复核并回归。** 风险高或评审意见相反时，交由另一位评审独立判断。记录分歧与裁决依据，调整评分说明后用同一版本复算两边。
5. **补上新题。** 将稳定复现的问题加入回归集。另保留新题验证泛化能力，跟踪线上反馈与离线结论的差距。

以上是本项目建议采用的流程。仓库已提供本地回放、盲评工具和自动测试，尚未接入生产流量，也没有代替评审填入真实意见。
