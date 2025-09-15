import os
import json
from datetime import datetime, date
from typing import Dict, List, Any, Optional

from app.models import Playlist
from .weather_service import WeatherService
from .event_service import EventService


class ContextManager:
    """Manages playlist context including weather, events, user input, and rules"""

    def __init__(self):
        self.weather_service = WeatherService()
        self.event_service = EventService()

    def initialize_daily_context(self, playlist: Playlist) -> Dict[str, Any]:
        """Initialize context for a new daily playlist"""
        context = {
            'date': playlist.date.isoformat(),
            'created_at': datetime.now().isoformat(),
            'initialization_type': 'daily_fresh_start'
        }

        # Add weather context
        weather_context = self._get_weather_context()
        if weather_context:
            context['weather'] = weather_context

        # Add events context
        events_context = self._get_events_context()
        if events_context:
            context['events'] = events_context

        # Add time-based context
        context['time_context'] = self._get_time_context()

        # Ensure context is JSON serializable
        serialized_context = self._ensure_json_serializable(context)

        # Store context in database
        playlist.add_context(serialized_context)

        return serialized_context

    def update_context(self, playlist: Playlist, update_type: str, data: Dict[str, Any]) -> Dict[str, Any]:
        """Update playlist context with new information"""
        # Ensure data is JSON serializable
        serialized_data = self._ensure_json_serializable(data)

        update_context = {
            'update_type': update_type,
            'timestamp': datetime.now().isoformat(),
            'data': serialized_data
        }

        # Store the update
        playlist.add_context(update_context)

        return update_context

    def get_current_context(self, playlist: Playlist) -> Dict[str, Any]:
        """Get the complete merged context for a playlist"""
        return playlist.get_merged_context()

    def _get_weather_context(self) -> Optional[Dict[str, Any]]:
        """Get current weather context"""
        try:
            weather = self.weather_service.get_today_weather()
            if not weather:
                return None

            # Extract key information for AI decision making
            return {
                'location': weather['location'],
                'temperature': {
                    'current': weather['temperature']['current'],
                    'high': weather['temperature']['max'],
                    'low': weather['temperature']['min']
                },
                'conditions': weather['weather']['description'],
                'mood': self._weather_to_mood(weather),
                'raw_data': weather
            }
        except Exception as e:
            print(f"Error getting weather context: {e}")
            return None

    def _get_events_context(self) -> Optional[Dict[str, Any]]:
        """Get current events context"""
        try:
            try:
                from flask import current_app
                ical_urls = current_app.config.get('ICAL_URLS', [])
            except RuntimeError:
                # Outside app context, try environment variable
                ical_urls_str = os.getenv('ICAL_URLS', '')
                ical_urls = ical_urls_str.split(',') if ical_urls_str else []

            if not ical_urls or not any(ical_urls):
                return None

            events_summary = self.event_service.get_relevant_events_summary(ical_urls)
            if not events_summary.get('available'):
                return None

            # Extract DJ-relevant information
            dj_mentions = self.event_service.get_dj_event_mentions(ical_urls)

            return {
                'summary': events_summary['summary_text'],
                'today_count': len(events_summary['events_by_timeframe'].get('today', [])),
                'tonight_count': len(events_summary['events_by_timeframe'].get('tonight', [])),
                'happening_now': len(events_summary['events_by_timeframe'].get('happening_now', [])),
                'dj_mentions': dj_mentions,
                'raw_data': events_summary
            }
        except Exception as e:
            print(f"Error getting events context: {e}")
            return None

    def _get_time_context(self) -> Dict[str, Any]:
        """Get time-based context information"""
        now = datetime.now()
        hour = now.hour
        day_name = now.strftime('%A')

        # Determine time period
        if 5 <= hour < 9:
            period = 'morning'
            mood = 'energizing'
        elif 9 <= hour < 12:
            period = 'late_morning'
            mood = 'productive'
        elif 12 <= hour < 14:
            period = 'lunch'
            mood = 'relaxed'
        elif 14 <= hour < 17:
            period = 'afternoon'
            mood = 'focused'
        elif 17 <= hour < 20:
            period = 'evening'
            mood = 'unwinding'
        elif 20 <= hour < 23:
            period = 'night'
            mood = 'mellow'
        else:
            period = 'late_night'
            mood = 'calm'

        return {
            'current_time': now.isoformat(),
            'hour': hour,
            'day_name': day_name,
            'is_weekend': day_name in ['Saturday', 'Sunday'],
            'period': period,
            'suggested_mood': mood
        }

    def _weather_to_mood(self, weather: Dict[str, Any]) -> str:
        """Convert weather conditions to mood suggestion"""
        conditions = weather['weather']['description'].lower()
        temp = weather['temperature']['current']

        # Weather-based mood mapping
        if 'storm' in conditions or 'thunder' in conditions:
            return 'dramatic'
        elif 'rain' in conditions or 'drizzle' in conditions:
            return 'cozy'
        elif 'snow' in conditions:
            return 'peaceful'
        elif 'cloud' in conditions:
            return 'contemplative'
        elif 'clear' in conditions or 'sun' in conditions:
            if temp > 75:
                return 'upbeat'
            else:
                return 'bright'
        else:
            return 'neutral'

    def add_user_message(self, playlist: Playlist, message: str, user_id: Optional[str] = None) -> Dict[str, Any]:
        """Add user message to context"""
        context_update = {
            'user_message': message,
            'user_id': user_id,
            'requires_adaptation': True
        }

        return self.update_context(playlist, 'user_input', context_update)

    def add_track_played(self, playlist: Playlist, track_info: Dict[str, Any]) -> Dict[str, Any]:
        """Add information about a track that was played"""
        context_update = {
            'track_played': track_info,
            'playlist_position': track_info.get('position'),
            'trigger_next_evaluation': True
        }

        return self.update_context(playlist, 'track_played', context_update)

    def should_regenerate_playlist(self, playlist: Playlist) -> Dict[str, Any]:
        """Determine if playlist should be regenerated based on context"""
        context = self.get_current_context(playlist)
        reasons = []

        # Check for user requests
        recent_updates = []
        for ctx in playlist.contexts.order_by(playlist.contexts.property.mapper.class_.created_at.desc()).limit(5):
            try:
                data = json.loads(ctx.context_data)
                if data.get('update_type') in ['user_input', 'track_played']:
                    recent_updates.append(data)
            except:
                continue

        # Look for adaptation triggers
        for update in recent_updates:
            if update.get('data', {}).get('requires_adaptation'):
                reasons.append('user_request')
            if update.get('data', {}).get('trigger_next_evaluation'):
                reasons.append('track_completion')

        # Check time-based regeneration
        last_generation = context.get('last_generation')
        if last_generation:
            try:
                last_gen_time = datetime.fromisoformat(last_generation)
                hours_since = (datetime.now() - last_gen_time).total_seconds() / 3600
                if hours_since > 2:  # Regenerate every 2 hours
                    reasons.append('time_based')
            except:
                pass

        return {
            'should_regenerate': len(reasons) > 0,
            'reasons': reasons,
            'context': context
        }

    def _ensure_json_serializable(self, obj):
        """Recursively ensure all objects are JSON serializable"""
        if isinstance(obj, dict):
            return {k: self._ensure_json_serializable(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self._ensure_json_serializable(item) for item in obj]
        elif isinstance(obj, datetime):
            return obj.isoformat()
        elif hasattr(obj, 'isoformat'):  # date objects
            return obj.isoformat()
        elif hasattr(obj, '__dict__'):
            # Convert objects to their dict representation
            try:
                return self._ensure_json_serializable(obj.__dict__)
            except:
                return str(obj)
        else:
            return obj