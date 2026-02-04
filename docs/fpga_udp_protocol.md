# FPGA ↔ PC UDP 通讯协议（当前版本）

本协议包含两部分：

- 控制流：PC -> FPGA（开/关）
- 数据流：FPGA -> PC（回波数据 + 辅助信息；辅助信息与回波同步）

## 1. 网络参数

- 传输：UDP 单播
- PC 接收：`0.0.0.0:1234`
- FPGA 目标：`192.168.1.10:7`
- 字节序：UDP payload 按 **big-endian** 解析为 32-bit word（网络字节序）

## 2. PC -> FPGA（控制包）

控制包为固定 4 字节命令：

| 命令 | Hex（4 bytes） | 功能 |
|---|---|---|
| `POWER_OFF` | `FF FF FF 00` | 关闭（具体含义：ADC/RF/采集使能，按 FPGA 固件实现） |
| `POWER_ON` | `FF FF FF 01` | 打开（同上） |

说明：

- 当前未定义控制应答包（ACK/NAK）。
- 控制包的发送端口为 PC 的接收端口（同一 UDP socket），以便 FPGA 回包/回流使用固定源端口。

## 3. FPGA -> PC（数据包）

FPGA 发给 PC 的 UDP 数据包分两类：

- **回波数据包（Echo）**：以 `0xFFFFFFFF` 作为 capture 起始 marker
- **辅助信息包（Aux）**：以 `0xFFFFFF00` 作为包头（GPS/车轮圈数等）

两类包均使用 32-bit word 序列承载数据。

### 3.1 通用帧格式

- 单包 payload 长度：**1032 bytes**
- 32-bit word 数：`1032 / 4 = 258` 个 word

### 3.2 回波数据包（Echo）

#### 3.2.1 Capture 起始 marker

- 若某个 UDP 包的 `word0 == 0xFFFFFFFF`，该包为**某次 capture 的第 1 包**
- marker word（`word0`）不包含采样数据；从 `word1` 开始才是采样数据
- 协议不定义“结束标记”：一次 capture 由 **20 个 UDP 包**拼接构成；下一个 marker 到来时代表下一次 capture 开始

20 包/次的组成：

- 第 1 包（带 marker）：`word0=0xFFFFFFFF`，数据从 `word1..257`（257 个数据 word）
- 后续 19 包（不带 marker）：数据为 `word0..257`（258 个数据 word）

由此一次 capture 的采样点数为：

- 第 1 包：`257 word * 2 = 514 samples`
- 后续 19 包：`19 * (258 word * 2) = 9804 samples`
- 合计：`10318 samples`

#### 3.2.2 采样编码（时间顺序）

每个“数据 word”包含两个 12-bit 有符号采样点（12-bit 二补码，范围 `[-2048, 2047]`），按时间顺序连续：

- `sample_t0 = word[11:0]`（更早）
- `sample_t1 = word[27:16]`（紧随其后）

位布局：

```
[31:28]  [27:16]    [15:12]  [11:0]
  RES1    sample_t1   RES0    sample_t0
```

- `RES0 = word[15:12]`：保留
- `RES1 = word[31:28]`：保留

### 3.3 辅助信息包（Aux，`0xFFFFFF00`）

辅助信息与回波同步：每次回波（20 包）发送完毕后，紧接着发送**1 包**辅助信息包。该包一次性携带所有辅助字段（不区分 AUX type）。

#### 3.3.1 通用格式

- 单包 payload：1032 bytes（258 个 32-bit word，big-endian）
- `word0` 固定为 `0xFFFFFF00`
- 未使用的字段填 0

#### 3.3.2 字段定义

| word index | 字段 | 类型 | 单位/说明 |
|---:|---|---|---|
| 0 | `AUX_MARKER` | uint32 | 固定 `0xFFFFFF00` |
| 1 | `CAPTURE_SEQ` | uint32 | 与回波对应的采样序号（当前填 0） |
| 2 | `LAT_E7` | int32 | 纬度 * 1e7（degrees） |
| 3 | `LON_E7` | int32 | 经度 * 1e7（degrees） |
| 4 | `ALT_MM` | int32 | 海拔（mm） |
| 5 | `FIX_TYPE` | uint32 | 定位类型（0=无解，1=2D，2=3D…由固件定义） |
| 6 | `SAT_CNT` | uint32 | 卫星数 |
| 7 | `TICKS_TOTAL` | uint32 | 累计 tick 总数 |
| 8 | `TICKS_DELTA` | int32 | 相对上一回波的 tick 增量 |
| 9..257 | `RESERVED` | uint32[] | 预留（填 0） |
