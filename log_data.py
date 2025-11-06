import sys, csv, time, serial
from datetime import datetime
from serial.tools import list_ports

def auto_port():
    ports = list(list_ports.comports())
    for p in ports:
        # Prefer boards that look like Arduino
        if "Arduino" in p.description or "usbmodem" in p.device:
            return p.device
    return ports[0].device if ports else None

def main():
    # --- Choose serial port ---
    # Option A: auto-detect (default)
    port = auto_port()
    # Option B: hardcode your port by uncommenting the next line and replacing with your value:
    # port = "/dev/cu.usbmodem1101"

    if not port:
        print("No serial ports found. Plug your board and close Arduino Serial Monitor.")
        sys.exit(1)

    print("Using port:", port)
    ser = serial.Serial(port, 115200, timeout=1)
    time.sleep(0.5)

    # --- Ask user for label and duration ---
    label = input("Label for this recording (awake/drowsy): ").strip().lower()
    try:
        duration = int(input("Duration in seconds (e.g., 60): ").strip())
    except:
        duration = 60

    fname = f"log_{label}_{int(time.time())}.csv"
    print(f"Recording {duration}s to {fname} ... (Ctrl+C to abort)")

    with open(fname, "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["ts","ir","ax","ay","az","gx","gy","gz","label"])
        start = time.time()
        while time.time() - start < duration:
            line = ser.readline().decode(errors="ignore").strip()
            if not line: 
                continue
            parts = line.split(",")
            if len(parts) != 7:
                # Expecting exactly 7 numbers: ir,ax,ay,az,gx,gy,gz
                continue
            try:
                ir, ax, ay, az, gx, gy, gz = map(float, parts)
            except:
                continue
            wr.writerow([round(time.time()-start,3), ir, ax, ay, az, gx, gy, gz, label])

    ser.close()
    print("Saved:", fname)

if __name__ == "__main__":
    main()
