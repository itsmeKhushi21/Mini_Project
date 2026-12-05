class ForecastModelUnavailableError(RuntimeError):
    """Raised when a real trained fill-level forecasting model is unavailable."""


def forecast_fill_level(days, fill_levels, future_day):
    raise ForecastModelUnavailableError(
        "No compatible trained LSTM model and scaler are available. "
        "No forecast was generated."
    )
