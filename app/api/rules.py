from flask import jsonify, request
from app.models import PlaylistRule, Playlist
from app.services.rule_engine import RuleEngine
from . import bp

rule_engine = RuleEngine()

@bp.route('/rules', methods=['GET'])
def get_rules():
    """Get all rules (global and playlist-specific)"""
    try:
        playlist_id = request.args.get('playlist_id', type=int)
        active_only = request.args.get('active_only', 'true').lower() == 'true'

        query = PlaylistRule.query

        if playlist_id:
            # Get rules for specific playlist + global rules
            query = query.filter((PlaylistRule.playlist_id == playlist_id) | (PlaylistRule.playlist_id == None))
        else:
            # Get only global rules
            query = query.filter(PlaylistRule.playlist_id == None)

        if active_only:
            query = query.filter(PlaylistRule.status == 'active')

        rules = query.order_by(PlaylistRule.priority.desc()).all()

        return jsonify({
            'success': True,
            'rules': [rule.to_dict() for rule in rules],
            'count': len(rules)
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/rules', methods=['POST'])
def create_rule():
    """Create a new rule"""
    try:
        data = request.get_json()

        if not data:
            return jsonify({
                'success': False,
                'error': 'Rule data is required'
            }), 400

        # Validate required fields
        required_fields = ['name', 'criteria']
        for field in required_fields:
            if not data.get(field):
                return jsonify({
                    'success': False,
                    'error': f'{field} is required'
                }), 400

        # Validate criteria
        rule_type = data.get('rule_type', 'preference')
        is_valid, validation_message = rule_engine.validate_rule_criteria(data['criteria'], rule_type)

        if not is_valid:
            return jsonify({
                'success': False,
                'error': f'Invalid criteria: {validation_message}'
            }), 400

        # Create the rule
        playlist_id = data.get('playlist_id')  # None for global rules

        if playlist_id:
            rule = PlaylistRule.create_playlist_rule(
                playlist_id=playlist_id,
                name=data['name'],
                criteria=data['criteria'],
                rule_type=rule_type,
                start_time=data.get('start_time'),
                end_time=data.get('end_time'),
                day_of_week=data.get('day_of_week'),
                priority=data.get('priority', 50),
                status=data.get('status', 'active'),
                description=data.get('description')
            )
        else:
            rule = PlaylistRule.create_global_rule(
                name=data['name'],
                criteria=data['criteria'],
                rule_type=rule_type,
                start_time=data.get('start_time'),
                end_time=data.get('end_time'),
                day_of_week=data.get('day_of_week'),
                priority=data.get('priority', 50),
                status=data.get('status', 'active'),
                description=data.get('description')
            )

        rule.save()

        return jsonify({
            'success': True,
            'message': 'Rule created successfully',
            'rule': rule.to_dict()
        }), 201

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/rules/<int:rule_id>', methods=['PUT'])
def update_rule(rule_id):
    """Update an existing rule"""
    try:
        rule = PlaylistRule.query.get(rule_id)
        if not rule:
            return jsonify({
                'success': False,
                'error': 'Rule not found'
            }), 404

        data = request.get_json()
        if not data:
            return jsonify({
                'success': False,
                'error': 'Update data is required'
            }), 400

        # Validate criteria if being updated
        if 'criteria' in data:
            rule_type = data.get('rule_type', rule.rule_type)
            is_valid, validation_message = rule_engine.validate_rule_criteria(data['criteria'], rule_type)

            if not is_valid:
                return jsonify({
                    'success': False,
                    'error': f'Invalid criteria: {validation_message}'
                }), 400

        # Update fields
        updatable_fields = ['name', 'criteria', 'rule_type', 'start_time', 'end_time',
                           'day_of_week', 'priority', 'status', 'description']

        for field in updatable_fields:
            if field in data:
                setattr(rule, field, data[field])

        rule.save()

        return jsonify({
            'success': True,
            'message': 'Rule updated successfully',
            'rule': rule.to_dict()
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/rules/<int:rule_id>', methods=['DELETE'])
def delete_rule(rule_id):
    """Delete a rule"""
    try:
        rule = PlaylistRule.query.get(rule_id)
        if not rule:
            return jsonify({
                'success': False,
                'error': 'Rule not found'
            }), 404

        rule_name = rule.name
        rule.delete()

        return jsonify({
            'success': True,
            'message': f'Rule "{rule_name}" deleted successfully'
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/rules/<int:rule_id>/toggle', methods=['POST'])
def toggle_rule(rule_id):
    """Toggle rule active/disabled status"""
    try:
        rule = PlaylistRule.query.get(rule_id)
        if not rule:
            return jsonify({
                'success': False,
                'error': 'Rule not found'
            }), 404

        # Toggle status
        rule.status = 'disabled' if rule.status == 'active' else 'active'
        rule.save()

        return jsonify({
            'success': True,
            'message': f'Rule "{rule.name}" is now {rule.status}',
            'rule': rule.to_dict()
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/rules/test', methods=['POST'])
def test_rule():
    """Test a rule against sample item data"""
    try:
        data = request.get_json()

        if not data or 'criteria' not in data or 'item_data' not in data:
            return jsonify({
                'success': False,
                'error': 'Both criteria and item_data are required'
            }), 400

        # Create a temporary rule for testing
        rule_type = data.get('rule_type', 'prefer')
        temp_rule = PlaylistRule(
            name='Test Rule',
            criteria=data['criteria'],
            rule_type=rule_type,
            priority=50,
            status='active'
        )

        # Test the rule
        item_data = data['item_data']
        context = data.get('context', {})

        is_allowed, reasons = rule_engine.evaluate_item_against_rules(
            item_data, [temp_rule], context
        )

        score = rule_engine.score_item_with_rules(
            item_data, [temp_rule], context
        )

        return jsonify({
            'success': True,
            'test_results': {
                'is_allowed': is_allowed,
                'reasons': reasons,
                'score': score,
                'rule_type': rule_type,
                'criteria': data['criteria']
            }
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/rules/create-samples', methods=['POST'])
def create_sample_rules():
    """Create sample rules for testing"""
    try:
        data = request.get_json() or {}
        playlist_id = data.get('playlist_id')

        sample_rules = rule_engine.create_sample_rules(playlist_id)

        # Save all sample rules
        for rule in sample_rules:
            rule.save()

        return jsonify({
            'success': True,
            'message': f'Created {len(sample_rules)} sample rules',
            'rules': [rule.to_dict() for rule in sample_rules]
        })

    except Exception as e:
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500