"""Train leaf-disease CNN (MobileNetV2 transfer learning).
Dataset: PlantVillage -> data/plantvillage/<Crop___Condition>/*.jpg"""
import json, tensorflow as tf
from tensorflow.keras import layers, models

DATA, IMG, BS = "data/plantvillage", (224, 224), 32
kw = dict(validation_split=0.2, seed=42, image_size=IMG, batch_size=BS)
tr = tf.keras.utils.image_dataset_from_directory(DATA, subset="training", **kw)
va = tf.keras.utils.image_dataset_from_directory(DATA, subset="validation", **kw)
names = tr.class_names
json.dump(names, open("models/class_names.json", "w"))
tr, va = tr.prefetch(2), va.prefetch(2)

base = tf.keras.applications.MobileNetV2(input_shape=IMG + (3,), include_top=False, weights="imagenet")
base.trainable = False
inp = layers.Input(IMG + (3,))
x = tf.keras.Sequential([layers.RandomFlip("horizontal"), layers.RandomRotation(0.1), layers.RandomZoom(0.1)])(inp)
x = tf.keras.applications.mobilenet_v2.preprocess_input(x)
x = layers.GlobalAveragePooling2D()(base(x, training=False))
out = layers.Dense(len(names), activation="softmax")(layers.Dropout(0.3)(x))
model = models.Model(inp, out)

model.compile("adam", "sparse_categorical_crossentropy", metrics=["accuracy"])
model.fit(tr, validation_data=va, epochs=5)           # train new head

base.trainable = True                                  # fine-tune top layers
for l in base.layers[:-30]: l.trainable = False
model.compile(tf.keras.optimizers.Adam(1e-5), "sparse_categorical_crossentropy", metrics=["accuracy"])
model.fit(tr, validation_data=va, epochs=5)
model.save("models/disease_model.keras")
print("Saved models/disease_model.keras")
