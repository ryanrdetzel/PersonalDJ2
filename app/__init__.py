import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from config import config

def create_app(config_name=None):
    """Application factory pattern"""
    if config_name is None:
        config_name = os.environ.get('FLASK_ENV', 'development')

    app = Flask(__name__)
    app.config.from_object(config[config_name])

    # Initialize extensions
    from app.models.base import db
    db.init_app(app)

    # Initialize database
    with app.app_context():
        from app.utils.database import init_database, run_migrations
        init_database()
        run_migrations()

    # Register blueprints
    from app.api import bp as api_bp
    app.register_blueprint(api_bp, url_prefix='/api')

    @app.route('/')
    def index():
        return {'message': 'PersonalDJ v2 API', 'status': 'running'}

    @app.route('/health')
    def health():
        return {'status': 'healthy', 'database': 'connected'}

    return app