# 看板启动与模拟联调

本仓库公开的是可独立运行的告警看板。完整竞赛项目中的训练、模型转换、固件与板端部署部分未随本仓库公开，原因见 [rights.md](rights.md)。

## 1 · 本机看板

从仓库根目录使用 PowerShell。Python 3.11，SQLite 随 Python 提供。在已安装 [Mosquitto](https://mosquitto.org/download/) 的演示机上启动本机 Broker。已运行的实例可以直接使用。

```powershell
mosquitto -p 1883
```

另开终端，按 [环境变量示例](../dashboard/.env.example) 设置参数。程序直接读取进程环境变量，默认两个主题分别为 demo/sentinel/alert 和 demo/sentinel/photo。SECRET_KEY 留空时启动自动生成。新建本地演示库可设置 SENTINEL_DB_PATH 到一个可写的新路径。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r dashboard/requirements.txt
$env:MQTT_BROKER = "127.0.0.1"
.\.venv\Scripts\python dashboard/app.py
```

打开 [本机看板](http://127.0.0.1:5000/)，检查 [/api/status](http://127.0.0.1:5000/api/status) 的 mqtt_connected。首次连接失败时先确保 Broker 可达，再启动服务。前端从 CDN 读取 Leaflet 和 Socket.IO，离线时可通过 API 验证数据。默认只显示告警标记，背景为空，浏览器不会请求 Esri 瓦片。

**可选街道底图**。先核实服务使用权，按 [Esri 署名要求](https://developers.arcgis.com/documentation/mapping-apis-and-services/deployment/basemap-attribution/) 和 [World Street Map 条目](https://www.arcgis.com/home/item.html?id=3b93337983e9436f8db950e38a8629af) 核对展示区域与缩放级别涉及的数据提供方。将覆盖这些视图的完整来源署名以纯文本填入进程环境变量 ESRI_WORLD_STREET_MAP_CREDITS，重启看板。页面同时展示 Powered by Esri、图层链接和所填署名。若适用条款要求认证、动态标注或无法核实授权，请将该变量留空。示例文件由程序使用者手动参考。

## 2 · 模拟消息验证

另开 PowerShell，用模拟消息验证地图、统计和历史查询。

```powershell
'{"device":"demo01","match_id":"demo01_1","timestamp":1,"level":"WARNING","class":"moderate","confidence":0.61,"lat":39.9042,"lng":116.4074}' | mosquitto_pub -h 127.0.0.1 -t demo/sentinel/alert -s
```

看板收到告警或照片后更新设备最近活动时间。连续 30 秒无消息会显示离线，串口心跳仅在本机打印。清除地图会清空内存事件和照片缓存，SQLite 仍保存记录。

## 隐私与运行边界

数据库默认写入根目录 sentinel.db，含坐标、设备信息和照片。仅在临时库进行演示。第三方地图服务可收到视口对应的瓦片请求。设备在线提示按消息时间推断。看板缺少访问鉴权，只接受可信演示消息，默认回环监听；请配合模拟坐标与授权素材使用，勿接入真实道路或公网。
