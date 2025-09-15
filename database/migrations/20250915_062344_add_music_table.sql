-- Migration: add_music_table
-- Created: 2025-09-15T06:23:44.122712

-- Create music library table in main database
CREATE TABLE music (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    artist TEXT,
    album TEXT,
    genre TEXT,
    duration_seconds INTEGER,
    energy_level INTEGER, -- 0-10 scale for energy/tempo
    explicit BOOLEAN DEFAULT 0,
    file_path TEXT NOT NULL, -- Relative path to music file
    year INTEGER,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes for performance
CREATE INDEX idx_music_artist ON music(artist);
CREATE INDEX idx_music_genre ON music(genre);
CREATE INDEX idx_music_energy_level ON music(energy_level);
CREATE INDEX idx_music_title ON music(title);

-- Add trigger for updated_at timestamp
CREATE TRIGGER update_music_updated_at
    AFTER UPDATE ON music
    BEGIN
        UPDATE music SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
    END;
