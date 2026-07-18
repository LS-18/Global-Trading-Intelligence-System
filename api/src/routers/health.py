from fastapi import APIRouter, Request

router = APIRouter()


@router.get("")
async def health_check(request: Request):
    redis = request.app.state.redis
    try:
        await redis.redis.ping()
        redis_status = "ok"
    except Exception:
        redis_status = "unreachable"
    return {"status": "ok", "redis": redis_status}
