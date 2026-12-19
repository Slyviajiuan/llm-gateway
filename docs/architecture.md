# 架构与设计决策（ADR）

## 请求链路

```
Client
  → TracingMiddleware (request_id / 延迟 / 在途数)
  → AuthMiddleware (API Key → tenant)
  → RateLimitMiddleware (令牌桶 / 租户配额)
  → /v1/chat/completions
      → 配额检查
      → 精确缓存 (Redis/memory, TTL)
      → 语义缓存 (相似度 ≥ 0.95)
      → Router (能力/上下文/熔断过滤 → cost/latency/balanced)
      → CircuitBreaker.allow
      → Adapter (openai/anthropic/vllm/mock)
      → Retry (指数退避 + 抖动)
      → 计费 Meter + Metrics
      → 回填缓存
      → Response (非流式) / SSE (流式)
```

## 关键设计决策

### ADR-001：为什么用 OpenAI 兼容协议
统一上游协议，业务方零迁移成本；切换模型不改调用方代码。

### ADR-002：为什么两级缓存
- 精确缓存：完全相同的请求，零成本命中。
- 语义缓存：相似请求命中，但设 0.95 高阈值防误命中（"怎么退款" vs "怎么不退款"）。
- 缓存键含 tenant/user 隔离，防串号。

### ADR-003：为什么熔断要有半开态
上游恢复后，若直接全量放行可能再次打垮；半开态用少量探针流量验证，成功则闭合，失败则继续断开。

### ADR-004：为什么限流放在鉴权之后
必须先识别租户，才能按租户维度限流。

### ADR-005：为什么重试要加抖动
多个客户端同时重试会形成重试风暴，抖动打散请求时间。

### ADR-006：为什么流式要检测客户端断连
客户端断开后若继续调用上游，仍会产生 token 费用；检测后立即停止，省钱。

### ADR-007：为什么 mock 模式用字符 n-gram 向量
语义缓存需要 embedding，但不希望压测依赖外部 embedding 服务；用确定性哈希向量即可验证缓存逻辑，真实环境可替换为模型 embedding。
