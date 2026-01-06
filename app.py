import os
import json

# IMPORTANT: Patch Flask's load_dotenv BEFORE importing Flask
# This prevents errors when Flask tries to load .env file with malformed entries
import flask.cli
if hasattr(flask.cli, 'load_dotenv'):
    original_flask_load_dotenv = flask.cli.load_dotenv
    def safe_flask_load_dotenv(path=None):
        try:
            return original_flask_load_dotenv(path)
        except (OSError, ValueError) as e:
            # Silently ignore .env loading errors - we already loaded it in config.py with error handling
            pass
        return None
    flask.cli.load_dotenv = safe_flask_load_dotenv

# Now import Flask and other modules
from flask import Flask, request, jsonify, render_template, send_file, session
import base64
import re
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from models import db, User, KT, ActionItem, Comment, KTFile, Template, Resource, kt_resource
from utils import extract_text_from_file, generate_ai_summary, answer_question, decrypt_credential, extract_excel_metadata, read_excel_sheet, answer_excel_question
from config import Config
from datetime import datetime, date
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
import io

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# Ensure upload directory exists
os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
os.makedirs('database', exist_ok=True)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in Config.ALLOWED_EXTENSIONS

# Frontend Routes
@app.route('/')
def index():
    if current_user.is_authenticated:
        return render_template('dashboard.html')
    return render_template('login.html')

@app.route('/login')
def login_page():
    return render_template('login.html')

@app.route('/signup')
def signup_page():
    return render_template('signup.html')

@app.route('/dashboard')
@login_required
def dashboard():
    return render_template('dashboard.html')

@app.route('/kt/new')
@login_required
def new_kt():
    return render_template('new_kt.html')

@app.route('/kt/<int:kt_id>')
@login_required
def view_kt(kt_id):
    return render_template('kt_detail.html', kt_id=kt_id)

@app.route('/kt/<int:kt_id>/edit')
@login_required
def edit_kt_page(kt_id):
    return render_template('edit_kt.html', kt_id=kt_id)

@app.route('/kt/all')
@login_required
def all_kt():
    return render_template('kt_list.html')

@app.route('/resources')
@login_required
def resources_list():
    return render_template('resources_list.html')

@app.route('/resources/new')
@login_required
def new_resource():
    return render_template('new_resource.html')

@app.route('/resources/<int:resource_id>')
@login_required
def view_resource(resource_id):
    return render_template('resource_detail.html', resource_id=resource_id)

@app.route('/resources/<int:resource_id>/edit')
@login_required
def edit_resource_page(resource_id):
    return render_template('edit_resource.html', resource_id=resource_id)

# API Routes - Authentication
@app.route('/api/register', methods=['POST'])
def register():
    data = request.get_json()
    username = data.get('username')
    email = data.get('email')
    password = data.get('password')
    
    if not username or not email or not password:
        return jsonify({'error': 'Missing required fields'}), 400
    
    if User.query.filter_by(username=username).first():
        return jsonify({'error': 'Username already exists'}), 400
    
    if User.query.filter_by(email=email).first():
        return jsonify({'error': 'Email already exists'}), 400
    
    user = User(
        username=username,
        email=email,
        password_hash=generate_password_hash(password)
    )
    db.session.add(user)
    db.session.commit()
    
    return jsonify({'message': 'User created successfully', 'user_id': user.id}), 201

@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    
    if not username or not password:
        return jsonify({'error': 'Username and password are required'}), 400
    
    user = User.query.filter_by(username=username).first()
    
    if not user:
        return jsonify({'error': 'User not found. Please sign up first.'}), 401
    
    if not check_password_hash(user.password_hash, password):
        return jsonify({'error': 'Invalid password'}), 401
    
    login_user(user)
    return jsonify({'message': 'Login successful', 'user': {'id': user.id, 'username': user.username}}), 200

