from unittest.mock import Mock

import pytest

from app.config import Settings
from app.core.exceptions import AppError
from app.llm.base import provider_call
from app.llm.groq_provider import GroqProvider
from app.rag.embeddings import GoogleEmbeddings, HuggingFaceEmbeddings, validate_batch, validate_vector
from app.schemas.rag import DraftAnswer


def test_ai_configuration_and_lazy_credentials(tmp_path):
    settings = Settings(_env_file=None, google_api_key="", groq_api_key="", chroma_persist_directory=tmp_path)
    assert not settings.ai_enabled
    assert settings.chroma_persist_directory == tmp_path.resolve()
    assert settings.groq_model == "openai/gpt-oss-120b"
    provider = GoogleEmbeddings(settings)
    with pytest.raises(AppError) as error:
        provider.embed_query("risk")
    assert error.value.code == "GOOGLE_KEY_REQUIRED"
    with pytest.raises(AppError) as error:
        GroqProvider(settings).generate([("human", "test")], DraftAnswer)
    assert error.value.code == "GROQ_KEY_REQUIRED"


def test_local_model_only_loads_when_invoked(tmp_path):
    settings = Settings(_env_file=None, embedding_provider="huggingface",
                        embedding_model="sentence-transformers/all-MiniLM-L6-v2", huggingface_model_path=tmp_path / "missing")
    provider = HuggingFaceEmbeddings(settings)
    with pytest.raises(AppError) as error:
        provider.embed_query("test")
    assert error.value.code == "LOCAL_MODEL_REQUIRED"


class ProviderFailure(Exception):
    def __init__(self, status):
        self.status_code = status


@pytest.mark.parametrize("status,code", [(401, "GOOGLE_AUTH"), (403, "GOOGLE_AUTH"), (404, "GOOGLE_MODEL_NOT_FOUND"), (400, "GOOGLE_INVALID_REQUEST")])
def test_permanent_provider_errors_are_not_retried(status, code):
    function = Mock(side_effect=ProviderFailure(status))
    with pytest.raises(AppError) as error:
        provider_call(function, "GOOGLE", 3)
    assert function.call_count == 1
    assert error.value.code == code


def test_rate_limit_retries_are_bounded(monkeypatch):
    monkeypatch.setattr("app.llm.base.sleep", lambda _: None)
    function = Mock(side_effect=ProviderFailure(429))
    with pytest.raises(AppError) as error:
        provider_call(function, "GOOGLE", 1)
    assert function.call_count == 2 and error.value.code == "GOOGLE_RATE_LIMIT"


def test_wrapped_gemini_provider_error(monkeypatch):
    monkeypatch.setattr("app.llm.base.sleep", lambda _: None)
    def fail():
        try:
            raise ProviderFailure(429)
        except ProviderFailure as inner:
            raise RuntimeError("wrapped provider error") from inner
    with pytest.raises(AppError) as error:
        provider_call(fail, "GOOGLE", 0)
    assert error.value.code == "GOOGLE_RATE_LIMIT"


@pytest.mark.parametrize("value", [[], [0, 0], [float("nan")], [float("inf")], [True, 1], ["1"]])
def test_invalid_vectors_rejected(value):
    with pytest.raises(AppError):
        validate_vector(value)


def test_dimension_and_batch_validation():
    assert validate_batch([[1, 2], [2, 1]], 2, 2) == [[1.0, 2.0], [2.0, 1.0]]
    with pytest.raises(AppError) as error:
        validate_vector([1, 2], 3)
    assert error.value.code == "EMBEDDING_DIMENSION_MISMATCH"
    with pytest.raises(AppError):
        validate_batch([[1], [1, 2]], 2)
