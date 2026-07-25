"""Runtime configuration, read once from the environment at startup."""

from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class Config:
    webhook_token: str
    practice_address: str
    from_address: str
    reply_domain: str
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_password: str
    decision_delay_seconds: int
    hourly_send_limit: int
    db_path: str
    documents_dir: str
    listen_host: str
    listen_port: int
    tick_seconds: int


def load_config(env: Mapping[str, str]) -> Config:
    practice_address = env.get("PRACTICE_ADDRESS", "practice@publicinformation.ie")
    return Config(
        # No default: an unset token makes token_matches() fail closed,
        # which is what we want if this is ever mis-deployed.
        webhook_token=env.get("WEBHOOK_TOKEN", ""),
        practice_address=practice_address,
        from_address=env.get("FROM_ADDRESS", practice_address),
        reply_domain=env.get("REPLY_DOMAIN", "in.publicinformation.ie"),
        smtp_host=env.get("SMTP_HOST", "smtp.tem.scw.cloud"),
        smtp_port=int(env.get("SMTP_PORT", "587")),
        smtp_user=env.get("SMTP_USER", ""),
        smtp_password=env.get("SMTP_PASSWORD", ""),
        decision_delay_seconds=int(env.get("DECISION_DELAY_SECONDS", "180")),
        # A hard stop independent of the per-user cap Django enforces:
        # Django's cap protects the user experience, this protects the
        # internet from a compromised container.
        hourly_send_limit=int(env.get("HOURLY_SEND_LIMIT", "60")),
        db_path=env.get("DB_PATH", "/data/practice.sqlite3"),
        documents_dir=env.get("DOCUMENTS_DIR", "/app/documents"),
        listen_host=env.get("LISTEN_HOST", "0.0.0.0"),
        listen_port=int(env.get("LISTEN_PORT", "8090")),
        tick_seconds=int(env.get("TICK_SECONDS", "15")),
    )
