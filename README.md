# LLM Gateway

一个生产级的大模型网关：统一封装多家 LLM，提供 **OpenAI 兼容接口**，内置多模型路由、熔断降级、两级缓存、限流、计费与全链路可观测。

**默认 Mock 模式**：clone 下来不需要任何 API Key 就能跑，压测不烧钱。

## 快速开始

```bash
cd llm-gateway
python -m venv .venv
# Windows PowerShell:  .\.venv\Scripts\Activate.ps1
# Windows CMD:         .venv\Scripts\activate.bat
# macOS / Linux:       source .venv/bin/activate
pip install -e ".[dev]"

# 启动（默认 mock 上游 + 内存缓存 + 内存限流）
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

> **Windows 提示**：`locust`/`uvicorn` 这类命令装在虚拟环境里。如果提示"不是内部或外部命令"，说明 venv 没激活。不想激活时，所有命令前面加 `.venv\Scripts\python -m` 即可，例如 `.venv\Scripts\python -m locust ...`、`.venv\Scripts\python -m uvicorn ...`——这种方式最省心，推荐。
>
> **Python 版本注意**：本机若同时装了多个 Python（例如 `python` 是 3.13、`py` 是 3.12），创建和激活 venv 必须用同一个解释器，否则会出现 `gevent` 等 C 扩展加载失败（`No module named 'gevent._gevent_c_hub_local'`）。建议全程用 `python -m venv` + `.venv\Scripts\python -m ...`，不要混用 `py`。

验证：

```bash
curl http://localhost:8000/v1/healthz

curl -X POST http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer sk-test-123" \
  -H "Content-Type: application/json" \
  -d '{"messages":[{"role":"user","content":"你好"}],"temperature":0}'
```

响应里 `gateway` 字段会告诉你：用了哪个模型、什么策略、缓存是否命中、成本多少、延迟多少。

## 环境变量

复制 `.env.example` 为 `.env` 后修改。关键项：

| 变量 | 默认 | 说明 |
|---|---|---|
| `GW_MOCK_UPSTREAM` | true | mock 模式，无需真实 Key |
| `GW_MOCK_LATENCY_MS` | 200 | 模拟上游延迟（压测时调大更真实） |
| `GW_CACHE_BACKEND` | memory | memory / redis |
| `GW_RATE_LIMIT_BACKEND` | memory | memory / redis |
| `GW_SEMANTIC_THRESHOLD` | 0.95 | 语义缓存命中阈值 |
| `GW_RATE_LIMIT_RPM` | 120 | 每租户每分钟请求数 |
| `GW_BREAKER_FAILURE_THRESHOLD` | 5 | 熔断失败阈值 |

真实上游模式：设 `GW_MOCK_UPSTREAM=false` 并配置 `GW_OPENAI_API_KEY` / `GW_ANTHROPIC_API_KEY`。

## 测试

```bash
pytest -q
```

## 压测

**Windows 最省事（双击即用，推荐）**：项目根目录有两个批处理，直接双击，不用激活 venv、不用 cd、不用设任何变量：
1. 双击 `start_server.bat` —— 启动服务（保持窗口开着）
2. 双击 `run_loadtest.bat` —— 跑 50 并发 / 30 秒压测，结果写到 `docs\benchmark_result_*.csv`

两个 bat 都用 venv 里 python 的完整路径，所以不受"新窗口没激活 venv"影响。

**手动敲命令方式**（已通过 `.env` 配好变量，无需再设）：

在项目根目录建一个 `.env` 文件，内容如下，就不用在每个终端里设变量了：
```
GW_MOCK_LATENCY_MS=200
GW_RATE_LIMIT_RPM=600000
```
然后终端1 直接 `uvicorn app.main:app --port 8000`，终端2 直接跑下面的 locust 命令。

CMD（提示符是 `C:\...>`，无 `PS` 前缀）终端1：
```cmd
set GW_MOCK_LATENCY_MS=200
set GW_RATE_LIMIT_RPM=600000
uvicorn app.main:app --port 8000
```
CMD 终端2（50 用户，每秒孵化 10 个，跑 30 秒）：
```cmd
locust -f tests\load\locustfile.py --host http://localhost:8000 --headless -u 50 -r 10 -t 30s --csv=docs\benchmark_result
```
> `set` 的等号两边不能有空格。`$env:VAR="值"` 是 PowerShell 语法，在 CMD 里会报"文件名、目录名或卷标语法不正确"。

PowerShell（提示符是 `PS C:\...>`）终端1：
```powershell
$env:GW_MOCK_LATENCY_MS="200"
$env:GW_RATE_LIMIT_RPM="600000"
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000
```
PowerShell 终端2：
```powershell
.\.venv\Scripts\python -m locust -f tests\load\locustfile.py --host http://localhost:8000 --headless -u 50 -r 10 -t 30s --csv=docs\benchmark_result
```

macOS / Linux（已激活 venv 时可直接用 `locust`）：
```bash
GW_MOCK_LATENCY_MS=200 GW_RATE_LIMIT_RPM=600000 uvicorn app.main:app --port 8000
# 另一个终端
locust -f tests/load/locustfile.py --host http://localhost:8000 --headless -u 50 -r 10 -t 30s
```

> 想用 Web 界面配置并发？去掉 `--headless`，浏览器打开 http://localhost:8089 。
>
> 注意：默认 `GW_RATE_LIMIT_RPM=120`（每租户每分钟 120 次）。压测 50 并发时会被限流成大量 429，所以上面临时调高了阈值。想验证限流本身，把阈值调回 120 再压，会看到 429 拒绝。

压测时观察指标：

```bash
curl http://localhost:8000/metrics       # Prometheus 原始指标
curl -H "Authorization: Bearer sk-test-123" http://localhost:8000/v1/stats  # 账单汇总 / 缓存命中
```

把结果填进 `docs/benchmark.md`。

## Docker 一键（含 Redis + Prometheus + Grafana）

```bash
cd deploy
docker compose up --build -d
```

- 网关：http://localhost:8000
- Prometheus：http://localhost:9090
- Grafana：http://localhost:3000 (admin/admin)

## 目录结构

```
app/
  main.py              入口
  config.py            配置（启动校验）
  api/v1/              chat / embeddings / health / stats
  middleware/          auth / rate_limit / tracing / error_handler
  gateway/
    service.py         编排层（核心链路）
    router.py          模型路由
    circuit_breaker.py 三态熔断
    retry.py           指数退避
    stream.py          SSE 流式
    adapter/           openai / anthropic / vllm / mock
  cache/               exact / semantic / key
  billing/             meter / price_table / quota
  observability/       metrics / log / traces
  db/                  持久化（预留 Postgres）
  workers/             后台聚合
configs/               models.yaml / routing.yaml
deploy/                Dockerfile / compose / k8s
tests/                 unit / integration / load
docs/                  architecture.md / benchmark.md
```

## 面试讲解要点

1. **一个请求走完整链路**：`/v1/chat/completions` → 缓存 → 路由 → 熔断 → 适配器 → 计费 → 响应。
2. **每个取舍都有理由**：见 `docs/architecture.md` 的 ADR。
3. **指标来自实测**：`docs/benchmark.md` 用 locust 跑出来的数字。
4. **可观测三件套**：Trace（request_id 贯穿）、Metrics（Prometheus）、Log（结构化 JSON）。
