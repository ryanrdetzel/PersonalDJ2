#!/usr/bin/env python3
"""
PersonalDJ v2 - Real-time Adaptive Playlist System
Entry point for running the Flask application
"""

import os
from app import create_app

if __name__ == '__main__':
    app = create_app()

    # Get configuration from environment
    host = os.environ.get('HOST', '127.0.0.1')
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_ENV') == 'development'

    print(f"Starting PersonalDJ v2 on {host}:{port}")
    print(f"Debug mode: {debug}")

    app.run(host=host, port=port, debug=debug)