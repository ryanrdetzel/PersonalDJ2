from .base import db, BaseModel

class Music(BaseModel):
    __tablename__ = 'music'

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    artist = db.Column(db.String(255))
    album = db.Column(db.String(255))
    genre = db.Column(db.String(100))
    duration_seconds = db.Column(db.Integer)
    energy_level = db.Column(db.Integer)  # 0-10 scale for energy/tempo
    explicit = db.Column(db.Boolean, default=False)
    file_path = db.Column(db.String(500), nullable=False)  # Relative path to music file
    year = db.Column(db.Integer)

    # Relationship to playlist items
    playlist_items = db.relationship('PlaylistItem', back_populates='music', lazy='dynamic')

    def __init__(self, title, file_path, artist=None, album=None, genre=None,
                 duration_seconds=None, energy_level=None, explicit=False, year=None):
        self.title = title
        self.file_path = file_path
        self.artist = artist
        self.album = album
        self.genre = genre
        self.duration_seconds = duration_seconds
        self.energy_level = energy_level
        self.explicit = explicit
        self.year = year

    def __repr__(self):
        return f'<Music {self.title} by {self.artist}>'

    def get_full_file_path(self):
        """Get the complete file path for this music file"""
        import os
        from flask import current_app

        # Get music library path from config
        music_library_path = current_app.config.get('MUSIC_LIBRARY_PATH', '../music')

        # Handle absolute vs relative paths
        if os.path.isabs(self.file_path):
            return self.file_path
        else:
            # Remove 'music/' prefix if present since we'll add the full music dir path
            relative_path = self.file_path
            if relative_path.startswith('music/'):
                relative_path = relative_path[6:]

            return os.path.join(music_library_path, relative_path)

    def file_exists(self):
        """Check if the actual music file exists on disk"""
        import os
        full_path = self.get_full_file_path()
        return os.path.isfile(full_path)

    def get_play_count(self, days=None):
        """Get how many times this song has been played"""
        from app.models.playlist_item import PlaylistItem
        query = self.playlist_items.filter_by(status='played')

        if days:
            from datetime import datetime, timedelta
            cutoff_date = datetime.utcnow() - timedelta(days=days)
            query = query.filter(db.func.coalesce(
                PlaylistItem.played_at,
                PlaylistItem.created_at
            ) >= cutoff_date)

        return query.count()

    def last_played_at(self):
        """Get the last time this song was played"""
        from app.models.playlist_item import PlaylistItem
        last_played = self.playlist_items.filter_by(status='played').order_by(
            db.desc(PlaylistItem.played_at)
        ).first()

        return last_played.played_at if last_played else None

    @classmethod
    def search(cls, genre=None, artist=None, energy_min=None, energy_max=None,
               explicit_ok=True, limit=50):
        """Search for music based on criteria"""
        query = cls.query

        if genre:
            query = query.filter(db.func.lower(cls.genre).like(f"%{genre.lower()}%"))

        if artist:
            query = query.filter(db.func.lower(cls.artist).like(f"%{artist.lower()}%"))

        if energy_min is not None:
            query = query.filter(cls.energy_level >= energy_min)

        if energy_max is not None:
            query = query.filter(cls.energy_level <= energy_max)

        if not explicit_ok:
            query = query.filter(db.or_(cls.explicit.is_(None), cls.explicit == False))

        return query.order_by(db.func.random()).limit(limit).all()

    @classmethod
    def find_similar(cls, reference_song, count=10):
        """Find songs similar to a reference song based on genre and energy"""
        query = cls.query.filter(cls.id != reference_song.id)

        # Match genre if available and not 'Unknown'
        if reference_song.genre and reference_song.genre != 'Unknown':
            query = query.filter(db.func.lower(cls.genre).like(f"%{reference_song.genre.lower()}%"))

        # Match energy level with some variation (+/- 2 levels)
        if reference_song.energy_level is not None:
            energy_min = max(0, reference_song.energy_level - 2)
            energy_max = min(10, reference_song.energy_level + 2)
            query = query.filter(
                cls.energy_level >= energy_min,
                cls.energy_level <= energy_max
            )

        return query.order_by(db.func.random()).limit(count).all()

    @classmethod
    def get_genres(cls):
        """Get all unique genres from the library"""
        return db.session.query(cls.genre).distinct().filter(
            cls.genre.is_not(None),
            cls.genre != 'Unknown'
        ).order_by(cls.genre).all()

    @classmethod
    def get_artists(cls, limit=100):
        """Get all unique artists from the library"""
        return db.session.query(cls.artist).distinct().filter(
            cls.artist.is_not(None)
        ).order_by(cls.artist).limit(limit).all()

    @classmethod
    def get_library_stats(cls):
        """Get statistics about the music library"""
        total_songs = cls.query.count()
        total_duration = db.session.query(db.func.sum(cls.duration_seconds)).filter(
            cls.duration_seconds.is_not(None)
        ).scalar() or 0
        total_genres = db.session.query(cls.genre).distinct().filter(
            cls.genre.is_not(None)
        ).count()
        total_artists = db.session.query(cls.artist).distinct().filter(
            cls.artist.is_not(None)
        ).count()

        return {
            'total_songs': total_songs,
            'total_duration_seconds': total_duration,
            'total_duration_hours': round(total_duration / 3600, 1),
            'total_genres': total_genres,
            'total_artists': total_artists
        }

    def to_dict(self):
        """Convert to dictionary"""
        result = super().to_dict()
        result['file_exists'] = self.file_exists()
        result['play_count'] = self.get_play_count()
        result['last_played_at'] = self.last_played_at().isoformat() if self.last_played_at() else None
        return result