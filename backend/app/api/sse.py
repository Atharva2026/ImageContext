import json
from collections.abc import AsyncIterator

from fastapi.responses import StreamingResponse

from app.core.errors import AppError


def sse_line(event: str, data: dict, id_: int | str | None = None) -> str:
    head = f"id: {id_}\n" if id_ is not None else ""
    return f"{head}event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def _guard(gen: AsyncIterator[tuple[str, dict]]) -> AsyncIterator[str]:
    try:
        async for event, data in gen:
            yield sse_line(event, data)
    except AppError as exc:
        yield sse_line("error", {"code": exc.code, "message": exc.message, "retryable": exc.retryable})


def sse_response(body: AsyncIterator[str]) -> StreamingResponse:
    return StreamingResponse(
        body,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


async def first_then_stream(gen: AsyncIterator[tuple[str, dict]]) -> StreamingResponse:
    """Run the generator to its first event before responding, so validation errors (quota, limits,
    empty message) come back as normal JSON errors instead of inside a 200 stream."""
    first = await gen.__anext__()

    async def body():
        yield sse_line(*first)
        async for line in _guard(gen):
            yield line

    return sse_response(body())
