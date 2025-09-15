import json
from datetime import datetime
from .base import db, BaseModel

class PlaylistItem(BaseModel):
    __tablename__ = 'playlist_items'

    id = db.Column(db.Integer, primary_key=True)
    playlist_id = db.Column(db.Integer, db.ForeignKey('playlists.id', ondelete='CASCADE'), nullable=False)
    order_position = db.Column(db.Integer, nullable=False)
    item_type = db.Column(db.String(20), nullable=False)  # 'music', 'dj_spot', 'announcement'
    file_path = db.Column(db.String(500))
    music_id = db.Column(db.Integer, db.ForeignKey('music.id'))
    title = db.Column(db.String(255))
    artist = db.Column(db.String(255))
    duration_seconds = db.Column(db.Integer)
    item_metadata = db.Column(db.Text)  # JSON string for additional data
    status = db.Column(db.String(20), default='pending')  # 'queued', 'playing', 'played', 'skipped', 'removed'
    played_at = db.Column(db.DateTime)

    __table_args__ = (db.UniqueConstraint('playlist_id', 'order_position'),)

    # Relationships
    music = db.relationship('Music', back_populates='playlist_items')

    def __init__(self, playlist_id, order_position, item_type, **kwargs):
        self.playlist_id = playlist_id
        self.order_position = order_position
        self.item_type = item_type

        # Set optional fields
        self.file_path = kwargs.get('file_path')
        self.music_id = kwargs.get('music_id')
        self.title = kwargs.get('title')
        self.artist = kwargs.get('artist')
        self.duration_seconds = kwargs.get('duration_seconds')
        self.status = kwargs.get('status', 'pending')

        # Handle metadata
        metadata = kwargs.get('metadata', {})
        if isinstance(metadata, dict):
            self.item_metadata = json.dumps(metadata) if metadata else None
        else:
            self.item_metadata = metadata

    def __repr__(self):
        return f'<PlaylistItem {self.order_position}: {self.title} ({self.item_type})>'

    @property
    def metadata_dict(self):
        """Get metadata as Python dictionary"""
        if not self.item_metadata:
            return {}
        try:
            return json.loads(self.item_metadata)
        except json.JSONDecodeError:
            return {}

    @metadata_dict.setter
    def metadata_dict(self, value):
        """Set metadata from Python dictionary"""
        if isinstance(value, dict):
            self.item_metadata = json.dumps(value) if value else None
        else:
            self.item_metadata = value

    def mark_as_playing(self):
        """Mark item as currently playing"""
        self.status = 'playing'
        self.played_at = datetime.utcnow()
        self.save()
        return self

    def mark_as_played(self):
        """Mark item as completed"""
        self.status = 'played'
        if not self.played_at:
            self.played_at = datetime.utcnow()
        self.save()
        return self

    def mark_as_skipped(self):
        """Mark item as skipped"""
        self.status = 'skipped'
        self.save()
        return self

    def remove_from_playlist(self):
        """Mark item as removed (soft delete)"""
        self.status = 'removed'
        self.save()
        return self

    @classmethod
    def get_next_position(cls, playlist_id):
        """Get the next available order position for a playlist"""
        max_position = db.session.query(db.func.max(cls.order_position)).filter_by(
            playlist_id=playlist_id
        ).scalar()
        return (max_position or 0) + 1

    @classmethod
    def create_music_item(cls, playlist_id, title, artist=None, file_path=None,
                         duration_seconds=None, music_id=None, **metadata):
        """Create a music playlist item"""
        position = cls.get_next_position(playlist_id)
        return cls(
            playlist_id=playlist_id,
            order_position=position,
            item_type='music',
            title=title,
            artist=artist,
            file_path=file_path,
            duration_seconds=duration_seconds,
            music_id=music_id,
            metadata=metadata
        )

    @classmethod
    def create_dj_spot(cls, playlist_id, title, file_path=None,
                      duration_seconds=None, **metadata):
        """Create a DJ spot playlist item"""
        position = cls.get_next_position(playlist_id)
        return cls(
            playlist_id=playlist_id,
            order_position=position,
            item_type='dj_spot',
            title=title,
            file_path=file_path,
            duration_seconds=duration_seconds,
            metadata=metadata
        )

    @classmethod
    def create_announcement(cls, playlist_id, title, content, **metadata):
        """Create an announcement playlist item"""
        position = cls.get_next_position(playlist_id)
        metadata['content'] = content
        return cls(
            playlist_id=playlist_id,
            order_position=position,
            item_type='announcement',
            title=title,
            metadata=metadata
        )

    def get_music_library_data(self):
        """Get full music library data for this item if it has a music_id"""
        if not self.music_id or self.item_type != 'music':
            return None

        return self.music.to_dict() if self.music else None

    def get_full_file_path(self):
        """Get the complete file path for this item"""
        if self.music_id and self.music:
            # Use music model to get path
            return self.music.get_full_file_path()

        # Fallback to file_path field
        if self.file_path:
            import os
            if os.path.isabs(self.file_path):
                return self.file_path
            else:
                # Assume relative to music directory
                base_path = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
                return os.path.join(base_path, 'music', self.file_path)

        return None

    def file_exists(self):
        """Check if the actual file exists on disk"""
        if self.music_id and self.music:
            return self.music.file_exists()

        file_path = self.get_full_file_path()
        if not file_path:
            return False

        import os
        return os.path.isfile(file_path)

    def update_from_music_library(self):
        """Update this item's metadata from the music library"""
        if not self.music_id or not self.music:
            return self

        # Update fields from music model
        self.title = self.music.title or self.title
        self.artist = self.music.artist or self.artist
        self.duration_seconds = self.music.duration_seconds or self.duration_seconds

        # Add additional metadata
        metadata = self.metadata_dict
        metadata.update({
            'genre': self.music.genre,
            'album': self.music.album,
            'year': self.music.year,
            'energy_level': self.music.energy_level,
            'explicit': self.music.explicit,
            'source': 'music_library'
        })
        self.metadata_dict = metadata

        return self

    @classmethod
    def create_from_music_library(cls, playlist_id, music_id, **extra_metadata):
        """Create a playlist item from a music library entry"""
        from app.models import Music
        music = Music.query.get(music_id)

        if not music:
            raise ValueError(f"Music with ID {music_id} not found in music library")

        metadata = {
            'genre': music.genre,
            'album': music.album,
            'year': music.year,
            'energy_level': music.energy_level,
            'explicit': music.explicit,
            'source': 'music_library'
        }
        metadata.update(extra_metadata)

        position = cls.get_next_position(playlist_id)
        return cls(
            playlist_id=playlist_id,
            order_position=position,
            item_type='music',
            title=music.title,
            artist=music.artist,
            duration_seconds=music.duration_seconds,
            music_id=music_id,
            file_path=music.file_path,
            metadata=metadata
        )

    def to_dict(self):
        """Convert to dictionary"""
        result = super().to_dict()
        result['metadata'] = self.metadata_dict

        # Add music library info if available
        if self.music_id and self.item_type == 'music':
            music_data = self.get_music_library_data()
            if music_data:
                result['music_library'] = {
                    'genre': music_data.get('genre'),
                    'album': music_data.get('album'),
                    'year': music_data.get('year'),
                    'energy_level': music_data.get('energy_level'),
                    'explicit': music_data.get('explicit')
                }

        # Add file existence check
        result['file_exists'] = self.file_exists()

        return result