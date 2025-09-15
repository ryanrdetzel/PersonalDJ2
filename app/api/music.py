import os
import mimetypes
from flask import jsonify, request, send_file, Response, current_app, make_response
from werkzeug.exceptions import NotFound
from app.models import Playlist, PlaylistItem
from app.services import MusicLibraryService
from . import bp

@bp.route('/music/<int:item_id>')
def serve_music_file(item_id):
    """Serve actual music file by playlist item ID with streaming support"""
    try:
        # Get the playlist item
        item = PlaylistItem.query.get(item_id)
        if not item:
            return jsonify({
                'success': False,
                'error': 'Playlist item not found'
            }), 404

        # Only serve music files
        if item.item_type != 'music':
            return jsonify({
                'success': False,
                'error': 'Item is not a music file'
            }), 400

        music_service = MusicLibraryService()

        # Get song from music library if we have a music_id
        song = None
        file_path = None

        if hasattr(item, 'music_id') and item.music_id:
            song = music_service.get_song_by_id(item.music_id)
            if song:
                file_path = music_service.get_full_file_path(song)

        # Fallback: use file_path from playlist item
        if not file_path and item.file_path:
            if os.path.isabs(item.file_path):
                file_path = item.file_path
            else:
                # Assume it's relative to music directory
                base_path = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
                file_path = os.path.join(base_path, 'music', item.file_path)

        if not file_path or not os.path.isfile(file_path):
            return jsonify({
                'success': False,
                'error': 'Music file not found on disk'
            }), 404

        # Record the play event
        if song:
            music_service.record_play(song['id'])

        # Mark item as playing/played
        if item.status == 'pending' or item.status == 'queued':
            item.status = 'playing'
            item.save()

        # Determine MIME type
        mime_type, _ = mimetypes.guess_type(file_path)
        if not mime_type or not mime_type.startswith('audio/'):
            mime_type = 'audio/mpeg'  # Default to MP3

        # Get file size for Content-Length
        file_size = os.path.getsize(file_path)

        # Handle Range requests for streaming
        range_header = request.headers.get('Range')
        if range_header:
            return _handle_range_request(file_path, file_size, mime_type, range_header)

        # Serve the complete file
        response = make_response(send_file(
            file_path,
            mimetype=mime_type,
            as_attachment=False,
            download_name=f"{item.artist} - {item.title}.mp3" if item.artist and item.title else None
        ))

        # Add headers for streaming
        response.headers['Accept-Ranges'] = 'bytes'
        response.headers['Content-Length'] = str(file_size)
        response.headers['Cache-Control'] = 'public, max-age=3600'

        return response

    except Exception as e:
        current_app.logger.error(f"Error serving music file {item_id}: {str(e)}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

def _handle_range_request(file_path, file_size, mime_type, range_header):
    """Handle HTTP Range requests for audio streaming"""
    try:
        # Parse range header (e.g., "bytes=0-1023" or "bytes=1024-")
        range_match = range_header.replace('bytes=', '').split('-')
        start = int(range_match[0]) if range_match[0] else 0
        end = int(range_match[1]) if range_match[1] else file_size - 1

        # Ensure valid range
        start = max(0, start)
        end = min(file_size - 1, end)
        content_length = end - start + 1

        # Read the requested range
        with open(file_path, 'rb') as f:
            f.seek(start)
            data = f.read(content_length)

        response = Response(
            data,
            206,  # Partial Content
            {
                'Content-Type': mime_type,
                'Accept-Ranges': 'bytes',
                'Content-Length': str(content_length),
                'Content-Range': f'bytes {start}-{end}/{file_size}',
                'Cache-Control': 'public, max-age=3600'
            }
        )

        return response

    except (ValueError, IOError) as e:
        current_app.logger.error(f"Error handling range request: {str(e)}")
        return jsonify({'error': 'Invalid range request'}), 416

@bp.route('/playlist/today.m3u8')
def get_todays_playlist_m3u():
    """Generate M3U8 playlist for today's queue"""
    try:
        playlist = Playlist.get_or_create_today()
        items = playlist.get_pending_items(limit=50)  # Reasonable limit for M3U

        # Generate M3U8 content
        m3u_lines = ['#EXTM3U']

        for item in items:
            if item.item_type == 'music':
                # Add track info
                duration = item.duration_seconds if item.duration_seconds else 0
                artist = item.artist or 'Unknown Artist'
                title = item.title or 'Unknown Title'

                m3u_lines.append(f'#EXTINF:{duration},{artist} - {title}')

                # Add URL to serve the file
                file_url = request.url_root.rstrip('/') + f'/api/music/{item.id}'
                m3u_lines.append(file_url)

        m3u_content = '\n'.join(m3u_lines)

        response = make_response(m3u_content)
        response.headers['Content-Type'] = 'application/vnd.apple.mpegurl'
        response.headers['Content-Disposition'] = f'inline; filename="PersonalDJ-{playlist.date}.m3u8"'

        # Cache for a short time since playlist can change
        response.headers['Cache-Control'] = 'public, max-age=300'  # 5 minutes

        return response

    except Exception as e:
        current_app.logger.error(f"Error generating M3U playlist: {str(e)}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/playlist/<playlist_date>.m3u8')
def get_playlist_m3u_by_date(playlist_date):
    """Generate M3U8 playlist for a specific date"""
    try:
        from datetime import datetime
        target_date = datetime.strptime(playlist_date, '%Y-%m-%d').date()
        playlist = Playlist.get_by_date(target_date)

        if not playlist:
            return jsonify({
                'success': False,
                'error': 'Playlist not found for that date'
            }), 404

        items = playlist.get_pending_items(limit=50)

        # Generate M3U8 content
        m3u_lines = ['#EXTM3U']

        for item in items:
            if item.item_type == 'music':
                duration = item.duration_seconds if item.duration_seconds else 0
                artist = item.artist or 'Unknown Artist'
                title = item.title or 'Unknown Title'

                m3u_lines.append(f'#EXTINF:{duration},{artist} - {title}')

                file_url = request.url_root.rstrip('/') + f'/api/music/{item.id}'
                m3u_lines.append(file_url)

        m3u_content = '\n'.join(m3u_lines)

        response = make_response(m3u_content)
        response.headers['Content-Type'] = 'application/vnd.apple.mpegurl'
        response.headers['Content-Disposition'] = f'inline; filename="PersonalDJ-{playlist_date}.m3u8"'
        response.headers['Cache-Control'] = 'public, max-age=300'

        return response

    except ValueError:
        return jsonify({
            'success': False,
            'error': 'Invalid date format. Use YYYY-MM-DD'
        }), 400
    except Exception as e:
        current_app.logger.error(f"Error generating M3U playlist for {playlist_date}: {str(e)}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/library/stats')
def get_library_stats():
    """Get music library statistics"""
    try:
        music_service = MusicLibraryService()
        stats = music_service.get_library_stats()

        return jsonify({
            'success': True,
            'stats': stats
        })
    except Exception as e:
        current_app.logger.error(f"Error getting library stats: {str(e)}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/library/search')
def search_music_library():
    """Search the music library"""
    try:
        # Get query parameters
        genre = request.args.get('genre')
        artist = request.args.get('artist')
        energy_min = request.args.get('energy_min', type=int)
        energy_max = request.args.get('energy_max', type=int)
        explicit_ok = request.args.get('explicit_ok', 'true').lower() == 'true'
        limit = request.args.get('limit', 20, type=int)

        music_service = MusicLibraryService()
        songs = music_service.search_songs(
            genre=genre,
            artist=artist,
            energy_min=energy_min,
            energy_max=energy_max,
            explicit_ok=explicit_ok,
            limit=limit
        )

        return jsonify({
            'success': True,
            'songs': songs,
            'count': len(songs)
        })
    except Exception as e:
        current_app.logger.error(f"Error searching music library: {str(e)}")
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/test/fallback-generation')
def test_fallback_generation():
    """Test the fallback playlist generation with real music"""
    try:
        from app.services import AIPlaylistAgent
        from app.models import Playlist

        # Get today's playlist or create a test one
        playlist = Playlist.get_or_create_today()

        # Build a test context
        context = {
            'weather': {
                'mood': 'contemplative',
                'conditions': 'cloudy',
                'temperature': {'current': 72}
            },
            'time_context': {'period': 'evening'}
        }

        # Force fallback generation by creating agent without OpenAI
        ai_agent = AIPlaylistAgent()
        ai_agent.client = None  # Force fallback

        # Generate items using fallback
        items = ai_agent._fallback_generate_items(playlist, context, 5)

        return jsonify({
            'success': True,
            'items': items,
            'count': len(items)
        })
    except Exception as e:
        import traceback
        current_app.logger.error(f"Error testing fallback generation: {str(e)}")
        current_app.logger.error(traceback.format_exc())
        return jsonify({
            'success': False,
            'error': str(e),
            'traceback': traceback.format_exc()
        }), 500

@bp.route('/test/create-real-playlist', methods=['POST'])
def create_real_playlist():
    """Create a playlist using real music library (force fallback)"""
    try:
        from app.services import PlaylistEngine
        from app.models import Playlist
        import sqlite3

        # Clear existing playlist data
        from app.models.base import db
        db.session.execute(db.text("DELETE FROM playlist_items"))
        db.session.execute(db.text("DELETE FROM playlist_context"))
        db.session.execute(db.text("DELETE FROM playlists"))
        db.session.commit()

        # Create playlist engine and force fallback
        engine = PlaylistEngine()
        engine.ai_agent.client = None  # Force fallback mode

        # Initialize playlist
        playlist = engine.initialize_daily_playlist()

        return jsonify({
            'success': True,
            'playlist_id': playlist.id,
            'message': 'Real music playlist created successfully'
        })
    except Exception as e:
        import traceback
        current_app.logger.error(f"Error creating real playlist: {str(e)}")
        current_app.logger.error(traceback.format_exc())
        return jsonify({
            'success': False,
            'error': str(e),
            'traceback': traceback.format_exc()
        }), 500

@bp.route('/test/tts', methods=['POST'])
def test_tts_generation():
    """Test TTS generation"""
    try:
        from app.services import TTSService

        # Get content from request or use default
        try:
            data = request.get_json(silent=True) or {}
        except Exception:
            data = {}
        content = data.get('content',
            "Welcome to your PersonalDJ experience! The weather is perfect today, "
            "and I've got an amazing playlist lined up for you.")
        voice = data.get('voice', 'onyx')
        speed = data.get('speed', 0.95)

        tts_service = TTSService()

        # Test TTS functionality
        test_result = tts_service.test_tts_generation(content)

        if test_result['test_successful']:
            # Generate actual file for this request
            audio_file = tts_service.generate_dj_spot_audio(
                content=content,
                voice=voice,
                speed=speed,
                cache=True
            )

            if audio_file:
                file_info = tts_service.get_file_info(audio_file)
                return jsonify({
                    'success': True,
                    'audio_file': audio_file,
                    'file_info': file_info,
                    'test_result': test_result,
                    'content': content,
                    'voice': voice,
                    'speed': speed
                })
            else:
                return jsonify({
                    'success': False,
                    'error': 'Failed to generate audio file',
                    'test_result': test_result
                })
        else:
            return jsonify({
                'success': False,
                'error': test_result.get('error', 'TTS test failed'),
                'test_result': test_result
            })

    except Exception as e:
        import traceback
        current_app.logger.error(f"Error testing TTS: {str(e)}")
        current_app.logger.error(traceback.format_exc())
        return jsonify({
            'success': False,
            'error': str(e),
            'traceback': traceback.format_exc()
        }), 500

@bp.route('/tts/voices')
def get_tts_voices():
    """Get available TTS voices"""
    try:
        from app.services import TTSService
        tts_service = TTSService()

        return jsonify({
            'success': True,
            'voices': tts_service.get_voice_options(),
            'recommended': 'onyx',
            'tts_available': tts_service.client is not None
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500