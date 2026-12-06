"""別ワーカーでカメラ OCR の内部ルートだけを起動する。"""
from contextlib import asynccontextmanager
from secrets import compare_digest

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from PIL import Image
from uvicorn import run

from app.api.v1.camera_translation import get_camera_ocr_service, router
from app.core.config import settings


@asynccontextmanager
async def lifespan(_application):
    """対応言語の OCR を初期化し、完了するまでは依存先を公開しない。"""
    service = get_camera_ocr_service()
    image = Image.new("RGB", (96, 64), "white")
    for language in ("en", "japan", "korean"):
        await service.extract_document_from_image(
            image, ocr_language=language, ocr_version=settings.OCR_VERSION
        )
    yield


application = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
application.include_router(router, prefix="/api/v1")


@application.middleware("http")
async def ocr_only(request: Request, call_next):
    """ループバックから受け取った OCR だけを既存の認証付きルートへ渡す。"""
    if request.url.path == "/healthz":
        return JSONResponse({"ready": True})
    if request.method != "POST" or request.url.path != "/api/v1/camera-translation/ocr":
        return JSONResponse({}, status_code=404)

    key = request.headers.get("x-api-key", "")
    if not key.isascii() or not compare_digest(key, settings.SERVER_API_KEY):
        return JSONResponse({}, status_code=401)
    return await call_next(request)


run(application, host="127.0.0.1", port=18102, access_log=False)
