from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Fora da pasta do projeto: não vai para o Git nem para a nuvem de arquivos.
LOCAL_EMAIL_FILE = Path.home() / ".painel-financeiro" / "email.env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", LOCAL_EMAIL_FILE), extra="ignore")

    env: Literal["development", "test", "production"] = "development"
    database_url: str = "postgresql://postgres:postgres@127.0.0.1:55432/postgres?sslmode=disable"
    db_pool_size: int = 5
    app_url: str = "http://localhost:5173"
    app_name: str = "Painel Financeiro"
    static_dir: str = "../frontend/dist"
    connector_dir: str = "../connector"
    # Quantos proxies confiáveis existem na frente da aplicação (0 = nenhum).
    trusted_proxy_hops: int = 0
    session_days: int = 30
    # Só pode ser desligada em um painel aberto neste próprio computador.
    require_email_verification: bool = True
    brevo_api_key: str = ""  # API HTTPS; tem prioridade sobre SMTP
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = ""
    fx_enabled: bool = True

    @model_validator(mode="after")
    def _check_production(self):
        local = urlsplit(self.app_url).hostname in ("localhost", "127.0.0.1")
        if not self.require_email_verification and (self.env == "production" or not local):
            raise ValueError("REQUIRE_EMAIL_VERIFICATION=false só é aceito no ambiente local")
        if self.env == "production":
            if not self.app_url.startswith("https://"):
                raise ValueError("APP_URL precisa usar https em produção")
            if not self.email_configured:
                raise ValueError("EMAIL_FROM e BREVO_API_KEY (ou SMTP_HOST) são obrigatórios em produção")
        self.app_url = self.app_url.rstrip("/")
        return self

    @property
    def email_configured(self) -> bool:
        return bool(self.email_from and (self.brevo_api_key or self.smtp_host))

    @property
    def secure(self) -> bool:
        return self.env == "production"

    @property
    def cookie_name(self) -> str:
        return "__Host-sid" if self.secure else "sid"

    @property
    def sqlalchemy_url(self) -> str:
        url = self.database_url
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
