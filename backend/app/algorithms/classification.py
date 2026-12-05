
import numpy as np
import re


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

classes = ["Wet Waste", "Dry Waste", "Hazardous Waste"]


# Tokenize text similar to CountVectorizer
def tokenize(text):
    return re.findall(r"(?u)\b\w\w+\b", text.lower())


# Build vocabulary
vocabulary = sorted(set(
    word
    for sentence in training_data
    for word in tokenize(sentence)
))

word_index = {
    word: index
    for index, word in enumerate(vocabulary)
}

# Count training words for each category
feature_counts = np.zeros(
    (len(classes), len(vocabulary)),
    dtype=float
)

class_counts = np.zeros(len(classes), dtype=float)

for sentence, label in zip(training_data, labels):

    class_index = classes.index(label)
    class_counts[class_index] += 1

    for word in tokenize(sentence):

        if word in word_index:
            feature_counts[class_index][word_index[word]] += 1


# Multinomial Naive Bayes with Laplace smoothing
alpha = 1.0

total_words = feature_counts.sum(axis=1)

log_priors = np.log(class_counts / class_counts.sum())

log_likelihoods = np.log(
    (feature_counts + alpha) /
    (total_words[:, None] + alpha * len(vocabulary))
)


def classify_waste(description):

    description = description.strip()

    words = tokenize(description)

    word_counts = {}

    for word in words:
        if word in word_index:
            index = word_index[word]
            word_counts[index] = word_counts.get(index, 0) + 1

    if not word_counts:
        return {
            "waste": description,
            "category": "Unknown - Manual Review",
            "confidence": 0
        }

    # Calculate Naive Bayes log probabilities
    scores = log_priors.copy()

    for index, count in word_counts.items():
        scores += count * log_likelihoods[:, index]

    # Convert scores into probabilities
    scores -= np.max(scores)
    probabilities = np.exp(scores)
    probabilities /= probabilities.sum()

    predicted_index = int(np.argmax(probabilities))

    prediction = classes[predicted_index]
    confidence = probabilities[predicted_index] * 100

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
