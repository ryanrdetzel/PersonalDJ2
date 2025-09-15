from flask import jsonify, request
from datetime import datetime, date
from app.services.playlist_engine import PlaylistEngine
from . import bp

# Initialize the playlist engine
playlist_engine = PlaylistEngine()

@bp.route('/control/message', methods=['POST'])
def handle_user_message():
    """Handle user message for playlist control"""
    try:
        data = request.get_json()

        if not data or 'message' not in data:
            return jsonify({
                'success': False,
                'error': 'Message is required'
            }), 400

        message = data['message']
        user_id = data.get('user_id')
        playlist_date = data.get('date')

        # Get or create playlist
        if playlist_date:
            try:
                target_date = datetime.strptime(playlist_date, '%Y-%m-%d').date()
                from app.models import Playlist
                playlist = Playlist.get_by_date(target_date)
                if not playlist:
                    return jsonify({
                        'success': False,
                        'error': f'No playlist found for {playlist_date}'
                    }), 404
            except ValueError:
                return jsonify({
                    'success': False,
                    'error': 'Invalid date format. Use YYYY-MM-DD'
                }), 400
        else:
            from app.models import Playlist
            playlist = Playlist.get_or_create_today()

        # Handle the message
        result = playlist_engine.handle_user_message(playlist.id, message, user_id)

        return jsonify(result)

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/control/track-played', methods=['POST'])
def handle_track_played():
    """Handle track played event"""
    try:
        data = request.get_json()

        if not data:
            return jsonify({
                'success': False,
                'error': 'Track info is required'
            }), 400

        playlist_id = data.get('playlist_id')
        if not playlist_id:
            # Default to today's playlist
            from app.models import Playlist
            playlist = Playlist.get_or_create_today()
            playlist_id = playlist.id

        # Handle the track played event
        result = playlist_engine.handle_track_played(playlist_id, data)

        return jsonify(result)

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/control/initialize', methods=['POST'])
def initialize_playlist():
    """Initialize a fresh playlist for a specific date"""
    try:
        data = request.get_json() or {}
        playlist_date = data.get('date')

        if playlist_date:
            try:
                target_date = datetime.strptime(playlist_date, '%Y-%m-%d').date()
            except ValueError:
                return jsonify({
                    'success': False,
                    'error': 'Invalid date format. Use YYYY-MM-DD'
                }), 400
        else:
            target_date = None  # Will default to today

        # Initialize the playlist
        playlist = playlist_engine.initialize_daily_playlist(target_date)

        return jsonify({
            'success': True,
            'message': 'Playlist initialized successfully',
            'playlist': {
                'id': playlist.id,
                'date': playlist.date.isoformat() if hasattr(playlist.date, 'isoformat') else str(playlist.date),
                'status': playlist.status
            }
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/control/status/<int:playlist_id>')
def get_playlist_status(playlist_id):
    """Get comprehensive playlist status"""
    try:
        result = playlist_engine.get_playlist_status(playlist_id)
        return jsonify(result)

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/control/status')
def get_today_status():
    """Get today's playlist status"""
    try:
        from app.models import Playlist
        playlist = Playlist.get_or_create_today()
        result = playlist_engine.get_playlist_status(playlist.id)
        return jsonify(result)

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/control/refresh-queue/<int:playlist_id>', methods=['POST'])
def refresh_queue(playlist_id):
    """Manually refresh the queue for a playlist"""
    try:
        from app.models import Playlist
        playlist = Playlist.query.get(playlist_id)

        if not playlist:
            return jsonify({
                'success': False,
                'error': 'Playlist not found'
            }), 404

        # Use the private method through the engine
        result = playlist_engine._refresh_queue(playlist)
        return jsonify(result)

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500