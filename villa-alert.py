"""
Dahua Camera Alarm → Telegram Notifier v2 (Mongolian)
======================================================
Receives HTTP POST alarm data from Dahua cameras and sends
notifications (with images) to a Telegram chat — IN MONGOLIAN.
"""

import os
import json
import base64
import time
import logging
from datetime import datetime
from flask import Flask, request, jsonify
import requests

# ============================================================
# CONFIGURATION — Edit these values
# ============================================================

TELEGRAM_BOT_TOKEN = "8647262661:AAEGVXTIkTaqxVp88UmVaVzKpzTWA6MJgJI"
TELEGRAM_CHAT_ID = "-5247700302"

SERVER_HOST = "0.0.0.0"
SERVER_PORT = 5000

SAVE_IMAGES = True
IMAGE_SAVE_DIR = "alarm_images"

IGNORED_AI_TYPES = {"sum"}
MIN_SCORE_THRESHOLD = 60

# ============================================================
# Mongolian translation dictionaries
# ============================================================

GENDER_MN = {
    "Male": "Эрэгтэй",
    "Female": "Эмэгтэй",
    "male": "Эрэгтэй",
    "female": "Эмэгтэй",
    "Man": "Эрэгтэй",
    "Woman": "Эмэгтэй",
    "Unknown": "Тодорхойгүй",
    "?": "?",
}

YESNO_MN = {
    "yes": "тийм",
    "no": "үгүй",
    "have": "байна",
    "no hat": "малгайгүй",
    "no glasses": "шилгүй",
    "no mask": "маскгүй",
    "no beard": "сахалгүй",
    "long hair": "урт үс",
    "short hair": "богино үс",
    "Unknown": "тодорхойгүй",
}

DIRECTION_MN = {
    "left": "зүүн тийш",
    "right": "баруун тийш",
    "front": "урагшаа",
    "back": "хойшоо",
    "Unknown": "тодорхойгүй",
    "?": "?",
}


def tr(value, table):
    """Translate a value if it's in the table, else return as-is."""
    if value is None:
        return "?"
    return table.get(str(value), str(value))


# ============================================================
# Flask app + logging setup
# ============================================================

app = Flask(__name__)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("alarm_log.txt", encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)

if SAVE_IMAGES:
    os.makedirs(IMAGE_SAVE_DIR, exist_ok=True)


