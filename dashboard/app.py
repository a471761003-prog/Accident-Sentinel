# -*- coding: utf-8 -*-
"""
智能路侧哨兵 - 车祸检测 - 云端看板
Flask + SocketIO + MQTT 实时接收 XIAO 上报的事故警报和照片
"""
# eventlet monkey patch 必须在所有其他 import 之前执行
import eventlet
eventlet.monkey_patch()

import os
import secrets
import json
import time
from datetime import datetime
from collections import deque
from flask import Flask, render_template, jsonify
from flask_socketio import SocketIO
import paho.mqtt.client as mqtt
from db import (init_db, insert_accident, insert_photo, insert_device_log,
                query_history, get_photo_by_accident, get_photo_by_match,
                query_stats, query_device_logs, get_overview)

# 实时刷新输出, 不缓冲
def log(msg):
    print(msg, flush=True)

# ===================== 配置 =====================
MQTT_BROKER = os.getenv("MQTT_BROKER", "127.0.0.1")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_TOPIC = os.getenv("MQTT_TOPIC", "demo/sentinel/alert")
PHOTO_TOPIC = os.getenv("PHOTO_TOPIC", "demo/sentinel/photo")
WEB_HOST = os.getenv("WEB_HOST", "127.0.0.1")
WEB_PORT = int(os.getenv("WEB_PORT", "5000"))

# ===================== Flask 应用 =====================
app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("SECRET_KEY") or secrets.token_hex(32)
socketio = SocketIO(app, async_mode="eventlet")

# 历史记录 (最多保留 200 条)
history = deque(maxlen=200)
# 照片缓存: match_id -> photo_data
photo_cache = {}
# 照片匹配超时 (秒)
PHOTO_MATCH_TIMEOUT = 30

mqtt_client_ref = {}
# MQTT 与设备状态
mqtt_connected = False
device_last_seen = 0  # 设备最后一次上报的时间戳
DEVICE_TIMEOUT = 30   # 设备离线判定阈值 (秒)

# ===================== MQTT 回调 =====================
def on_mqtt_connect(client, userdata, flags, reason_code, properties=None):
    log(f"[MQTT] 连接回调触发, reason_code={reason_code}")
    global mqtt_connected
    is_ok = (getattr(reason_code, "is_failure", True) is False)
    if is_ok:
        mqtt_connected = True
        client.subscribe(MQTT_TOPIC)
        client.subscribe(PHOTO_TOPIC)
        log(f"[MQTT] 已订阅主题: {MQTT_TOPIC}, {PHOTO_TOPIC}")
        try:
            insert_device_log("system", "mqtt_connect", {"broker": MQTT_BROKER})
        except Exception as e:
            log(f"[DB] 记录MQTT连接日志失败: {e}")
    else:
        log(f"[MQTT] 连接失败")

def on_mqtt_disconnect(client, userdata, *args, **kwargs):
    global mqtt_connected
    mqtt_connected = False
    log(f"[MQTT] 断开连接, 尝试重连...")
    try:
        client.reconnect()
    except Exception as e:
        log(f"[MQTT] 重连失败: {e}")

