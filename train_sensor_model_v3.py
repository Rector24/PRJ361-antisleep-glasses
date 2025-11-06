import json, numpy as np, tensorflow as tf
from tensorflow.keras import layers, models
from sklearn.metrics import classification_report, confusion_matrix
from collections import Counter

DROPOUT = 0.25

def build_model(T, C):
    inputs = layers.Input(shape=(T, C))
    x = layers.Conv1D(64, 5, padding="same", activation="relu")(inputs)
    x = layers.BatchNormalization()(x)
    x = layers.MaxPooling1D(2)(x)

    x = layers.Conv1D(96, 5, padding="same", activation="relu")(x)
    x = layers.BatchNormalization()(x)
    x = layers.MaxPooling1D(2)(x)

    x = layers.Conv1D(96, 3, padding="same", activation="relu")(x)
    x = layers.BatchNormalization()(x)
    x = layers.GlobalAveragePooling1D()(x)

    x = layers.Dropout(DROPOUT)(x)
    x = layers.Dense(64, activation="relu")(x)
    out = layers.Dense(1, activation="sigmoid")(x)

    model = models.Model(inputs, out)
    model.compile(optimizer=tf.keras.optimizers.Adam(1e-3),
                  loss="binary_crossentropy",
                  metrics=["accuracy", tf.keras.metrics.AUC(name="auc")])
    return model

def main():
    data = np.load("dataset_windows.npz", allow_pickle=True)
    Xtr, Xte, ytr, yte = data["Xtr"], data["Xte"], data["ytr"], data["yte"]
    mean, scale = data["mean"], data["scale"]
    sensors = list(data["sensors"])
    T, C = Xtr.shape[1], Xtr.shape[2]

    counts = Counter(ytr.tolist())
    total = sum(counts.values())
    class_weight = {k: total/(len(counts)*v) for k,v in counts.items()}
    print("class_weight:", class_weight, "counts:", counts)

    model = build_model(T, C)
    cb = [
        tf.keras.callbacks.EarlyStopping(patience=10, restore_best_weights=True, monitor="val_auc", mode="max"),
        tf.keras.callbacks.ReduceLROnPlateau(patience=5, factor=0.5)
    ]
    model.fit(Xtr, ytr, validation_split=0.2, epochs=100, batch_size=64,
              callbacks=cb, class_weight=class_weight, verbose=2)

    eval_res = model.evaluate(Xte, yte, verbose=0)
    print("Test:", dict(zip(model.metrics_names, eval_res)))

    yprob = model.predict(Xte, verbose=0).ravel()
    ypred = (yprob >= 0.5).astype(int)
    print(classification_report(yte, ypred, target_names=["awake","drowsy"]))
    print("Confusion:\n", confusion_matrix(yte, ypred))

    model.save("sensor_drowsy_model.keras")
    with open("preprocess.json","w") as f:
        json.dump({"mean": mean.tolist(), "scale": scale.tolist(), "sensors": sensors}, f)
    print("Saved sensor_drowsy_model.keras and preprocess.json")

if __name__ == "__main__":
    main()
