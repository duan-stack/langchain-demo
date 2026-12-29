from contextlib import asynccontextmanager
import logging
import os

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, StrictBool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from chat import answer, build_model
from settings import ROOT, Settings, load_settings


class ChatRequest(BaseModel):
    message: str
    web_search: StrictBool = False
    thinking: StrictBool = False


def error(status: int, message: str):
    return JSONResponse({'answer': None, 'error': message}, status_code=status)


def create_app(config: Settings | None = None) -> FastAPI:
    config = config or load_settings()
    web_available = config.model == 'deepseek-flash'
    model = build_model(config) if config.api_key else None

    @asynccontextmanager
    async def lifespan(app):
        try:
            yield
        finally:
            if model is not None:
                await model.root_async_client.close()
                model.root_client.close()

    app = FastAPI(title='LangChain · DeepSeek', lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=['127.0.0.1', 'localhost', 'testserver'])

    @app.get('/', include_in_schema=False)
    async def home():
        return FileResponse(ROOT / 'index.html')

    @app.get('/api/model')
    async def info():
        return {'model': config.model, 'configured': model is not None, 'web_available': web_available}

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        return error(400, '请检查 message 字符串和两个布尔开关。')

    @app.post('/api/chat')
    async def chat(body: ChatRequest):
        question = body.message.strip()
        if not question or len(body.message) > 4000:
            return error(400, '请输入 1 到 4000 个字符的有效问题。')
        if model is None:
            return error(503, '请设置 AI_API_KEY 并重启应用。')
        if body.web_search and not web_available:
            return error(400, '联网搜索请使用 deepseek-flash。')
        try:
            result = await answer(model, question, body.web_search, body.thinking)
        except Exception as exc:
            logging.warning('Model request failed: %s', type(exc).__name__)
            return error(502, '调用模型失败，请检查地址、模型、密钥和网络，或关闭联网后重试。')
        if not result['answer']:
            return error(502, '模型未返回文本，请重试。')
        return result

    return app


if __name__ == '__main__':
    import uvicorn
    uvicorn.run(create_app(), host='127.0.0.1', port=int(os.getenv('SERVER_PORT', '8092')))
