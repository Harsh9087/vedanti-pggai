
from machine import Pin, I2S
import struct
import time
import gc

RATE = 16000
SECONDS = 3

gc.collect()

recording = bytearray(RATE * SECONDS * 2)
buffer = bytearray(1024)

mic = I2S(
    1,
    sck=Pin(14),
    ws=Pin(15),
    sd=Pin(16),
    mode=I2S.RX,
    bits=32,
    format=I2S.MONO,
    rate=RATE,
    ibuf=8192
)

position = 0

try:
    print("Get ready...")
    time.sleep(2)
    print("Speak now!")

    while position < len(recording):
        n = mic.readinto(buffer)

        for i in range(0, n - 3, 4):
            if position >= len(recording):
                break

            sample = struct.unpack_from("<i", buffer, i)[0]
            sample = sample >> 16

            struct.pack_into("<h", recording, position, sample)
            position += 2

    print("Recording completed:", position, "bytes")

finally:
    mic.deinit()

gc.collect()
time.sleep(1)

speaker = I2S(
    0,
    sck=Pin(10),
    ws=Pin(11),
    sd=Pin(12),
    mode=I2S.TX,
    bits=16,
    format=I2S.MONO,
    rate=RATE,
    ibuf=8192
)

try:
    print("Playing your recorded voice...")

    for i in range(0, position, 2048):
        speaker.write(recording[i:min(i + 2048, position)])

    time.sleep(1)
    print("Playback completed!")

finally:
    speaker.deinit()
