from joystick import *
from button import *
from orchestrator import *
from scanner import *
from wsclient import WSClient
from message import *
from machine import Pin
import neopixel
from time import sleep
from ledstripe import *
from lightsensor import *
from mpu6050 import MPU6050, MPU6050Wirings

CLIENT_NAME = "ESP32_NATHAN"
SEND_TO_SERVER = True
SEND_MPU = True
SEND_LED_STATE = False
MPU_CONTROL_LEDS = True
MPU_TILT_AXIS = "Y"  # X, Y, or Z
MPU_TILT_SIGN = 1    # set -1 if forward tilt gives negative g
MPU_TILT_MIN_G = 0.0
MPU_TILT_MAX_G = 0.8
MPU_TILT_DEADZONE = 0.05
MPU_FILTER_ALPHA = 0.2
MPU_CALIBRATE_SAMPLES = 30
MPU_TILT_GAMMA = 1.6  # >1.0 reduces sensitivity near zero
_mpu_last_leds = None
_mpu_calib_sum = 0.0
_mpu_calib_count = 0
_mpu_axis_offset = 0.0
_mpu_filtered_g = 0.0
_mpu_calibrated = False
REMOTE_ACCEL_LEDS = True
ACCEL_LEVEL_MAX_RAW = int((MPU_TILT_MAX_G or 1.0) * 16384)
if ACCEL_LEVEL_MAX_RAW <= 0:
    ACCEL_LEVEL_MAX_RAW = 16384
_accel_t1 = ACCEL_LEVEL_MAX_RAW // 3
_accel_t2 = (ACCEL_LEVEL_MAX_RAW * 2) // 3
ACCEL_LEVEL_TABLE = [
    ((0, _accel_t1), 1),
    ((_accel_t1, _accel_t2), 2),
    ((_accel_t2, ACCEL_LEVEL_MAX_RAW), 3),
]
 
def on_connect(ws):
    print("WS connected")
    msg = Message(
        message_type=MessageType.DECLARATION,
        emitter=CLIENT_NAME,
        receiver="SERVER",
        value="hello je suis connecté"
    )
    ws.send(msg.to_json())
 
import json
 
def on_message(msg):
    received = Message.from_json(msg)
 
    mtype = received.message_type
    emitter = received.emitter
    receiver = received.receiver
    sensor_id = getattr(received, "sensor_id", None)
    value = received.value
 
    print("type:", mtype, "sensor:", sensor_id, "value:", value)
 
    # ----------------------------
    # OTHER
    # ----------------------------
    if mtype == "DECLARATION":
        print("📢 Device connected:", emitter)
        return
 
    if mtype == "SYS_MESSAGE":
        print("🖥️ System:", value)
        return
 
    if mtype == "WARNING":
        print("⚠️ Warning:", value)
        return
 
    # ----------------------------
    # TEXT
    # ----------------------------
    if mtype in ("RECEPTION_TEXT", "ENVOI_TEXT"):
        recv = (receiver or "").strip().upper()
        emit = (emitter or "").strip()
 
        print("DEBUG emit=", repr(emit), "recv=", repr(receiver), "recv_norm=", repr(recv))
 
        if recv == "ALL":
            print(f"📢 {emit} → ALL : {value}")
        elif recv == "":
            print(f"❓ receiver vide (broadcast/serveur?) | {emit} → ??? : {value}")
        else:
            print(f"📩 {emit} → {receiver} : {value}")
        return
 
    if mtype == "RECEPTION_CLIENT_LIST":
        print("👥 Clients connectés:", value)
        return
 
 
    # ----------------------------
    # MEDIA
    # ----------------------------
    if mtype in ("RECEPTION_IMAGE", "ENVOI_IMAGE"):
        print("🖼️ Image received")
        return
 
    if mtype in ("RECEPTION_AUDIO", "ENVOI_AUDIO"):
        print("🔊 Audio received")
        return
 
    # ----------------------------
    # SENSOR
    # ----------------------------
    # SENSOR
    if mtype in ("RECEPTION_SENSOR", "ENVOI_SENSOR"):
        if not sensor_id:
            print("❌ Sensor message without sensor_id")
            return
 
        # ---- FIX IMPORTANT ----
        if isinstance(value, str):
            try:
                data = json.loads(value)
            except:
                print("❌ Invalid sensor JSON:", value)
                return
        else:
            data = value  # déjà un dict
        # -----------------------
 
        print("DATA SENSOR:", data)
 
        if sensor_id == "LED":
            led_id = data.get("led_id")
            state = data.get("state")
            if led_id is not None:
                try:
                    led_id = int(led_id)
                except:
                    led_id = None
            if led_id is not None:
                strip.flash_led(led_id - 1, (255, 255, 255))
                strip.show()
            return

        if sensor_id == "ACCELEROMETER" and REMOTE_ACCEL_LEDS:
            level = _extract_accel_level(data)
            if level is None:
                print("❌ Invalid accelerometer payload:", data)
                return
            level_range = _range_from_level(level)
            if level_range is not None:
                print("ACCEL level range:", level_range)
            _set_leds_by_level(level)
            return
        if sensor_id == "TEMPERATURE":
            temperature = data.get("temperature")
            humidty = data.get("humidity")
            if temperature > 37:
                strip.flash_led(110, (255,0,0))
                strip.show()
            if temperature < 37:
                strip.flash_led(110, (255,255,0))
                strip.show()
            return
 
        print("❓ Unknown sensor:", sensor_id)
        return
 
    # ----------------------------
    print("❓ Unknown message type:", mtype)
    return
 
 
