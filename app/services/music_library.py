import os
import random
from typing import List, Dict, Optional, Any
from pathlib import Path
from flask import current_app
from app.models import Music, PlaylistItem
from app.models.base import db

class MusicLibraryService:
    """Service for interacting with the music library in the main database"""

    def __init__(self, music_dir_path: str = None):
        if music_dir_path is None:
            self.music_dir_path = current_app.config.get('MUSIC_LIBRARY_PATH', './music')
        else:
            self.music_dir_path = music_dir_path

    def get_all_songs(self, limit: int = None) -> List[Dict[str, Any]]:
        """Get all songs from the music library"""
        query = Music.query.order_by(Music.artist, Music.title)

        if limit:
            query = query.limit(limit)

        return [music.to_dict() for music in query.all()]

    def search_songs(self,
                    genre: str = None,
                    artist: str = None,
                    energy_min: int = None,
                    energy_max: int = None,
                    explicit_ok: bool = True,
                    limit: int = 50) -> List[Dict[str, Any]]:
        """Search for songs based on criteria"""
        results = Music.search(
            genre=genre,
            artist=artist,
            energy_min=energy_min,
            energy_max=energy_max,
            explicit_ok=explicit_ok,
            limit=limit
        )
        return [music.to_dict() for music in results]

    def get_song_by_id(self, song_id: int) -> Optional[Dict[str, Any]]:
        """Get a specific song by its ID"""
        music = Music.query.get(song_id)
        return music.to_dict() if music else None

    def get_song_by_title_artist(self, title: str, artist: str) -> Optional[Dict[str, Any]]:
        """Find a song by title and artist"""
        music = Music.query.filter(
            db.func.lower(Music.title) == title.lower(),
            db.func.lower(Music.artist).like(f"%{artist.lower()}%")
        ).first()
        return music.to_dict() if music else None

    def get_full_file_path(self, song: Dict[str, Any]) -> str:
        """Convert relative file path to absolute path"""
        # This is now handled by the Music model itself
        # but keeping for backward compatibility
        relative_path = song['file_path']

        # Remove 'music/' prefix if present since we'll add the full music dir path
        if relative_path.startswith('music/'):
            relative_path = relative_path[6:]

        return os.path.join(self.music_dir_path, relative_path)

    def file_exists(self, song: Dict[str, Any]) -> bool:
        """Check if the actual music file exists"""
        full_path = self.get_full_file_path(song)
        return os.path.isfile(full_path)

    def get_genres(self) -> List[str]:
        """Get all unique genres from the library"""
        genres = Music.get_genres()
        return [genre[0] for genre in genres]

    def get_artists(self, limit: int = 100) -> List[str]:
        """Get all unique artists from the library"""
        artists = Music.get_artists(limit)
        return [artist[0] for artist in artists]

    def find_similar_songs(self, reference_song: Dict[str, Any], count: int = 10) -> List[Dict[str, Any]]:
        """Find songs similar to a reference song based on genre and energy"""
        # Get the Music object for the reference song
        music = Music.query.get(reference_song['id'])
        if not music:
            return []

        similar = Music.find_similar(music, count)
        return [music.to_dict() for music in similar]

    def get_recently_played(self, days: int = 7, limit: int = 100) -> List[Dict[str, Any]]:
        """Get recently played songs to avoid repetition"""
        from datetime import datetime, timedelta

        cutoff_date = datetime.utcnow() - timedelta(days=days)

        # Query playlist items that have been played within the date range
        recently_played = db.session.query(PlaylistItem).join(Music).filter(
            PlaylistItem.status == 'played',
            PlaylistItem.music_id.is_not(None),
            db.or_(
                PlaylistItem.played_at >= cutoff_date,
                db.and_(
                    PlaylistItem.played_at.is_(None),
                    PlaylistItem.created_at >= cutoff_date
                )
            )
        ).order_by(
            db.desc(db.func.coalesce(PlaylistItem.played_at, PlaylistItem.created_at))
        ).limit(limit).all()

        # Convert to the expected format
        results = []
        for item in recently_played:
            if item.music:
                results.append({
                    'id': item.music.id,
                    'title': item.music.title,
                    'artist': item.music.artist,
                    'genre': item.music.genre,
                    'played_at': (item.played_at or item.created_at).isoformat()
                })

        return results

    def record_play(self, song_id: int, playlist_date: str = None):
        """Record that a song was played - now handled by PlaylistItem.mark_as_played()"""
        # This method is deprecated - play tracking is now handled by
        # PlaylistItem.mark_as_played() when songs are actually played
        # Keeping for backward compatibility but it does nothing
        pass

    def get_library_stats(self) -> Dict[str, Any]:
        """Get statistics about the music library"""
        return Music.get_library_stats()