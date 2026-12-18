# Vedanti Pico W Configuration Template
# Copy this file to `pico w/config.py` and fill in your Wi-Fi and VPS details.

WIFI_SSID = "YOUR_2_4GHZ_WIFI_SSID"
WIFI_PASSWORD = "YOUR_WIFI_PASSWORD"

# BigRock VPS without TLS: "ws://YOUR_BIGROCK_VPS_IP:8000/ws/robot"
# BigRock VPS with Nginx TLS: "wss://vedanti.yourschool.in/ws/robot"
BACKEND_WS_URL = "ws://YOUR_BIGROCK_VPS_IP:8000/ws/robot"
ROBOT_AUTH_TOKEN = "vedanti-robot-secret-change-me"

# Audio configuration (matches microphone.py and speaker.py)
SAMPLE_RATE = 16000
I2S_MIC_ID = 1
MIC_SCK_PIN = 14
MIC_WS_PIN = 15
MIC_SD_PIN = 16

I2S_SPK_ID = 0
SPK_SCK_PIN = 10
SPK_WS_PIN = 11
SPK_SD_PIN = 12

# Developer OLED (SSD1306 128x64 I2C0)
OLED_I2C_ID = 0
OLED_SDA_PIN = 0
OLED_SCL_PIN = 1
OLED_ADDR = 0x3C

# 4-Motor base pins (matches motor.py)
MOTOR_ENABLE_PINS = (6, 7, 8, 9)
MOTOR_LF_PIN = 2
MOTOR_LR_PIN = 3
MOTOR_RF_PIN = 4
MOTOR_RR_PIN = 5

# Hand Servo (matches servo.py)
SERVO_PIN = 18
SERVO_REST_NS = 800000
SERVO_HIGH_NS = 2100000
SERVO_MID_NS = 1500000
