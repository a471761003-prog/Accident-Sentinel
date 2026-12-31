# 发布前权利核对

当前 LICENSE 为状态说明。拟公开范围需由项目权利人核准。当前清单按本地源码、模型元数据、已装包元数据和上游声明整理，完整依赖树及比赛条款仍待复核。

| 组成 | 核对结果与待办 |
|---|---|
| Ultralytics | 原框架 LICENSE 为 GNU AGPL v3。best.pt、ONNX、SavedModel 信息均指向 AGPL-3.0。确认所用版本、修改、训练与部署授权，依实际适用条款处理对应源码、许可证及通知义务。项目作者已确认未持有企业授权。上游[开源指南](https://docs.ultralytics.com/help/contributing/#how-to-comply-with-agpl-30)列出修改或微调的权重。当前排除所有模型，完整项目的公开发布条件尚未确认。[上游说明](https://www.ultralytics.com/license) |
| 模型和样本 | 检查点及派生产物只在本地保存。图像、标注、校准数据的来源与许可缺证。需核对样本权益、比赛规则、隐私处理以及权重和评估图的再分发权限。 |
| 演示素材 | 两段视频含事故影像和第三方素材，画面可见车牌或来源标识。原片仅本地留存，公开前核对影像和音轨授权，处理个人信息与录屏中的配置。 |
| 代码和设计 | 确认独立开发者及学校对脚本、看板、固件、外壳和文稿的权利。训练和转换文件为原项目脚本的整理与适配版，须确认原作者及引用片段。外壳本地保留。 |
| 看板与通信 | Flask 为 BSD-3-Clause，Flask-SocketIO、Eventlet 为 MIT，paho-mqtt 为 EPL-2.0 或 BSD-3-Clause。SQLite 由 Python 提供。[Leaflet](https://github.com/Leaflet/Leaflet/blob/v1.9.4/LICENSE) 为 BSD-2-Clause，[Socket.IO](https://github.com/socketio/socket.io) 为 MIT。页面外链 CDN。Esri World Street Map 默认关闭，经授权并配置数据来源后才启用，参见[部署说明](setup.md)。[Esri 条款](https://www.esri.com/en-us/legal/terms/full-master-agreement) |
| 设备 | [Arduino-ESP32](https://github.com/espressif/arduino-esp32) 项目标注 LGPL-2.1，组件另核。[PubSubClient](https://github.com/knolleary/pubsubclient) 与 [ArduinoJson](https://github.com/bblanchon/ArduinoJson) 标注 MIT。当前只引用依赖。分发固件二进制前复核核心和库的对应版本及通知要求。 |
| 转换工具 | ONNX、TensorFlow、Vela 包标注 Apache-2.0，onnx2tf 标注 MIT。PyTorch 含多种许可组件。独立安装，发布二进制或依赖包前逐项核验所用发行版。 |

若项目或衍生物受 AGPL 条款约束，须先落实相应义务或取得覆盖计划用途的单独授权。保留权重在本地仅控制文件范围。公开前还需确认奖项证书表述、允许展示的图表及源码范围。
