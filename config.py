import os

_REQUIRED = {
    "FEISHU_APP_ID": "飞书应用 App ID",
    "FEISHU_APP_SECRET": "飞书应用 App Secret",
    "OPENAI_API_KEY": "OpenAI 兼容 API Key",
    "OPENAI_BASE_URL": "OpenAI 兼容 API Base URL",
}

_missing = [f"{k} ({v})" for k, v in _REQUIRED.items() if not os.environ.get(k)]
if _missing:
    raise RuntimeError(f"缺少必要环境变量: {', '.join(_missing)}")

FEISHU_APP_ID: str = os.environ["FEISHU_APP_ID"]
FEISHU_APP_SECRET: str = os.environ["FEISHU_APP_SECRET"]
OPENAI_API_KEY: str = os.environ["OPENAI_API_KEY"]
OPENAI_BASE_URL: str = os.environ["OPENAI_BASE_URL"]
FEISHU_ENCRYPT_KEY: str = os.environ.get("FEISHU_ENCRYPT_KEY", "")
FEISHU_VERIFICATION_TOKEN: str = os.environ.get("FEISHU_VERIFICATION_TOKEN", "")
OPENAI_MODEL: str = os.environ.get("OPENAI_MODEL", "gpt-4o")
DATABASE_PATH: str = os.environ.get("DATABASE_PATH", "./gpu_locks.db")
DEDUP_TTL_SECONDS: int = int(os.environ.get("DEDUP_TTL_SECONDS", "300"))
