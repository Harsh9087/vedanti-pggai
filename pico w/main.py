# Vedanti Live Robot Main Firmware (Raspberry Pi Pico W)
import gc
import ujson as json
import network
import rp2
from time import sleep_ms

import config
from hal import AudioIO, DeveloperOLED, HandServo, MotorBase
from ws_client import OP_BIN, OP_CLOSE, OP_TEXT, WebSocketClient


def connect_wifi(oled):
    rp2.country("IN")
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    try:
        wlan.config(pm=0xA11140)
    except Exception:
        pass
    if wlan.isconnected():
        ip = wlan.ifconfig()[0]
        oled.show("WIFI CONNECTED", ip, "CONNECTING VPS")
        return wlan

    oled.show("CONNECTING WIFI", config.WIFI_SSID[:16], "PLEASE WAIT...")
    wlan.connect(config.WIFI_SSID, config.WIFI_PASSWORD)

    retries = 0
    while not wlan.isconnected():
        sleep_ms(500)
        retries += 1
        if retries > 40:
            raise OSError("Wi-Fi timeout (st={})".format(wlan.status()))

    ip = wlan.ifconfig()[0]
    print("Wi-Fi connected:", ip)
    oled.show("WIFI OK", ip, "CONNECTING VPS")
    return wlan


def build_ws_url():
    sep = "&" if "?" in config.BACKEND_WS_URL else "?"
    return "{}{}token={}".format(
        config.BACKEND_WS_URL, sep, config.ROBOT_AUTH_TOKEN
    )


def handle_control_message(msg, motors, servo, oled):
    msg_type = msg.get("type")

    if msg_type == "oled":
        oled.show(
            msg.get("line1", ""),
            msg.get("line2", ""),
            msg.get("line3", ""),
        )
        return None

    if msg_type == "tts_start":
        lang = msg.get("language", "").upper()
        oled.show("[ SPEAKING... ]", "LANG: " + lang, "AUDIO OUTPUT")
        return "speaking_start"

    if msg_type == "tts_end":
        oled.show("[ LISTENING ]", "READY FOR VOICE", "")
        return "speaking_end"

    if msg_type == "action":
        action = msg.get("action")
        speed = int(msg.get("speed", 35))
        duration_ms = int(msg.get("duration_ms", 1800))

        if action == "handshake":
            servo.trigger_handshake()
        elif action == "move_forward":
            motors.move(speed, speed, duration_ms)
        elif action == "move_backward":
            motors.move(-speed, -speed, duration_ms)
        elif action == "turn_left":
            motors.move(-speed, speed, duration_ms)
        elif action == "turn_right":
            motors.move(speed, -speed, duration_ms)
        elif action == "stop":
            motors.stop()

    return None


def run():
    oled = DeveloperOLED()
    motors = MotorBase()
    servo = HandServo()
    audio = AudioIO()

    is_speaking = False

    try:
        while True:
            ws = None
            try:
                connect_wifi(oled)
                ws = WebSocketClient(build_ws_url())
                ws.connect(timeout_s=10)
                print("Connected to Vedanti VPS backend")
                oled.show("[ LISTENING ]", "VPS CONNECTED", "READY FOR VOICE")
                is_speaking = False
                gc.collect()

                while True:
                    motors.tick()
                    servo.tick()

                    # Process all pending incoming frames (commands & TTS audio)
                    while ws.has_data(0):
                        opcode, payload = ws.recv_frame()
                        if opcode == OP_CLOSE:
                            raise OSError("Server closed WebSocket")
                        elif opcode == OP_BIN:
                            audio.play_pcm16(payload)
                        elif opcode == OP_TEXT:
                            try:
                                msg = json.loads(payload.decode("utf-8"))
                                event = handle_control_message(
                                    msg, motors, servo, oled
                                )
                                if event == "speaking_start":
                                    is_speaking = True
                                    audio.start_speaking()
                                elif event == "speaking_end":
                                    audio.stop_speaking()
                                    is_speaking = False
                            except Exception as exc:
                                print("JSON handler error:", exc)

                    # Stream live microphone audio only when Vedanti is not speaking
                    if not is_speaking:
                        pcm_frame = audio.read_pcm16_frame()
                        if pcm_frame:
                            ws.send_binary(pcm_frame)
                    else:
                        sleep_ms(10)

            except Exception as exc:
                print("Session error:", exc)
                motors.stop()
                if is_speaking:
                    audio.stop_speaking()
                is_speaking = False
                oled.show("RECONNECTING", str(exc)[:16], "RETRYING...")
                if ws:
                    ws.close()
                gc.collect()
                sleep_ms(500)

    finally:
        motors.stop()
        servo.deinit()
        audio.deinit()
        oled.show("VEDANTI HALTED", "MOTORS SAFE", "")


if __name__ == "__main__":
    run()
