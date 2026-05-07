from urllib.parse import quote_plus

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # DB parts — used to build DATABASE_URL safely (handles @ and other special chars)
    DB_USER: str = "arechs"
    DB_PASSWORD: str = "arechs"
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str = "arechs"
    DATABASE_URL: str = ""
    JWT_SECRET: str = "dev-secret-change-in-production"
    JWT_ACCESS_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_EXPIRE_DAYS: int = 7
    JWT_ALGORITHM: str = "HS256"

    TALLY_BRIDGE_URL: str = "http://localhost:9090"
    TALLY_BRIDGE_CHEMICALS_URL: str = "http://localhost:9090"
    TALLY_BRIDGE_RREPL_URL: str = "http://localhost:9091"
    TALLY_BRIDGE_TIMEOUT_SECONDS: int = 60
    TALLY_SYNC_ENABLED: bool = True
    TALLY_SYNC_INTERVAL_SECONDS: int = 300

    SMTP_HOST: str = "localhost"
    SMTP_PORT: int = 25
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "noreply@rmc.in"

    OLD_ERP_HOST: str = "203.115.112.61"
    OLD_ERP_PORT: int = 1433
    OLD_ERP_DB: str = "RMCPL"
    OLD_ERP_USER: str = "sa"
    OLD_ERP_PASSWORD: str = ""

    NEW_ERP_HOST: str = "27.107.115.66"
    NEW_ERP_DB: str = "scpl"

    ERROR_ALERT_RECIPIENTS: str = "admin@rmc.in"
    ANTHROPIC_API_KEY: str = ""

    # Outreach module: Gmail OAuth
    GOOGLE_CLIENT_ID: str = "not_configured"
    GOOGLE_CLIENT_SECRET: str = "not_configured"
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/outreach/accounts/gmail/callback"

    # Outreach module: enrichment
    APOLLO_API_KEY: str = "dummy-replace-when-ready"

    # Market Map: Apollo search (free, no credits consumed)
    APOLLO_PEOPLE_SEARCH_KEY: str = ""   # SluvpeWgNfjxuj3Iy1HvAw
    APOLLO_ORG_SEARCH_KEY: str = ""      # uhMdp82IrmJWyFdE7LEx4g
    APOLLO_COMPANIES_SEARCH_KEY: str = "" # Third key for companies search

    # Market Map: Apify (paid -- cost tracked)
    APIFY_API_KEY: str = ""
    APIFY_MONTHLY_BUDGET_USD: float = 50.0  # hard stop for automated runs

    # Outreach module: tracking
    TRACKING_BASE_URL: str = "http://localhost:8000"

    # Outreach module: WhatsApp sidecar
    WHATSAPP_SIDECAR_URL: str = "http://localhost:3001"

    # Frontend URL (for OAuth callback redirects)
    FRONTEND_URL: str = "http://localhost:3000"

    class Config:
        env_file = ".env"

    def model_post_init(self, __context):
        if not self.DATABASE_URL:
            pw = quote_plus(self.DB_PASSWORD)
            self.DATABASE_URL = (
                f"postgresql+asyncpg://{self.DB_USER}:{pw}"
                f"@{self.DB_HOST}:{self.DB_PORT}/{self.DB_NAME}"
            )


settings = Settings()
