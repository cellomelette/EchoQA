# 从缺陷到可复现的用例

## 先运行本地样例

```shell
python -m echoqa check --plans examples/plans.json --out artifacts/local
python -m echoqa demo --plans examples/plans.json --out artifacts/mutations
```

检查第二个计划 `volume_99 → up_retry → down_retry`。从 99 上调，音量上限会把一次和两次执行的结果都限制在 100。只测试上调会漏掉重复写入。随后下调并丢失首次回执，正确值为 90，重复执行会降到 80。这个例子说明，经过故障路径与观察到故障是两回事。

## 测试依据

[规格与合成缺陷](../echoqa/knowledge/spec.json) 描述模拟家庭的初始状态、六项需求和四类缺陷。数值用例取下界前后、上界前后、两个端点和中点。每条用例使用独立会话，各步比较状态码、尝试次数和完整状态。切换房间后检查其他设备，能发现成功响应掩盖的误操作。

[编译器](../echoqa/cases.py) 根据动作元数据计算预期值，无需调用设备解析器。测试遍历 35 × 35 个有序动作对，并额外检查带请求编号的场景。此处的 1,225 对属于开发自检，不计入默认演示用例数。长链场景按最后一个动作归类，缺陷标签仅作追溯，实际检出结果由执行差异决定。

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
