# This loads .env once and validates that required keys exist before any agent runs.

import os
from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()


class DBConfig(BaseModel):
    host: str = Field(..., min_length=1)
    port: int = Field(default=5432)
    user: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)
    dbname: str = Field(..., min_length=1)


class Settings(BaseModel):
    db: DBConfig
    groq_api_key: str = Field(..., min_length=1)
    default_schema: str = "public"


def load_settings() -> Settings:
    """Load and validate environment variables from .env."""
    missing = [
        key for key in ("host", "user", "password", "database", "GROQ_API_KEY")
        if not os.getenv(key)
    ]
    if missing:
        raise EnvironmentError(
            f"Missing required environment variable(s) in .env: {', '.join(missing)}"
        )

    return Settings(
        db=DBConfig(
            host=os.environ["host"],
            port=int(os.getenv("port", "5432")),
            user=os.environ["user"],
            password=os.environ["password"],
            dbname=os.environ["database"],
        ),
        groq_api_key=os.environ["GROQ_API_KEY"],
    )


settings = load_settings()
