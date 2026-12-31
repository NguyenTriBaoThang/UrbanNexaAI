"""Response shared by the trip and assistant event streams."""

from fastapi.responses import StreamingResponse


class TripEventStream(StreamingResponse):
    # FastAPI reads the class attribute when generating the OpenAPI success response.
    media_type = "text/event-stream"

    def __init__(self, events, status_code: int = 200):
        super().__init__(events, status_code=status_code, headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
