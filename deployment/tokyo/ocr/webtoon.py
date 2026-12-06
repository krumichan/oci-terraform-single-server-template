"""専用の Webtoon OCR を起動し、翻訳を OCI に渡す。"""
from contextlib import asynccontextmanager
import os
from secrets import compare_digest

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from httpx import AsyncClient
from PIL import Image
from uvicorn import run

from app.api.internal.image_translation import get_image_translation_service, router
from app.core.config import settings
from app.features.image_translation.service import ImageTranslationService
from app.services.ocr_service import OCRService


class OciTranslation:
    """入力順で翻訳結果を返し、認証や応答の失敗を呼び出し元へ伝える。"""

    def __init__(self, client, token):
        self.client = client
        self.token = token

    async def translate_batch(self, texts, type_name):
        """一度に OCR の文字列だけを既存のテキスト翻訳 API に送る。"""
        response = await self.client.post(
            "http://127.0.0.1:18103/api/v1/translate/batch",
            headers={"X-API-KEY": self.token},
            json={"texts": texts, "type": type_name},
        )
        response.raise_for_status()
        return response.json()["translated"]


@asynccontextmanager
async def lifespan(application):
    """言語モデルの読み込みと翻訳接続をサービスの生存期間に合わせる。"""
    ocr = OCRService()
    image = Image.new("RGB", (96, 64), "white")
    for language in ("en", "japan", "korean"):
        await ocr.extract_document_from_image(
            image, ocr_language=language, ocr_version=settings.OCR_VERSION
        )

    async with AsyncClient(timeout=30.0, follow_redirects=False, trust_env=False) as client:
        service = ImageTranslationService(ocr, OciTranslation(client, os.environ["WEBTOON_TRANSLATION_KEY"]))
        application.dependency_overrides[get_image_translation_service] = lambda: service
        yield


application = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
application.include_router(router, prefix="/internal/v1")
key = os.environ["WEBTOON_OCR_KEY"]


@application.middleware("http")
async def only_page_translation(request: Request, call_next):
    """他サービスのルートと OCR キーを持たないリクエストを拒否する。"""
    if request.url.path == "/healthz":
        return JSONResponse({"ready": True})
    if request.method != "POST" or request.url.path != "/internal/v1/image-translation/page":
        return JSONResponse({}, status_code=404)

    provided = request.headers.get("x-api-key", "")
    if not provided.isascii() or not compare_digest(provided, key):
        return JSONResponse({}, status_code=401)
    return await call_next(request)


run(application, host="127.0.0.1", port=18096, access_log=False)
