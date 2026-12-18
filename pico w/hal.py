# Hardware Abstraction Layer for Vedanti Robot (Raspberry Pi Pico W)
import struct
import micropython
from time import ticks_ms, ticks_add, ticks_diff, sleep_ms
from machine import I2S, PWM, Pin, SoftI2C

import config
from ssd1306 import SSD1306_I2C


class DeveloperOLED:
    def __init__(self):
        self.oled = None
        self._init_oled(retries=2)

    def _init_oled(self, retries=1):
        for _ in range(retries):
            try:
                i2c = SoftI2C(
                    scl=Pin(config.OLED_SCL_PIN),
                    sda=Pin(config.OLED_SDA_PIN),
                    freq=400000,
                    timeout=50000,
                )
                self.oled = SSD1306_I2C(128, 64, i2c, addr=config.OLED_ADDR)
                self.show("[ BOOTING ]", "OLED READY", "CONNECTING...")
                return True
            except Exception as exc:
                print("OLED init retry:", exc)
                self.oled = None
                sleep_ms(50)
        return False

    def show(self, line1="", line2="", line3=""):
        if self.oled is None:
            if not self._init_oled(retries=1):
                return
        try:
            self.oled.fill(0)
            self.oled.text("VEDANTI AI", 24, 0)
            self.oled.hline(0, 12, 128, 1)
            self.oled.text(str(line1)[:16], 0, 20)
            self.oled.text(str(line2)[:16], 0, 35)
            self.oled.text(str(line3)[:16], 0, 50)
            self.oled.show()
        except Exception:
            self.oled = None


class MotorBase:
    def __init__(self):
        self.enables = [Pin(p, Pin.OUT, value=0) for p in config.MOTOR_ENABLE_PINS]
        self.LF = PWM(Pin(config.MOTOR_LF_PIN))
        self.LR = PWM(Pin(config.MOTOR_LR_PIN))
        self.RF = PWM(Pin(config.MOTOR_RF_PIN))
        self.RR = PWM(Pin(config.MOTOR_RR_PIN))
        for pin in (self.LF, self.LR, self.RF, self.RR):
            pin.freq(1000)
            pin.duty_u16(0)

        self._moving = False
        self._stop_at_ms = 0

    def _drive_pair(self, fwd_pin, rev_pin, speed):
        fwd_pin.duty_u16(0)
        rev_pin.duty_u16(0)
        duty = int(min(abs(speed), 100) * 65535 / 100)
        if speed > 0:
            fwd_pin.duty_u16(duty)
        elif speed < 0:
            rev_pin.duty_u16(duty)

    def move(self, left_speed, right_speed, duration_ms=1800):
        for pin in self.enables:
            pin.value(1)
        self._drive_pair(self.LF, self.LR, left_speed)
        self._drive_pair(self.RF, self.RR, right_speed)
        self._moving = True
        self._stop_at_ms = ticks_add(ticks_ms(), duration_ms)

    def stop(self):
        for pin in (self.LF, self.LR, self.RF, self.RR):
            pin.duty_u16(0)
        for pin in self.enables:
            pin.value(0)
        self._moving = False

    def tick(self):
        if self._moving and ticks_diff(ticks_ms(), self._stop_at_ms) >= 0:
            self.stop()


class HandServo:
    def __init__(self):
        self.servo = PWM(Pin(config.SERVO_PIN))
        self.servo.freq(50)
        self.servo.duty_ns(config.SERVO_REST_NS)
        self._steps = []
        self._next_step_ms = 0

    def trigger_handshake(self):
        # Non-blocking wave sequence: raise -> wave twice -> return to rest
        self._steps = [
            (config.SERVO_HIGH_NS, 350),
            (config.SERVO_MID_NS, 300),
            (config.SERVO_HIGH_NS, 300),
            (config.SERVO_MID_NS, 300),
            (config.SERVO_HIGH_NS, 300),
            (config.SERVO_REST_NS, 300),
        ]
        self._next_step_ms = ticks_ms()

    def tick(self):
        if not self._steps:
            return
        if ticks_diff(ticks_ms(), self._next_step_ms) >= 0:
            duty_ns, hold_ms = self._steps.pop(0)
            self.servo.duty_ns(duty_ns)
            self._next_step_ms = ticks_add(ticks_ms(), hold_ms)

    def deinit(self):
        self.servo.duty_ns(config.SERVO_REST_NS)
        sleep_ms(200)
        self.servo.deinit()


@micropython.viper
def _downshift_32_to_16(src: ptr16, dst: ptr16, count: int):
    for i in range(count):
        dst[i] = src[2 * i + 1]


class AudioIO:
    """Half-duplex I2S audio manager (RP2040 runs one I2S block cleanly at a time)."""

    def __init__(self):
        self.mic = None
        self.speaker = None
        # 4096 bytes of 32-bit I2S -> 1024 samples -> 2048 bytes 16-bit PCM (64ms)
        self._rx_buf = bytearray(4096)
        self._pcm_buf = bytearray(2048)
        self._silence = bytes(2048)
        self.start_listening()

    def start_listening(self):
        if self.speaker is not None:
            try:
                self.speaker.deinit()
            except Exception:
                pass
            self.speaker = None
        if self.mic is None:
            self.mic = I2S(
                config.I2S_MIC_ID,
                sck=Pin(config.MIC_SCK_PIN),
                ws=Pin(config.MIC_WS_PIN),
                sd=Pin(config.MIC_SD_PIN),
                mode=I2S.RX,
                bits=32,
                format=I2S.MONO,
                rate=config.SAMPLE_RATE,
                ibuf=32768,
            )
            # Discard initial ~500ms I2S MEMS startup DC ramp
            for _ in range(8):
                self.mic.readinto(self._rx_buf)

    def start_speaking(self):
        if self.mic is not None:
            try:
                self.mic.deinit()
            except Exception:
                pass
            self.mic = None
        if self.speaker is None:
            self.speaker = I2S(
                config.I2S_SPK_ID,
                sck=Pin(config.SPK_SCK_PIN),
                ws=Pin(config.SPK_WS_PIN),
                sd=Pin(config.SPK_SD_PIN),
                mode=I2S.TX,
                bits=16,
                format=I2S.MONO,
                rate=config.SAMPLE_RATE,
                ibuf=8192,
            )

    def stop_speaking(self):
        if self.speaker is not None:
            try:
                self.speaker.write(self._silence)
                sleep_ms(120)
                self.speaker.deinit()
            except Exception:
                pass
            self.speaker = None
        self.start_listening()

    def read_pcm16_frame(self):
        if self.mic is None:
            return None
        n = self.mic.readinto(self._rx_buf)
        if not n or n < 4:
            return None
        samples = n // 4
        _downshift_32_to_16(self._rx_buf, self._pcm_buf, samples)
        out_bytes = samples * 2
        if out_bytes == len(self._pcm_buf):
            return self._pcm_buf
        return memoryview(self._pcm_buf)[:out_bytes]

    def play_pcm16(self, pcm_bytes):
        if self.speaker is not None and pcm_bytes:
            self.speaker.write(pcm_bytes)

    def deinit(self):
        if self.mic is not None:
            try:
                self.mic.deinit()
            except Exception:
                pass
            self.mic = None
        if self.speaker is not None:
            try:
                self.speaker.deinit()
            except Exception:
                pass
            self.speaker = None