def on_close():
    print("WS closed")

def send_sensor(sensor_id, value, receiver="ALL"):
    if not SEND_TO_SERVER:
        return
    msg = Message(
        message_type=MessageType.ENVOI.SENSOR,
        emitter=CLIENT_NAME,
        receiver=receiver,
        sensor_id=sensor_id,
        value=value,
    )
    ws.send(msg.to_json())
 
#ws://192.168.1.133:8765
#"ws://192.168.4.230:9000"
ws = WSClient(
    "ws://192.168.4.230:9000",
    on_message=on_message,
    on_connect=on_connect,
    on_close=on_close
)
 
def on_button_clicked(btn):
    print(btn.state.to_json())
    print(btn.state.pressed)
    print("clické")
    send_sensor(SensorId.BUTTON, btn.state.to_json())
 
def on_click_joystick(joystick:Joystick):
    print(joystick.state.to_json())
    print(joystick.state.pressed)
    print("clické joystick")
    send_sensor(SensorId.JOYSTICK, joystick.state.to_json())
 
def on_card_detected(scanner:Scanner):
    print("Carte détectée :", scanner.state.uid)
    send_sensor(SensorId.RFID, scanner.state.to_json())
def on_led_strip_changed(ledStrip:LedStrip):
    print("ledStrip :", ledStrip.state)
    if not SEND_LED_STATE:
        return
    payload = {
        "led_id": 0,
        "state": "on" if ledStrip.state.is_on else "off",
    }
    send_sensor(SensorId.LED, payload)
 
    
def on_light_changed(lightSensor:LightSensor):
    #strip.bar(lightSensor.state.percent, color=(255, 0, 0))
    send_sensor(SensorId.LIGHT, lightSensor.state.to_json())

def on_mpu_changed(mpu):
    state = mpu.state
    print(
        "ACC(g):", round(state.ax_g, 3), round(state.ay_g, 3), round(state.az_g, 3),
        "| GYRO(dps):", round(state.gx_dps, 1), round(state.gy_dps, 1), round(state.gz_dps, 1),
        "| TEMP:", round(state.temp_c, 2), "C"
    )
    def _axis_g():
        axis = (MPU_TILT_AXIS or "Y").upper()
        if axis == "X":
            g = state.ax_g
        elif axis == "Z":
            g = state.az_g
        else:
            g = state.ay_g
        return g * MPU_TILT_SIGN

    g_val = _axis_g()
    global _mpu_calib_sum, _mpu_calib_count, _mpu_axis_offset, _mpu_filtered_g, _mpu_calibrated
    if not _mpu_calibrated:
        _mpu_calib_sum += g_val
        _mpu_calib_count += 1
        if _mpu_calib_count >= MPU_CALIBRATE_SAMPLES:
            _mpu_axis_offset = _mpu_calib_sum / max(1, _mpu_calib_count)
            _mpu_calibrated = True
            _mpu_filtered_g = 0.0
            print("MPU calibrated, offset:", _mpu_axis_offset)
        return

    g_val = g_val - _mpu_axis_offset

    if SEND_MPU:
        raw_centered = int(abs(g_val * 16384.0))
        level = _accel_level_from_raw(raw_centered)
        if level is not None:
            send_sensor(SensorId.ACCELEROMETER, {"state": level})

    if not MPU_CONTROL_LEDS:
        return
    _update_leds_from_g(g_val, apply_filter=True)

def _axis_raw_from_state(state):
    axis = (MPU_TILT_AXIS or "Y").upper()
    if axis == "X":
        return state.ax
    if axis == "Z":
        return state.az
    return state.ay

