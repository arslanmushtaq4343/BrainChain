from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from datetime import datetime
import json

db = SQLAlchemy()

# Junction table for many-to-many relationship between KTs and Resources
kt_resource = db.Table('kt_resource',
    db.Column('kt_id', db.Integer, db.ForeignKey('kt.id'), primary_key=True),
    db.Column('resource_id', db.Integer, db.ForeignKey('resource.id'), primary_key=True),
    db.Column('created_at', db.DateTime, default=datetime.utcnow)
)

class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    role = db.Column(db.String(20), default='user')  # user, admin, editor, viewer
    
    kts = db.relationship('KT', backref='owner', lazy=True)
    comments = db.relationship('Comment', backref='author', lazy=True)
    resources = db.relationship('Resource', backref='owner', lazy=True)

class KT(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    raw_content = db.Column(db.Text, nullable=False)
    ai_summary = db.Column(db.Text)
    project = db.Column(db.String(100))
    tags = db.Column(db.String(500))  # Comma-separated tags
    owner_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    meeting_date = db.Column(db.Date)
    category = db.Column(db.String(50))
    language = db.Column(db.String(20), default='english')  # english, roman_urdu, mixed
    action_items = db.relationship('ActionItem', backref='kt', lazy=True, cascade='all, delete-orphan')
    comments = db.relationship('Comment', backref='kt', lazy=True, cascade='all, delete-orphan')
    files = db.relationship('KTFile', backref='kt', lazy=True, cascade='all, delete-orphan')
    resources = db.relationship('Resource', secondary=kt_resource, lazy='subquery', backref=db.backref('kts', lazy=True))
    
    def to_dict(self):
        ai_summary_parsed = None
        if self.ai_summary:
            try:
                ai_summary_parsed = json.loads(self.ai_summary)
            except (TypeError, ValueError):
                ai_summary_parsed = None

        return {
            'id': self.id,
            'title': self.title,
            'raw_content': self.raw_content,
            'ai_summary': self.ai_summary,
            'ai_summary_parsed': ai_summary_parsed,
            'project': self.project,
            'tags': self.tags.split(',') if self.tags else [],
            'owner': self.owner.username,
            'owner_id': self.owner_id,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'meeting_date': self.meeting_date.isoformat() if self.meeting_date else None,
            'category': self.category,
            'language': self.language or 'english',
            'action_items': [item.to_dict() for item in self.action_items],
            'files': [f.to_dict() for f in self.files],
            'resources': [r.to_dict() for r in self.resources]
        }

class ActionItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    kt_id = db.Column(db.Integer, db.ForeignKey('kt.id'), nullable=False)
    description = db.Column(db.Text, nullable=False)
    assigned_to = db.Column(db.String(100))
    status = db.Column(db.String(20), default='pending')  # pending, in_progress, completed
    due_date = db.Column(db.Date)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'kt_id': self.kt_id,
            'description': self.description,
            'assigned_to': self.assigned_to,
            'status': self.status,
            'due_date': self.due_date.isoformat() if self.due_date else None,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    kt_id = db.Column(db.Integer, db.ForeignKey('kt.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'kt_id': self.kt_id,
            'user': self.author.username,
            'content': self.content,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class KTFile(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    kt_id = db.Column(db.Integer, db.ForeignKey('kt.id'), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    filepath = db.Column(db.String(500), nullable=False)
    file_type = db.Column(db.String(50))
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'kt_id': self.kt_id,
            'filename': self.filename,
            'filepath': self.filepath,
            'file_type': self.file_type,
            'uploaded_at': self.uploaded_at.isoformat() if self.uploaded_at else None
        }

class Template(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    template_content = db.Column(db.Text)
    category = db.Column(db.String(50))
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description,
            'template_content': self.template_content,
            'category': self.category,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }

class Resource(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    resource_type = db.Column(db.String(50), nullable=False)  # link, credential, file, note
    content = db.Column(db.Text)  # For links, notes, or encrypted credentials
    encrypted_data = db.Column(db.Text)  # Encrypted credential data (JSON)
    filepath = db.Column(db.String(500))  # For file resources
    filename = db.Column(db.String(255))  # For file resources
    description = db.Column(db.Text)
    tags = db.Column(db.String(500))  # Comma-separated tags
    owner_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    project = db.Column(db.String(100))
    category = db.Column(db.String(50))
    excel_metadata = db.Column(db.Text)  # JSON string storing Excel sheet names and metadata
    excel_rule = db.Column(db.Text)  # Custom prompt/rule for Excel AI Q&A
    image_paths = db.Column(db.Text)  # JSON array of image paths for storing multiple reference images (screenshots, etc.)
    
    def to_dict(self, include_sensitive=False):
        """Convert resource to dict. Set include_sensitive=True to decrypt credentials."""
        result = {
            'id': self.id,
            'title': self.title,
            'resource_type': self.resource_type,
            'description': self.description,
            'tags': self.tags.split(',') if self.tags else [],
            'owner': self.owner.username,
            'owner_id': self.owner_id,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'project': self.project,
            'category': self.category
        }
        
        if self.resource_type == 'file':
            result['filename'] = self.filename
            result['filepath'] = self.filepath
            # Parse Excel metadata if available
            if self.excel_metadata:
                try:
                    result['excel_sheets'] = json.loads(self.excel_metadata)
                except (TypeError, ValueError):
                    result['excel_sheets'] = None
            # Include Excel rule if available
            if self.excel_rule:
                result['excel_rule'] = self.excel_rule
        elif self.resource_type == 'link':
            result['url'] = self.content
        elif self.resource_type == 'note':
            result['note_content'] = self.content
        elif self.resource_type == 'credential':
            if include_sensitive:
                credential_payload = None
                if self.content:
                    try:
                        credential_payload = json.loads(self.content)
                    except (TypeError, ValueError):
                        credential_payload = self.content
                elif self.encrypted_data:
                    credential_payload = self.encrypted_data

                if credential_payload:
                    result['credential_data'] = credential_payload
            else:
                result['has_credential'] = bool(self.content or self.encrypted_data)
        elif self.resource_type == 'apikey':
            if include_sensitive:
                api_payload = None
                if self.content:
                    try:
                        api_payload = json.loads(self.content)
                    except (TypeError, ValueError):
                        api_payload = self.content
                
                if api_payload:
                    result['api_data'] = api_payload
            else:
                result['has_api_data'] = bool(self.content)
        
        if self.image_paths:
            try:
                result['image_paths'] = json.loads(self.image_paths)
            except (TypeError, ValueError):
                # Fallback for old single image_path if exists (backward compatibility)
                result['image_paths'] = [self.image_paths] if self.image_paths else []
        else:
            result['image_paths'] = []
        
        return result

