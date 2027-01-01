"""Model providers. To add one, write a class like these and list it in PROVIDERS."""
from constants import config

from .base import Provider, ProviderError, Reply, ToolCall
from .ollama import OllamaProvider
from .openai_compatible import OpenAICompatibleProvider

PROVIDERS = {
    "ollama": OllamaProvider,
    "openai_compatible": OpenAICompatibleProvider,
}


def get_provider() -> Provider:
    """Create the provider named in LLM_PROVIDER."""
    provider_class = PROVIDERS.get(config.LLM_PROVIDER)
    if provider_class is None:
        raise ProviderError(f"Unknown LLM_PROVIDER '{config.LLM_PROVIDER}'. Use one of: {', '.join(PROVIDERS)}.")
    return provider_class(config.MODEL_NAME)
