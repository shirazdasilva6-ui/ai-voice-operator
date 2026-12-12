from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"  # "production" makes missing secrets a startup error (fail closed)
    dashboard_token: str = ""     # bearer token for /metrics, /calls and the assistant config

    database_url: str = "postgresql://postgres:postgres@localhost:5432/operator"
    public_base_url: str = "http://localhost:8000"
    web_origin: str = "http://localhost:3000"

    anthropic_api_key: str = ""
    llm_model: str = "claude-haiku-5-5"

    vapi_secret: str = ""

    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_sms_from: str = ""
    twilio_validate: bool = True

    calendly_token: str = ""
    calendly_event_type_uri: str = ""

    hubspot_token: str = ""

    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_price_id: str = ""
    # Per-country monthly price and one-off setup price, as JSON: {"US": "price_...", "GB": "price_..."}
    stripe_price_ids: dict[str, str] = {}
    stripe_setup_price_ids: dict[str, str] = {}

    vapi_api_key: str = ""
    # Twilio regulatory bundle + address per country, required to buy GB/AU numbers: {"GB": "BU..."}
    twilio_bundle_sids: dict[str, str] = {}
    twilio_address_sids: dict[str, str] = {}

    resend_api_key: str = ""
    resend_from: str = "Voice Operator <onboarding@example.com>"
    ops_email: str = ""

    human_cost_per_call: float = 7.00

    # Haygon & Co. concierge + client ledger (house name, budget floor etc. are per house, in the houses table)
    concierge_public: bool = True            # serve /concierge/* and /widget.js for websites
    concierge_rate_per_minute: int = 12      # per guest session; per IP is 3x this
    whatsapp_agent: str = "sdr"              # numbers not linked to a house: "sdr" (Ava) or "concierge" (default house)

    # Encrypts HubSpot/Google/Twilio-subaccount tokens at rest. Generate:
    # python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    token_encryption_key: str = ""
    hubspot_client_id: str = ""
    hubspot_client_secret: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""


    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"


def production_problems(s: Settings) -> list[str]:
    """Settings that would leave a public endpoint unauthenticated. Empty list = safe to serve."""
    if not s.is_production:
        return []
    problems = [f"{name.upper()} is not set" for name in ("vapi_secret", "twilio_auth_token", "dashboard_token") if not getattr(s, name)]
    if not s.twilio_validate:
        problems.append("TWILIO_VALIDATE must be true")
    if (s.hubspot_client_id or s.google_client_id) and not s.token_encryption_key:
        problems.append("TOKEN_ENCRYPTION_KEY is not set (required to store connected accounts)")
    if s.stripe_secret_key:
        # Every paid checkout triggers auto-provisioning. Without these, setup fails *after* the client has paid.
        for name in ("stripe_webhook_secret", "vapi_api_key", "twilio_account_sid"):
            if not getattr(s, name):
                problems.append(f"{name.upper()} is not set (required when STRIPE_SECRET_KEY is)")
    return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()