@app.route('/api/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    return jsonify({'message': 'Logout successful'}), 200

@app.route('/api/user', methods=['GET'])
@login_required
def get_current_user():
    return jsonify({'user': {'id': current_user.id, 'username': current_user.username, 'email': current_user.email}}), 200

# API Routes - KT Management
@app.route('/api/kt', methods=['POST'])
@login_required
def create_kt():
    try:
        title = request.form.get('title')
        raw_content = request.form.get('raw_content', '')
        project = request.form.get('project', '')
        tags = request.form.get('tags', '')
        meeting_date = request.form.get('meeting_date')
        category = request.form.get('category', '')
        language = request.form.get('language', 'english')
        
        if not title:
            return jsonify({'error': 'Title is required'}), 400
        
        # Handle file uploads
        uploaded_files = []
        if 'files' in request.files:
            files = request.files.getlist('files')
            for file in files:
                if file and file.filename and allowed_file(file.filename):
                    filename = secure_filename(file.filename)
                    filepath = os.path.join(Config.UPLOAD_FOLDER, f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}")
                    file.save(filepath)
                    
                    # Extract text from file
                    file_ext = filename.rsplit('.', 1)[1].lower()
                    file_text = extract_text_from_file(filepath, file_ext, language)
                    raw_content += f"\n\n[From {filename}]:\n{file_text}"
                    
                    uploaded_files.append({
                        'filename': filename,
                        'filepath': filepath,
                        'file_type': file_ext
                    })
        
        # Create KT
        kt = KT(
            title=title,
            raw_content=raw_content,
            project=project,
            tags=tags,
            owner_id=current_user.id,
            meeting_date=datetime.strptime(meeting_date, '%Y-%m-%d').date() if meeting_date else None,
            category=category,
            language=language
        )
        db.session.add(kt)
        db.session.flush()
        
        # Save file references
        for file_info in uploaded_files:
            kt_file = KTFile(
                kt_id=kt.id,
                filename=file_info['filename'],
                filepath=file_info['filepath'],
                file_type=file_info['file_type']
            )
            db.session.add(kt_file)
        
        # Generate AI structured notes/summary if content exists
        if raw_content:
            summary_data = generate_ai_summary(raw_content, language)
            if isinstance(summary_data, dict) and summary_data:
                kt.ai_summary = json.dumps(summary_data, ensure_ascii=False)
                for item_desc in summary_data.get('action_items', []):
                    if item_desc:
                        action_item = ActionItem(
                            kt_id=kt.id,
                            description=item_desc,
                            status='pending'
                        )
                        db.session.add(action_item)
            elif isinstance(summary_data, str) and summary_data:
                kt.ai_summary = summary_data
        
        db.session.commit()
        
        return jsonify({'message': 'KT created successfully', 'kt': kt.to_dict()}), 201
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/kt', methods=['GET'])
@login_required
def get_all_kt():
    try:
        query = KT.query.filter_by(owner_id=current_user.id)
        
        # Filters
        project = request.args.get('project')
        if project:
            query = query.filter(KT.project == project)
        
        category = request.args.get('category')
        if category:
            query = query.filter(KT.category == category)
        
        search = request.args.get('search')
        if search:
            query = query.filter(
                (KT.title.contains(search)) |
                (KT.raw_content.contains(search)) |
                (KT.ai_summary.contains(search)) |
                (KT.tags.contains(search))
            )
        
        # Sorting
        sort_by = request.args.get('sort', 'recent')
        if sort_by == 'recent':
            query = query.order_by(KT.created_at.desc())
        elif sort_by == 'old':
            query = query.order_by(KT.created_at.asc())
        elif sort_by == 'project':
            query = query.order_by(KT.project.asc())
        elif sort_by == 'title':
            query = query.order_by(KT.title.asc())
        
        kts = query.all()
        return jsonify({'kts': [kt.to_dict() for kt in kts]}), 200
    except Exception as e:
        return jsonify({'error': str(e), 'kts': []}), 500

@app.route('/api/kt/<int:kt_id>', methods=['GET'])
@login_required
def get_kt(kt_id):
    kt = KT.query.get_or_404(kt_id)
    if kt.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    return jsonify({'kt': kt.to_dict()}), 200

@app.route('/api/kt/<int:kt_id>', methods=['PUT'])
@login_required
def update_kt(kt_id):
    kt = KT.query.get_or_404(kt_id)
    if kt.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    kt.title = data.get('title', kt.title)
    kt.raw_content = data.get('raw_content', kt.raw_content)
    kt.project = data.get('project', kt.project)
    kt.tags = data.get('tags', kt.tags)
    kt.category = data.get('category', kt.category)
    if 'language' in data:
        kt.language = data.get('language', 'english')
    kt.updated_at = datetime.utcnow()
    
    if data.get('meeting_date'):
        kt.meeting_date = datetime.strptime(data['meeting_date'], '%Y-%m-%d').date()
    
    db.session.commit()
    return jsonify({'message': 'KT updated successfully', 'kt': kt.to_dict()}), 200

@app.route('/api/kt/<int:kt_id>', methods=['DELETE'])
@login_required
def delete_kt(kt_id):
    kt = KT.query.get_or_404(kt_id)
    if kt.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    db.session.delete(kt)
    db.session.commit()
    return jsonify({'message': 'KT deleted successfully'}), 200

@app.route('/api/kt/bulk-delete', methods=['POST'])
@login_required
def bulk_delete_kt():
    data = request.get_json()
    kt_ids = data.get('ids', [])
    if not isinstance(kt_ids, list) or not kt_ids:
        return jsonify({'error': 'No KT IDs provided'}), 400
    
    try:
        deleted = 0
        for kt_id in kt_ids:
            kt = KT.query.get(kt_id)
            if kt and kt.owner_id == current_user.id:
                db.session.delete(kt)
                deleted += 1
        if deleted:
            db.session.commit()
        return jsonify({'message': f'Deleted {deleted} KT(s).'}), 200
    except Exception as exc:
        db.session.rollback()
        return jsonify({'error': str(exc)}), 500

@app.route('/api/kt/<int:kt_id>/summarize', methods=['POST'])
@login_required
def summarize_kt(kt_id):
    kt = KT.query.get_or_404(kt_id)
    if kt.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    language = request.json.get('language', kt.language) if request.is_json else (kt.language or 'english')
    summary_data = generate_ai_summary(kt.raw_content, language)
    
    structured_notes = ''
    summary_text = ''
    key_points = []
    risks = []
    action_items = []
    
    if isinstance(summary_data, dict):
        structured_notes = summary_data.get('structured_notes', '') or ''
        summary_text = summary_data.get('summary', '') or ''
        key_points = summary_data.get('key_points', []) or []
        risks = summary_data.get('risks', []) or []
        action_items = summary_data.get('action_items', []) or []
        kt.ai_summary = json.dumps(summary_data, ensure_ascii=False)
    elif isinstance(summary_data, str):
        summary_text = summary_data
        kt.ai_summary = summary_data
    
    if action_items:
        existing_descriptions = [item.description for item in kt.action_items]
        for item_desc in action_items:
            if item_desc and item_desc not in existing_descriptions:
                action_item = ActionItem(
                    kt_id=kt.id,
                    description=item_desc,
                    status='pending'
                )
                db.session.add(action_item)
    
    db.session.commit()
    
    return jsonify({
        'message': 'Summary generated successfully',
        'structured_notes': structured_notes,
        'summary': summary_text,
        'key_points': key_points,
        'risks': risks,
        'action_items': action_items
    }), 200

@app.route('/api/kt/bulk-qa', methods=['POST'])
@login_required
def bulk_qa():
    data = request.get_json() or {}
    question = data.get('question')
    language = data.get('language', current_user.language if hasattr(current_user, 'language') else 'english')
    kt_ids = data.get('ids')
    
    if not question:
        return jsonify({'error': 'Question is required'}), 400
    
    query = KT.query.filter_by(owner_id=current_user.id)
    if isinstance(kt_ids, list) and kt_ids:
        query = query.filter(KT.id.in_(kt_ids))
    
    kts = query.order_by(KT.created_at.desc()).all()
    if not kts:
        return jsonify({'error': 'No KTs available to answer from'}), 404
    
    context_parts = []
    for kt in kts:
        summary = ''
        if kt.ai_summary:
            try:
                parsed = json.loads(kt.ai_summary)
                if isinstance(parsed, dict):
                    summary = parsed.get('structured_notes') or parsed.get('summary') or ''
                else:
                    summary = kt.ai_summary
            except (ValueError, TypeError):
                summary = kt.ai_summary
        context_parts.append(
            f"### KT {kt.id}: {kt.title}\n"
            f"Project: {kt.project or 'N/A'}\n"
            f"Category: {kt.category or 'N/A'}\n"
            f"Tags: {kt.tags or 'N/A'}\n"
            f"Raw Notes:\n{kt.raw_content}\n"
            f"AI Structured Notes:\n{summary}\n"
            f"Action Items:\n" + "\n".join(
                f"- {item.description} [{item.status}]"
                for item in kt.action_items
            )
        )
    
    combined_context = "\n\n".join(context_parts)
    
    try:
        answer = answer_question(combined_context, question, language)
        return jsonify({'answer': answer, 'language': language}), 200
    except Exception as exc:
        return jsonify({'error': str(exc)}), 500

@app.route('/api/kt/<int:kt_id>/qa', methods=['POST'])
@login_required
def qa_kt(kt_id):
    kt = KT.query.get_or_404(kt_id)
    if kt.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    question = data.get('question')
    language = data.get('language', kt.language or 'english')
    
    if not question:
        return jsonify({'error': 'Question is required'}), 400
    
    ai_notes = ''
    if kt.ai_summary:
        try:
            parsed = json.loads(kt.ai_summary)
            if isinstance(parsed, dict):
                ai_notes = parsed.get('structured_notes') or parsed.get('summary') or ''
            else:
                ai_notes = kt.ai_summary
        except (ValueError, TypeError):
            ai_notes = kt.ai_summary
    
    content = f"{kt.title}\n\n{kt.raw_content}\n\n{ai_notes}"
    answer = answer_question(content, question, language)
    
    return jsonify({'answer': answer}), 200

@app.route('/api/kt/<int:kt_id>/export', methods=['GET'])
@login_required
def export_kt(kt_id):
    kt = KT.query.get_or_404(kt_id)
    if kt.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    export_format = request.args.get('format', 'pdf')
    
    if export_format == 'pdf':
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=letter)
        styles = getSampleStyleSheet()
        story = []
        
        story.append(Paragraph(f"<b>{kt.title}</b>", styles['Title']))
        story.append(Spacer(1, 12))
        
        if kt.project:
            story.append(Paragraph(f"<b>Project:</b> {kt.project}", styles['Normal']))
        if kt.meeting_date:
            story.append(Paragraph(f"<b>Meeting Date:</b> {kt.meeting_date}", styles['Normal']))
        story.append(Spacer(1, 12))
        
        story.append(Paragraph("<b>Raw Content:</b>", styles['Heading2']))
        story.append(Paragraph(kt.raw_content.replace('\n', '<br/>'), styles['Normal']))
        story.append(Spacer(1, 12))
        
        if kt.ai_summary:
            story.append(Paragraph("<b>AI Summary:</b>", styles['Heading2']))
            story.append(Paragraph(kt.ai_summary.replace('\n', '<br/>'), styles['Normal']))
            story.append(Spacer(1, 12))
        
        if kt.action_items:
            story.append(Paragraph("<b>Action Items:</b>", styles['Heading2']))
            for item in kt.action_items:
                story.append(Paragraph(f"• {item.description} ({item.status})", styles['Normal']))
        
        doc.build(story)
        buffer.seek(0)
        return send_file(buffer, mimetype='application/pdf', as_attachment=True, download_name=f"{kt.title}.pdf")
    
    elif export_format == 'markdown':
        md_content = f"# {kt.title}\n\n"
        if kt.project:
            md_content += f"**Project:** {kt.project}\n\n"
        if kt.meeting_date:
            md_content += f"**Meeting Date:** {kt.meeting_date}\n\n"
        md_content += f"## Raw Content\n\n{kt.raw_content}\n\n"
        if kt.ai_summary:
            md_content += f"## AI Summary\n\n{kt.ai_summary}\n\n"
        if kt.action_items:
            md_content += "## Action Items\n\n"
            for item in kt.action_items:
                md_content += f"- [ ] {item.description} ({item.status})\n"
        
        buffer = io.BytesIO()
        buffer.write(md_content.encode('utf-8'))
        buffer.seek(0)
        return send_file(buffer, mimetype='text/markdown', as_attachment=True, download_name=f"{kt.title}.md")
    
    elif export_format == 'csv':
        import csv
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(['Field', 'Value'])
        writer.writerow(['Title', kt.title])
        writer.writerow(['Project', kt.project or ''])
        writer.writerow(['Meeting Date', str(kt.meeting_date) if kt.meeting_date else ''])
        writer.writerow(['Raw Content', kt.raw_content])
        writer.writerow(['AI Summary', kt.ai_summary or ''])
        writer.writerow(['Tags', kt.tags or ''])
        for i, item in enumerate(kt.action_items, 1):
            writer.writerow([f'Action Item {i}', f"{item.description} ({item.status})"])
        
        buffer.seek(0)
        return send_file(io.BytesIO(buffer.getvalue().encode('utf-8')), mimetype='text/csv', as_attachment=True, download_name=f"{kt.title}.csv")
    
    return jsonify({'error': 'Invalid format'}), 400

