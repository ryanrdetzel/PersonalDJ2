import os
import sqlite3
from pathlib import Path
from flask import current_app

def init_database():
    """Initialize the database with the schema"""
    db_path = current_app.config['DATABASE_PATH']
    schema_path = Path(__file__).parent.parent.parent / 'database' / 'schema.sql'

    # Ensure database directory exists
    os.makedirs(db_path.parent, exist_ok=True)

    # Check if database already exists and has tables
    if db_path.exists():
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='playlists';")
        has_tables = cursor.fetchone() is not None
        conn.close()

        if has_tables:
            print(f"Database already initialized at {db_path}")
            return

    # Create database with schema
    print(f"Initializing database at {db_path}")

    with open(schema_path, 'r') as f:
        schema_sql = f.read()

    conn = sqlite3.connect(db_path)
    conn.executescript(schema_sql)
    conn.close()

    print("Database initialized successfully!")

def run_migrations():
    """Run any pending database migrations"""
    db_path = current_app.config['DATABASE_PATH']
    migrations_dir = Path(__file__).parent.parent.parent / 'database' / 'migrations'

    if not migrations_dir.exists():
        print("No migrations directory found")
        return

    # Get list of migration files
    migration_files = sorted([f for f in migrations_dir.glob('*.sql')])

    if not migration_files:
        print("No migrations to run")
        return

    # Create migrations tracking table if it doesn't exist
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            filename TEXT PRIMARY KEY,
            applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()

    # Check which migrations have already been applied
    cursor.execute("SELECT filename FROM schema_migrations")
    applied_migrations = {row[0] for row in cursor.fetchall()}

    # Apply pending migrations
    pending_migrations = [f for f in migration_files if f.name not in applied_migrations]

    if not pending_migrations:
        print("All migrations are up to date")
        conn.close()
        return

    print(f"Running {len(pending_migrations)} pending migrations...")

    for migration_file in pending_migrations:
        print(f"  Applying: {migration_file.name}")

        with open(migration_file, 'r') as f:
            migration_sql = f.read()

        try:
            conn.executescript(migration_sql)
            cursor.execute("INSERT INTO schema_migrations (filename) VALUES (?)", (migration_file.name,))
            conn.commit()
            print(f"  ✅ {migration_file.name} applied successfully")
        except Exception as e:
            conn.rollback()
            print(f"  ❌ {migration_file.name} failed: {e}")
            break

    conn.close()
    print("Migrations complete!")

def create_migration(name):
    """Create a new migration file"""
    migrations_dir = Path(__file__).parent.parent.parent / 'database' / 'migrations'
    migrations_dir.mkdir(exist_ok=True)

    # Generate timestamp
    from datetime import datetime
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    filename = f"{timestamp}_{name}.sql"
    filepath = migrations_dir / filename

    template = f"""-- Migration: {name}
-- Created: {datetime.now().isoformat()}

-- Add your SQL statements here
-- Example:
-- ALTER TABLE playlists ADD COLUMN new_field TEXT;

-- Remember to test your migration!
"""

    with open(filepath, 'w') as f:
        f.write(template)

    print(f"Created migration: {filepath}")
    return filepath