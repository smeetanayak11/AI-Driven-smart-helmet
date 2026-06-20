import serial

ser = serial.Serial("COM9",115200,timeout=1)

while True:
    print(ser.readline().decode(errors="ignore").strip())