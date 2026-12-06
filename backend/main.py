from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
import dotenv
from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.exceptions import RequestValidationError
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope
from app.core.common import AppError
from app.core.uploads import ensure_uploads_directory
from app.scope.common import error_handler, ok
from app.types.common import ResponsePayload
from app.scope.authentication import router as authentication_router
from app.scope.bookings import router as bookings_router
from app.scope.events import router as events_router
from app.scope.seats import router as seats_router
from app.scope.tickets import router as tickets_router
from app.scope.uploads import router as uploads_router
from app.scope.venues import router as venues_router
from app.repos.database import run_migrations
from app.scope.ratings import router as ratings_router
from app.scope.comments import router as comments_router
from app.scope.lotteries import router as lotteries_router
from app.scope.ai import router as ai_router

# Uploaded images are content-unique (random name per upload), so they can be
# cached aggressively. Content types are pinned to the extension we generated
# instead of relying on the platform's mimetypes database.
_UPLOAD_CONTENT_TYPES: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
_UPLOAD_CACHE_CONTROL = "public, max-age=31536000, immutable"


class UploadsStaticFiles(StaticFiles):
    """`StaticFiles` for uploads: explicit Content-Type and a long cache policy."""

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        if response.status_code == 200:
            content_type = _UPLOAD_CONTENT_TYPES.get(Path(path).suffix.lower())
            if content_type is not None:
                response.headers["content-type"] = content_type
            response.headers["cache-control"] = _UPLOAD_CACHE_CONTROL
        return response


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    run_migrations()
    yield


dotenv.load_dotenv()
router = APIRouter()
app = FastAPI(title="SeatVerse", lifespan=lifespan)
app.add_exception_handler(AppError, error_handler)
app.add_exception_handler(RequestValidationError, error_handler)
app.add_exception_handler(Exception, error_handler)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@router.get("/")
def health() -> ResponsePayload[str]:
    return ok("Hello from SeatVerse!")


api_router = APIRouter(prefix="/api")
api_router.include_router(router, tags=["health"])
api_router.include_router(authentication_router, tags=["authentication"])
api_router.include_router(events_router, tags=["events"])
api_router.include_router(bookings_router, tags=["bookings"])
api_router.include_router(seats_router, tags=["seats"])
api_router.include_router(venues_router, tags=["venues"])
api_router.include_router(tickets_router, tags=["tickets"])
app.include_router(api_router)
api_router.include_router(ratings_router, tags=["ratings"])
api_router.include_router(comments_router, tags=["comments"])
api_router.include_router(lotteries_router, tags=["lotteries"])
api_router.include_router(ai_router, tags=["ai"])
api_router.include_router(uploads_router, tags=["uploads"])

# Static serving of uploaded images. Mounted after `app.include_router(api_router)`
# so the POST route above wins for the exact `/api/uploads` path, while
# `GET /api/uploads/{filename}` is served here. The prefix keeps the dev Vite
# `^/api/` proxy working unchanged.
_uploads_directory = ensure_uploads_directory()
app.mount(
    "/api/uploads",
    UploadsStaticFiles(directory=str(_uploads_directory)),
    name="uploads",
)


def main() -> None:
    print("Hello from seat-verse!")


if __name__ == "__main__":
    main()
