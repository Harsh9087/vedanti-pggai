
from machine import Pin, I2C
from ssd1306 import SSD1306_I2C
from time import sleep

i2c = I2C(0, sda=Pin(0), scl=Pin(1), freq=100000)
oled = SSD1306_I2C(128, 64, i2c, addr=0x3C)

oled.fill(0)
oled.text("AI ROBOT", 32, 0)
oled.hline(0, 12, 128, 1)
oled.text("Servo  : OK", 0, 20)
oled.text("Motors : OK", 0, 35)
oled.text("OLED   : OK", 0, 50)
oled.show()

print("OLED test completed")
