import csv, numpy as np
from datetime import datetime

FPS = 50
TSCALE = 1000

def gen_segment(label, seconds):
    n = int(seconds * FPS)
    t = np.arange(n) / FPS

    ir = 520 + 15*np.sin(2*np.pi*0.5*t) + np.random.normal(0, 5, size=n)
    ax = 0.05*np.sin(2*np.pi*0.3*t) + np.random.normal(0, 0.02, n)
    ay = 0.05*np.sin(2*np.pi*0.25*t) + np.random.normal(0, 0.02, n)
    az = 9.81 + 0.05*np.sin(2*np.pi*0.2*t) + np.random.normal(0, 0.03, n)
    gx = 0.01*np.sin(2*np.pi*0.2*t) + np.random.normal(0, 0.005, n)
    gy = 0.01*np.sin(2*np.pi*0.2*t) + np.random.normal(0, 0.005, n)
    gz = 0.01*np.sin(2*np.pi*0.2*t) + np.random.normal(0, 0.005, n)

    if label == "drowsy":
        for start in range(0, n, int(3*FPS)):
            L = np.random.randint(int(0.7*FPS), int(1.5*FPS))
            ir[start:start+L] -= np.random.uniform(80, 150)
        ax += 0.25*np.sin(2*np.pi*0.1*t)
        ay += 0.20*np.sin(2*np.pi*0.1*t)
        gx += 0.05*np.sin(2*np.pi*0.1*t)
        gy += 0.05*np.sin(2*np.pi*0.1*t)

    return ir, ax, ay, az, gx, gy, gz

def write_csv(fname, blocks):
    with open(fname, "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["ts","ir","ax","ay","az","gx","gy","gz","label"])
        ts = 0
        for label, secs in blocks:
            ir, ax, ay, az, gx, gy, gz = gen_segment(label, secs)
            for i in range(len(ir)):
                wr.writerow([ts, ir[i], ax[i], ay[i], az[i], gx[i], gy[i], gz[i], label])
                ts += int(TSCALE/FPS)

if __name__ == "__main__":
    fname = f"session_sim_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    plan = [("awake",20),("drowsy",20),("awake",20),("drowsy",20),("awake",20),("drowsy",20)]
    write_csv(fname, plan)
    print("Wrote", fname)
