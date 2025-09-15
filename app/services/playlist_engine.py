from typing import Dict, List, Any, Optional
from datetime import datetime

from app.models import Playlist, PlaylistItem, PlaylistRule
from app.models.base import db
from .context_manager import ContextManager
from .ai_agent import AIPlaylistAgent


class PlaylistEngine:
    """Main engine for managing playlist generation, adaptation, and queue management"""

    def __init__(self):
        self.context_manager = ContextManager()
        self.ai_agent = AIPlaylistAgent()

    def initialize_daily_playlist(self, target_date=None) -> Playlist:
        """Initialize a fresh playlist for the specified date (defaults to today)"""
        # Get or create playlist
        if target_date:
            playlist = Playlist.get_by_date(target_date)
            if not playlist:
                playlist = Playlist(date=target_date)
                playlist.save()
        else:
            playlist = Playlist.get_or_create_today()

        # Initialize context
        context = self.context_manager.initialize_daily_context(playlist)

        # Generate initial playlist items
        try:
            from flask import current_app
            queue_size = current_app.config.get('QUEUE_SIZE', 30)
        except RuntimeError:
            queue_size = 30  # Default queue size

        initial_items = self.ai_agent.generate_playlist_items(
            playlist, context, queue_size
        )

        # Add items to playlist
        for item_data in initial_items:
            item = self._create_playlist_item(playlist.id, item_data)
            item.save()

        # Update context with generation info
        self.context_manager.update_context(playlist, 'playlist_generated', {
            'generation_type': 'initial',
            'items_count': len(initial_items),
            'last_generation': datetime.now().isoformat()
        })

        return playlist

    def handle_user_message(self, playlist_id: int, message: str, user_id: Optional[str] = None) -> Dict[str, Any]:
        """Handle user input and adapt playlist accordingly"""
        playlist = Playlist.query.get(playlist_id)
        if not playlist:
            return {'success': False, 'error': 'Playlist not found'}

        # Add user message to context
        self.context_manager.add_user_message(playlist, message, user_id)

        # Check if adaptation is needed
        regeneration_info = self.context_manager.should_regenerate_playlist(playlist)

        if regeneration_info['should_regenerate']:
            return self._adapt_playlist(playlist, message)
        else:
            return {
                'success': True,
                'message': 'Message received, no immediate changes needed',
                'playlist_id': playlist_id
            }

    def handle_track_played(self, playlist_id: int, track_info: Dict[str, Any]) -> Dict[str, Any]:
        """Handle when a track starts playing - triggers queue evaluation"""
        playlist = Playlist.query.get(playlist_id)
        if not playlist:
            return {'success': False, 'error': 'Playlist not found'}

        # Mark track as playing
        if 'item_id' in track_info:
            item = PlaylistItem.query.get(track_info['item_id'])
            if item:
                item.mark_as_playing()

        # Add to context
        self.context_manager.add_track_played(playlist, track_info)

        # Check if queue needs refreshing
        pending_items = playlist.get_pending_items()
        try:
            from flask import current_app
            queue_size = current_app.config.get('QUEUE_SIZE', 30)
        except RuntimeError:
            queue_size = 30

        if len(pending_items) < queue_size * 0.7:  # Refresh when queue is 70% depleted
            return self._refresh_queue(playlist)

        # Check if adaptation is needed
        regeneration_info = self.context_manager.should_regenerate_playlist(playlist)
        if regeneration_info['should_regenerate']:
            return self._adapt_modifiable_items(playlist)

        return {
            'success': True,
            'message': 'Track updated, queue is healthy',
            'queue_size': len(pending_items)
        }

    def _adapt_playlist(self, playlist: Playlist, user_message: str) -> Dict[str, Any]:
        """Adapt playlist based on user input"""
        context = self.context_manager.get_current_context(playlist)

        # Get adaptation suggestions from AI
        new_items = self.ai_agent.adapt_playlist(playlist, context, user_message)

        if not new_items:
            return {
                'success': True,
                'message': 'No adaptations needed',
                'changes': 0
            }

        # Replace modifiable items
        modifiable_items = playlist.get_modifiable_items()
        changes_made = 0

        # Remove old modifiable items
        for item in modifiable_items:
            item.remove_from_playlist()
            changes_made += 1

        # Add new items
        for item_data in new_items:
            item = self._create_playlist_item(playlist.id, item_data)
            item.save()
            changes_made += 1

        # Update context
        self.context_manager.update_context(playlist, 'playlist_adapted', {
            'user_message': user_message,
            'changes_made': changes_made,
            'adaptation_timestamp': datetime.now().isoformat()
        })

        return {
            'success': True,
            'message': f'Playlist adapted based on your request',
            'changes': changes_made,
            'new_items': len(new_items)
        }

    def _adapt_modifiable_items(self, playlist: Playlist) -> Dict[str, Any]:
        """Adapt only the modifiable items based on current context"""
        context = self.context_manager.get_current_context(playlist)

        # Generate new items for modifiable section
        modifiable_count = len(playlist.get_modifiable_items())
        if modifiable_count == 0:
            return {'success': True, 'message': 'No modifiable items to update'}

        new_items = self.ai_agent.generate_playlist_items(playlist, context, modifiable_count)

        # Replace modifiable items
        modifiable_items = playlist.get_modifiable_items()
        for item in modifiable_items:
            item.remove_from_playlist()

        # Add new items
        for item_data in new_items:
            item = self._create_playlist_item(playlist.id, item_data)
            item.save()

        # Update context
        self.context_manager.update_context(playlist, 'queue_refreshed', {
            'items_replaced': modifiable_count,
            'refresh_timestamp': datetime.now().isoformat()
        })

        return {
            'success': True,
            'message': 'Queue refreshed with new content',
            'items_updated': len(new_items)
        }

    def _refresh_queue(self, playlist: Playlist) -> Dict[str, Any]:
        """Refresh the queue when it gets low"""
        context = self.context_manager.get_current_context(playlist)
        try:
            from flask import current_app
            queue_size = current_app.config.get('QUEUE_SIZE', 30)
        except RuntimeError:
            queue_size = 30
        current_items = len(playlist.get_pending_items())

        items_needed = queue_size - current_items
        if items_needed <= 0:
            return {'success': True, 'message': 'Queue is already full'}

        # Generate new items
        new_items = self.ai_agent.generate_playlist_items(playlist, context, items_needed)

        # Add to playlist
        for item_data in new_items:
            item = self._create_playlist_item(playlist.id, item_data)
            item.save()

        # Update context
        self.context_manager.update_context(playlist, 'queue_extended', {
            'items_added': len(new_items),
            'new_queue_size': current_items + len(new_items),
            'extension_timestamp': datetime.now().isoformat()
        })

        return {
            'success': True,
            'message': f'Queue extended with {len(new_items)} new items',
            'items_added': len(new_items),
            'new_queue_size': current_items + len(new_items)
        }

    def _create_playlist_item(self, playlist_id: int, item_data: Dict[str, Any]) -> PlaylistItem:
        """Create a PlaylistItem from item data"""
        if item_data['item_type'] == 'music':
            metadata = item_data.get('metadata', {})
            if not isinstance(metadata, dict):
                metadata = {}
            return PlaylistItem.create_music_item(
                playlist_id=playlist_id,
                title=item_data.get('title', 'Unknown Track'),
                artist=item_data.get('artist', 'Unknown Artist'),
                file_path=item_data.get('file_path'),
                duration_seconds=item_data.get('duration_seconds', 180),
                music_id=item_data.get('music_id'),
                **metadata
            )
        elif item_data['item_type'] == 'dj_spot':
            metadata = item_data.get('metadata', {})
            if not isinstance(metadata, dict):
                metadata = {}

            # Generate TTS audio for DJ spot
            audio_file_path = self._generate_dj_spot_audio(item_data)

            return PlaylistItem.create_dj_spot(
                playlist_id=playlist_id,
                title=item_data.get('title', 'DJ Spot'),
                file_path=audio_file_path,
                duration_seconds=item_data.get('duration_seconds', 30),
                content=item_data.get('content', ''),
                **metadata
            )
        elif item_data['item_type'] == 'announcement':
            return PlaylistItem.create_announcement(
                playlist_id=playlist_id,
                title=item_data.get('title', 'Announcement'),
                content=item_data.get('content', ''),
                **item_data.get('metadata', {})
            )
        else:
            # Default to music item
            return PlaylistItem.create_music_item(
                playlist_id=playlist_id,
                title=item_data.get('title', 'Unknown Track'),
                artist=item_data.get('artist', 'Unknown Artist'),
                duration_seconds=item_data.get('duration_seconds', 180)
            )

    def get_playlist_status(self, playlist_id: int) -> Dict[str, Any]:
        """Get comprehensive status of a playlist"""
        playlist = Playlist.query.get(playlist_id)
        if not playlist:
            return {'success': False, 'error': 'Playlist not found'}

        pending_items = playlist.get_pending_items()
        locked_items = playlist.get_locked_items()
        modifiable_items = playlist.get_modifiable_items()
        context = self.context_manager.get_current_context(playlist)

        return {
            'success': True,
            'playlist_id': playlist_id,
            'date': playlist.date.isoformat(),
            'status': playlist.status,
            'queue': {
                'total_pending': len(pending_items),
                'locked_items': len(locked_items),
                'modifiable_items': len(modifiable_items)
            },
            'context_summary': {
                'weather': context.get('weather', {}).get('conditions'),
                'mood': context.get('weather', {}).get('mood'),
                'time_period': context.get('time_context', {}).get('period'),
                'events_today': context.get('events', {}).get('today_count', 0)
            },
            'last_update': context.get('last_generation', 'Never')
        }

    def _generate_dj_spot_audio(self, item_data: Dict[str, Any]) -> Optional[str]:
        """Generate TTS audio for a DJ spot"""
        try:
            from app.services import TTSService

            content = item_data.get('content', '')
            if not content:
                return None

            tts_service = TTSService()
            audio_file = tts_service.generate_dj_spot_audio(
                content=content,
                voice="onyx",  # Deep, authoritative DJ voice
                speed=0.95,    # Slightly slower for clarity
                cache=True     # Cache for reuse
            )

            return audio_file

        except Exception as e:
            print(f"Error generating DJ spot audio: {e}")
            return None