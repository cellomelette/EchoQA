# 从缺陷到可复现的用例

## 先运行本地样例

```shell
python -m echoqa check --plans examples/plans.json --out artifacts/local
python -m echoqa demo --plans examples/plans.json --out artifacts/mutations
```

检查第二个计划 `volume_99 → up_retry → down_retry`。从 99 上调，音量上限会把一次和两次执行的结果都限制在 100。只测试上调会漏掉重复写入。随后下调并丢失首次回执，正确值为 90，重复执行会降到 80。这个例子说明，经过故障路径与观察到故障是两回事。

## 测试依据

[规格与合成缺陷](../echoqa/knowledge/spec.json) 描述模拟家庭的初始状态、八项需求和十二类缺陷。数值用例取下界前后、上界前后、两个端点和中点。每条用例使用独立会话，各步比较状态码、尝试次数和完整状态。切换房间后检查其他设备，能发现成功响应掩盖的误操作。

[编译器](../echoqa/cases.py) 根据动作元数据计算预期值，无需调用设备解析器。原始 45 条用例与 35 个动作保留为历史对照。扩展集包含 8 条针对已知故障编写的回归用例和 8 条设备切换、耳机降噪及弱网用例。评估自动搜索时应单独列出人工回归结果，避免把已知复现序列计作自动发现。

生成器单元测试遍历当前 43 × 43 个有序动作对，包括重复动作。这里的 1,849 对属于开发自检。模型计划按最后一个动作归类，缺陷标签仅作追溯，实际检出结果由执行差异决定。

## 在本地查找相关需求

```shell
python -c "from echoqa.cases import retrieve_knowledge; [print(hit['score'], hit['id'], hit['name']) for hit in retrieve_knowledge('离线重连') ]"
```

检索器把连续中文拆成相邻字对，对英文标识和数字按完整词匹配，统一全半角及大小写。每个不同词在编号、标题、正文命中时分别加 8、3、1 分，按总分降序、编号升序取前四条，忽略零分条目。可以直接查 `mute_stuck` 或 `ANC`。单个汉字不会形成字对，同义词也不会自动扩展。

调用 `generate_llm_cases(focus="耳机降噪")` 时，程序用检索结果和初始状态替换完整规格，仍发送动作目录和部分基线，保留跨设备编排能力。原始查询保留在本机。每条用例的 `retrieved_ids` 记录命中编号；命中不能证明模型实际覆盖了目标，仍须逐步核对。非空关键词无匹配时停止请求。省略关键词则使用全部模拟规格。

## 接入模型

设置可信服务的三个环境变量后运行 `python -m echoqa demo --llm --out artifacts/online`。此命令会将模拟需求、模拟缺陷、动作目录和部分基线序列发送给所选服务，可能产生费用。密钥仅通过环境变量提供，避免写入仓库或命令历史。

| 环境变量 | 含义 |
| --- | --- |
| ECHOQA_BASE_URL | Chat Completions 兼容服务前缀，通常以 /v1 结束。只允许 HTTPS 或本机 HTTP |
| ECHOQA_MODEL | 该服务支持的模型标识 |
| ECHOQA_API_KEY | 该服务的凭证 |

模型只负责编排动作。程序拒绝未知动作、批内重复、与基线相同的请求序列、额外字段及越限计划。每批允许 1–12 条，每条 2–6 步。请求超时设置为 30 秒，响应最多 256 KiB。任何一条格式不合规都会中止整批。校验通过只说明计划可执行，建议人工检查是否增加了有意义的观察点。测试套件模拟了接口响应，实际兼容性取决于服务。

## 固化有价值的模型结果

从在线产物提取动作序列，保留原文件以便追溯。重新编译时将标记为本地计划，ID 与相同动作序列对应。

```shell
python -c "import json,pathlib; p=pathlib.Path('artifacts/online'); cases=json.loads((p/'cases.json').read_text('utf-8')); (p/'plans.json').write_text(json.dumps(dict(plans=[c['plan'] for c in cases if c['source']=='llm'])),encoding='utf-8')"
python -m echoqa check --plans artifacts/online/plans.json --out artifacts/replay
```

提交前先删减无关动作并复查是否仍能检出同一故障。若需要新指令，先补充规格和动作元数据，再单独修改模拟器并添加测试。避免直接复制设备实际输出作为断言。
