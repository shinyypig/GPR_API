# GPR_API

该项目用于**探地雷达（GPR）**与 FPGA 通信获取回波数据，并将数据打包后通过 HTTP API 提供给上位机调用。

仓库包含三部分：

- 协议文档：定义 FPGA↔PC 的 UDP 协议与 PC↔上位机的 HTTP API
- 仿真与服务端：`sim_fpga.py`（仿真 FPGA 发包）+ `gpr_api/`（接收/缓存/对外 API）

用途：让上位机在没有 FPGA 的情况下，也可以通过模拟数据进行联调与压力测试。

## 文档入口

- `docs/fpga_udp_protocol.md`：FPGA ↔ PC 的 UDP 协议（回波 + 辅助信息）
- `docs/http_api_spec.md`：对上位机提供的 HTTP API 规范（v1）

## 快速开始（仿真 FPGA + API）

1. 安装依赖（建议使用虚拟环境）

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. 启动 FPGA 仿真（默认发到 `127.0.0.1:1234`）

```bash
python sim_fpga.py --captures-per-sec 200
```

如需同时跑 `udp_recv.py` + API，请让二者监听不同的 UDP 端口，并让仿真同时发送到两个端口，例如：

```bash
python sim_fpga.py --pc 127.0.0.1:1234 --pc 127.0.0.1:1235
```

3. 启动 API（默认监听 UDP `0.0.0.0:1234` 并提供 HTTP `:8000`；可用 `GPR_PC_PORT` 改端口）

```bash
python run_api.py
```

1. 内置可视化

- 打开：`http://localhost:8000/viewer`
- 功能：显示最新一条 frame（非 drain），并提供 POWER ON/OFF 按钮

5. 上位机接口

- `GET /api/v1/buffer/status`
- `POST /api/v1/frames/drain`（`format=bin` 推荐）
