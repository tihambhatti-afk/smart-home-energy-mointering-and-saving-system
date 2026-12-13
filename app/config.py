import os


class Settings:
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./energy.db")
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-secret-change-me")
    TOKEN_MINUTES: int = int(os.getenv("TOKEN_MINUTES", "720"))
    ADMIN_EMAIL: str = os.getenv("ADMIN_EMAIL", "")
    ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "")
    ONLINE_SECONDS: int = int(os.getenv("ONLINE_SECONDS", "15"))
    # Gaps longer than this between readings are not integrated into energy
    MAX_GAP_SECONDS: int = 60


settings = Settings()
