# HTTP API 规范（v1，批量拉取/清空缓存）

本规范定义 PC 对上位机提供的 HTTP 接口。PC 侧将数据写入 FIFO 缓存；上位机通过 drain 接口批量拉取并清空缓存。

## 0. 通用约定

- Base path：`/api/v1`
- 编码：JSON 使用 UTF-8
- 时间戳：Unix epoch seconds（`float`）
- 顺序：FIFO（先入先出）
- 响应：除二进制接口外，响应 `Content-Type: application/json`

## 1. 数据模型

### 1.1 Frame

一条 `Frame` 表示一次完整采样（Echo + AUX）：

```json
{
    "capture_id": 123,
    "ts": 1730000000.123,
    "echo": {
        "sample_format": "int16",
        "count": 10318,
        "samples": [12, 13, 14]
    },
    "aux": {
        "gps": {
            "lat_e7": 0,
            "lon_e7": 0,
            "alt_mm": 0,
            "fix_type": 0,
            "sat_cnt": 0
        },
        "wheel": { "ticks_total": 0, "ticks_delta": 0 }
    }
}
```

字段定义：

- `capture_id`：uint32，PC 侧递增编号（从 1 开始）
- `ts`：float，PC 收到该条 AUX 包的时间（frame 组包完成时间）
- `echo.sample_format`：固定 `"int16"`
- `echo.count`：uint32，采样点数量（本协议固定为 `10318`，见 `docs/fpga_udp_protocol.md`）
- `echo.samples`：int 数组，时间顺序采样点（值域 `[-2048, 2047]`）
- `aux.gps`：
    - `lat_e7`：int32，纬度 \* 1e7（degrees）
    - `lon_e7`：int32，经度 \* 1e7（degrees）
    - `alt_mm`：int32，海拔（mm）
    - `fix_type`：uint32，定位类型（由固件定义）
    - `sat_cnt`：uint32，卫星数
- `aux.wheel`：
    - `ticks_total`：uint32，累计 tick 总数（取值范围 `0..4294967295`）
    - `ticks_delta`：int32，相对上一条 frame 的 tick 增量

## 2. API

### 2.1 健康检查

`GET /api/v1/health`

响应（200）：

```json
{ "ok": true, "ts": 1730000000 }
```

### 2.2 缓存状态

`GET /api/v1/buffer/status`

响应（200）：

```json
{
    "buffer": {
        "queued": 1200,
        "oldest_capture_id": 100,
        "newest_capture_id": 1299,
        "dropped_total": 0
    }
}
```

字段说明：

- `queued`：uint32，当前待拉取 frame 数
- `oldest_capture_id`：uint32|null，缓存中最旧 frame 的 `capture_id`（空缓存时为 null）
- `newest_capture_id`：uint32|null，缓存中最新 frame 的 `capture_id`（空缓存时为 null）
- `dropped_total`：uint64，累计丢弃 frame 数（缓存满时丢弃最旧数据）

### 2.3 批量拉取并清空缓存（drain）

`POST /api/v1/frames/drain`

请求（JSON body）：

```json
{
    "format": "bin",
    "max_items": 5000,
    "timeout_ms": 0
}
```

字段说明：

- `format`：`"json"` 或 `"bin"`
- `max_items`：uint32，本次最多返回多少条 frame
- `timeout_ms`：uint32，当缓存为空时最多等待多久（毫秒；`0` 表示不等待）

语义：

- 返回并移除缓存中最早的一批 frame（FIFO），返回条数 `<= max_items`
- 上位机通过循环调用 `POST /api/v1/frames/drain` 直到 `GET /api/v1/buffer/status` 的 `queued == 0`，完成一次“取走全部缓存数据”
- 当缓存为空时：
  - `timeout_ms == 0`：立即返回空结果
  - `timeout_ms > 0`：等待至缓存非空或超时，随后返回（可能为空）

#### 2.3.1 JSON 响应（format=json）

响应（200，`Content-Type: application/json`）：

```json
{
    "items": [
        {
            "capture_id": 1,
            "ts": 1730000000.1,
            "echo": {
                "sample_format": "int16",
                "count": 10318,
                "samples": [0]
            },
            "aux": {
                "gps": {
                    "lat_e7": 0,
                    "lon_e7": 0,
                    "alt_mm": 0,
                    "fix_type": 0,
                    "sat_cnt": 0
                },
                "wheel": { "ticks_total": 0, "ticks_delta": 0 }
            }
        }
    ]
}
```

空缓存响应：

```json
{ "items": [] }
```

#### 2.3.2 二进制响应（format=bin）

响应（200，`Content-Type: application/octet-stream`）：

- body：由多条 record 顺序拼接组成（小端编码）

每条 record 格式（小端）：

```
u32  record_bytes                # 本条 record 的总字节数（从本字段开始计）
u32  capture_id
f64  ts                          # Unix epoch seconds
u32  echo_count
i32  lat_e7
i32  lon_e7
i32  alt_mm
u32  fix_type
u32  sat_cnt
u32  ticks_total
i32  ticks_delta
u32  reserved[4]                 # 预留，填 0
i16  echo_samples[echo_count]    # 小端 int16
```

解析规则：

- 整数类型均为 little-endian；`f64` 为 IEEE754 little-endian
- 按 `record_bytes` 逐条跳转解析

空缓存响应：body 为空（0 bytes）。

### 2.4 FPGA 开/关

`POST /api/v1/fpga/power`

请求：

```json
{ "state": "on" }
```

响应：

```json
{ "ok": true }
```

语义映射：

- `on` -> `FF FF FF 01`
- `off` -> `FF FF FF 00`
