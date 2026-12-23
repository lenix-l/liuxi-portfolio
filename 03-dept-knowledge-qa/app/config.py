"""应用配置：全部支持环境变量覆盖，便于容器化部署。"""
import os


class Settings:
    def __init__(self) -> None:
        self.database_url: str = os.getenv("DATABASE_URL", "sqlite:///./knowledge_qa.db")
        self.redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")
        # 权限缓存 TTL（秒）
        self.permission_cache_ttl: int = int(os.getenv("PERMISSION_CACHE_TTL", "600"))
        # 兼容 OpenAI Chat Completions 协议的模型服务；留空时使用抽取式兜底回答
        self.llm_base_url: str = os.getenv("LLM_BASE_URL", "")
        self.llm_api_key: str = os.getenv("LLM_API_KEY", "")
        self.llm_model: str = os.getenv("LLM_MODEL", "qwen-plus")
        self.llm_timeout: float = float(os.getenv("LLM_TIMEOUT", "5"))
        self.top_k: int = int(os.getenv("RETRIEVAL_TOP_K", "3"))
        self.log_level: str = os.getenv("LOG_LEVEL", "INFO")


settings = Settings()
