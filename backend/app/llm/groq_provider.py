import json

from pydantic import BaseModel

from app.config import Settings
from app.core.exceptions import AppError
from app.llm.base import provider_call


class GroqProvider:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.model_id = settings.groq_model

    def generate(self, messages: list[tuple[str, str]], schema: type[BaseModel]) -> BaseModel:
        if not self.settings.groq_api_key.get_secret_value().strip():
            raise AppError(503, "GROQ_KEY_REQUIRED", "Configure GROQ_API_KEY to generate answers")
        from langchain_groq import ChatGroq

        def invoke():
            options = {}
            if self.model_id.startswith("openai/gpt-oss"):
                options["reasoning_effort"] = "low"
            model = ChatGroq(
                model=self.model_id,
                api_key=self.settings.groq_api_key,
                temperature=self.settings.llm_temperature,
                max_tokens=self.settings.llm_max_tokens,
                timeout=self.settings.ai_timeout_seconds,
                max_retries=0,
                **options,
            )
            if self.model_id.startswith("openai/gpt-oss"):
                structured = model.with_structured_output(schema, method="json_schema")
                input_messages = messages
            else:
                structured = model.with_structured_output(schema, method="json_mode")
                schema_instruction = "Return a JSON object matching this schema: " + json.dumps(schema.model_json_schema())
                input_messages = [("system", schema_instruction), *messages]
            response = structured.invoke(input_messages)
            return schema.model_validate(response)

        return provider_call(invoke, "GROQ", self.settings.ai_retry_limit)
