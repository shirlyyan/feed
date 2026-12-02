"""集中导入模型，确保 Base.metadata 注册了所有表。"""

from app.models.rendition import VideoRendition
from app.models.upload import UploadPart, UploadSession
from app.models.video import Video

__all__ = ["Video", "UploadSession", "UploadPart", "VideoRendition"]