def on_mqtt_message(client, userdata, msg):
    try:
        global device_last_seen
        topic = msg.topic
        payload = msg.payload.decode("utf-8")
        data = json.loads(payload)
        data["server_time"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        # 记录设备最后一次上报时间 (收到任何主题的消息都算在线)
        device_last_seen = time.time()

        if topic == MQTT_TOPIC:
            # 警报消息
            match_id = data.get("match_id", "")
            # 如果有缓存的照片匹配, 附加照片数据
            if match_id in photo_cache:
                data["photo"] = photo_cache.pop(match_id)
                log(f"[MATCH] 照片匹配成功 match_id={match_id}")
            socketio.emit("new_accident", data)
            history.append(data)
            # 写入数据库
            try:
                accident_id = insert_accident(data)
                # 保存 _db_id 到内存 history (供后续 PHOTO_TOPIC 回调快速关联)
                data["_db_id"] = accident_id
                if data.get("photo"):
                    insert_photo(match_id, data["photo"], accident_id)
            except Exception as e:
                log(f"[DB] 报警入库失败: {e}")
            log(f"[ALERT] {data.get('server_time')} | level={data.get('level')} | "
                f"class={data.get('class')} | conf={data.get('confidence')}")

        elif topic == PHOTO_TOPIC:
            # 照片消息
            match_id = data.get("match_id", "")
            photo_data = data.get("photo", "")
            log(f"[PHOTO] match_id={match_id} | size={len(photo_data)} bytes")
            # 存入缓存, 等待警报消息匹配
            if match_id:
                photo_cache[match_id] = photo_data
            # 写入数据库 (三优先级: DB accidents 表 -> 内存 history -> 临时不关联, 但立即用 match_id 回查补全)
            try:
                accident_id = None
                # 1) 优先查数据库 accidents 表 (最可靠: 覆盖所有非并发场景)
                try:
                    from db import get_db
                    _c = get_db()
                    _r = _c.cursor()
                    _r.execute(
                        "SELECT id FROM accidents WHERE match_id=? AND level='CRITICAL' ORDER BY id DESC LIMIT 1",
                        (match_id,)
                    )
                    _row = _r.fetchone()
                    if _row:
                        accident_id = _row["id"]
                    _c.close()
                except Exception as _e:
                    log(f"[DB] photo查accidents表异常(跳过): {_e}")
                # 2) 兜底: 内存 history 查找 (刚入库但 DB 查询有延迟时)
                if not accident_id:
                    for h in reversed(history):
                        if h.get("match_id") == match_id and h.get("level") == "CRITICAL":
                            accident_id = h.get("_db_id")
                            if accident_id:
                                break
                # 3) 入库照片
                photo_rec_id = insert_photo(match_id, photo_data, accident_id)
                # 4) 同时更新 accidents.has_photo 标记 (如果 accident_id 有值)
                if accident_id:
                    try:
                        from db import get_db as _get_db2
                        _c2 = _get_db2()
                        _c2.cursor().execute("UPDATE accidents SET has_photo=1 WHERE id=?", (accident_id,))
                        _c2.commit()
                        _c2.close()
                    except Exception as _e2:
                        log(f"[DB] 更新has_photo异常: {_e2}")
                log(f"[DB] 照片入库: photo_id={photo_rec_id}  accident_id={accident_id}  match_id={match_id}")
            except Exception as e:
                log(f"[DB] 照片入库失败: {e}")
            # 同时查找已有的 CRITICAL 历史记录, 直接附加照片
            for h in reversed(history):
                if h.get("match_id") == match_id and h.get("level") == "CRITICAL":
                    h["photo"] = photo_data
                    # 通知前端更新
                    socketio.emit("photo_ready", {"match_id": match_id, "photo": photo_data})
                    log(f"[PHOTO] 已附加到历史记录 match_id={match_id}")
                    break

            # 清理过期缓存
            now = time.time()
            # 简化: 直接清理超过 30 条的缓存
            if len(photo_cache) > 30:
                keys_to_remove = list(photo_cache.keys())[:len(photo_cache)-30]
                for k in keys_to_remove:
                    photo_cache.pop(k, None)

    except Exception as e:
        log(f"[ERROR] 解析MQTT消息失败: {e}")

# ===================== 路由 =====================
@app.route("/")
def dashboard():
    credits = os.getenv("ESRI_WORLD_STREET_MAP_CREDITS", "").strip()
    return render_template("map.html", esri_credits=credits)

@app.route("/api/history")
def api_history():
    return jsonify(list(history))

@app.route("/api/stats")
def api_stats():
    total = len(history)
    critical = sum(1 for h in history if h.get("level") == "CRITICAL")
    warning = sum(1 for h in history if h.get("level") == "WARNING")
    severe = sum(1 for h in history if h.get("class") == "severe")
    moderate = sum(1 for h in history if h.get("class") == "moderate")
    return jsonify({
        "total": total,
        "critical": critical,
        "warning": warning,
        "severe": severe,
        "moderate": moderate,
    })

@app.route("/api/photo/<match_id>")
def api_photo(match_id):
    """获取指定 match_id 的照片"""
    for h in history:
        if h.get("match_id") == match_id and "photo" in h:
            return jsonify({"photo": h["photo"]})
    return jsonify({"photo": None}), 404



@app.route("/api/status")
def api_status():
    """返回 MQTT 和设备的在线状态"""
    now = time.time()
    device_online = (now - device_last_seen) < DEVICE_TIMEOUT if device_last_seen > 0 else False
    device_time = ""
    if device_last_seen > 0:
        device_time = datetime.fromtimestamp(device_last_seen).strftime("%Y-%m-%d %H:%M:%S")
    return jsonify({
        "mqtt_connected": mqtt_connected,
        "device_online": device_online,
        "device_last_seen": device_time,
        "device_idle_sec": int(now - device_last_seen) if device_last_seen > 0 else -1,
        "timeout": DEVICE_TIMEOUT,
    })


# ===================== 数据库查询 API =====================

@app.route("/api/db/history")
def api_db_history():
    """分页查询历史报警记录
    参数: page, per_page, level, device, start, end
    """
    from flask import request
    page = int(request.args.get("page", 1))
    per_page = int(request.args.get("per_page", 20))
    level = request.args.get("level") or None
    device_id = request.args.get("device") or None
    start_time = request.args.get("start") or None
    end_time = request.args.get("end") or None
    try:
        return jsonify(query_history(page, per_page, level, device_id, start_time, end_time))
    except Exception as e:
        log(f"[DB] 查询历史失败: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/db/photo/<int:accident_id>")
def api_db_photo(accident_id):
    """获取指定事故的照片 (兜底: accident_id 无 -> 再用事故 match_id 查 photos)"""
    try:
        photo = get_photo_by_accident(accident_id)
        if photo:
            return jsonify({"ok": True, "photo": photo["photo_data"],
                            "size": photo["size_bytes"], "created_at": photo["created_at"]})
        # 兜底: 从 accidents 表取 match_id 再查 photos
        try:
            from db import get_db as _gd
            _c = _gd()
            _r = _c.cursor().execute("SELECT match_id FROM accidents WHERE id=?", (accident_id,)).fetchone()
            if _r and _r["match_id"]:
                p2 = get_photo_by_match(_r["match_id"])
                if p2:
                    return jsonify({"ok": True, "photo": p2["photo_data"],
                                    "size": p2["size_bytes"], "created_at": p2["created_at"]})
            _c.close()
        except Exception as _ef:
            pass
        return jsonify({"ok": False, "photo": None}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/db/photo_by_match/<match_id>")
def api_db_photo_match(match_id):
    """根据 match_id 获取照片"""
    try:
        photo = get_photo_by_match(match_id)
        if photo:
            return jsonify({"ok": True, "photo": photo["photo_data"],
                            "size": photo["size_bytes"], "accident_id": photo.get("accident_id")})
        return jsonify({"ok": False, "photo": None}), 404
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/db/stats")
def api_db_stats():
    """统计报表: period=daily|monthly, limit=N"""
    from flask import request
    period = request.args.get("period", "daily")
    limit = int(request.args.get("limit", 30))
    try:
        return jsonify(query_stats(period, limit))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/db/device_logs")
def api_db_device_logs():
    """设备状态日志"""
    from flask import request
    limit = int(request.args.get("limit", 50))
    device_id = request.args.get("device") or None
    try:
        return jsonify(query_device_logs(limit, device_id))
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/db/overview")
def api_db_overview():
    """数据库总览统计"""
    try:
        return jsonify(get_overview())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/clear", methods=["POST"])
def api_clear():
    """清空历史记录和照片缓存, 防止 WebSocket 重连时重新推送"""
    cleared = len(history)
    history.clear()
    photo_cache.clear()
    log(f"[CLEAR] 已清空 {cleared} 条历史记录和照片缓存")
    return jsonify({"ok": True, "cleared": cleared})

@socketio.on("connect")
def on_ws_connect():
    log("[WS] 客户端已连接")
    recent = list(history)[-20:]
    for h in reversed(recent):
        # 给历史回放数据打标记, 前端根据此标记跳过 Toast 和飞行动画
        payload = dict(h)
        payload["is_historical"] = True
        socketio.emit("new_accident", payload)

# ===================== 启动 =====================
def start_mqtt():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_connect = on_mqtt_connect
    client.on_disconnect = on_mqtt_disconnect
    client.on_message = on_mqtt_message
    mqtt_client_ref["client"] = client
    try:
        client.connect(MQTT_BROKER, MQTT_PORT, 60)
        client.loop_start()
        log(f"[MQTT] 正在连接 {MQTT_BROKER}:{MQTT_PORT} ...")
    except Exception as e:
        log(f"[MQTT] 连接失败: {e}")

if __name__ == "__main__":
    # 初始化数据库
    init_db()
    log("=" * 50)
    log("  车祸哨兵 方案A - 云端看板")
    log(f"  MQTT: {MQTT_BROKER}:{MQTT_PORT} (主题: {MQTT_TOPIC}, {PHOTO_TOPIC})")
    log(f"  网页: http://localhost:{WEB_PORT}")
    log("=" * 50)
    start_mqtt()
    socketio.run(app, host=WEB_HOST, port=WEB_PORT, debug=False, allow_unsafe_werkzeug=True)
