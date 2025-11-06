import json, time, collections, numpy as np, serial
from serial.tools import list_ports
import tensorflow as tf

# Configuration
WINDOW = 100          # samples per prediction window (~2s at 50 Hz)
STRIDE = 10           # keep but unused (we predict every frame)
THRESHOLD = 0.65
CONSEC = 2         # consecutive drowsy windows before buzzer
CLIP_Z = 3.0          # clip z-scores to [-CLIP_Z, CLIP_Z]

# Auto-detect Arduino port
def auto_port():
    ports = list(list_ports.comports())
    for p in ports:
        if "Arduino" in p.description or "usbmodem" in p.device:
            return p.device
    return ports[0].device if ports else None

# Load model and preprocessing
model = tf.keras.models.load_model("sensor_drowsy_model.keras", compile=False)
pre = json.load(open("preprocess.json"))
mean = np.array(pre["mean"], dtype=np.float32)
scale = np.array(pre["scale"], dtype=np.float32)

# z-score helper
def zscore(x):
    return (x - mean) / (scale + 1e-8)

# Connect to Arduino
port = auto_port() or input("Enter port (e.g., /dev/cu.usbmodem1101): ").strip()
ser = serial.Serial(port, 115200, timeout=1)

buf = collections.deque(maxlen=WINDOW)
streak = 0
print("Running… Ctrl+C to exit.")

try:
    while True:
        line = ser.readline().decode(errors="ignore").strip()
        if not line:
            continue

        # Accept either single IR or 7-field CSV; in both cases, we IGNORE IMU and feed training means
        parts = line.split(",")
        try:
            if len(parts) == 1:
                ir = float(parts[0])
            elif len(parts) == 7:
                ir = float(parts[0])  # ax..gz will be neutralized below
            else:
                continue
        except:
            continue

        # Neutralize IMU channels by setting them to training means
        ax, ay, az, gx, gy, gz = mean[1], mean[2], mean[3], mean[4], mean[5], mean[6]

        # Build the feature row and window
        buf.append([ir, ax, ay, az, gx, gy, gz])
        if len(buf) < WINDOW:
            continue

        # Prepare window and standardize
        X = np.stack(buf)[None, ...]    # (1, T, 7)
        X = zscore(X)

        # Clip extreme z-scores to avoid saturating the network when live ranges differ
        X = np.clip(X, -CLIP_Z, CLIP_Z)

        # Predict drowsiness
        p = float(model.predict(X, verbose=0)[0][0])
        is_drowsy = p >= THRESHOLD
        streak = streak + 1 if is_drowsy else 0

        # Trigger buzzer on Arduino if drowsy for CONSEC consecutive windows
        if streak >= CONSEC:
            try:
                ser.write(b"A")
            except:
                pass
            streak = 0

        # Optional quick debug: show last IR raw and its z-score
        print("IR raw/z:", buf[-1][0], float(X[0, -1, 0]))

        print(f"p(drowsy)={p:.2f}  {'DROWSY' if is_drowsy else 'awake'}  streak={streak}")

except KeyboardInterrupt:
    pass
finally:
    ser.close()
