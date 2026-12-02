"""FastAPI 通用依赖。"""

from app.config import settings
from app.services.storage import Storage


def get_storage() -> Storage:
    """本地存储实例；测试中会覆盖为临时目录。"""
    return Storage(settings.storage_root)
