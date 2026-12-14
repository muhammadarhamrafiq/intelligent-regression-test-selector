from app.core.settings import settings


def test_settings_loaded():
    assert settings.APP_NAME
    assert settings.DATABASE_URL.startswith("postgresql+asyncpg://")
