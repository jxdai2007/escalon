from __future__ import annotations

import time
from fastapi import APIRouter, HTTPException

from escalon.eval.openrouter_client import OpenRouterClient, ModelInfo, OpenRouterError


router = APIRouter(prefix="/api/openrouter", tags=["openrouter"])

_CACHE_TTL_S = 3600
_cache: dict[str, tuple[float, list[ModelInfo]]] = {}


async def _fetch_models() -> list[ModelInfo]:
    client = OpenRouterClient()
    return await client.list_models()


@router.get("/models")
async def list_models():
    now = time.time()
    cached = _cache.get("models")
    if cached and (now - cached[0]) < _CACHE_TTL_S:
        models = cached[1]
    else:
        try:
            models = await _fetch_models()
        except OpenRouterError as e:
            raise HTTPException(status_code=502, detail=str(e))
        _cache["models"] = (now, models)
    return {
        "models": [
            {
                "id": m.id,
                "context_length": m.context_length,
                "prompt_price_per_token": m.prompt_price_per_token,
            }
            for m in models
        ]
    }
