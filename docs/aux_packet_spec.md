# 辅助信息包（`0xFFFFFF00`）格式建议（草案）

背景：FPGA 在每次回波数据发送完毕后，会紧接着发送一包或多包辅助信息（例如 GPS、车轮旋转圈数/里程计）。目前只确认：

- 辅助包 `word0 = 0xFFFFFF00`
- 其发送频率与回波同步（回波后紧跟辅助包）

为便于上位机与中间件稳定对接，建议尽快把辅助包定义为“可扩展、可版本化”的结构。

## 1. 总体约束（建议）

- 传输：UDP，payload 按 big-endian 解析为 32-bit word
- 固定头 + 变长 payload（同一类型允许扩展字段）
- 必须可把辅助信息与“某次回波 capture”关联（用序号或时间戳）

## 2. 推荐包头（word 级）

| word index | 名称 | 说明 |
|---|---|---|
| 0 | `AUX_MARKER` | 固定 `0xFFFFFF00` |
| 1 | `AUX_TYPE` | 辅助数据类型（见 3） |
| 2 | `CAPTURE_ID` | 与回波对应的采样序号（建议与 marker 开始的那次 capture 对齐） |
| 3 | `AUX_VERSION` | 版本号（建议从 `1` 开始） |
| 4.. | `PAYLOAD` | 按 `AUX_TYPE` 解释 |

说明：

- `CAPTURE_ID` 强烈建议由 FPGA 生成并随回波递增，这样 PC 侧即使丢包也能对齐。
- 若 FPGA 暂时不方便生成 `CAPTURE_ID`，可先用 `TIMESTAMP` 代替（例如 `word2..3` 组成 64-bit 微秒时间戳）。

## 3. AUX_TYPE 建议枚举

- `1`：GPS（结构化字段或 NMEA 片段）
- `2`：车轮计数（ticks / revolutions / distance）
- `3`：IMU（加速度/角速度/姿态）
- `4`：系统状态（温度/电压/错误码）

## 4. payload 示例（建议）

### 4.1 车轮计数（AUX_TYPE=2, AUX_VERSION=1）

| word index | 字段 | 说明 |
|---|---|---|
| 4 | `TICKS_TOTAL` | 累计 tick 总数（uint32） |
| 5 | `TICKS_DELTA` | 相对上一 capture 的增量（int32） |
| 6 | `PULSES_PER_REV` | 一圈多少 tick（uint32，可选） |

### 4.2 GPS（AUX_TYPE=1）

两种可选路线（建议选其一，避免混用）：

1) **结构化二进制字段**（推荐）
   - `LAT_E7` / `LON_E7`：纬经度 * 1e7（int32）
   - `ALT_MM`：海拔毫米（int32）
   - `SPEED_MMPS`：速度 mm/s（uint32）
   - `HEADING_E5`：航向 * 1e5（uint32）
   - `FIX_TYPE` / `SAT_CNT` / `HDOP_E2` 等

2) **NMEA 原始片段**
   - payload 直接按 byte 流存放 ASCII，按 `0x00` 结尾或长度字段裁切
   - 上位机/中间件再做 NMEA 解析

## 5. 待 FPGA 端确认

- 辅助包 UDP payload 长度是否固定（是否仍为 1032B）
- 是否存在多个辅助包连续发送（例如 GPS 分包）
- 是否有 CRC/校验需求
- `CAPTURE_ID`/时间戳在 FPGA 侧是否可提供

