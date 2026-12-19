from app.config import Settings
from app.core.exceptions import AppError
from app.llm.groq_provider import GroqProvider


def create_llm(settings: Settings):
    if settings.llm_provider.lower() == "groq":
        return GroqProvider(settings)
    raise AppError(503, "LLM_PROVIDER_UNSUPPORTED", "Unsupported LLM provider")
