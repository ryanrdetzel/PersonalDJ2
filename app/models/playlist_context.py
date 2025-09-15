import json
from .base import db, BaseModel

class PlaylistContext(BaseModel):
    __tablename__ = 'playlist_context'

    id = db.Column(db.Integer, primary_key=True)
    playlist_id = db.Column(db.Integer, db.ForeignKey('playlists.id', ondelete='CASCADE'), nullable=False)
    context_data = db.Column(db.Text, nullable=False)

    def __init__(self, playlist_id, context_data):
        self.playlist_id = playlist_id
        if isinstance(context_data, dict):
            self.context_data = json.dumps(context_data, indent=2)
        else:
            self.context_data = context_data

    def __repr__(self):
        return f'<PlaylistContext {self.id} for playlist {self.playlist_id}>'

    @property
    def data(self):
        """Get context data as Python dictionary"""
        try:
            return json.loads(self.context_data) if self.context_data else {}
        except json.JSONDecodeError:
            return {}

    @data.setter
    def data(self, value):
        """Set context data from Python dictionary"""
        if isinstance(value, dict):
            self.context_data = json.dumps(value, indent=2)
        else:
            self.context_data = value

    def update_context(self, new_data):
        """Update context with new data (merges with existing)"""
        current = self.data
        current.update(new_data)
        self.data = current
        self.save()
        return self

    def to_dict(self):
        """Convert to dictionary"""
        result = super().to_dict()
        result['data'] = self.data
        return result