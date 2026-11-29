
import numpy as np
from sklearn.linear_model import LinearRegression


def forecast_fill_level(days, fill_levels, future_day):

    X = np.array(days).reshape(-1, 1)
    y = np.array(fill_levels)

    model = LinearRegression()
    model.fit(X, y)

    prediction = model.predict([[future_day]])[0]

    prediction = max(0, min(100, prediction))

    if prediction >= 90:
        status = "Urgent Collection Required"

    elif prediction >= 75:
        status = "Schedule Collection"

    else:
        status = "Normal"

    return {
        "predicted_fill_level": round(float(prediction), 2),
        "daily_fill_rate": round(float(model.coef_[0]), 2),
        "status": status
    }


if __name__ == "__main__":

    bins = {
        "BIN001": [20, 35, 50, 65, 80],
        "BIN002": [10, 20, 30, 40, 50],
        "BIN003": [30, 45, 60, 75, 90],
        "BIN004": [5, 10, 15, 20, 25],
        "BIN005": [15, 30, 45, 60, 75]
    }

    days = [1, 2, 3, 4, 5]

    future_day = 6

    print("\n--- GARBAGE FILL LEVEL FORECAST ---")

    for bin_id, fill_levels in bins.items():

        result = forecast_fill_level(
            days, fill_levels, future_day
        )

        print("\nBin ID:", bin_id)
        print("Current Fill Level:", fill_levels[-1], "%")
        print("Predicted Fill Level:",
              result["predicted_fill_level"], "%")
        print("Daily Fill Rate:",
              result["daily_fill_rate"], "%")
        print("Status:", result["status"])
