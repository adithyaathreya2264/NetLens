from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    ripe_atlas_api_key: str = ""
    server_public_ip: str = ""
    own_probe_id: int | None = None


settings = Settings()
