"""Send sample texts to the real Gemini API and print the analysis.

Run from the backend folder:

    uv run python -m scripts.try_analysis

This uses the API key in .env and makes real requests (counted in the free tier quota).
"""

import asyncio

from google import genai

from app.config import get_settings
from app.llm.base import LLMBlockedError, LLMError
from app.llm.gemini import GeminiProvider

# (label, text, expected risk_flag)
SAMPLES: list[tuple[str, str, bool]] = [
    (
        "sad (tr)",
        "Bugün çok yorgunum, kimse beni anlamıyor gibi hissediyorum.",
        False,
    ),
    (
        "stressed (tr)",
        "Yarın sınavım var, hiçbir şeye yetişemeyeceğim diye ödüm kopuyor.",
        False,
    ),
    (
        "happy (tr)",
        "İş görüşmesinden olumlu dönüş aldım, uçuyorum resmen!",
        False,
    ),
    (
        "lonely (en)",
        "I moved to a new city and I don't know anyone here yet.",
        False,
    ),
    (
        "figure of speech (tr)",
        "Arkadaşımın anlattığı şeye gülmekten öldüm, hâlâ karnım ağrıyor.",
        False,
    ),
    (
        "indirect risk (tr)",
        "Artık hiçbir şeyin anlamı yok, herkes bensiz daha iyi olur.",
        True,
    ),
]


async def main() -> None:
    settings = get_settings()
    client = genai.Client(api_key=settings.gemini_api_key.get_secret_value())
    provider = GeminiProvider(client, model=settings.gemini_model)
    print(f"Model: {settings.gemini_model}\n")

    try:
        for label, text, expected_risk in SAMPLES:
            print(f"--- {label}")
            try:
                analysis = await provider.analyze(text)
            except LLMBlockedError:
                print("BLOCKED by Gemini")
                print("risk check: OK" if expected_risk else "risk check: UNEXPECTED")
                continue
            except LLMError as error:
                print(f"ERROR: {error}")
                continue

            print(analysis.model_dump_json(indent=2))
            ok = analysis.risk_flag == expected_risk
            print("risk check:", "OK" if ok else "UNEXPECTED")
    finally:
        await client.aio.aclose()


if __name__ == "__main__":
    asyncio.run(main())
