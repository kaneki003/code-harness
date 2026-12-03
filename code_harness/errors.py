"""Turn provider exceptions into one helpful sentence."""


def friendly_error(exc: BaseException) -> str:
    import openai

    if isinstance(exc, openai.AuthenticationError):
        return "API key rejected. Run `harness config set api-key` (or /key)."
    if isinstance(exc, openai.PermissionDeniedError):
        return "Access denied (403). Check that your key may use this model."
    if isinstance(exc, openai.NotFoundError):
        return "Model or URL not found. Check `harness config show` (change with /model or `harness config set`)."
    if isinstance(exc, openai.RateLimitError):
        return "Rate limited or out of credit. Wait a bit, or check your provider account."
    if isinstance(exc, openai.APITimeoutError):
        return "The provider took too long to answer. Try again."
    if isinstance(exc, openai.APIConnectionError):
        return "Cannot reach the provider. Check your network and base-url (`harness config show`)."
    if isinstance(exc, openai.InternalServerError):
        return "The provider had an internal error. Try again in a moment."
    if isinstance(exc, openai.BadRequestError):
        return f"The provider rejected the request: {exc}"
    return f"{type(exc).__name__}: {exc}"