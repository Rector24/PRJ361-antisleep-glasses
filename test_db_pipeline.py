# test_db_pipeline.py
import time
import serial
import pyodbc
from datetime import datetime
from serial.tools import list_ports

# === CONFIG ===
DEVICE_ID = 6  # CHANGE TO YOUR DeviceID FROM SSMS (e.g., 8)
SERIAL_PORT = None  # Auto-detect or hardcode, e.g., "COM4"
BAUD_RATE = 115200
INSERT_INTERVAL = 0.04  # Match Arduino’s 40ms (~25Hz)

# === AUTO-DETECT SERIAL PORT ===
def auto_port():
    ports = list(list_ports.comports())
    for p in ports:
        if "Arduino" in p.description or "usbmodem" in p.device:
            return p.device
    return ports[0].device if ports else None

# === DATABASE CONNECTION ===
try:
    conn = pyodbc.connect(
        'DRIVER={ODBC Driver 17 for SQL Server};'
        'SERVER=localhost\\SQLEXPRESS;'
        'DATABASE=AntiSleepIOTDB;'
        'Trusted_Connection=yes;'
        'Connect Timeout=10;'
    )
    cursor = conn.cursor()
    print("Connected to SQL Server!")
except Exception as e:
    print(f"Connection failed: {e}")
    exit()

# === SERIAL SETUP ===
SERIAL_PORT = auto_port() or input("Enter Arduino port (e.g., COM4): ").strip()
try:
    ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
    time.sleep(2)
    print(f"Connected to Arduino on {SERIAL_PORT}")
except Exception as e:
    print(f"Serial connection failed: {e}")
    conn.close()
    exit()

# === MAIN LOOP ===
print("Starting live Arduino → DB pipeline...")
print("Watch SSMS: SELECT * FROM SensorReading ORDER BY Timestamp DESC")
count = 0
try:
    while True:
        line = ser.readline().decode('utf-8', errors='ignore').strip()
        if not line:
            continue

        try:
            parts = line.split()
            ir_val = None
            pitch_ema = None
            head_down = None

            for part in parts:
                if part.startswith("IR="):
                    ir_val = int(float(part.split("=")[1]))
                elif part.startswith("pitchEMA="):
                    pitch_ema = float(part.split("=")[1])
                elif part.startswith("headDownNow="):
                    head_down = 1 if part.split("=")[1] == "1" else 0

            if ir_val is None or pitch_ema is None or head_down is None:
                print("Incomplete data, skipping...")
                continue

            timestamp = datetime.now()
            cursor.execute("""
                INSERT INTO SensorReading 
                (DeviceID, Timestamp, IR_Value, PitchEMA, HeadDown, IsDrowsy)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (DEVICE_ID, timestamp, ir_val, pitch_ema, head_down, 0))

            conn.commit()
            count += 1
            print(f"Inserted #{count} | IR={ir_val} | PitchEMA={pitch_ema:.2f} | HeadDown={head_down}")

        except Exception as e:
            print(f"Error parsing/inserting: {e}")
            continue

        time.sleep(INSERT_INTERVAL)

except KeyboardInterrupt:
    print("\nStopped by user.")
finally:
    ser.close()
    conn.close()
    print("Connections closed.")