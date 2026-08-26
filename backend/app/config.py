"""应用配置：全部通过环境变量读取，密钥禁止写死。"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings:
    # LLM（OpenAI-compatible）
    LLM_BASE_URL: str = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "deepseek-chat")

    # 外部服务
    PANDAWIKI_URL: str = os.getenv("PANDAWIKI_URL", "http://localhost:9000")
    PANDAWIKI_API_KEY: str = os.getenv("PANDAWIKI_API_KEY", "")
    AGENT_COMPOSE_URL: str = os.getenv("AGENT_COMPOSE_URL", "http://localhost:8210")
    FIREWALL_MCP_URL: str = os.getenv("FIREWALL_MCP_URL", "http://localhost:8002")

    # 数据库
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", f"sqlite:///{BASE_DIR / 'data' / 'bank_firewall.db'}"
    )

    # 标准文档目录（PandaWiki 不可用时的本地导入数据源）
    STANDARDS_DIR: Path = BASE_DIR.parent / "docs" / "standards"

    # 报告输出目录
    REPORTS_DIR: Path = BASE_DIR.parent / "reports"


settings = Settings()
