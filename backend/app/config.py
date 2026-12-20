import base64
from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Fora da pasta do projeto: não vai para o Git nem para a nuvem de arquivos.
LOCAL_EMAIL_FILE = Path.home() / ".painel-financeiro" / "email.env"

BREVO_URL = "https://api.brevo.com/v3/smtp/email"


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
    session_days: int = 30  # sem uso; cada acesso renova o prazo
    session_max_days: int = 180  # desde o login, mesmo com uso contínuo
    # Só pode ser desligada em um painel aberto neste próprio computador.
    require_email_verification: bool = True
    max_accounts: int = 50  # o plano gratuito da Cloudflare não comporta muito mais
    brevo_url: str = BREVO_URL  # só muda em testes
    brevo_api_key: str = ""  # API HTTPS; tem prioridade sobre SMTP
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = ""
    # Credenciais oficiais (OAuth) de cada corretora. Sem elas, a conexão pela web fica desligada.
    iqoption_client_id: str = ""
    iqoption_client_secret: str = ""
    bullex_client_id: str = ""
    bullex_client_secret: str = ""
    token_key: str = ""  # 32 bytes em base64: cifra os tokens da corretora no banco
    broker_test_url: str = ""  # corretora falsa dos testes
    fx_enabled: bool = True
    api_docs: bool = True  # só vale fora da produção
    max_export_rows: int = 50_000
    # Argon2id. Na Cloudflare a memória é de 128 MB, então usa-se a configuração mínima da OWASP.
    argon2_time: int = 3
    argon2_memory_kib: int = 65536
    argon2_lanes: int = 4

    @model_validator(mode="after")
    def _check_production(self):
        local = urlsplit(self.app_url).hostname in ("localhost", "127.0.0.1")
        if not self.require_email_verification and (self.env == "production" or not local):
            raise ValueError("REQUIRE_EMAIL_VERIFICATION=false só é aceito no ambiente local")
        if self.env == "production" and not self.app_url.startswith("https://"):
            raise ValueError("APP_URL precisa usar https em produção")
        if self.env == "production" and self.brevo_url != BREVO_URL:
            raise ValueError("BREVO_URL não pode ser trocado em produção")
        if self.env == "production" and self.broker_test_url:
            raise ValueError("BROKER_TEST_URL não existe em produção")
        if self.token_key and len(base64.b64decode(self.token_key)) != 32:
            raise ValueError("TOKEN_KEY precisa ter 32 bytes em base64")
        self.app_url = self.app_url.rstrip("/")
        return self

    @property
    def email_configured(self) -> bool:
        return bool(self.email_from and (self.brevo_api_key or self.smtp_host))

    @property
    def confirms_email(self) -> bool:
        """Sem provedor de e-mail, a conta é liberada no cadastro. Com ele, as novas confirmam."""
        return self.require_email_verification and (self.env == "test" or self.email_configured)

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
