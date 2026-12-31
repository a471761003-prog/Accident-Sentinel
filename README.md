# Accident Sentinel · 智能交通事故检测与抓拍告警系统

**全国三维数字化创新设计大赛“AMD杯”全国总决赛二等奖** · [English](README.en.md) · [部署与演示](docs/setup.md)

**我独立开发了 Accident Sentinel**，从训练 YOLOv8n、完成 INT8 量化和 NPU 部署，到编写 XIAO 抓拍告警固件、搭建 Flask 地图看板，再到整机联调，均由我本人完成。

> **本仓库的公开范围**：这里公开的是可独立运行的告警看板（Flask + MQTT + SQLite + Leaflet 地图），可用模拟消息完整演示告警、抓拍关联和历史查询。完整竞赛项目的系统架构、训练与部署成果见下文介绍；训练代码、模型转换与板端部署代码、模型权重因第三方许可原因暂未公开，演示视频因含车牌等隐私信息未公开。

摄像头在路侧完成目标检测。XIAO 从检测框中选出最高置信度目标，先向看板发送告警，再按级别请求抓拍。两条 MQTT 消息通过 `match_id` 关联，即使图片稍后到达，看板也能更新对应记录。

```mermaid
flowchart LR
    C[摄像头] --> V[Grove Vision AI V2]
    V <-->|I²C 检测框与抓拍请求| X[XIAO ESP32C3]
    X -->|Wi-Fi| B[MQTT Broker]
    B -->|告警 JSON| A[Flask + Paho]
    B -->|Base64 照片| A
    A --> D[(SQLite)]
    A -->|Socket.IO| M[Leaflet 看板]
    D -->|历史查询| A
```

### 模型识别什么，设备如何响应

设备将两类碰撞标为 `moderate` 和 `severe`。**告警级别取决于最高检测置信度**。举例来说，得分 0.80 的 moderate 会触发抓拍，得分 0.60 的 severe 只产生二级记录。

| 置信度 | 上报行为 |
|---|---|
| ≥ 0.70 | CRITICAL，先发一级告警，随后请求抓拍并尝试单独上报照片 |
| ≥ 0.50 且 < 0.70 | WARNING，仅发二级记录 |
| < 0.50 | 丢弃 |

设备使用预设坐标，地图为避免标记重叠做了轻微随机偏移。看板显示告警、照片、历史筛选和统计。设备断线期间可能丢失告警。

### 训练实验

YOLOv8n · RTX 3090 · 200 epochs · batch 32 · 640×640。共 10,518 张图像，其中训练集 7,362 张，验证集 3,156 张。

| 第 200 轮验证集 | Precision | Recall | mAP@50 | mAP@50–95 |
|---|---:|---:|---:|---:|
| YOLOv8n | 99.58% | 97.40% | 99.01% | 94.86% |

独立测试集评估与量化后板端精度尚缺记录。

### 实际部署

导出输入为 192×192。模型经 INT8 量化与 Arm Vela 编译后部署到 Grove Vision AI V2，XIAO ESP32C3 通过 I²C 读取结果。设备端按需传输照片，日常检测时只读取结构化结果。

### 快速开始（看板演示）

默认地图仅显示事件标记。启用 Esri 街道底图前，请按[部署说明](docs/setup.md)核对服务权限和数据署名。

在仓库根打开两个 PowerShell 窗口。第一个窗口启动本机 Mosquitto，第二个窗口运行以下命令。模拟消息步骤见[联调说明](docs/setup.md)。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r dashboard/requirements.txt
.\.venv\Scripts\python dashboard/app.py
```

访问 [本机看板](http://127.0.0.1:5000/)。请使用隔离的演示环境和获授权素材。

### 仓库导航

| 目录 | 入口 |
|---|---|
| dashboard/ | [服务](dashboard/app.py) · [数据层](dashboard/db.py) · [环境变量](dashboard/.env.example) · [地图](dashboard/templates/map.html) |
| docs/ | [启动与模拟联调](docs/setup.md) · [第三方权益](docs/rights.md) |

权重、数据、抓拍、数据库和外壳设计稿均不在公开范围内。项目许可待确认。[LICENSE](LICENSE) · [忽略规则](.gitignore)
