from machine import Pin, PWM
from time import sleep

servo = PWM(Pin(18))
servo.freq(50)

try:
    while True:
        print("Maximum position")
        servo.duty_ns(2200000)
        sleep(1)

        print("Minimum position")
        servo.duty_ns(800000)
        sleep(1)

finally:
    servo.deinit()
