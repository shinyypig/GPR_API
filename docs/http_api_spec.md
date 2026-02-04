# HTTP API 规范（草案）

目标：为上位机提供稳定的 HTTP 接口，包含：

- 数据流：回波数据（echo）与辅助信息（telemetry，例如 GPS/车轮圈数）
- 控制流：FPGA 开/关（当前只保留开关两条命令）

约定：`/api/v1` 为版本前缀；所有时间戳使用 Unix epoch seconds（float 或 int）。

## 1. 数据模型（最小集）

### 1.1 EchoCapture（回波）

- `capture_id`：PC 侧递增编号（建议从 1 开始）
- `ts`：PC 收到“该次回波开始 marker”时刻，或提交该次回波时刻（需在实现阶段统一口径）
- `samples`：采样点序列（时间顺序的一维数组）
- `sample_format`：`"int16"`（对外统一用 int16 表达 12-bit signed）

补充：一次回波由多个 UDP 包拼接（当前约 20 包/次），每个 32-bit word 中包含两个 12-bit 采样点，按时间顺序连续（见 `docs/fpga_udp_protocol.md`）。

### 1.2 TelemetryPacket（辅助信息）

对外可提供 **raw** 形式（与 FPGA UDP 协议一致，见 `docs/fpga_udp_protocol.md`），也可在实现阶段增加语义化字段：

- `ts`：PC 收到该包的时刻
- `words`：该 UDP payload 按 big-endian 解析的 32-bit word 数组（包含 `0xFFFFFF00` 作为 `words[0]`）

建议：未来在 `words` 之外增加 `parsed` 字段（GPS/车轮等结构化 JSON），并保证向后兼容。

## 2. API 列表

### 2.1 健康检查

`GET /api/v1/health`

响应：

```json
{ "ok": true, "ts": 1730000000 }
```

### 2.2 获取最新回波（元信息）

`GET /api/v1/gpr/echo/latest/meta`

响应：

```json
{
  "capture_id": 123,
  "ts": 1730000000.123,
  "samples": 10280,
  "sample_format": "int16"
}
```

### 2.3 获取最新回波（数据）

`GET /api/v1/gpr/echo/latest`

查询参数：

- `format`：`json`（默认）或 `bin`
- `max_samples`：可选，限制返回的最大采样点数（用于 UI 预览/调试）

JSON 响应：

```json
{
  "capture_id": 123,
  "ts": 1730000000.123,
  "sample_format": "int16",
  "samples": [12, 13, 14]
}
```

二进制响应（`format=bin`）：

- `Content-Type: application/octet-stream`
- body：小端 `int16` 流（`N * 2` bytes）
- headers（建议）：
  - `X-GPR-Capture-Id: 123`
  - `X-GPR-Samples: N`
  - `X-GPR-Timestamp: 1730000000.123`
  - `X-GPR-Sample-Format: int16-le`

### 2.4 获取最新辅助信息（raw）

`GET /api/v1/telemetry/latest`

响应（raw）：

```json
{
  "ts": 1730000000.456,
  "words": [4294967040, 1, 2, 3]
}
```

说明：`words[0]` 应为 `0xFFFFFF00`（十进制 `4294967040`）。

### 2.5 FPGA 开/关

`POST /api/v1/fpga/power`

请求：

```json
{ "state": "on" }
```

响应：

```json
{ "ok": true }
```

语义映射（当前联调约定）：

- `on`  -> `FF FF FF 01`
- `off` -> `FF FF FF 00`

## 3. 回波与辅助信息的同步关系（约定）

已知现象：FPGA 在发送完一段回波数据后，会紧接着发送辅助信息包（`0xFFFFFF00`）。

建议实现阶段提供以下能力（保持向后兼容）：

- 在 `GET /gpr/echo/latest` 的 JSON 响应中可选增加 `telemetry` 字段，返回与该次 capture 紧随其后的辅助包（raw 或 parsed）。
- 或提供 `GET /api/v1/gpr/echo/latest/with-telemetry` 一次性返回二者（更明确）。
