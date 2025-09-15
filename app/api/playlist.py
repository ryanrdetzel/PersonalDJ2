from flask import jsonify, request
from datetime import date, datetime
from app.models import Playlist, PlaylistItem, PlaylistRule
from app.services import WeatherService, EventService
from . import bp

@bp.route('/playlist/today')
def get_todays_playlist():
    """Get or create today's playlist"""
    try:
        playlist = Playlist.get_or_create_today()
        return jsonify({
            'success': True,
            'playlist': playlist.to_dict()
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/playlist/<playlist_date>')
def get_playlist_by_date(playlist_date):
    """Get playlist for specific date (YYYY-MM-DD format)"""
    try:
        target_date = datetime.strptime(playlist_date, '%Y-%m-%d').date()
        playlist = Playlist.get_by_date(target_date)

        if not playlist:
            return jsonify({
                'success': False,
                'error': 'Playlist not found for that date'
            }), 404

        return jsonify({
            'success': True,
            'playlist': playlist.to_dict()
        })
    except ValueError:
        return jsonify({
            'success': False,
            'error': 'Invalid date format. Use YYYY-MM-DD'
        }), 400
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/playlist/context')
def get_playlist_context():
    """Get merged context for today's playlist"""
    try:
        playlist = Playlist.get_or_create_today()
        context = playlist.get_merged_context()

        return jsonify({
            'success': True,
            'context': context,
            'playlist_id': playlist.id
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/playlist/queue')
def get_playlist_queue():
    """Get upcoming items in today's playlist"""
    try:
        limit = request.args.get('limit', 30, type=int)
        playlist = Playlist.get_or_create_today()
        items = playlist.get_pending_items(limit=limit)

        return jsonify({
            'success': True,
            'items': [item.to_dict() for item in items],
            'count': len(items),
            'playlist_id': playlist.id
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/playlist/rules')
def get_playlist_rules():
    """Get active rules for today's playlist"""
    try:
        playlist = Playlist.get_or_create_today()
        rules = playlist.get_active_rules()

        return jsonify({
            'success': True,
            'rules': [rule.to_dict() for rule in rules],
            'count': len(rules),
            'playlist_id': playlist.id
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/context/weather')
def get_weather_context():
    """Get current weather context"""
    try:
        weather_service = WeatherService()
        weather = weather_service.get_today_weather()

        if not weather:
            return jsonify({
                'success': False,
                'error': 'Unable to fetch weather data'
            }), 503

        return jsonify({
            'success': True,
            'weather': weather
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/context/events')
def get_events_context():
    """Get current events context"""
    try:
        from flask import current_app
        ical_urls = current_app.config.get('ICAL_URLS', [])

        if not ical_urls or not any(ical_urls):
            return jsonify({
                'success': True,
                'events': [],
                'message': 'No calendar URLs configured'
            })

        event_service = EventService()
        events = event_service.get_relevant_events_summary(ical_urls)

        return jsonify({
            'success': True,
            'events': events
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500