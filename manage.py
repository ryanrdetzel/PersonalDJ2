#!/usr/bin/env python3
"""
PersonalDJ v2 Management Commands
Database migrations and other administrative tasks
"""

import sys
import argparse
from app import create_app
from app.utils.database import init_database, run_migrations, create_migration

def init_db():
    """Initialize the database"""
    app = create_app()
    with app.app_context():
        init_database()

def migrate():
    """Run database migrations"""
    app = create_app()
    with app.app_context():
        run_migrations()

def create_migration_cmd(name):
    """Create a new migration file"""
    if not name:
        print("Error: Migration name is required")
        sys.exit(1)

    create_migration(name)

def main():
    parser = argparse.ArgumentParser(description='PersonalDJ v2 Management Commands')
    subparsers = parser.add_subparsers(dest='command', help='Available commands')

    # Database commands
    db_parser = subparsers.add_parser('db', help='Database commands')
    db_subparsers = db_parser.add_subparsers(dest='db_command')

    # db init
    db_subparsers.add_parser('init', help='Initialize database with schema')

    # db migrate
    db_subparsers.add_parser('migrate', help='Run pending migrations')

    # db create-migration
    migration_parser = db_subparsers.add_parser('create-migration', help='Create new migration file')
    migration_parser.add_argument('name', help='Migration name (e.g., add_user_preferences)')

    args = parser.parse_args()

    if args.command == 'db':
        if args.db_command == 'init':
            init_db()
        elif args.db_command == 'migrate':
            migrate()
        elif args.db_command == 'create-migration':
            create_migration_cmd(args.name)
        else:
            db_parser.print_help()
    else:
        parser.print_help()

if __name__ == '__main__':
    main()