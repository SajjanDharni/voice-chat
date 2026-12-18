import openai


def describe_model_error(error: Exception) -> str | None:
    """A message a person can act on when the model call fails, or None when the error is not the model's."""
    if isinstance(error, openai.RateLimitError):
        return "The model is busy or the free daily limit is used up. Try again in a moment."
    if isinstance(error, openai.AuthenticationError):
        return "OpenRouter rejected the API key. Check OPENROUTER_API_KEY in .env."
    if isinstance(error, openai.APITimeoutError | openai.APIConnectionError):
        return "The model could not be reached. Try again in a moment."
    if isinstance(error, openai.APIStatusError):
        return f"The model returned an error ({error.status_code}). Try again, or pick another OPENROUTER_MODEL."
    return None
