import uvicorn
from app.core.config import settings
from loguru import logger

if __name__ == "__main__":
    try:
        logger.info(f"Starting server on {settings.host}:{settings.port}")
        uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)
    except Exception as e:
        logger.error(f"Failed to start server: {str(e)}")
        raise e