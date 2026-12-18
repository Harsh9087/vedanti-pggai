
from machine import Pin, PWM
from time import sleep

# Enable pins - initially disabled
enables = [Pin(p, Pin.OUT, value=0)
           for p in (6, 7, 8, 9)]

# Left motor driver
LF = PWM(Pin(2))
LR = PWM(Pin(3))

# Right motor driver
RF = PWM(Pin(4))
RR = PWM(Pin(5))

for pin in (LF, LR, RF, RR):
    pin.freq(1000)
    pin.duty_u16(0)

def stop():
    for pin in (LF, LR, RF, RR):
        pin.duty_u16(0)
    sleep(0.5)

def drive(forward, reverse, speed):
    forward.duty_u16(0)
    reverse.duty_u16(0)

    duty = int(min(abs(speed), 100) * 65535 / 100)

    if speed > 0:
        forward.duty_u16(duty)
    elif speed < 0:
        reverse.duty_u16(duty)

def move(left, right):
    stop()
    drive(LF, LR, left)
    drive(RF, RR, right)

try:
    for pin in enables:
        pin.value(1)

    print("Left motors forward")
    move(30, 0)
    sleep(2)
    stop()

    print("Left motors reverse")
    move(-30, 0)
    sleep(2)
    stop()

    print("Right motors forward")
    move(0, 30)
    sleep(2)
    stop()

    print("Right motors reverse")
    move(0, -30)
    sleep(2)
    stop()

    print("All motors forward")
    move(30, 30)
    sleep(2)
    stop()

    print("All motors backward")
    move(-30, -30)
    sleep(2)

finally:
    for pin in enables:
        pin.value(0)
    stop()
    print("Test completed. Motors stopped.")