def _accel_level_from_raw(raw_val):
    try:
        v = abs(int(raw_val))
    except Exception:
        return None
    # Table-driven mapping: [min, max) except last range is [min, max]
    for idx, (bounds, level) in enumerate(ACCEL_LEVEL_TABLE):
        min_v, max_v = bounds
        if idx < len(ACCEL_LEVEL_TABLE) - 1:
            if v >= min_v and v < max_v:
                return level
        else:
            if v >= min_v and v <= max_v:
                return level
    # Clamp to last level if above max
    return ACCEL_LEVEL_TABLE[-1][1]

def _extract_accel_level(data):
    # Accept direct int, string int, or dict {"state": n} / {"level": n}
    if isinstance(data, int):
        return data
    if isinstance(data, str):
        try:
            return int(data)
        except Exception:
            return None
    if isinstance(data, dict):
        if "state" in data:
            try:
                return int(data.get("state"))
            except Exception:
                return None
        if "level" in data:
            try:
                return int(data.get("level"))
            except Exception:
                return None
        # Backward-compat: x/y/z payload
        if "x" in data or "y" in data or "z" in data:
            raw = _axis_raw_from_payload(data)
            return _accel_level_from_raw(raw)
    return None

def _axis_raw_from_payload(data):
    try:
        ax = int(data.get("x", 0))
        ay = int(data.get("y", 0))
        az = int(data.get("z", 0))
    except Exception:
        return 0
    axis = (MPU_TILT_AXIS or "Y").upper()
    if axis == "X":
        return ax
    if axis == "Z":
        return az
    return ay

def _range_from_level(level):
    try:
        lvl = int(level)
    except Exception:
        return None
    for bounds, value in ACCEL_LEVEL_TABLE:
        if value == lvl:
            return bounds
    return None

def _set_leds_by_level(level):
    try:
        lvl = int(level)
    except Exception:
        return
    if lvl < 1:
        lvl = 1
    if lvl > 3:
        lvl = 3
    percent = int((lvl / 3.0) * 100)
    strip.bar(percent, color=(255, 0, 0))

def _update_leds_from_g(g_val, apply_filter=False):
    global _mpu_filtered_g, _mpu_last_leds

    if abs(g_val) < MPU_TILT_DEADZONE:
        g_val = 0.0

    if apply_filter:
        _mpu_filtered_g = _mpu_filtered_g + (MPU_FILTER_ALPHA * (g_val - _mpu_filtered_g))
        g_val = _mpu_filtered_g

    denom = (MPU_TILT_MAX_G - MPU_TILT_MIN_G) or 1.0
    ratio = (g_val - MPU_TILT_MIN_G) / denom
    if ratio < 0.0:
        ratio = 0.0
    if ratio > 1.0:
        ratio = 1.0
    if MPU_TILT_GAMMA and MPU_TILT_GAMMA != 1.0:
        ratio = ratio ** MPU_TILT_GAMMA

    count = strip.wiring.led_count
    n_on = int(round(ratio * count))
    if n_on < 0:
        n_on = 0
    if n_on > count:
        n_on = count

    if _mpu_last_leds is None or n_on != _mpu_last_leds:
        _mpu_last_leds = n_on
        percent = int((n_on * 100) / count) if count else 0
        strip.bar(percent, color=(255, 0, 0))
 
 
button = Button(ButtonWirings.default(), on_button_clicked)
joystick = Joystick(JoystickWirings.default(), on_clicked_button_function=on_click_joystick)
scanner = Scanner(ScannerWirings.default(), card_detected_fn=on_card_detected)
strip = LedStrip(LedStripWirings.default(), on_changed_fn=on_led_strip_changed)
light = LightSensor(LightSensorWirings.default(), on_changed_fn=on_light_changed)
mpu = MPU6050(MPU6050Wirings.default(), on_changed_fn=on_mpu_changed, read_interval_ms=200)
 
 
o = Orchestrator(verbose=False) \
    .add_sensor(button) \
    .add_sensor(joystick) \
    .add_sensor(scanner).add_sensor(light).add_sensor(mpu)
 
while True:
    for _ in range(10):  # évite boucle infinie
        if ws.poll() is None:
            break
 
 
    o.update()
    #strip.rainbow(duration_ms=30, brightness=0.2, speed=2.0, step=5)
 
    #strip.rainbow()  # boucle infinie (Ctrl+C pour arrêter)
 
    # ou pendant 5 secondes
    #strip.rainbow(duration_ms=5000, brightness=0.2, speed=2.0, step=5)
