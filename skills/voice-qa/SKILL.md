---
name: voice-qa
description: 为 EchoQA 模拟语音设备编排可回放的多步测试，验证故障检出与恢复。
---

在 EchoQA 仓库根目录工作。只使用模拟数据。用户没有明确要求在线生成时，使用本地计划。

1. 阅读 echoqa/knowledge/spec.json 和 examples/plans.json。将下面的关键词替换成目标风险，查找相关记录并查看允许的动作。若无结果，尝试需求编号或至少两个连续汉字。

   ```shell
   python -c "from echoqa.cases import retrieve_knowledge; print(retrieve_knowledge('离线重连'))"
   python -c "from echoqa.cases import ACTIONS; [print(k,a.text,a.network,a.rule) for k,a in ACTIONS.items()]"
   ```

2. 从需求选一个可观察的风险，如丢失回执后的重复写入。考虑饱和、幂等和初始状态可能掩盖错误。先写下要对比的两种结果。
3. 在独立的 JSON 文件写入 {"plans":[["living_on","up_retry","bed_on"]]} 结构的候选计划，按风险替换动作。每批 1–12 条，每条 2–6 步。只填动作名，不写断言或 Python 代码。
4. 用 python -m echoqa check --plans 文件路径 验证基线。再用 python -m echoqa demo --plans 文件路径 验证检出。若校验拒绝计划，检查动作名和重复序列，保持断言不变。
5. 从 artifacts/results.json 的 kills 查找新增 PLAN- 编号。分别报告基线结果、该编号检出的故障和首次失败步骤。若只有原有用例检出，明确记录新增用例未检出。按步骤删减并验证最小复现。
