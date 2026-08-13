from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # GCP
    gcp_project_id: str = "marketing-ops-bot"
    firestore_database: str = "(default)"

    # Auth — override via Secret Manager / env in production
    basic_auth_username: str = "admin"
    basic_auth_password: str = "changeme"

    # Scheduler tick endpoint shared secret (optional extra gate)
    internal_tick_token: str = ""

    # App
    app_env: str = "development"
    log_level: str = "INFO"

    # Google Ads — from Secret Manager / env in production.
    # When developer token is empty (or google_ads_use_mock=true), adapter returns mock metrics.
    google_ads_use_mock: bool = False
    google_ads_developer_token: str = ""
    google_ads_client_id: str = ""
    google_ads_client_secret: str = ""
    google_ads_refresh_token: str = ""
    google_ads_login_customer_id: str = ""  # MCC / manager account id

    # Meta Ads
    meta_ads_use_mock: bool = False
    meta_ads_access_token: str = ""

    # Facebook organic (Page)
    facebook_organic_use_mock: bool = False
    facebook_page_access_token: str = ""

    # Reddit
    reddit_use_mock: bool = False
    reddit_client_id: str = ""
    reddit_client_secret: str = ""
    reddit_username: str = ""
    reddit_password: str = ""
    reddit_user_agent: str = "marketing-ops-bot/0.1 by local"

    # Anthropic
    anthropic_use_mock: bool = False
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-20250514"


@lru_cache
def get_settings() -> Settings:
    return Settings()
