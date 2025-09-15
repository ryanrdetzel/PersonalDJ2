import json
from datetime import date
from sqlalchemy.orm import relationship
from .base import db, BaseModel

class Playlist(BaseModel):
    __tablename__ = 'playlists'

    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.Date, unique=True, nullable=False)
    status = db.Column(db.String(20), default='active', nullable=False)

    # Relationships
    contexts = relationship('PlaylistContext', backref='playlist', lazy='dynamic', cascade='all, delete-orphan')
    items = relationship('PlaylistItem', backref='playlist', lazy='dynamic', cascade='all, delete-orphan')
    rules = relationship('PlaylistRule', backref='playlist', lazy='dynamic', cascade='all, delete-orphan')

    def __init__(self, date=None, status='active'):
        self.date = date if date else date.today()
        self.status = status

    def __repr__(self):
        return f'<Playlist {self.date} ({self.status})>'

    @classmethod
    def get_or_create_today(cls):
        """Get or create playlist for today"""
        today = date.today()
        playlist = cls.query.filter_by(date=today).first()
        if not playlist:
            playlist = cls(date=today)
            playlist.save()
        return playlist

    @classmethod
    def get_by_date(cls, target_date):
        """Get playlist by specific date"""
        return cls.query.filter_by(date=target_date).first()

    def add_context(self, context_data):
        """Add context information to playlist"""
        from .playlist_context import PlaylistContext

        if isinstance(context_data, dict):
            context_data = json.dumps(context_data)

        context = PlaylistContext(playlist_id=self.id, context_data=context_data)
        context.save()
        return context

    def get_latest_context(self):
        """Get the most recent context entry"""
        from .playlist_context import PlaylistContext
        return self.contexts.order_by(PlaylistContext.created_at.desc()).first()

    def get_merged_context(self):
        """Get all context merged into a single dictionary"""
        contexts = self.contexts.order_by(PlaylistContext.created_at.asc()).all()
        merged = {}

        for context in contexts:
            try:
                data = json.loads(context.context_data) if context.context_data else {}
                merged.update(data)
            except json.JSONDecodeError:
                continue

        return merged

    def get_pending_items(self, limit=None):
        """Get upcoming playlist items that haven't been played"""
        from .playlist_item import PlaylistItem
        query = self.items.filter(PlaylistItem.status.in_(['queued', 'pending'])).order_by(PlaylistItem.order_position.asc())
        if limit:
            query = query.limit(limit)
        return query.all()

    def get_locked_items(self, count=3):
        """Get the next N items that shouldn't be modified (for smooth playback)"""
        return self.get_pending_items(limit=count)

    def get_modifiable_items(self, skip_count=3):
        """Get items that can be safely modified (after locked items)"""
        all_pending = self.get_pending_items()
        return all_pending[skip_count:] if len(all_pending) > skip_count else []

    def get_active_rules(self):
        """Get all active rules for this playlist (including global rules)"""
        from .playlist_rule import PlaylistRule

        # Get playlist-specific rules
        playlist_rules = self.rules.filter_by(status='active').all()

        # Get global rules (playlist_id is NULL)
        global_rules = PlaylistRule.query.filter_by(playlist_id=None, status='active').all()

        # Combine and sort by priority (highest first)
        all_rules = playlist_rules + global_rules
        return sorted(all_rules, key=lambda x: x.priority, reverse=True)

    def to_dict(self):
        """Convert to dictionary with related data"""
        result = super().to_dict()
        result['contexts'] = [ctx.to_dict() for ctx in self.contexts]
        result['items'] = [item.to_dict() for item in self.items.order_by(PlaylistItem.order_position.asc())]
        result['rules'] = [rule.to_dict() for rule in self.rules]
        return result