# API Routes - Action Items
@app.route('/api/kt/<int:kt_id>/action-items', methods=['POST'])
@login_required
def create_action_item(kt_id):
    kt = KT.query.get_or_404(kt_id)
    if kt.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    action_item = ActionItem(
        kt_id=kt_id,
        description=data.get('description'),
        assigned_to=data.get('assigned_to'),
        status=data.get('status', 'pending'),
        due_date=datetime.strptime(data['due_date'], '%Y-%m-%d').date() if data.get('due_date') else None
    )
    db.session.add(action_item)
    db.session.commit()
    
    return jsonify({'message': 'Action item created', 'action_item': action_item.to_dict()}), 201

@app.route('/api/action-item/<int:item_id>', methods=['PUT'])
@login_required
def update_action_item(item_id):
    item = ActionItem.query.get_or_404(item_id)
    kt = KT.query.get_or_404(item.kt_id)
    if kt.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    item.description = data.get('description', item.description)
    item.assigned_to = data.get('assigned_to', item.assigned_to)
    item.status = data.get('status', item.status)
    if data.get('due_date'):
        item.due_date = datetime.strptime(data['due_date'], '%Y-%m-%d').date()
    
    db.session.commit()
    return jsonify({'message': 'Action item updated', 'action_item': item.to_dict()}), 200

