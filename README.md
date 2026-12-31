# EchoQA · 中文语音设备回归测试实验室

**“音量调高”只说了一次，音箱却从 50 跳到 70。两次请求都返回成功，怎么测出问题？**

EchoQA 模拟语音识别后的智能家居控制链路。设备第一次执行成功，但回执丢失，客户端重试。如果设备没有按请求去重，同一条指令就会执行两次。这个场景中，返回码和重试次数都符合预期，只有检查设备状态才能发现异常。

[设备契约](docs/device.md) · [生成策略](docs/generation.md) · [需求与缺陷库](echoqa/knowledge/spec.json) · [离线报告](docs/index.html)

## 60 秒复现

Python 3.10+，仅使用标准库。解压后在仓库根目录运行。Windows 也可双击 `demo.cmd`。

```bash
python -m echoqa demo
python -m echoqa.evaluate
python -m echoqa.replay artifacts/results.json
python -m unittest discover -v
```

打开 `artifacts/index.html`，在「故障注入」阶段搜索 **ONCE-UP_RETRY**。对照预期值、实际值，展开执行轨迹。切换到「修复回归」查看恢复结果。GitHub 浏览文件时请下载 HTML 后本地打开，或将 docs 目录发布到 Pages。

## 实验结果

45 条规则用例，覆盖音量、温度、房间路由、文本理解、网络异常与请求幂等。对同一批输入只改变断言字段，每次单独注入一种故障。表中数字是能检出该故障的用例数。

| 断言策略 | 音量越界 | 重试重复执行 | 房间误控 | 离线写入 | 检出故障 |
|---|---:|---:|---:|---:|---:|
| 返回状态 | 1 | 0 | 3 | 0 | 2/4 |
| 返回状态 + 尝试次数 | 1 | 0 | 3 | 0 | 2/4 |
| 再检查设备完整状态 | 1 | 2 | 3 | 2 | **4/4** |

只有基线通过且注入后失败的用例才计入检出。四类故障同时开启时，45 条中有 8 条失败。关闭注入后全量 45 条通过，从原报告提取的 8 条失败用例复测全部通过。这里的“修复”指恢复正常逻辑。样本是四种人为设计的故障，无法据此推断生产环境缺陷检出率。

## 测试流程

```mermaid
flowchart LR
  K[需求与模拟缺陷库] --> R[边界值与序列生成]
  K --> L[可选 LLM 规划]
  L --> V[动作白名单与去重]
  V --> O[独立计算预期]
  R --> O
  O --> T[逐步执行与断言]
  D[模拟设备与故障开关] --> T
  T --> H[HTML 与 JSON]
  H --> F[冻结失败输入与预期]
  F --> T
```

- **生成** · [cases.py](echoqa/cases.py) 根据需求构造边界和状态转移。模型只选择动作序列，预期由本地规则计算。默认运行不调用模型。
- **执行** · [runner.py](echoqa/runner.py) 为每个场景创建新设备。场景内保留状态，首次断言不符即停止并记录步骤。缺陷标签不参与判定。
- **复测** · [replay.py](echoqa/replay.py) 从历史结果提取失败场景，保留当时的输入与预期。请使用自己生成的报告。
- **持续集成** · [GitHub Actions](.github/workflows/test.yml) 配置了 Python 3.10、3.12、3.13 测试矩阵，并上传报告。无需模型密钥。

## 常用命令

```bash
# 对照正常设备
python -m echoqa check --out artifacts/clean

# 单条故障复现，预期退出码为 1
python -m echoqa check --fault double_apply --case ONCE-UP_RETRY --out artifacts/bug

# 复测刚才的失败场景，预期退出码为 0
python -m echoqa.replay artifacts/bug/results.json

# 加载 3 条手写计划，离线验证与模型输出相同的编译路径
python -m echoqa demo --plans examples/plans.json --out artifacts/plans

# 配置可信服务后才使用，可能产生费用
python -m echoqa demo --llm --out artifacts/online
```

`check` 对任何失败返回 1。`demo` 要求基线与恢复阶段全部通过、组合注入出现失败、每种独立故障均被检出。参数或配置错误返回 2。重复运行会覆盖同一输出目录下的同名文件。

## 范围

独立个人模拟项目，使用合成数据。输入从中文文本开始，不包含麦克风、唤醒率、ASR、真实网络或硬件测量。未接入小米内部系统或企业数据。接入真机时需替换设备适配层，独立读取设备状态，并处理状态上报延迟及测试后复位。
