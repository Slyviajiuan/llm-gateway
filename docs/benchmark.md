# 压测报告

测试时间：2026-12-19　机器：Windows / Python 3.13

## 环境

- 模式：Mock 上游（延迟 200ms），内存缓存 + 内存限流
- 并发：Locust 50 users，hatch rate 10/s，持续 30s
- 负载混合：缓存命中 6 : 唯一请求 3 : 健康检查 1
- 命令：`locust -f tests/load/locustfile.py --host http://localhost:8000 --headless -u 50 -r 10 -t 30s --csv=docs/benchmark_result`

## 结果

| 指标 | 数值 |
|---|---|
| 总请求数 | 5915 |
| 聚合 QPS | 203.44 |
| 失败率 | 0.00% |
| 聚合 P50 / P95 / P99 | 170ms / 410ms / 480ms |
| 缓存命中请求 P95 | 230ms（122 QPS） |
| 穿透请求 P95 | 440ms（60 QPS） |
| 健康检查 P95 | 110ms |

## 关键观察

1. **缓存收益可量化**：命中请求的 P95 延迟 230ms，比穿透请求的 440ms 低约 48%，QPS 承载能力从 60 提升到 122（约 2 倍）。
2. **穿透请求延迟贴近 mock 上游延迟**（200ms + 序列化开销），说明网关自身开销很小。
3. **限流有效性另测**：以 6000 RPM + burst 20 压测 100 并发时，出现 76.83% 的 429（约 16673 次拒绝），证明令牌桶在高压下正确保护了上游；提高阈值后失败率归零。
4. **熔断日志**：`gw_circuit_state` 指标可读出每个模型的闭合/半开/断开状态。

## Prometheus 指标验证

```
gw_cache_total{level="exact",result="hit"}    # 精确缓存命中
gw_cache_total{level="semantic",result="miss"} # 语义缓存未命中
gw_requests_total{endpoint="/v1/chat/completions",status="200"}
gw_ttft_seconds                                # 首 token 延迟
gw_cost_usd_total                              # 累计成本
```

## 截图

- Grafana 面板：`docs/screenshots/grafana.png`（可选）
- CSV 原始数据在 `docs/benchmark_result_*.csv`

## 备注

以上为本地 Mock 上游数字，用于验证网关自身性能与缓存收益。真实上游的延迟由模型决定，网关侧开销（P95 - 上游延迟）才是可迁移的结论。
