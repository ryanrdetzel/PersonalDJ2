from datetime import datetime, time
from .base import db, BaseModel

class PlaylistRule(BaseModel):
    __tablename__ = 'playlist_rules'

    id = db.Column(db.Integer, primary_key=True)
    playlist_id = db.Column(db.Integer, db.ForeignKey('playlists.id', ondelete='CASCADE'), nullable=True)
    name = db.Column(db.String(100), nullable=False)
    start_time = db.Column(db.String(5))  # HH:MM format
    end_time = db.Column(db.String(5))    # HH:MM format
    day_of_week = db.Column(db.String(50))  # Comma-separated days
    criteria = db.Column(db.Text, nullable=False)
    rule_type = db.Column(db.String(20), default='preference', nullable=False)  # 'block', 'prefer', 'require'
    priority = db.Column(db.Integer, default=50)
    status = db.Column(db.String(20), default='active', nullable=False)
    description = db.Column(db.Text)

    def __init__(self, name, criteria, rule_type='preference', **kwargs):
        self.name = name
        self.criteria = criteria
        self.rule_type = rule_type

        # Optional fields
        self.playlist_id = kwargs.get('playlist_id')
        self.start_time = kwargs.get('start_time')
        self.end_time = kwargs.get('end_time')
        self.day_of_week = kwargs.get('day_of_week')
        self.priority = kwargs.get('priority', 50)
        self.status = kwargs.get('status', 'active')
        self.description = kwargs.get('description')

    def __repr__(self):
        return f'<PlaylistRule {self.name} ({self.rule_type})>'

    @property
    def is_global(self):
        """Check if this is a global rule (applies to all playlists)"""
        return self.playlist_id is None

    @property
    def days_list(self):
        """Get list of days this rule applies to"""
        if not self.day_of_week:
            return ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
        return [day.strip() for day in self.day_of_week.split(',')]

    @days_list.setter
    def days_list(self, days):
        """Set days from a list"""
        if isinstance(days, list):
            self.day_of_week = ','.join(days)
        else:
            self.day_of_week = days

    @property
    def start_time_obj(self):
        """Convert start_time string to time object"""
        if not self.start_time:
            return None
        try:
            hour, minute = self.start_time.split(':')
            return time(int(hour), int(minute))
        except ValueError:
            return None

    @property
    def end_time_obj(self):
        """Convert end_time string to time object"""
        if not self.end_time:
            return None
        try:
            hour, minute = self.end_time.split(':')
            return time(int(hour), int(minute))
        except ValueError:
            return None

    def applies_to_time(self, check_time=None, check_day=None):
        """Check if this rule applies to a given time and day"""
        if check_time is None:
            check_time = datetime.now().time()

        if check_day is None:
            check_day = datetime.now().strftime('%a')  # Mon, Tue, etc.

        # Check day of week
        if check_day not in self.days_list:
            return False

        # Check time range
        start_time = self.start_time_obj
        end_time = self.end_time_obj

        if start_time and end_time:
            # Handle overnight rules (e.g., 22:00 to 06:00)
            if start_time <= end_time:
                return start_time <= check_time <= end_time
            else:
                return check_time >= start_time or check_time <= end_time
        elif start_time:
            return check_time >= start_time
        elif end_time:
            return check_time <= end_time

        # No time restrictions
        return True

    def is_blocking_rule(self):
        """Check if this is a blocking rule"""
        return self.rule_type == 'block'

    def is_preference_rule(self):
        """Check if this is a preference rule"""
        return self.rule_type == 'prefer'

    def is_requirement_rule(self):
        """Check if this is a requirement rule"""
        return self.rule_type == 'require'

    @classmethod
    def create_global_rule(cls, name, criteria, rule_type='preference', **kwargs):
        """Create a global rule that applies to all playlists"""
        return cls(
            name=name,
            criteria=criteria,
            rule_type=rule_type,
            playlist_id=None,  # Global rule
            **kwargs
        )

    @classmethod
    def create_playlist_rule(cls, playlist_id, name, criteria, rule_type='preference', **kwargs):
        """Create a rule specific to a playlist"""
        return cls(
            name=name,
            criteria=criteria,
            rule_type=rule_type,
            playlist_id=playlist_id,
            **kwargs
        )

    @classmethod
    def get_active_rules_for_time(cls, playlist_id=None, check_time=None, check_day=None):
        """Get all active rules that apply to a specific time/day"""
        if check_time is None:
            check_time = datetime.now().time()
        if check_day is None:
            check_day = datetime.now().strftime('%a')

        # Get all active rules (both global and playlist-specific)
        query = cls.query.filter_by(status='active')
        if playlist_id:
            query = query.filter((cls.playlist_id == playlist_id) | (cls.playlist_id == None))
        else:
            query = query.filter_by(playlist_id=None)

        rules = query.order_by(cls.priority.desc()).all()

        # Filter by time/day
        applicable_rules = []
        for rule in rules:
            if rule.applies_to_time(check_time, check_day):
                applicable_rules.append(rule)

        return applicable_rules

    def to_dict(self):
        """Convert to dictionary"""
        result = super().to_dict()
        result['is_global'] = self.is_global
        result['days_list'] = self.days_list
        result['applies_now'] = self.applies_to_time()
        return result