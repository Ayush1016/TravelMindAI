from langchain_openai import ChatOpenAI
from app.config import get_settings


def get_openrouter_llm(model_name: str | None = None, temperature: float = 0.2) -> ChatOpenAI | None:
    settings = get_settings()
    if settings.is_ai_demo_mode:
        return None
    chosen = model_name or settings.openrouter_model
    return ChatOpenAI(
        model=chosen,
        api_key=settings.openrouter_api_key,
        base_url="https://openrouter.ai/api/v1",
        temperature=temperature,
        timeout=10.0,
        max_retries=0,
        default_headers={
            "HTTP-Referer": settings.app_base_url,
            "X-Title": "TravelMind AI",
        },
    )
