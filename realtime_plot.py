import time, json, collections, numpy as np, tensorflow as tf
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation

WINDOW, STRIDE, THRESHOLD, FPS = 100, 10, 0.6, 50

def gen_stream(fps=50):
    while True:
        for label, secs in [("awake",10), ("drowsy",10)]:
            n = secs * fps
            t = np.arange(n)/fps
            ir = 520 + 15*np.sin(2*np.pi*0.5*t) + np.random.normal(0, 5, n)
            ax = 0.05*np.sin(2*np.pi*0.3*t) + np.random.normal(0, 0.02, n)
            ay = 0.05*np.sin(2*np.pi*0.25*t) + np.random.normal(0, 0.02, n)
            az = 9.81 + 0.05*np.sin(2*np.pi*0.2*t) + np.random.normal(0, 0.03, n)
            gx = np.random.normal(0, 0.01, n)
            gy = np.random.normal(0, 0.01, n)
            gz = np.random.normal(0, 0.01, n)
            if label == "drowsy":
                for start in range(0, n, int(3*fps)):
                    L = np.random.randint(int(0.7*fps), int(1.2*fps))
                    ir[start:start+L] -= np.random.uniform(80, 150)
                ax += 0.25*np.sin(2*np.pi*0.1*t)
                ay += 0.2*np.sin(2*np.pi*0.1*t)
                gx += 0.05*np.sin(2*np.pi*0.1*t)
                gy += 0.05*np.sin(2*np.pi*0.1*t)
            for i in range(n):
                yield np.array([ir[i], ax[i], ay[i], az[i], gx[i], gy[i], gz[i]], dtype=np.float32), label
                time.sleep(1/fps)

def zscore(x, mean, scale): return (x - mean) / (scale + 1e-8)

model = tf.keras.models.load_model("sensor_drowsy_model.keras", compile=False)
pre = json.load(open("preprocess.json"))
mean = np.array(pre["mean"], dtype=np.float32)
scale = np.array(pre["scale"], dtype=np.float32)

buf = collections.deque(maxlen=WINDOW)
stream = gen_stream(FPS)

probs, labels, times = [], [], []

fig, ax = plt.subplots()
(line_prob,) = ax.plot([], [], label="p(drowsy)")
ax.axhline(THRESHOLD, linestyle="--", label="threshold")
ax.set_ylim(0,1); ax.set_xlim(0, 500); ax.set_xlabel("time"); ax.set_ylabel("prob"); ax.legend()

def update(_):
    sample, label = next(stream)
    buf.append(sample)

    # Only predict once the buffer is full; after that, predict every frame.
    if len(buf) == WINDOW:
        X = np.stack(buf)[None, ...]
        X = zscore(X, mean, scale)
        p = float(model.predict(X, verbose=0)[0][0])
    else:
        p = 0.0  # warming up

    probs.append(p)
    labels.append(label)
    times.append(len(probs))

    # keep plot window manageable
    if len(probs) > 500:
        probs.pop(0); labels.pop(0); times.pop(0)

    line_prob.set_data(times, probs)
    ax.set_xlim(times[0], times[-1])
    ax.set_title(f"current: {label}  p(drowsy)={p:.2f}")

    # 🚫 DO NOT pop from buf here; deque(maxlen=WINDOW) auto-slides the window
    return (line_prob,)

ani = FuncAnimation(fig, update, interval=20, blit=True)
plt.show()
