# 同机回放性能基线

在源码根目录用 Python 3.10+ 运行，无需模型、网络或第三方包。先在改动前运行第一条计时命令，再用同一台机器和解释器测改动后的代码。保留两份文件。

```sh
mkdir -p runs
python3 -B -m benchmarks.performance.run > runs/before.json
# 应用改动后
python3 -B -m benchmarks.performance.run --baseline runs/before.json --max-slowdown-pct 25 > runs/after.json
```

每组预热 3 次，独立执行 21 次，用 `perf_counter_ns` 量取单次 SDK 调用的墙钟时间，取中位数 P50。计时包含输入校验和评分，排除文件读取、输入构造、结果核对和 JSON 输出。每次执行后核对 Swarm 各组通过数和长交接判定。

[一次本地实测](measured.json) 使用 Darwin 25.1.0 arm64、CPython 3.13.1。下表记录整组回放耗时，不能用于推断生产吞吐量或模型延迟。

| 工作负载 | 单次调用 | P50 |
| --- | --- | ---: |
| [Swarm 录制样本](../../integrations/swarm/README.md) | `experiment` 比较 8 个配置，每个配置 8 条用例 | 5.862 ms |
| 合成长交接 | `evaluate` 核对 1,000 个请求和逆序返回的 1,000 个回执，按调用编号关联并检查工单编号 | 7.900 ms |

标准输出为 JSON，比较明细发往标准错误。任一负载 P50 增幅**超过**指定百分比（默认 25%）即退出 1，恰好达到阈值仍通过。成功退出 0。参数、基线或预期结果无效时退出 2。可用 `python3 -B -m unittest tests.test_performance` 验证边界。

比较前会核对操作系统版本、架构、Python、采样次数和输入摘要。环境字段相同仍可能来自不同机器。请用本机新采的基线，避免并行构建或节能模式干扰。若接近阈值，空闲时重测两版。
