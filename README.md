# GPR_API

该项目用于**探地雷达（GPR）**与 FPGA 通信获取回波数据，并将数据打包后通过 HTTP API 提供给上位机调用。

当前阶段仓库以**协议/接口文档**为主，配套一个联调脚本：

- `udp_recv.py`：从 FPGA 接收 UDP 回波帧并在浏览器里画图（Dash），用于联调与抓包验证。

后续会按这些文档实现“协议层/数据整理层/HTTP 层”的代码，但目前先把**对外接口**与**对 FPGA 协议**固定下来，避免反复改上位机。

## 文档入口

- `docs/fpga_udp_protocol.md`：FPGA ↔ PC 的 UDP 协议（回波 + 辅助信息）
- `docs/http_api_spec.md`：对上位机提供的 HTTP API 规范（草案/约定）
- `docs/aux_packet_spec.md`：辅助信息包（`0xFFFFFF00`）建议格式（草案）

## 待办事项

见 `TODO.md`。
