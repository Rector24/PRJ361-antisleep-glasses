# realtime_infer_db.py
import json
import time
import collections
import numpy as np
import serial
import pyodbc
import tensorflow as tf
from datetime import datetime
from serial.tools import list_ports

# === CONFIG ===
WINDOW, STRIDE, THRESHOLD, CONSEC = 100, 10, 0.6, 3
DEVICE_ID = 6  # CHANGE TO YOUR Arduino_Glasses DeviceID
SERIAL_PORT = None  # Set below or hardcode, e.g., "COM3"
BAUD_RATE = 115200
DB_INSERT_BATCH = 10  # Batch inserts for efficiency

# === LOAD AI MODEL ===
model = tf.keras.models.load_model("sensor_drowsy_model.keras", compile=False)
pre = json.load(open("preprocess.json"))
mean = np.array(pre["mean"], dtype=np.float32)
scale = np.array(pre["scale"], dtype=np.float32)

def zscore(x): return (x - mean) / (scale + 1e-8)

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
def auto_port():
    ports = list(list_ports.comports())
    for p in ports:
        if "Arduino" in p.description or "usbmodem" in p.device:
            return p.device
    return ports[0].device if ports else None

SERIAL_PORT = auto_port() or input("Enter Arduino port (e.g., COM3): ").strip()
try:
    ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
    time.sleep(2)
    print(f"Connected to Arduino on {SERIAL_PORT}")
except Exception as e:
    print(f"Serial connection failed: {e}")
    conn.close()
    exit()

# === BUFFER & ALERTS ===
buf = collections.deque(maxlen=WINDOW)
sensor_buffer = []
streak = 0

def insert_sensor_reading(ir_val, pitch_ema, head_down, is_drowsy):
    timestamp = datetime.now()
    sensor_buffer.append((DEVICE_ID, timestamp, ir_val, pitch_ema, head_down, is_drowsy))
    
    if len(sensor_buffer) >= DB_INSERT_BATCH:
        cursor.executemany("""
            INSERT INTO SensorReading 
            (DeviceID, Timestamp, IR_Value, PitchEMA, HeadDown, IsDrowsy)
            VALUES (?, ?, ?, ?, ?, ?)
        """, sensor_buffer)
        conn.commit()
        sensor_buffer.clear()

def insert_alert():
    cursor.execute("""
        INSERT INTO Alert (ReadingID, Timestamp, Type, Severity)
        SELECT TOP 1 ReadingID, GETDATE(), 'ML_Drowsy', 'High'
        FROM SensorReading 
        WHERE DeviceID = ? AND IsDrowsy = 1
        ORDER BY ReadingID DESC
    """, (DEVICE_ID,))
    conn.commit()

# === MAIN LOOP ===
print("Starting Arduino → AI → DB pipeline...")
print("Watch SSMS: SELECT * FROM SensorReading ORDER BY Timestamp DESC")
print("Watch VS Code for AI predictions + alerts")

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
                continue

            # Simulate 7-sensor input for AI compatibility
            sensor_data = [ir_val, 0.0, 0.0, 9.81, 0.0, 0.0, 0.0]  # Fill missing ax,ay,az,gx,gy,gz
            buf.append(sensor_data)
            insert_sensor_reading(ir_val, pitch_ema, head_down, 0)  # Default IsDrowsy=0

            if len(buf) < WINDOW:
                print(f"Warming up... {len(buf)}/{WINDOW}")
                continue

            X = np.stack(buf)[None, ...]
            X = zscore(X)
            p = float(model.predict(X, verbose=0)[0][0])
            is_drowsy = p >= THRESHOLD
            streak = streak + 1 if is_drowsy else 0

            # Update last buffered reading with AI prediction
            if sensor_buffer:
                sensor_buffer[-1] = (
                    sensor_buffer[-1][0], sensor_buffer[-1][1],
                    sensor_buffer[-1][2], sensor_buffer[-1][3],
                    sensor_buffer[-1][4], 1 if is_drowsy else 0
                )

            if streak >= CONSEC:
                insert_alert()
                print(f"ALERT! DROWSY DETECTED | p={p:.2f} | streak={streak}")
                streak = 0
            else:
                print(f"Inserted #{count} | IR={ir_val} | PitchEMA={pitch_ema:.2f} | p(drowsy)={p:.2f} | {'DROWSY' if is_drowsy else 'awake'}")

            count += 1

        except Exception as e:
            print(f"Error parsing/processing: {e}")
            continue

except KeyboardInterrupt:
    print("\nStopped by user.")
finally:
    if sensor_buffer:
        cursor.executemany("""
            INSERT INTO SensorReading 
            (DeviceID, Timestamp, IR_Value, PitchEMA, HeadDown, IsDrowsy)
            VALUES (?, ?, ?, ?, ?, ?)
        """, sensor_buffer)
        conn.commit()
    ser.close()
    conn.close()
    print("Connections closed.")