# Quick Start Guide

## Getting Started in 5 Minutes

### Step 1: Install Dependencies
```bash
pip install -r requirements.txt
```

### Step 2: Configure Environment
Create a `.env` file:
```env
GROQ_API_KEY=your_groq_api_key_here
SECRET_KEY=change-this-to-a-random-secret-key
DATABASE_URL=sqlite:///kt_database.db
```

**Note:** Get your Groq API key from https://console.groq.com/

### Step 3: Initialize Database
```bash
python setup.py
```

This creates the database tables and adds default templates.

### Step 4: Start the Server
```bash
python app.py
```

### Step 5: Access the Application
Open your browser and go to: `http://localhost:8080`

### Step 6: Create Your First Account
1. Click "Sign up" on the login page
2. Enter your username, email, and password
3. You'll be redirected to login

### Step 7: Create Your First KT
1. Click "New KT" from the dashboard
2. Fill in the form:
   - Title: "My First Knowledge Transfer"
   - Content: Enter your notes or paste meeting transcript
   - (Optional) Upload PDF/DOCX/TXT files
3. Click "Create KT"
4. The AI will automatically generate a summary and extract action items

## Key Features to Try

### AI Summarization
- After creating a KT, click "Regenerate Summary" to get an AI-powered summary
- Action items are automatically extracted

### AI Q&A
- On any KT detail page, use the Q&A section
- Ask questions like "What are the main points?" or "Who is responsible for what?"

### Export Options
- Export any KT as PDF, Markdown, or CSV
- Use the export buttons on the KT detail page

### Search & Filter
- Go to "All KTs" to see all your knowledge transfers
- Use the search bar to find specific KTs
- Filter by project, category, or sort by date

### Templates
- Default templates are available for:
  - Meeting KT
  - Onboarding KT
  - Project Transition KT
- Access via API: `GET /api/templates`

## Troubleshooting

### "Module not found" errors
- Make sure you've installed all dependencies: `pip install -r requirements.txt`

### "GROQ_API_KEY not set" warning
- The app will work without it, but AI features won't function
- Get a free API key from https://console.groq.com/

### Database errors
- Delete the database file and run `python setup.py` again
- Make sure the `database/` directory exists and is writable

### Port already in use
- Change the port in `app.py`: `app.run(debug=True, host='0.0.0.0', port=5001)`

## Next Steps

- Explore the API endpoints (see README.md)
- Customize templates for your workflow
- Set up Docker deployment for production
- Integrate with your team's tools

