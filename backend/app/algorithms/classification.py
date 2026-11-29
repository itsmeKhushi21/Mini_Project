
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline


training_data = [
    "banana peel",
    "vegetable waste",
    "leftover food",
    "fruit peel",
    "rice waste",
    "tea leaves",
    "egg shells",
    "spoiled vegetables",
    "apple peel",
    "food scraps",

    "plastic bottle",
    "paper",
    "cardboard box",
    "glass bottle",
    "metal can",
    "newspaper",
    "plastic bag",
    "aluminium foil",
    "plastic container",
    "packaging material",

    "used battery",
    "chemical waste",
    "expired medicine",
    "broken thermometer",
    "paint container",
    "pesticide bottle",
    "electronic waste",
    "used syringe",
    "fluorescent bulb",
    "toxic chemical"
]

labels = (
    ["Wet Waste"] * 10
    + ["Dry Waste"] * 10
    + ["Hazardous Waste"] * 10
)


model = Pipeline([
    ("vectorizer", CountVectorizer()),
    ("classifier", MultinomialNB())
])

model.fit(training_data, labels)


def classify_waste(description):

    description = description.strip()

    vectorizer = model.named_steps["vectorizer"]

    features = vectorizer.transform([description])

    if features.nnz == 0:
        return {
            "waste": description,
            "category": "Unknown - Manual Review",
            "confidence": 0
        }

    prediction = model.predict([description])[0]

    probabilities = model.predict_proba(
        [description]
    )[0]

    confidence = max(probabilities) * 100

    return {
        "waste": description,
        "category": prediction,
        "confidence": round(float(confidence), 2)
    }


if __name__ == "__main__":

    print("\n--- GARBAGE CLASSIFICATION SYSTEM ---")

    while True:

        waste = input(
            "\nEnter waste description (or exit): "
        )

        if waste.lower().strip() == "exit":
            break

        if not waste.strip():
            continue

        result = classify_waste(waste)

        print("Waste:", result["waste"])
        print("Category:", result["category"])
        print("Model Confidence:",
              result["confidence"], "%")