@app.route('/api/action-item/<int:item_id>', methods=['DELETE'])
@login_required
def delete_action_item(item_id):
    item = ActionItem.query.get_or_404(item_id)
    kt = KT.query.get_or_404(item.kt_id)
    if kt.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    db.session.delete(item)
    db.session.commit()
    return jsonify({'message': 'Action item deleted'}), 200

# API Routes - Comments
@app.route('/api/kt/<int:kt_id>/comments', methods=['POST'])
@login_required
def create_comment(kt_id):
    kt = KT.query.get_or_404(kt_id)
    if kt.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    comment = Comment(
        kt_id=kt_id,
        user_id=current_user.id,
        content=data.get('content')
    )
    db.session.add(comment)
    db.session.commit()
    
    return jsonify({'message': 'Comment added', 'comment': comment.to_dict()}), 201

# API Routes - Templates
@app.route('/api/templates', methods=['GET'])
@login_required
def get_templates():
    templates = Template.query.filter(
        (Template.created_by == current_user.id) | (Template.created_by.is_(None))
    ).all()
    return jsonify({'templates': [t.to_dict() for t in templates]}), 200

@app.route('/api/templates', methods=['POST'])
@login_required
def create_template():
    data = request.get_json()
    template = Template(
        name=data.get('name'),
        description=data.get('description'),
        template_content=data.get('template_content'),
        category=data.get('category'),
        created_by=current_user.id
    )
    db.session.add(template)
    db.session.commit()
    return jsonify({'message': 'Template created', 'template': template.to_dict()}), 201

@app.route('/api/templates/<int:template_id>', methods=['GET'])
@login_required
def get_template(template_id):
    template = Template.query.get_or_404(template_id)
    if template.created_by and template.created_by != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    return jsonify({'template': template.to_dict()}), 200

@app.route('/api/templates/<int:template_id>', methods=['PUT'])
@login_required
def update_template(template_id):
    template = Template.query.get_or_404(template_id)
    if template.created_by != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    template.name = data.get('name', template.name)
    template.description = data.get('description', template.description)
    template.template_content = data.get('template_content', template.template_content)
    template.category = data.get('category', template.category)
    
    db.session.commit()
    return jsonify({'message': 'Template updated', 'template': template.to_dict()}), 200

@app.route('/api/templates/<int:template_id>', methods=['DELETE'])
@login_required
def delete_template(template_id):
    template = Template.query.get_or_404(template_id)
    if template.created_by != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    db.session.delete(template)
    db.session.commit()
    return jsonify({'message': 'Template deleted'}), 200

# API Routes - Comments
@app.route('/api/kt/<int:kt_id>/comments', methods=['GET'])
@login_required
def get_comments(kt_id):
    kt = KT.query.get_or_404(kt_id)
    if kt.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    comments = Comment.query.filter_by(kt_id=kt_id).order_by(Comment.created_at.desc()).all()
    return jsonify({'comments': [c.to_dict() for c in comments]}), 200

