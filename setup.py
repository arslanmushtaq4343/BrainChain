"""
Setup script to initialize the database and create default templates
"""
from app import app, db
from models import Template, User
from werkzeug.security import generate_password_hash

def init_db():
    """Initialize database with default data"""
    with app.app_context():
        # Create all tables
        db.create_all()
        
        # Create default templates
        default_templates = [
            {
                'name': 'Meeting KT Template',
                'description': 'Standard template for meeting knowledge transfer',
                'template_content': '''Meeting Title: [Title]
Date: [Date]
Attendees: [List attendees]

Agenda:
- [Item 1]
- [Item 2]

Key Points Discussed:
1. [Point 1]
2. [Point 2]

Action Items:
- [ ] [Action item 1]
- [ ] [Action item 2]

Next Steps:
[Describe next steps]''',
                'category': 'Meeting'
            },
            {
                'name': 'Onboarding KT Template',
                'description': 'Template for onboarding new team members',
                'template_content': '''Onboarding Session: [Title]
Date: [Date]
New Team Member: [Name]
Mentor: [Name]

Topics Covered:
1. [Topic 1]
   - Details: [Details]
2. [Topic 2]
   - Details: [Details]

Resources Shared:
- [Resource 1]
- [Resource 2]

Key Learnings:
[Summarize key learnings]

Follow-up Required:
- [ ] [Follow-up item 1]
- [ ] [Follow-up item 2]''',
                'category': 'Onboarding'
            },
            {
                'name': 'Project Transition Template',
                'description': 'Template for project handover/transition',
                'template_content': '''Project: [Project Name]
Transition Date: [Date]
From: [Person/Team]
To: [Person/Team]

Project Overview:
[Brief project description]

Current Status:
[Describe current project status]

Key Components:
1. [Component 1]
2. [Component 2]

Important Files/Locations:
- [File/Location 1]
- [File/Location 2]

Known Issues:
- [Issue 1]
- [Issue 2]

Outstanding Tasks:
- [ ] [Task 1]
- [ ] [Task 2]

Contact Information:
[Relevant contacts]''',
                'category': 'Transition'
            }
        ]
        
        # Check if templates already exist
        existing_templates = Template.query.all()
        if not existing_templates:
            for template_data in default_templates:
                template = Template(
                    name=template_data['name'],
                    description=template_data['description'],
                    template_content=template_data['template_content'],
                    category=template_data['category'],
                    created_by=None  # System templates
                )
                db.session.add(template)
        
        db.session.commit()
        print("Database initialized successfully!")
        print("Default templates created.")

if __name__ == '__main__':
    init_db()