def send_telegram_message(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": text, "parse_mode": "HTML"}
    try:
        resp = requests.post(url, json=payload, timeout=10)
        resp.raise_for_status()
        logger.info("Telegram message sent successfully")
        return True
    except Exception as e:
        logger.error(f"Failed to send Telegram message: {e}")
        return False


def send_telegram_photo(image_data, caption=""):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendPhoto"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "caption": caption, "parse_mode": "HTML"}
    files = {"photo": ("alarm.jpg", image_data, "image/jpeg")}
    try:
        resp = requests.post(url, data=payload, files=files, timeout=30)
        resp.raise_for_status()
        logger.info("Telegram photo sent successfully")
        return True
    except Exception as e:
        logger.error(f"Failed to send Telegram photo: {e}")
        return False


def extract_image(data):
    for field in ["img_str", "img_str_s"]:
        img_b64 = data.get(field, "")
        if not img_b64 or img_b64 == "(null)" or len(img_b64) < 100:
            continue
        try:
            img_b64 = img_b64.strip()
            missing_padding = len(img_b64) % 4
            if missing_padding:
                img_b64 += "=" * (4 - missing_padding)
            image_bytes = base64.b64decode(img_b64)
            if image_bytes[:2] == b"\xff\xd8":
                logger.info(f"Decoded image from '{field}': {len(image_bytes)} bytes")
                return image_bytes
            else:
                logger.warning(f"Decoded '{field}' but it's not a valid JPEG (header: {image_bytes[:4].hex()})")
        except Exception as e:
            logger.error(f"Failed to decode base64 image from '{field}': {e}")
    return None


# ============================================================
# Message formatters (Mongolian)
# ============================================================

def format_face_message(data):
    """Царай таних мэдэгдэл."""
    age = data.get("age", "?")
    gender = tr(data.get("gender", "?"), GENDER_MN)
    score = data.get("score", "?")
    hair = tr(data.get("hair", "?").replace("_", " "), YESNO_MN)
    beard = tr(data.get("beard", "?").replace("_", " "), YESNO_MN)
    glasses = tr(data.get("glasses", "?").replace("_", " "), YESNO_MN)
    mask = tr(data.get("mask", "?").replace("_", " "), YESNO_MN)
    hat = tr(data.get("hat", "?").replace("_", " "), YESNO_MN)
    ch_name = data.get("chName", "Камер")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    msg = (
        f"👤 <b>ЦАРАЙ ИЛЭРЛЭЭ</b>\n"
        f"━━━━━━━━━━━━━━━\n"
        f"🕐 {timestamp}\n"
        f"📹 {ch_name}\n"
        f"━━━━━━━━━━━━━━━\n"
        f"📊 Магадлал: <b>{score}%</b>"
    )
    return msg


def format_alarm_message(data):
    """Сэрэмжлүүлгийн мэдэгдэл."""
    alarm_type = data.get("alarmStrEn", data.get("alarmStr", "Тодорхойгүй сэрэмжлүүлэг"))
    score = data.get("score", "?")
    risk_level = data.get("riskLevel", "?")
    ch_name = data.get("chName", "Камер")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    risk_emoji = {"0": "🟢", "1": "🟡", "2": "🟠", "3": "🔴"}.get(str(risk_level), "⚪")
    risk_text = {"0": "Бага", "1": "Дунд", "2": "Өндөр", "3": "Маш өндөр"}.get(str(risk_level), str(risk_level))

    msg = (
        f"🚨 <b>СЭРЭМЖЛҮҮЛЭГ</b>\n"
        f"━━━━━━━━━━━━━━━\n"
        f"🕐 {timestamp}\n"
        f"📹 {ch_name}\n"
        f"━━━━━━━━━━━━━━━\n"
        f"⚠️ Төрөл: <b>{alarm_type}</b>\n"
        f"{risk_emoji} Эрсдэлийн түвшин: <b>{risk_text}</b>\n"
        f"📊 Магадлал: <b>{score}%</b>"
    )
    return msg


def format_human_message(data):
    """Хүн илрүүлсэн мэдэгдэл."""
    sex = tr(data.get("sex", "?"), GENDER_MN)
    clothes = data.get("clothes", "?").replace("_", " ")
    pants = data.get("pants", "?").replace("_", " ")
    bags = data.get("bags", "?")
    cap = data.get("cap", "?")
    direction = tr(data.get("direction", "?"), DIRECTION_MN)
    score = data.get("score", "?")
    ch_name = data.get("chName", "Камер")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    activities = []
    if data.get("running") == "1":
        activities.append("🏃 Гүйж байна")
    if data.get("smoking") == "1":
        activities.append("🚬 Тамхи татаж байна")
    if data.get("calling") == "1":
        activities.append("📱 Утсаар ярьж байна")
    if data.get("watchPhone") == "1":
        activities.append("📱 Утас харж байна")
    if data.get("tumble") == "1":
        activities.append("⚠️ Унасан")

    activity_str = ", ".join(activities) if activities else "Илрээгүй"
    msg = (
        f"🏃 <b>ХҮН ИЛЭРЛЭЭ</b>\n"
        f"━━━━━━━━━━━━━━━\n"
        f"🕐 {timestamp}\n"
        f"📹 {ch_name}\n"
        f"━━━━━━━━━━━━━━━\n"
        f"➡️ Чиглэл: {direction}\n"
        f"🎯 Үйлдэл: {activity_str}\n"
        f"📊 Магадлал: <b>{score}%</b>"
    )
    return msg


def format_generic_message(data):
    """Бусад төрлийн үйл явдлын мэдэгдэл."""
    ai_type = data.get("aiType", "тодорхойгүй")
    msg_type = data.get("msgType", "тодорхойгүй")
    ch_name = data.get("chName", "Камер")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    msg = (
        f"📢 <b>ҮЙЛ ЯВДАЛ: {ai_type.upper()}</b>\n"
        f"━━━━━━━━━━━━━━━\n"
        f"🕐 {timestamp}\n"
        f"📹 {ch_name}\n"
        f"📋 Зурвасын төрөл: {msg_type}\n"
        f"🔧 AI төрөл: {ai_type}"
    )
    return msg


@app.route("/alarm", methods=["POST", "GET"])
def handle_alarm():
    logger.info(f"Received {request.method} request from {request.remote_addr}")

    alarm_data = {}

    if request.content_type and "json" in request.content_type:
        try:
            alarm_data = request.get_json(force=True) or {}
        except Exception:
            alarm_data = {}
    elif request.content_type and "multipart" in request.content_type:
        for key in request.form:
            try:
                alarm_data = json.loads(request.form[key])
            except (json.JSONDecodeError, TypeError):
                alarm_data[key] = request.form[key]
    else:
        raw = request.get_data()
        try:
            alarm_data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            alarm_data = {"raw": raw.decode("utf-8", errors="replace")[:500]}

    ai_type = alarm_data.get("aiType", "unknown")
    msg_type = alarm_data.get("msgType", "unknown")

    if ai_type in IGNORED_AI_TYPES:
        logger.info(f"Skipped '{ai_type}' message (filtered)")
        return jsonify({"status": "ok", "message": "Filtered"}), 200

# ============================================================
# Check score threshold for face and alarm types 
# ============================================================

    score_value = alarm_data.get("score")
    if score_value is not None:
        try:
            score_number = float(score_value)
        except (TypeError, ValueError):
            score_number = None
        if score_number is not None and score_number < MIN_SCORE_THRESHOLD:
            logger.info(f"Skipped low-score alarm (score={score_number}%, threshold={MIN_SCORE_THRESHOLD}%)")
            return jsonify({"status": "ok", "message": "Filtered low score"}), 200

    logger.info(f"Processing: aiType={ai_type}, msgType={msg_type}")

    if ai_type == "face":
        message = format_face_message(alarm_data)
    elif ai_type == "aialarm":
        message = format_alarm_message(alarm_data)
    elif ai_type == "human":
        message = format_human_message(alarm_data)
    else:
        message = format_generic_message(alarm_data)

    image_data = extract_image(alarm_data)

    if not image_data and request.files:
        for key in request.files:
            file = request.files[key]
            image_data = file.read()
            if image_data:
                logger.info(f"Got image from multipart file: {key}, {len(image_data)} bytes")
                break

    if image_data and SAVE_IMAGES:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filepath = os.path.join(IMAGE_SAVE_DIR, f"{ai_type}_{timestamp}.jpg")
        with open(filepath, "wb") as f:
            f.write(image_data)
        logger.info(f"Image saved: {filepath}")

    if image_data:
        send_telegram_photo(image_data, caption=message)
    else:
        send_telegram_message(message)

    log_data = {k: (v[:50] + "..." if isinstance(v, str) and len(v) > 50 else v)
                for k, v in alarm_data.items()}
    logger.info(f"Alarm data: {json.dumps(log_data, default=str, ensure_ascii=False)}")

    return jsonify({"status": "ok", "message": "Alarm received"}), 200


@app.route("/test", methods=["GET"])
def test_endpoint():
    message = (
        f"✅ <b>ТЕСТ МЭДЭГДЭЛ</b>\n"
        f"━━━━━━━━━━━━━━━\n"
        f"🕐 {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"Сервер ажиллаж, Telegram-тай холбогдсон байна!"
    )
    success = send_telegram_message(message)

    if success:
        return "<h2>✅ Тест мэдэгдэл Telegram руу илгээгдлээ!</h2><p>Telegram чатаа шалгана уу.</p>"
    else:
        return "<h2>❌ Илгээж чадсангүй.</h2><p>Bot token болон chat ID-аа шалгана уу.</p>"


@app.route("/", methods=["GET"])
def home():
    return (
        "<h2>🟢 Dahua Сэрэмжлүүлгийн Сервер v2 ажиллаж байна</h2>"
        f"<p>Серверийн цаг: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>"
        "<p>Endpoint-ууд:</p>"
        "<ul>"
        "<li><b>/alarm</b> — Камер сэрэмжлүүлэг энд илгээдэг (POST)</li>"
        "<li><a href='/test'><b>/test</b></a> — Тест мэдэгдэл илгээх</li>"
        "</ul>"
        "<p>Шүүгдсэн: sum (heartbeat)</p>"
        "<p>Dahua камерынхаа HTTP Mode Main Server-ийг дараах байдлаар тохируулна уу:<br>"
        f"<code>http://YOUR_IP:{SERVER_PORT}/alarm</code></p>"
    )


if __name__ == "__main__":
    print("=" * 50)
    print("  Dahua Камер → Telegram Сэрэмжлүүлгийн Сервер v2")
    print("=" * 50)
    print(f"  Listening on: http://0.0.0.0:{SERVER_PORT}")
    print(f"  Alarm endpoint: http://YOUR_IP:{SERVER_PORT}/alarm")
    print(f"  Test endpoint: http://YOUR_IP:{SERVER_PORT}/test")
    print(f"  Filtering out: {IGNORED_AI_TYPES}")
    print("=" * 50)

    if TELEGRAM_BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        print("\n⚠️  WARNING: You haven't set your Telegram Bot Token!")
        print("  Edit the TELEGRAM_BOT_TOKEN variable in this file.\n")

    app.run(host=SERVER_HOST, port=SERVER_PORT, debug=False)
