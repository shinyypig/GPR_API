# GPR_API

该项目用于 **探地雷达（GPR）** 与 FPGA 通信获取回波数据，并将数据打包后通过 HTTP API 提供给上位机调用。

仓库包含三部分：

- 协议文档：定义 FPGA↔PC 的 UDP 协议与 PC↔上位机的 HTTP API
- 仿真与服务端：`gpr_api/`（接收/缓存/对外 API，内置 FPGA 仿真）

用途：让上位机在没有 FPGA 的情况下，也可以通过模拟数据进行联调与压力测试。

## 文档入口

- `docs/fpga_udp_protocol.md`：FPGA ↔ PC 的 UDP 协议（回波 + 辅助信息）
- `docs/http_api_spec.md`：对上位机提供的 HTTP API 规范（v1）

## 快速开始（仿真 FPGA + API）

1. 初始化 Python 环境（推荐使用 `uv`）

```bash
# 1) 安装 uv（任选其一）
# brew install uv
# 或：pipx install uv

# 2) 创建虚拟环境
uv venv .venv
source .venv/bin/activate

# 3) 安装依赖
uv pip install -r requirements.txt

# 可选：开发依赖
uv pip install -r requirements-dev.txt
```

2. 配置

编辑 `config.json`（默认配置文件，可直接修改）：

- `pc.ip/pc.port`：PC 监听地址与端口
- `fpga.ip/fpga.port`：真实 FPGA 地址与端口（仅用于发送控制命令）
- `sim.enabled/sim.captures_per_sec`：是否启用内置仿真与仿真频率

也可用环境变量 `GPR_CONFIG_PATH` 指定其它配置文件路径。

3. 启用内置 FPGA 仿真（可选）

```bash
python run_api.py
```

指定配置文件启动（等价于设置 `GPR_CONFIG_PATH`）：

```bash
python run_api.py --config config.test.json --host 127.0.0.1 --port 8001
```

4. 内置可视化

- 打开：`http://localhost:8000/viewer`
- 功能：显示最新一条 frame（非 drain），并提供 POWER ON/OFF 按钮

5. 启用仿真后测试

- 打开 `http://localhost:8000/viewer` 观察曲线
- 通过上位机接口拉取数据：
  - `GET /api/v1/buffer/status`
  - `POST /api/v1/frames/drain`（`format=bin` 推荐）

## 仿真开关（运行时）

以下接口仅控制“内置仿真”，不影响真实 FPGA：

- `GET /api/v1/sim/status`
- `POST /api/v1/sim/enable`：`{"enabled": true|false}`
- `POST /api/v1/sim/rate`：`{"captures_per_sec": 1000}`
