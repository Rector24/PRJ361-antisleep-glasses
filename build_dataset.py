import glob, numpy as np, pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

WINDOW = 100   # 2s at 50Hz
STRIDE = 50    # 50% overlap
SENSORS = ["ir","ax","ay","az","gx","gy","gz"]

def load_all():
    files = sorted(glob.glob("session_*.csv"))
    if not files:
        raise SystemExit("No session_*.csv files found. Run simulate_data.py first.")
    frames = []
    for fn in files:
        df = pd.read_csv(fn)
        df["ir"] = pd.to_numeric(df["ir"], errors="coerce")
        for c in ["ax","ay","az","gx","gy","gz"]:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        df = df.dropna(subset=SENSORS+["label"])
        frames.append(df)
    return pd.concat(frames, ignore_index=True)

def windowize(df):
    X, y = [], []
    data = df[SENSORS].values.astype(np.float32)
    labels = df["label"].values
    N = len(df)
    for start in range(0, N - WINDOW + 1, STRIDE):
        end = start + WINDOW
        seg = data[start:end]
        lab = labels[start:end]
        vals, counts = np.unique(lab, return_counts=True)
        label = vals[np.argmax(counts)]
        if label not in ("awake","drowsy"): continue
        X.append(seg)
        y.append(1 if label=="drowsy" else 0)
    return np.array(X, dtype=np.float32), np.array(y, dtype=np.int64)

def main():
    df = load_all()
    X, y = windowize(df)
    print(f"Windows: {X.shape}, Labels: {y.shape}, drowsy ratio: {y.mean():.3f}")
    Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)

    scaler = StandardScaler()
    Ntr, T, C = Xtr.shape
    Xtr2 = Xtr.reshape(-1, C)
    Xte2 = Xte.reshape(-1, C)
    scaler.fit(Xtr2)
    Xtr = scaler.transform(Xtr2).reshape(Ntr, T, C)
    Xte = scaler.transform(Xte2).reshape(Xte.shape[0], T, C)

    np.savez("dataset_windows.npz", Xtr=Xtr, Xte=Xte, ytr=ytr, yte=yte,
             mean=scaler.mean_, scale=scaler.scale_, sensors=np.array(SENSORS))
    print("Saved dataset_windows.npz")

if __name__ == "__main__":
    main()
