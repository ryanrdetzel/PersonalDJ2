import os
from pathlib import Path


class Config:
    """Base configuration"""

    SECRET_KEY = os.environ.get("SECRET_KEY") or "dev-secret-key-change-in-production"

    # Database configuration
    BASE_DIR = Path(__file__).parent.parent
    DATABASE_PATH = BASE_DIR / "database" / "personaldj.db"
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{DATABASE_PATH}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # External API keys
    OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
    OPENWEATHER_API_KEY = os.environ.get("OPENWEATHER_API_KEY")

    # Location settings
    WEATHER_LOCATION = os.environ.get("WEATHER_LOCATION", "New York, NY")

    # Music library settings
    MUSIC_LIBRARY_PATH = os.environ.get("MUSIC_LIBRARY_PATH", "./music")
    DJ_SPOTS_PATH = os.environ.get("DJ_SPOTS_PATH", "./dj_spots")

    # Playlist settings
    QUEUE_SIZE = 30  # Number of songs to keep in queue
    LOCKED_ITEMS = 3  # Number of upcoming items that can't be modified

    # Calendar integration
    ICAL_URLS = (
        os.environ.get("ICAL_URLS", "").split(",")
        if os.environ.get("ICAL_URLS")
        else []
    )


class DevelopmentConfig(Config):
    """Development configuration"""

    DEBUG = True
    TESTING = False


class TestingConfig(Config):
    """Testing configuration"""

    TESTING = True
    DATABASE_PATH = ":memory:"  # Use in-memory database for tests
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"


class ProductionConfig(Config):
    """Production configuration"""

    DEBUG = False
    TESTING = False
    SECRET_KEY = os.environ.get("SECRET_KEY")  # Must be set in production


config = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
    "default": DevelopmentConfig,
}

