# realtime_infer_db_arduino.py
import json, time, collections, numpy as np, serial, pyodbc
from serial.tools import list_ports
import tensorflow as tf
from datetime import datetime

# === CONFIG ===
WINDOW, STRIDE, THRESHOLD, CONSEC = 100, 10, 0.6, 3
DEVICE_ID = 8  # CHANGE TO YOUR DeviceID FROM SSMS
PORT = "COM3"  # CHANGE TO YOUR ARDUINO PORT (e.g., /dev/cu.usbmodem1101)
BAUD_RATE = 115200
DB_INSERT_BATCH = 10

# === Load Model & Preprocessing ===
try:
    model = tf.keras.models.load_model("sensor_drowsy_model.keras", compile=False)
    pre = json.load(open("preprocess.json"))
    mean = np.array(pre["mean"], dtype=np.float32)
    scale = np.array(pre["scale"], dtype=np.float32)
except Exception as e:
    print(f"Model/Preprocess load failed: {e}")
    exit()

def zscore(x): return (x - mean) / (scale + 1e-8)

# === Database Connection ===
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
    print(f"DB Connection failed: {e}")
    exit()

# === Database Functions ===
sensor_buffer = []
def insert_sensor_reading(ir, ax, ay, az, gx, gy, gz, is_drowsy):
    timestamp = datetime.now()
    sensor_buffer.append((DEVICE_ID, timestamp, ir, ax, ay, az, gx, gy, gz, is_drowsy))
    if len(sensor_buffer) >= DB_INSERT_BATCH:
        cursor.executemany("""
            INSERT INTO SensorReading 
            (DeviceID, Timestamp, IR_Value, AccelX, AccelY, AccelZ, GyroX, GyroY, GyroZ, IsDrowsy)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, sensor_buffer)
        conn.commit()
        sensor_buffer.clear()

def insert_alert(is_drowsy, alert_type="ML_Drowsy", severity="High"):
    cursor.execute("SELECT TOP 1 ReadingID FROM SensorReading ORDER BY ReadingID DESC")
    row = cursor.fetchone()
    reading_id = row[0] if row else None
    cursor.execute("""
        INSERT INTO Alert (ReadingID, Timestamp, Type, Severity)
        VALUES (?, GETDATE(), ?, ?)
    """, (reading_id, alert_type, severity))
    conn.commit()

# === Serial Setup ===
try:
    ser = serial.Serial(PORT, BAUD_RATE, timeout=1)
    time.sleep(2)
    print(f"Connected to Arduino on {PORT}")
except Exception as e:
    print(f"Arduino connection failed: {e}")
    exit()

# === Main Loop ===
buf = collections.deque(maxlen=WINDOW)
streak = 0
count = 0

print("Running LIVE ARDUINO READINGS... Press Ctrl+C to stop.")
print("Watch SSMS: SELECT * FROM SensorReading ORDER BY Timestamp DESC")
try:
    while True:
        line = ser.readline().decode(errors="ignore").strip()
        if not line or "IR=" in line or "Baseline" in line:
            time.sleep(0.04)
            continue
        try:
            ir, ax, ay, az, gx, gy, gz = map(float, line.split(","))
        except:
            time.sleep(0.04)
            continue

        count += 1
        is_drowsy_pred = False

        # Log raw sensor data
        insert_sensor_reading(ir, ax, ay, az, gx, gy, gz, False)

        # AI Prediction
        buf.append([ir, ax, ay, az, gx, gy, gz])
        if len(buf) < WINDOW:
            print(f"Warming up... {len(buf)}/{WINDOW} | IR={ir:.1f} | Accel=({ax:.3f},{ay:.3f},{az:.3f}) | #{count}")
            time.sleep(0.04)
            continue

        X = np.stack(buf)[None, ...]
        X = zscore(X)
        p = float(model.predict(X, verbose=0)[0][0])
        is_drowsy_pred = p >= THRESHOLD
        streak = streak + 1 if is_drowsy_pred else 0

        # Update last reading with ML prediction
        if sensor_buffer:
            sensor_buffer[-1] = (
                sensor_buffer[-1][0], sensor_buffer[-1][1],
                sensor_buffer[-1][2], sensor_buffer[-1][3],
                sensor_buffer[-1][4], sensor_buffer[-1][5],
                sensor_buffer[-1][6], sensor_buffer[-1][7],
                sensor_buffer[-1][8], sensor_buffer[-1][9],
                1 if is_drowsy_pred else 0
            )

        if streak >= CONSEC:
            try:
                ser.write(b"A")
                insert_alert(is_drowsy_pred, alert_type="Buzzer+Vibration", severity="High")
                print(f"ALERT! DROWSY STREAK={streak} | p={p:.2f} | IR={ir:.1f} | #{count}")
                streak = 0
            except:
                pass
        else:
            print(f"p(drowsy)={p:.2f} {'DROWSY' if is_drowsy_pred else 'awake'} | IR={ir:.1f} | Accel=({ax:.3f},{ay:.3f},{az:.3f}) | #{count}")

        time.sleep(0.04)

except KeyboardInterrupt:
    print("\nStopped.")
finally:
    if sensor_buffer:
        cursor.executemany("""
            INSERT INTO SensorReading 
            (DeviceID, Timestamp, IR_Value, AccelX, AccelY, AccelZ, GyroX, GyroY, GyroZ, IsDrowsy)
        """, sensor_buffer)
        conn.commit()
    ser.close()
    conn.close()
    print("Connections closed.")