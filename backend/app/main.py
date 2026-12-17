from fastapi import FastAPI

from app.api import analyze

app = FastAPI(title="Beni Ne Kurtarır?")
app.include_router(analyze.router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
