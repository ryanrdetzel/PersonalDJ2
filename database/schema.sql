-- PersonalDJ v2 Database Schema
-- Real-time adaptive playlist system with context awareness

-- Central playlist entity (one per day)
CREATE TABLE playlists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date DATE UNIQUE NOT NULL,
    status TEXT DEFAULT 'active' CHECK (status IN ('active', 'completed', 'pending')),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Context for each playlist (evolves throughout the day)
CREATE TABLE playlist_context (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    playlist_id INTEGER NOT NULL,
    context_data TEXT NOT NULL, -- JSON string with weather, events, user messages, etc.
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (playlist_id) REFERENCES playlists(id) ON DELETE CASCADE
);

-- Playlist items (songs and DJ spots)
CREATE TABLE playlist_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    playlist_id INTEGER NOT NULL,
    order_position INTEGER NOT NULL,
    item_type TEXT NOT NULL CHECK (item_type IN ('music', 'dj_spot', 'announcement')),
    file_path TEXT, -- Path to actual file
    music_id INTEGER, -- Foreign key to music table (if exists)
    title TEXT,
    artist TEXT,
    duration_seconds INTEGER, -- Duration in seconds
    item_metadata TEXT, -- JSON string for additional flexible data
    status TEXT DEFAULT 'pending' CHECK (status IN ('queued', 'playing', 'played', 'skipped', 'removed')),
    played_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (playlist_id) REFERENCES playlists(id) ON DELETE CASCADE,
    UNIQUE(playlist_id, order_position)
);

-- Rules for playlist generation
CREATE TABLE playlist_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    playlist_id INTEGER, -- NULL for global rules, specific playlist_id for playlist-specific rules
    name TEXT NOT NULL, -- Human readable name for the rule
    start_time TEXT, -- HH:MM format, NULL for all-day rules
    end_time TEXT, -- HH:MM format, NULL for all-day rules
    day_of_week TEXT, -- Comma-separated: Mon,Tue,Wed,Thu,Fri,Sat,Sun or NULL for all days
    criteria TEXT NOT NULL, -- Description of the rule: 'block explicit lyrics', 'prefer pop music', etc.
    rule_type TEXT NOT NULL DEFAULT 'preference' CHECK (rule_type IN ('block', 'prefer', 'require')),
    priority INTEGER DEFAULT 50, -- Higher numbers = higher priority
    status TEXT DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    description TEXT, -- Optional longer description
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (playlist_id) REFERENCES playlists(id) ON DELETE CASCADE
);

-- Indexes for performance
CREATE INDEX idx_playlists_date ON playlists(date);
CREATE INDEX idx_playlists_status ON playlists(status);

CREATE INDEX idx_playlist_context_playlist_id ON playlist_context(playlist_id);
CREATE INDEX idx_playlist_context_created_at ON playlist_context(created_at);

CREATE INDEX idx_playlist_items_playlist_id ON playlist_items(playlist_id);
CREATE INDEX idx_playlist_items_order_position ON playlist_items(order_position);
CREATE INDEX idx_playlist_items_status ON playlist_items(status);
CREATE INDEX idx_playlist_items_item_type ON playlist_items(item_type);

CREATE INDEX idx_playlist_rules_playlist_id ON playlist_rules(playlist_id);
CREATE INDEX idx_playlist_rules_status ON playlist_rules(status);
CREATE INDEX idx_playlist_rules_priority ON playlist_rules(priority DESC);

-- Triggers to automatically update updated_at timestamps
CREATE TRIGGER update_playlists_updated_at
    AFTER UPDATE ON playlists
    BEGIN
        UPDATE playlists SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
    END;

CREATE TRIGGER update_playlist_items_updated_at
    AFTER UPDATE ON playlist_items
    BEGIN
        UPDATE playlist_items SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
    END;

CREATE TRIGGER update_playlist_rules_updated_at
    AFTER UPDATE ON playlist_rules
    BEGIN
        UPDATE playlist_rules SET updated_at = CURRENT_TIMESTAMP WHERE id = NEW.id;
    END;