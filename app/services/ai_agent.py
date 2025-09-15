import os
import json
import openai
from typing import Dict, List, Any, Optional
from datetime import datetime

from app.models import Playlist, PlaylistItem, PlaylistRule


class AIPlaylistAgent:
    """AI agent for generating and adapting playlists based on context and rules"""

    def __init__(self):
        self.client = None

    def _initialize_openai(self):
        """Initialize OpenAI client if API key is available"""
        try:
            from flask import current_app
            api_key = current_app.config.get('OPENAI_API_KEY')
        except RuntimeError:
            # Outside app context, try environment variable
            api_key = os.getenv('OPENAI_API_KEY')

        if api_key:
            self.client = openai.OpenAI(api_key=api_key)
        else:
            print("Warning: OPENAI_API_KEY not found. AI features will use fallback logic.")

    def generate_playlist_items(self, playlist: Playlist, context: Dict[str, Any],
                               target_count: int = 20) -> List[Dict[str, Any]]:
        """Generate playlist items based on context and rules"""
        # Initialize OpenAI if not already done
        if self.client is None:
            self._initialize_openai()

        if self.client:
            return self._ai_generate_items(playlist, context, target_count)
        else:
            return self._fallback_generate_items(playlist, context, target_count)

    def _ai_generate_items(self, playlist: Playlist, context: Dict[str, Any],
                          target_count: int) -> List[Dict[str, Any]]:
        """Use AI to generate playlist items"""
        try:
            # Get active rules
            rules = playlist.get_active_rules()
            rules_text = self._format_rules_for_ai(rules)

            # Format context for AI
            context_text = self._format_context_for_ai(context)

            # Create AI prompt
            prompt = self._build_playlist_generation_prompt(
                context_text, rules_text, target_count
            )

            response = self.client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system", "content": self._get_system_prompt()},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=2000
            )

            # Parse AI response
            ai_response = response.choices[0].message.content
            return self._parse_ai_playlist_response(ai_response)

        except Exception as e:
            print(f"AI generation failed: {e}")
            return self._fallback_generate_items(playlist, context, target_count)

    def _fallback_generate_items(self, playlist: Playlist, context: Dict[str, Any],
                                target_count: int) -> List[Dict[str, Any]]:
        """Fallback playlist generation without AI using real music library"""
        items = []

        # Initialize music library service
        from app.services import MusicLibraryService
        music_service = MusicLibraryService()

        # Determine music mood based on context
        mood = self._determine_mood_from_context(context)
        time_period = context.get('time_context', {}).get('period', 'day')

        # Generate mix of music and DJ spots
        music_count = int(target_count * 0.8)  # 80% music
        dj_spot_count = target_count - music_count

        # Add opening DJ spot
        if dj_spot_count > 0:
            items.append({
                'item_type': 'dj_spot',
                'title': f'Welcome to your {time_period} playlist',
                'content': self._generate_fallback_dj_content(context, 'opening'),
                'duration_seconds': 30
            })
            dj_spot_count -= 1

        # Get recently played songs to avoid repetition
        recently_played = music_service.get_recently_played(days=7)
        recently_played_ids = [song['id'] for song in recently_played]

        # Generate music items based on mood and rules using real music library
        selected_songs = self._select_songs_from_library(
            music_service, mood, context, music_count, recently_played_ids, playlist
        )

        for song in selected_songs:
            items.append(self._convert_library_song_to_item(song))

        # Add remaining DJ spots throughout
        if dj_spot_count > 0:
            # Distribute DJ spots evenly throughout the playlist
            music_items = [item for item in items if item['item_type'] == 'music']
            dj_interval = max(1, len(music_items) // dj_spot_count)

            for i in range(dj_spot_count):
                insert_pos = (i + 1) * dj_interval + i  # Account for previous DJ spots
                dj_content = self._generate_fallback_dj_content(context, 'transition')

                dj_item = {
                    'item_type': 'dj_spot',
                    'title': f'DJ Transition {i + 1}',
                    'content': dj_content,
                    'duration_seconds': 20
                }

                # Insert at the calculated position
                if insert_pos < len(items):
                    items.insert(insert_pos, dj_item)
                else:
                    items.append(dj_item)

        return items[:target_count]

    def adapt_playlist(self, playlist: Playlist, context: Dict[str, Any],
                      user_message: Optional[str] = None) -> List[Dict[str, Any]]:
        """Adapt existing playlist based on new context or user input"""
        # Initialize OpenAI if not already done
        if self.client is None:
            self._initialize_openai()

        if self.client and user_message:
            return self._ai_adapt_playlist(playlist, context, user_message)
        else:
            return self._fallback_adapt_playlist(playlist, context, user_message)

    def _ai_adapt_playlist(self, playlist: Playlist, context: Dict[str, Any],
                          user_message: str) -> List[Dict[str, Any]]:
        """Use AI to adapt playlist based on user input"""
        try:
            # Get current modifiable items
            modifiable_items = playlist.get_modifiable_items()
            current_items = [item.to_dict() for item in modifiable_items]

            # Create adaptation prompt
            prompt = self._build_adaptation_prompt(context, user_message, current_items)

            response = self.client.chat.completions.create(
                model="gpt-4",
                messages=[
                    {"role": "system", "content": self._get_adaptation_system_prompt()},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.7,
                max_tokens=1500
            )

            ai_response = response.choices[0].message.content
            return self._parse_ai_adaptation_response(ai_response)

        except Exception as e:
            print(f"AI adaptation failed: {e}")
            return self._fallback_adapt_playlist(playlist, context, user_message)

    def _determine_mood_from_context(self, context: Dict[str, Any]) -> str:
        """Determine music mood from context"""
        # Check weather mood
        weather_mood = context.get('weather', {}).get('mood', 'neutral')

        # Check time-based mood
        time_mood = context.get('time_context', {}).get('suggested_mood', 'neutral')

        # Priority: weather mood if strong, otherwise time mood
        if weather_mood in ['dramatic', 'cozy', 'peaceful']:
            return weather_mood
        else:
            return time_mood


    def _generate_fallback_dj_content(self, context: Dict[str, Any], spot_type: str) -> str:
        """Generate DJ content without AI"""
        weather = context.get('weather', {})
        time_context = context.get('time_context', {})
        events = context.get('events', {})

        if spot_type == 'opening':
            content = f"Good {time_context.get('period', 'day')}! "
            if weather.get('conditions'):
                content += f"It's {weather['conditions']} outside with a temperature of {weather['temperature']['current']}°F. "
            if events.get('today_count', 0) > 0:
                content += f"You have {events['today_count']} events today. "
            content += "Let's start your personalized playlist!"

        else:  # transition
            content = "Here's your next track, perfectly selected for this moment."
            if weather.get('mood'):
                content += f" The {weather['mood']} weather inspired this choice."

        return content

    def _get_system_prompt(self) -> str:
        """Get system prompt for playlist generation"""
        return """You are an expert DJ and music curator. Your job is to create personalized playlists that perfectly match the context, mood, and user preferences.

You should:
- Consider weather, time of day, and events when selecting music
- Follow any specified rules strictly
- Create a good mix of music and DJ commentary
- Ensure smooth transitions between songs
- Adapt to the user's mood and preferences
- Suggest popular, well-known songs that are likely to be in a music library
- Focus on classic hits, popular albums, and mainstream artists

When selecting music, prefer:
- Well-known artists (Beatles, Rolling Stones, Bob Dylan, Radiohead, etc.)
- Popular songs from major albums
- Classic hits from various decades
- Mainstream genres (Rock, Pop, Jazz, Hip-Hop, Folk, etc.)

Respond with a JSON array of playlist items, each containing:
- item_type: 'music' or 'dj_spot'
- title: Song title or DJ spot description
- artist: Artist name (for music)
- genre: Music genre
- duration_seconds: Duration
- content: DJ script (for DJ spots)
- metadata: Additional information"""

    def _get_adaptation_system_prompt(self) -> str:
        """Get system prompt for playlist adaptation"""
        return """You are a DJ adapting a playlist based on user feedback. The user has made a request or given feedback, and you need to modify the upcoming songs accordingly.

You should:
- Understand the user's intent from their message
- Modify only the songs that haven't been locked for playback
- Maintain good flow and transitions
- Respect any existing rules
- Provide a brief explanation of changes made

Respond with JSON containing:
- changes: Array of modifications to make
- explanation: Brief explanation of changes
- new_items: Any new items to add"""

    def _build_playlist_generation_prompt(self, context_text: str, rules_text: str, target_count: int) -> str:
        """Build prompt for playlist generation"""
        return f"""Generate a {target_count}-item playlist based on this context and rules.

CONTEXT:
{context_text}

RULES TO FOLLOW:
{rules_text}

Please create a balanced mix of music and DJ spots that fits this context perfectly. Include opening and transition DJ spots with personalized content based on the weather, events, and time of day."""

    def _build_adaptation_prompt(self, context: Dict[str, Any], user_message: str, current_items: List[Dict]) -> str:
        """Build prompt for playlist adaptation"""
        return f"""The user said: "{user_message}"

Current upcoming items:
{json.dumps(current_items, indent=2)}

Current context:
{json.dumps(context, indent=2)}

Please adapt the playlist based on the user's request while maintaining good flow and respecting the context."""

    def _format_context_for_ai(self, context: Dict[str, Any]) -> str:
        """Format context information for AI prompt"""
        parts = []

        if 'weather' in context:
            weather = context['weather']
            parts.append(f"Weather: {weather['conditions']}, {weather['temperature']['current']}°F, mood: {weather['mood']}")

        if 'time_context' in context:
            time_ctx = context['time_context']
            parts.append(f"Time: {time_ctx['period']} on {time_ctx['day_name']}, mood: {time_ctx['suggested_mood']}")

        if 'events' in context and context['events'].get('today_count', 0) > 0:
            events = context['events']
            parts.append(f"Events: {events['today_count']} events today - {events['summary']}")

        return "\n".join(parts) if parts else "No specific context available"

    def _format_rules_for_ai(self, rules: List[PlaylistRule]) -> str:
        """Format rules for AI prompt"""
        if not rules:
            return "No specific rules"

        formatted = []
        for rule in rules:
            rule_text = f"- {rule.rule_type.upper()}: {rule.criteria}"
            if rule.start_time or rule.end_time:
                rule_text += f" (Time: {rule.start_time or 'any'} to {rule.end_time or 'any'})"
            formatted.append(rule_text)

        return "\n".join(formatted)

    def _parse_ai_playlist_response(self, response: str) -> List[Dict[str, Any]]:
        """Parse AI response into playlist items and enhance with real music library data"""
        try:
            # Try to extract JSON from response
            start_idx = response.find('[')
            end_idx = response.rfind(']') + 1
            if start_idx >= 0 and end_idx > start_idx:
                json_str = response[start_idx:end_idx]
                ai_items = json.loads(json_str)

                # Enhance music items with real library data
                enhanced_items = []
                for item in ai_items:
                    if item.get('item_type') == 'music':
                        enhanced_item = self._enhance_music_item_with_library(item)
                        enhanced_items.append(enhanced_item)
                    else:
                        enhanced_items.append(item)

                return enhanced_items
        except Exception as e:
            print(f"Error parsing AI response: {e}")

        # Fallback: return empty list
        return []

    def _parse_ai_adaptation_response(self, response: str) -> List[Dict[str, Any]]:
        """Parse AI adaptation response"""
        try:
            # Try to extract JSON from response
            start_idx = response.find('{')
            end_idx = response.rfind('}') + 1
            if start_idx >= 0 and end_idx > start_idx:
                json_str = response[start_idx:end_idx]
                adaptation_data = json.loads(json_str)
                return adaptation_data.get('new_items', [])
        except:
            pass

        return []

    def _fallback_adapt_playlist(self, playlist: Playlist, context: Dict[str, Any],
                                user_message: Optional[str]) -> List[Dict[str, Any]]:
        """Fallback adaptation logic"""
        if not user_message:
            return []

        # Simple keyword-based adaptation
        message_lower = user_message.lower()

        if any(word in message_lower for word in ['upbeat', 'energetic', 'pump up']):
            mood = 'energizing'
        elif any(word in message_lower for word in ['calm', 'relax', 'chill']):
            mood = 'mellow'
        elif any(word in message_lower for word in ['jazz', 'smooth']):
            mood = 'contemplative'
        else:
            mood = 'neutral'

        # Generate a few new items with the requested mood using real music library
        from app.services import MusicLibraryService
        music_service = MusicLibraryService()

        # Get recently played songs to avoid repetition
        recently_played = music_service.get_recently_played(days=3)
        recently_played_ids = [song['id'] for song in recently_played]

        selected_songs = self._select_songs_from_library(
            music_service, mood, context, 3, recently_played_ids, playlist
        )

        items = []
        for song in selected_songs:
            items.append(self._convert_library_song_to_item(song))

        return items

    def _select_songs_from_library(self, music_service, mood: str, context: Dict[str, Any],
                                   count: int, exclude_ids: List[int], playlist: Playlist) -> List[Dict[str, Any]]:
        """Select songs from the music library based on mood and context"""
        # Mood-based genre mapping
        mood_genres = {
            'energizing': ['Pop', 'Rock', 'Electronic', 'Dance'],
            'upbeat': ['Pop', 'Dance', 'Funk', 'Rock'],
            'cozy': ['Indie', 'Folk', 'Jazz', 'Indie Rock'],
            'peaceful': ['Folk', 'Jazz', 'Indie', 'Alternative'],
            'dramatic': ['Rock', 'Alternative', 'Indie Rock'],
            'bright': ['Pop', 'Indie', 'Electronic', 'Indie Rock'],
            'mellow': ['Jazz', 'Indie', 'R&B', 'Folk'],
            'contemplative': ['Indie', 'Alternative', 'Folk', 'Indie Rock']
        }

        # Get energy level mapping for mood
        mood_energy = {
            'energizing': (6, 10),
            'upbeat': (6, 9),
            'cozy': (3, 6),
            'peaceful': (1, 5),
            'dramatic': (5, 8),
            'bright': (5, 8),
            'mellow': (2, 5),
            'contemplative': (3, 6)
        }

        # Apply playlist rules
        rules = playlist.get_active_rules()
        explicit_ok = True
        preferred_genres = mood_genres.get(mood, ['Pop', 'Rock', 'Indie'])

        for rule in rules:
            if rule.rule_type == 'block' and 'explicit' in rule.criteria.lower():
                explicit_ok = False
            elif rule.rule_type == 'prefer' and any(genre.lower() in rule.criteria.lower()
                                                    for genre in music_service.get_genres()):
                # Extract preferred genres from rule
                rule_genres = [g for g in music_service.get_genres()
                              if g.lower() in rule.criteria.lower()]
                if rule_genres:
                    preferred_genres = rule_genres

        selected_songs = []
        attempts = 0
        max_attempts = count * 5  # Try up to 5x the needed count

        energy_min, energy_max = mood_energy.get(mood, (3, 7))

        # Try to get songs matching mood and rules
        while len(selected_songs) < count and attempts < max_attempts:
            attempts += 1

            # Pick a genre from the preferred list
            genre = preferred_genres[attempts % len(preferred_genres)]

            # Search for songs
            candidates = music_service.search_songs(
                genre=genre,
                energy_min=energy_min,
                energy_max=energy_max,
                explicit_ok=explicit_ok,
                limit=20  # Get multiple options
            )

            # Filter out recently played and already selected
            candidates = [song for song in candidates
                         if song['id'] not in exclude_ids
                         and song['id'] not in [s['id'] for s in selected_songs]
                         and music_service.file_exists(song)]

            # Add candidates until we have enough
            for candidate in candidates:
                if len(selected_songs) >= count:
                    break
                selected_songs.append(candidate)

        # If we still don't have enough, get random songs
        if len(selected_songs) < count:
            remaining_needed = count - len(selected_songs)
            random_songs = music_service.search_songs(
                explicit_ok=explicit_ok,
                limit=remaining_needed * 3
            )

            random_songs = [song for song in random_songs
                           if song['id'] not in exclude_ids
                           and song['id'] not in [s['id'] for s in selected_songs]
                           and music_service.file_exists(song)]

            selected_songs.extend(random_songs[:remaining_needed])

        return selected_songs[:count]

    def _convert_library_song_to_item(self, song: Dict[str, Any]) -> Dict[str, Any]:
        """Convert a music library song to a playlist item"""
        return {
            'item_type': 'music',
            'title': song.get('title', 'Unknown Title'),
            'artist': song.get('artist', 'Unknown Artist'),
            'duration_seconds': song.get('duration_seconds', 180),
            'music_id': song['id'],
            'file_path': song.get('file_path'),
            'metadata': {
                'genre': song.get('genre'),
                'album': song.get('album'),
                'year': song.get('year'),
                'energy_level': song.get('energy_level'),
                'explicit': song.get('explicit'),
                'source': 'music_library'
            }
        }

    def _enhance_music_item_with_library(self, ai_item: Dict[str, Any]) -> Dict[str, Any]:
        """Enhance AI-generated music item with real library data"""
        from app.services import MusicLibraryService
        music_service = MusicLibraryService()

        ai_title = ai_item.get('title', '').lower()
        ai_artist = ai_item.get('artist', '').lower()
        ai_genre = ai_item.get('genre', '').lower()

        # Strategy 1: Try exact title and artist match
        if ai_title and ai_artist:
            library_song = music_service.get_song_by_title_artist(ai_title, ai_artist)
            if library_song:
                return self._convert_library_song_to_item(library_song)

        # Strategy 2: Search by artist and find similar songs
        if ai_artist:
            artist_songs = music_service.search_songs(artist=ai_artist, limit=10)
            if artist_songs:
                # Pick the first available song by this artist
                for song in artist_songs:
                    if music_service.file_exists(song):
                        return self._convert_library_song_to_item(song)

        # Strategy 3: Search by genre if specified
        if ai_genre:
            genre_songs = music_service.search_songs(genre=ai_genre, limit=20)
            if genre_songs:
                # Pick a random song from this genre
                import random
                available_songs = [s for s in genre_songs if music_service.file_exists(s)]
                if available_songs:
                    selected_song = random.choice(available_songs)
                    return self._convert_library_song_to_item(selected_song)

        # Strategy 4: Fallback to a random song that matches the general vibe
        mood = ai_item.get('mood', 'neutral')
        fallback_songs = music_service.search_songs(limit=50)
        available_songs = [s for s in fallback_songs if music_service.file_exists(s)]

        if available_songs:
            import random
            selected_song = random.choice(available_songs)
            enhanced_item = self._convert_library_song_to_item(selected_song)

            # Keep AI-suggested metadata where it makes sense
            enhanced_item['metadata']['ai_suggested_title'] = ai_item.get('title')
            enhanced_item['metadata']['ai_suggested_artist'] = ai_item.get('artist')
            enhanced_item['metadata']['ai_suggested_mood'] = mood

            return enhanced_item

        # Last resort: return AI item as-is (will be a placeholder)
        return ai_item