"""Application exceptions for external service configuration and failures."""


class LLMConfigurationError(RuntimeError):
    """The configured LLM provider cannot be used because its setup is incomplete."""


class LLMProviderError(RuntimeError):
    """The configured LLM provider returned an API or network error."""
