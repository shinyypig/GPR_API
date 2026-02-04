# TODO

## 0. 项目基础

- [ ] 明确部署方式（裸机 / Docker / systemd）
- [ ] 加入 CI（文档校验 + lint + 单元测试）

## 1. FPGA 协议与数据打包

- [ ] 明确 FPGA 命令集（`FFFF_FF00/01` 的确切语义、是否需要“开始采集/停止采集”命令）
- [ ] 明确回波数据结构：帧头/序号/时间戳/通道数/采样率等元数据（当前仅按 32-bit word 的两个 12-bit 有符号采样解码）
- [ ] 定义对外二进制打包格式（建议：小端 int16 + header；或 Protobuf/FlatBuffers）
- [ ] 增加丢包检测与重组策略（基于序号/长度等）
- [ ] 定义辅助信息包 `0xFFFFFF00` 格式（GPS/车轮圈数等）并与回波 capture 对齐（序号或时间戳）

## 2. API 完善

- [ ] 鉴权（Token/签名/白名单等）
- [ ] 支持“订阅/流式”回波（WebSocket/SSE）而非轮询
- [ ] 支持按时间/序号获取历史 capture（内存环形缓存或落盘）
- [ ] 增加配置接口（动态设置 FPGA IP/端口、marker、expected_frame_bytes 等）

## 3. GPS 等传感器

- [ ] 明确 GPS 数据来源（串口/NMEA、UDP、专用模块）
- [ ] 完成 GPS 数据采集与解析
- [ ] `GET /gps/latest` 返回标准字段（lat/lon/alt/speed/heading/utc/fix/hdop 等）
- [ ] 统一时间基准（FPGA 时间戳 vs GPS UTC vs 本机时间）

## 4. 稳定性与性能

- [ ] 接收线程与 API 的生命周期管理（优雅停止、重启）
- [ ] 大数据量 JSON 的性能与内存优化（默认走二进制）
- [ ] 压测与最大吞吐评估（RCVBUF、线程模型、GIL 影响）