# API Routes - Resources
@app.route('/api/resources', methods=['POST'])
@login_required
def create_resource():
    try:
        resource_type = request.form.get('resource_type')
        title = request.form.get('title')
        description = request.form.get('description', '')
        tags = request.form.get('tags', '')
        project = request.form.get('project', '')
        category = request.form.get('category', '')
        
        if not title or not resource_type:
            return jsonify({'error': 'Title and resource type are required'}), 400
        
        content = None
        encrypted_data = None
        filepath = None
        filename = None
        image_paths = []
        
        if resource_type == 'link':
            content = request.form.get('url', '').strip()
            if not content:
                return jsonify({'error': 'URL is required for link resources'}), 400
        elif resource_type == 'credential':
            username = request.form.get('username', '')
            password = request.form.get('password', '')
            api_key = request.form.get('api_key', '')
            other_info = request.form.get('other_info', '')
            
            cred_data = {}
            if username:
                cred_data['username'] = username
            if password:
                cred_data['password'] = password
            if api_key:
                cred_data['api_key'] = api_key
            if other_info:
                cred_data['other_info'] = other_info
            
            if cred_data:
                content = json.dumps(cred_data, ensure_ascii=False)
                encrypted_data = None
            else:
                return jsonify({'error': 'At least one credential field is required'}), 400
        elif resource_type == 'file':
            if 'file' not in request.files or not request.files['file'].filename:
                return jsonify({'error': 'File is required for file resources'}), 400
            
            file = request.files['file']
            if not file or not file.filename:
                return jsonify({'error': 'Invalid file'}), 400
            
            # Check if file has an extension
            if '.' not in file.filename:
                return jsonify({'error': 'File must have an extension'}), 400
            
            ext = file.filename.rsplit('.', 1)[1].lower()
            
            # For resource files, check RESOURCE_FILE_EXTENSIONS instead of ALLOWED_EXTENSIONS
            if ext not in Config.RESOURCE_FILE_EXTENSIONS:
                return jsonify({'error': f'File type .{ext} not allowed for resources. Supported: {", ".join(sorted(Config.RESOURCE_FILE_EXTENSIONS))}'}), 400
            
            filename = secure_filename(file.filename)
            filepath = os.path.join(Config.UPLOAD_FOLDER, f"resource_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}")
            file.save(filepath)
            
            # Process Excel files to extract metadata
            excel_metadata = None
            if ext in ['xlsx', 'xls']:
                try:
                    metadata = extract_excel_metadata(filepath)
                    if 'error' not in metadata:
                        excel_metadata = json.dumps(metadata, ensure_ascii=False)
                except Exception as e:
                    print(f"Warning: Could not extract Excel metadata: {e}")
        elif resource_type == 'note':
            content = request.form.get('note_content', '').strip()
            if not content:
                return jsonify({'error': 'Note content is required'}), 400
        elif resource_type == 'apikey':
            token_url = request.form.get('token_url', '')
            client_id = request.form.get('client_id', '')
            client_secret = request.form.get('client_secret', '')
            scope = request.form.get('scope', '')
            postman_workspace_url = request.form.get('postman_workspace_url', '')
            content_type = request.form.get('content_type', '')
            tenant_url = request.form.get('tenant_url', '')
            environment_url = request.form.get('environment_url', '')
            
            api_data = {}
            if token_url:
                api_data['token_url'] = token_url
            if client_id:
                api_data['client_id'] = client_id
            if client_secret:
                api_data['client_secret'] = client_secret
            if scope:
                api_data['scope'] = scope
            if postman_workspace_url:
                api_data['postman_workspace_url'] = postman_workspace_url
            if content_type:
                api_data['content_type'] = content_type
            if tenant_url:
                api_data['tenant_url'] = tenant_url
            if environment_url:
                api_data['environment_url'] = environment_url
            
            if api_data:
                content = json.dumps(api_data, ensure_ascii=False)
            else:
                return jsonify({'error': 'At least one API key field is required'}), 400
        
        # Handle multiple image uploads (files or paste from clipboard)
        # Handle file uploads (multiple files)
        if 'images' in request.files:
            files = request.files.getlist('images')
            for image_file in files:
                if image_file and image_file.filename:
                    # Check if it's an image file
                    ext = image_file.filename.rsplit('.', 1)[1].lower() if '.' in image_file.filename else ''
                    if ext not in ['png', 'jpg', 'jpeg', 'gif', 'webp']:
                        continue  # Skip invalid images
                    
                    image_filename = secure_filename(image_file.filename)
                    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
                    image_path = os.path.join(Config.UPLOAD_FOLDER, f"image_{timestamp}_{image_filename}")
                    image_file.save(image_path)
                    image_paths.append(image_path)
        
        # Handle single image upload (backward compatibility)
        if 'image' in request.files and request.files['image'].filename:
            image_file = request.files['image']
            if image_file and image_file.filename:
                ext = image_file.filename.rsplit('.', 1)[1].lower() if '.' in image_file.filename else ''
                if ext in ['png', 'jpg', 'jpeg', 'gif', 'webp']:
                    image_filename = secure_filename(image_file.filename)
                    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
                    image_path = os.path.join(Config.UPLOAD_FOLDER, f"image_{timestamp}_{image_filename}")
                    image_file.save(image_path)
                    image_paths.append(image_path)
        
        # Handle pasted images (multiple can be passed as JSON array)
        if 'image_paste' in request.form:
            paste_data = request.form.get('image_paste')
            if paste_data:
                try:
                    # Try to parse as JSON array first (for multiple pastes)
                    paste_images = json.loads(paste_data) if paste_data.startswith('[') else [paste_data]
                    
                    for idx, image_data in enumerate(paste_images):
                        if image_data and image_data.startswith('data:image'):
                            try:
                                # Extract image data and format from data URL
                                header, encoded = image_data.split(',', 1)
                                format_match = re.match(r'data:image/(\w+);base64', header)
                                if format_match:
                                    img_format = format_match.group(1)
                                    # Convert to standard extension
                                    ext_map = {'png': 'png', 'jpeg': 'jpg', 'jpg': 'jpg', 'gif': 'gif', 'webp': 'webp'}
                                    ext = ext_map.get(img_format, 'png')
                                    
                                    image_data_bytes = base64.b64decode(encoded)
                                    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
                                    image_filename = f"pasted_{timestamp}_{idx}.{ext}"
                                    image_path = os.path.join(Config.UPLOAD_FOLDER, image_filename)
                                    
                                    with open(image_path, 'wb') as f:
                                        f.write(image_data_bytes)
                                    
                                    image_paths.append(image_path)
                            except Exception as e:
                                print(f"Error processing pasted image {idx}: {e}")
                                continue
                except Exception as e:
                    print(f"Error processing pasted images: {e}")
                    return jsonify({'error': f'Error processing pasted images: {str(e)}'}), 400
        
        resource = Resource(
            title=title,
            resource_type=resource_type,
            content=content,
            encrypted_data=encrypted_data,
            filepath=filepath,
            filename=filename,
            description=description,
            tags=tags,
            project=project,
            category=category,
            owner_id=current_user.id,
            excel_metadata=excel_metadata if 'excel_metadata' in locals() else None,
            image_paths=json.dumps(image_paths, ensure_ascii=False) if image_paths else None
        )
        
        db.session.add(resource)
        db.session.commit()
        
        return jsonify({'message': 'Resource created successfully', 'resource': resource.to_dict()}), 201
    
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/resources', methods=['GET'])
@login_required
def get_all_resources():
    try:
        resources = Resource.query.filter_by(owner_id=current_user.id).order_by(Resource.created_at.desc()).all()
        return jsonify({'resources': [r.to_dict() for r in resources]}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/resources/<int:resource_id>', methods=['GET'])
@login_required
def get_resource(resource_id):
    try:
        resource = Resource.query.get_or_404(resource_id)
        if resource.owner_id != current_user.id:
            return jsonify({'error': 'Unauthorized'}), 403
        
        resource_dict = resource.to_dict(include_sensitive=True)
        
        # Include credential data if stored
        if resource.resource_type == 'credential':
            credential_payload = None
            if resource.content:
                try:
                    credential_payload = json.loads(resource.content)
                except (json.JSONDecodeError, TypeError):
                    credential_payload = resource.content
            elif resource.encrypted_data:
                credential_payload = decrypt_credential(resource.encrypted_data)

            if credential_payload:
                resource_dict['credential_data'] = credential_payload
        elif resource.resource_type == 'apikey':
            api_payload = None
            if resource.content:
                try:
                    api_payload = json.loads(resource.content)
                except (json.JSONDecodeError, TypeError):
                    api_payload = resource.content

            if api_payload:
                resource_dict['api_data'] = api_payload
        
        return jsonify({'resource': resource_dict}), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/resources/<int:resource_id>', methods=['PUT'])
@login_required
def update_resource(resource_id):
    try:
        resource = Resource.query.get_or_404(resource_id)
        if resource.owner_id != current_user.id:
            return jsonify({'error': 'Unauthorized'}), 403
        
        resource.title = request.form.get('title', resource.title)
        resource.description = request.form.get('description', resource.description)
        resource.tags = request.form.get('tags', resource.tags)
        resource.project = request.form.get('project', resource.project)
        resource.category = request.form.get('category', resource.category)
        
        if resource.resource_type == 'link':
            resource.content = request.form.get('url', resource.content)
        elif resource.resource_type == 'credential':
            username = request.form.get('username', '')
            password = request.form.get('password', '')
            api_key = request.form.get('api_key', '')
            other_info = request.form.get('other_info', '')
            
            cred_data = {}
            if username:
                cred_data['username'] = username
            if password:
                cred_data['password'] = password
            if api_key:
                cred_data['api_key'] = api_key
            if other_info:
                cred_data['other_info'] = other_info
            
            if cred_data:
                resource.content = json.dumps(cred_data, ensure_ascii=False)
                resource.encrypted_data = None
        elif resource.resource_type == 'note':
            resource.content = request.form.get('note_content', resource.content)
        elif resource.resource_type == 'apikey':
            token_url = request.form.get('token_url', '')
            client_id = request.form.get('client_id', '')
            client_secret = request.form.get('client_secret', '')
            scope = request.form.get('scope', '')
            postman_workspace_url = request.form.get('postman_workspace_url', '')
            content_type = request.form.get('content_type', '')
            tenant_url = request.form.get('tenant_url', '')
            environment_url = request.form.get('environment_url', '')
            
            api_data = {}
            if token_url:
                api_data['token_url'] = token_url
            if client_id:
                api_data['client_id'] = client_id
            if client_secret:
                api_data['client_secret'] = client_secret
            if scope:
                api_data['scope'] = scope
            if postman_workspace_url:
                api_data['postman_workspace_url'] = postman_workspace_url
            if content_type:
                api_data['content_type'] = content_type
            if tenant_url:
                api_data['tenant_url'] = tenant_url
            if environment_url:
                api_data['environment_url'] = environment_url
            
            if api_data:
                resource.content = json.dumps(api_data, ensure_ascii=False)
        elif resource.resource_type == 'file':
            if 'file' in request.files and request.files['file'].filename:
                file = request.files['file']
                
                # Validate file extension
                if '.' not in file.filename:
                    return jsonify({'error': 'File must have an extension'}), 400
                
                ext = file.filename.rsplit('.', 1)[1].lower()
                if ext not in Config.RESOURCE_FILE_EXTENSIONS:
                    return jsonify({'error': f'File type .{ext} not allowed for resources. Supported: {", ".join(sorted(Config.RESOURCE_FILE_EXTENSIONS))}'}), 400
                
                # Delete old file
                if resource.filepath and os.path.exists(resource.filepath):
                    os.remove(resource.filepath)
                
                filename = secure_filename(file.filename)
                filepath = os.path.join(Config.UPLOAD_FOLDER, f"resource_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}")
                file.save(filepath)
                resource.filepath = filepath
                resource.filename = filename
                
                # Process Excel files to extract metadata
                if ext in ['xlsx', 'xls']:
                    try:
                        metadata = extract_excel_metadata(filepath)
                        if 'error' not in metadata:
                            resource.excel_metadata = json.dumps(metadata, ensure_ascii=False)
                        else:
                            resource.excel_metadata = None
                    except Exception as e:
                        print(f"Warning: Could not extract Excel metadata: {e}")
                        resource.excel_metadata = None
        
        # Handle multiple image uploads (files or paste from clipboard)
        new_image_paths = []
        
        # Handle file uploads (multiple files)
        if 'images' in request.files:
            files = request.files.getlist('images')
            for image_file in files:
                if image_file and image_file.filename:
                    ext = image_file.filename.rsplit('.', 1)[1].lower() if '.' in image_file.filename else ''
                    if ext in ['png', 'jpg', 'jpeg', 'gif', 'webp']:
                        image_filename = secure_filename(image_file.filename)
                        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
                        image_path = os.path.join(Config.UPLOAD_FOLDER, f"image_{timestamp}_{image_filename}")
                        image_file.save(image_path)
                        new_image_paths.append(image_path)
        
        # Handle single image upload (backward compatibility)
        if 'image' in request.files and request.files['image'].filename:
            image_file = request.files['image']
            if image_file and image_file.filename:
                ext = image_file.filename.rsplit('.', 1)[1].lower() if '.' in image_file.filename else ''
                if ext in ['png', 'jpg', 'jpeg', 'gif', 'webp']:
                    image_filename = secure_filename(image_file.filename)
                    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
                    image_path = os.path.join(Config.UPLOAD_FOLDER, f"image_{timestamp}_{image_filename}")
                    image_file.save(image_path)
                    new_image_paths.append(image_path)
        
        # Handle pasted images (multiple can be passed as JSON array)
        if 'image_paste' in request.form:
            paste_data = request.form.get('image_paste')
            if paste_data:
                try:
                    # Try to parse as JSON array first (for multiple pastes)
                    paste_images = json.loads(paste_data) if paste_data.startswith('[') else [paste_data]
                    
                    for idx, image_data in enumerate(paste_images):
                        if image_data and image_data.startswith('data:image'):
                            try:
                                header, encoded = image_data.split(',', 1)
                                format_match = re.match(r'data:image/(\w+);base64', header)
                                if format_match:
                                    img_format = format_match.group(1)
                                    ext_map = {'png': 'png', 'jpeg': 'jpg', 'jpg': 'jpg', 'gif': 'gif', 'webp': 'webp'}
                                    ext = ext_map.get(img_format, 'png')
                                    
                                    image_data_bytes = base64.b64decode(encoded)
                                    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
                                    image_filename = f"pasted_{timestamp}_{idx}.{ext}"
                                    image_path = os.path.join(Config.UPLOAD_FOLDER, image_filename)
                                    
                                    with open(image_path, 'wb') as f:
                                        f.write(image_data_bytes)
                                    
                                    new_image_paths.append(image_path)
                            except Exception as e:
                                print(f"Error processing pasted image {idx}: {e}")
                                continue
                except Exception as e:
                    print(f"Error processing pasted images: {e}")
                    return jsonify({'error': f'Error processing pasted images: {str(e)}'}), 400
        
        # If new images were uploaded, update the resource
        if new_image_paths:
            # Get existing images
            existing_paths = []
            if resource.image_paths:
                try:
                    existing_paths = json.loads(resource.image_paths)
                except (json.JSONDecodeError, TypeError):
                    # Backward compatibility: handle old single image_path
                    if hasattr(resource, 'image_path') and resource.image_path:
                        existing_paths = [resource.image_path]
            
            # Append new images to existing ones
            all_paths = existing_paths + new_image_paths
            resource.image_paths = json.dumps(all_paths, ensure_ascii=False)
        
        resource.updated_at = datetime.utcnow()
        db.session.commit()
        
        return jsonify({'message': 'Resource updated', 'resource': resource.to_dict()}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/resources/<int:resource_id>', methods=['DELETE'])
@login_required
def delete_resource(resource_id):
    try:
        resource = Resource.query.get_or_404(resource_id)
        if resource.owner_id != current_user.id:
            return jsonify({'error': 'Unauthorized'}), 403
        
        # Delete file if exists
        if resource.filepath and os.path.exists(resource.filepath):
            os.remove(resource.filepath)
        
        # Delete all images if exist
        if resource.image_paths:
            try:
                image_paths_list = json.loads(resource.image_paths)
                for img_path in image_paths_list:
                    if img_path and os.path.exists(img_path):
                        try:
                            os.remove(img_path)
                        except Exception as e:
                            print(f"Warning: Could not delete image {img_path}: {e}")
            except (json.JSONDecodeError, TypeError):
                # Backward compatibility: handle old single image_path
                if hasattr(resource, 'image_path') and resource.image_path and os.path.exists(resource.image_path):
                    try:
                        os.remove(resource.image_path)
                    except Exception as e:
                        print(f"Warning: Could not delete image: {e}")
        
        db.session.delete(resource)
        db.session.commit()
        
        return jsonify({'message': 'Resource deleted'}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/resources/<int:resource_id>/file', methods=['GET'])
@login_required
def download_resource_file(resource_id):
    resource = Resource.query.get_or_404(resource_id)
    if resource.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    if resource.resource_type != 'file' or not resource.filepath:
        return jsonify({'error': 'Not a file resource'}), 400
    
    if not os.path.exists(resource.filepath):
        return jsonify({'error': 'File not found'}), 404
    
    return send_file(resource.filepath, as_attachment=True, download_name=resource.filename)

@app.route('/api/resources/<int:resource_id>/image/<int:image_index>', methods=['GET'])
@login_required
def get_resource_image(resource_id, image_index):
    """Serve a specific resource image by index"""
    resource = Resource.query.get_or_404(resource_id)
    if resource.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    image_paths = []
    if resource.image_paths:
        try:
            image_paths = json.loads(resource.image_paths)
        except (json.JSONDecodeError, TypeError):
            # Backward compatibility: handle old single image_path
            if hasattr(resource, 'image_path') and resource.image_path:
                image_paths = [resource.image_path]
    
    if not image_paths or image_index < 0 or image_index >= len(image_paths):
        return jsonify({'error': 'Image not found'}), 404
    
    image_path = image_paths[image_index]
    if not os.path.exists(image_path):
        return jsonify({'error': 'Image file not found'}), 404
    
    return send_file(image_path)

@app.route('/api/resources/<int:resource_id>/image', methods=['GET'])
@login_required
def get_resource_image_legacy(resource_id):
    """Serve first resource image (backward compatibility)"""
    return get_resource_image(resource_id, 0)

@app.route('/api/resources/<int:resource_id>/excel/sheets', methods=['GET'])
@login_required
def get_excel_sheets(resource_id):
    """Get list of sheets in Excel file"""
    resource = Resource.query.get_or_404(resource_id)
    if resource.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    if resource.resource_type != 'file' or not resource.filepath:
        return jsonify({'error': 'Not a file resource'}), 400
    
    ext = resource.filename.rsplit('.', 1)[1].lower() if resource.filename else ''
    if ext not in ['xlsx', 'xls']:
        return jsonify({'error': 'Not an Excel file'}), 400
    
    try:
        metadata = extract_excel_metadata(resource.filepath)
        if 'error' in metadata:
            return jsonify({'error': metadata['error']}), 400
        
        return jsonify({
            'sheets': metadata.get('sheets', []),
            'sheet_names': metadata.get('sheet_names', []),
            'total_sheets': metadata.get('total_sheets', 0)
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/resources/<int:resource_id>/excel/sheet', methods=['GET'])
@login_required
def get_excel_sheet_data(resource_id):
    """Get data from a specific Excel sheet"""
    resource = Resource.query.get_or_404(resource_id)
    if resource.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    if resource.resource_type != 'file' or not resource.filepath:
        return jsonify({'error': 'Not a file resource'}), 400
    
    sheet_name = request.args.get('sheet')
    max_rows = int(request.args.get('max_rows', 1000))
    
    try:
        df = read_excel_sheet(resource.filepath, sheet_name=sheet_name, max_rows=max_rows)
        
        # Convert DataFrame to JSON
        data = {
            'sheet_name': sheet_name or 'Sheet1',
            'columns': list(df.columns),
            'rows': len(df),
            'data': df.to_dict('records')
        }
        
        return jsonify(data), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/resources/<int:resource_id>/excel/qa', methods=['POST'])
@login_required
def excel_qa(resource_id):
    """Ask AI questions about Excel data"""
    resource = Resource.query.get_or_404(resource_id)
    if resource.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    if resource.resource_type != 'file' or not resource.filepath:
        return jsonify({'error': 'Not a file resource'}), 400
    
    ext = resource.filename.rsplit('.', 1)[1].lower() if resource.filename else ''
    if ext not in ['xlsx', 'xls']:
        return jsonify({'error': 'Not an Excel file'}), 400
    
    data = request.get_json()
    question = data.get('question', '').strip()
    sheet_name = data.get('sheet_name')  # Optional: specific sheet
    language = data.get('language', 'english')
    use_rule = data.get('use_rule', False)  # Whether to use custom rule
    ai_provider = data.get('ai_provider', 'groq')  # 'groq', 'gemini', or 'openrouter'
    model_name = data.get('model_name')  # Optional: specific model name
    
    if not question:
        return jsonify({'error': 'Question is required'}), 400
    
    # If rule is enabled, default to Gemini unless explicitly set to Groq
    if use_rule and resource.excel_rule and ai_provider == 'groq' and not data.get('ai_provider'):
        ai_provider = 'gemini'
    
    try:
        answer = answer_excel_question(resource.filepath, question, sheet_name=sheet_name, 
                                      language=language, custom_rule=resource.excel_rule if use_rule and resource.excel_rule else None,
                                      ai_provider=ai_provider, model_name=model_name)
        return jsonify({
            'answer': answer,
            'question': question,
            'sheet_name': sheet_name,
            'language': language,
            'rule_used': use_rule and bool(resource.excel_rule),
            'ai_provider': ai_provider,
            'model_used': model_name or (
                'gemini-2.5-flash' if ai_provider == 'gemini' 
                else 'openai/gpt-4o-mini' if ai_provider == 'openrouter' 
                else 'llama-3.3-70b-versatile'
            )
        }), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/resources/<int:resource_id>/excel/rule', methods=['PUT'])
@login_required
def update_excel_rule(resource_id):
    """Save or update custom rule/prompt for Excel Q&A"""
    resource = Resource.query.get_or_404(resource_id)
    if resource.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    if resource.resource_type != 'file' or not resource.filepath:
        return jsonify({'error': 'Not a file resource'}), 400
    
    ext = resource.filename.rsplit('.', 1)[1].lower() if resource.filename else ''
    if ext not in ['xlsx', 'xls']:
        return jsonify({'error': 'Not an Excel file'}), 400
    
    data = request.get_json()
    rule = data.get('rule', '').strip()
    
    try:
        resource.excel_rule = rule if rule else None
        resource.updated_at = datetime.utcnow()
        db.session.commit()
        
        return jsonify({
            'message': 'Rule saved successfully',
            'rule': resource.excel_rule
        }), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': str(e)}), 500

@app.route('/api/kt/<int:kt_id>/resources', methods=['GET'])
@login_required
def get_kt_resources(kt_id):
    kt = KT.query.get_or_404(kt_id)
    if kt.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    resources = [r.to_dict() for r in kt.resources]
    return jsonify({'resources': resources}), 200

@app.route('/api/kt/<int:kt_id>/resources', methods=['POST'])
@login_required
def attach_resource_to_kt(kt_id):
    kt = KT.query.get_or_404(kt_id)
    if kt.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    data = request.get_json()
    resource_id = data.get('resource_id')
    
    if not resource_id:
        return jsonify({'error': 'Resource ID is required'}), 400
    
    resource = Resource.query.get_or_404(resource_id)
    if resource.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    if resource not in kt.resources:
        kt.resources.append(resource)
        db.session.commit()
    
    return jsonify({'message': 'Resource attached', 'resources': [r.to_dict() for r in kt.resources]}), 200

@app.route('/api/kt/<int:kt_id>/resources/<int:resource_id>', methods=['DELETE'])
@login_required
def detach_resource_from_kt(kt_id, resource_id):
    kt = KT.query.get_or_404(kt_id)
    if kt.owner_id != current_user.id:
        return jsonify({'error': 'Unauthorized'}), 403
    
    resource = Resource.query.get_or_404(resource_id)
    if resource in kt.resources:
        kt.resources.remove(resource)
        db.session.commit()
    
    return jsonify({'message': 'Resource detached'}), 200

# API Routes - Statistics
@app.route('/api/stats', methods=['GET'])
@login_required
def get_stats():
    try:
        total_kts = KT.query.filter_by(owner_id=current_user.id).count()
        total_action_items = ActionItem.query.join(KT).filter(KT.owner_id == current_user.id).count()
        pending_actions = ActionItem.query.join(KT).filter(KT.owner_id == current_user.id, ActionItem.status == 'pending').count()
        completed_actions = ActionItem.query.join(KT).filter(KT.owner_id == current_user.id, ActionItem.status == 'completed').count()
        
        projects = db.session.query(KT.project).filter_by(owner_id=current_user.id).distinct().all()
        project_count = len([p[0] for p in projects if p[0]])
        
        return jsonify({
            'total_kts': total_kts,
            'total_action_items': total_action_items,
            'pending_actions': pending_actions,
            'completed_actions': completed_actions,
            'project_count': project_count
        }), 200
    except Exception as e:
        return jsonify({
            'error': str(e),
            'total_kts': 0,
            'total_action_items': 0,
            'pending_actions': 0,
            'completed_actions': 0,
            'project_count': 0
        }), 500

if __name__ == '__main__':
    with app.app_context():
        try:
            db.create_all()
            # Ensure language column exists (for existing databases)
            try:
                from sqlalchemy import inspect, text
                inspector = inspect(db.engine)
                
                # Migrate KT table - add language column if missing
                if 'kt' in inspector.get_table_names():
                    columns = [col['name'] for col in inspector.get_columns('kt')]
                    if 'language' not in columns:
                        print("Adding 'language' column to existing database...")
                        with db.engine.connect() as conn:
                            conn.execute(text("ALTER TABLE kt ADD COLUMN language VARCHAR(20) DEFAULT 'english'"))
                            conn.commit()
                        print("KT migration completed!")
                
                # Migrate Resource table - add excel_metadata and excel_rule columns if missing
                if 'resource' in inspector.get_table_names():
                    columns = [col['name'] for col in inspector.get_columns('resource')]
                    if 'excel_metadata' not in columns:
                        print("Adding 'excel_metadata' column to resource table...")
                        with db.engine.connect() as conn:
                            conn.execute(text("ALTER TABLE resource ADD COLUMN excel_metadata TEXT"))
                            conn.commit()
                    if 'excel_rule' not in columns:
                        print("Adding 'excel_rule' column to resource table...")
                        with db.engine.connect() as conn:
                            conn.execute(text("ALTER TABLE resource ADD COLUMN excel_rule TEXT"))
                            conn.commit()
                    print("Resource migration completed!")
            except Exception as e:
                print(f"Note: {e}")
        except Exception as e:
            print(f"Database initialization note: {e}")
    
    port = int(os.environ.get('PORT', 8080))
    app.run(debug=True, host='0.0.0.0', port=port)

