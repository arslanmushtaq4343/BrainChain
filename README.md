# BrainChain - Knowledge Transfer Management System

A comprehensive platform for capturing, organizing, and managing knowledge transfer (KT) sessions with AI-powered summarization.

## Features

### Core Features (MVP)
- User Authentication (Login/Signup)
- KT Note Capture (Text entry, file uploads: PDF, DOCX, TXT, audio, and video with automatic Groq transcription)
- AI Summarization & Structuring (Groq API)
- KT Repository/Database
- Search & Filter
- Dashboard & UI
- Export & Backup (PDF, Markdown, CSV)

### Advanced Features
- Collaboration (Multiple users, team workspaces)
- AI-powered Q&A
- Integration Capabilities
- Templates & Automation
- Reminders & To-Do
- Rich Analytics
- Audio/Video Integration
- Security & Reliability
- Mobile-friendly/Responsive Design
- REST API
- Multilingual Support

## Setup

### Local Development

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Install [ffmpeg](https://ffmpeg.org/) (required for audio/video transcription). Examples:
   - macOS (Homebrew): `brew install ffmpeg`
   - Ubuntu/Debian: `sudo apt install ffmpeg`
   - Windows: download from [ffmpeg.org/download.html](https://ffmpeg.org/download.html) and add it to your `PATH`.

3. Create a `.env` file in the root directory (copy from `.env.example`):
```
GROQ_API_KEY=your_groq_api_key_here
SECRET_KEY=your_secret_key_here_change_in_production
DATABASE_URL=sqlite:///kt_database.db
```

4. Initialize the database and create default templates:
```bash
python setup.py
```

5. (Optional) If you have existing KTs, run migration to add language support:
```bash
python migrate_add_language.py
```

6. Run the application:
```bash
python app.py
```

7. Open your browser and navigate to `http://localhost:8080`

### Docker Deployment

1. Create a `.env` file with your configuration:
```
GROQ_API_KEY=your_groq_api_key_here
SECRET_KEY=your_secret_key_here
```

2. Build and run with Docker Compose:
```bash
docker-compose up -d
```

3. Initialize the database (run once):
```bash
docker-compose exec web python setup.py
```

4. Access the application at `http://localhost:8080`

## Audio & Video Transcription

- Upload audio (`.mp3`, `.wav`, `.m4a`, `.aac`, `.ogg`, `.flac`) or video (`.mp4`, `.mov`, `.mkv`, `.avi`, `.webm`) alongside your KT.
- The backend extracts audio (via `ffmpeg`) and sends it to Groq’s Whisper (`whisper-large-v3`) for multilingual transcription.
- The resulting transcript is appended automatically to your KT raw content before AI summaries run.
- The app bundles [`imageio-ffmpeg`](https://github.com/imageio/imageio-ffmpeg) to auto-download a portable `ffmpeg` binary when one is not already on PATH. If that fails, the KT will include a helpful error message.

## Project Structure

```
BrainChain/
├── app.py                 # Main Flask application
├── models.py              # Database models
├── utils.py               # Utility functions (file parsing, AI integration)
├── config.py              # Configuration
├── requirements.txt       # Python dependencies
├── templates/             # HTML templates
├── static/                # CSS, JS, and uploaded files
│   ├── css/
│   ├── js/
│   └── uploads/
└── database/              # SQLite database (created automatically)
```

## API Endpoints

### Authentication
- `POST /api/register` - User registration
- `POST /api/login` - User login
- `POST /api/logout` - User logout
- `GET /api/user` - Get current user info

### Knowledge Transfers
- `POST /api/kt` - Create new KT
- `GET /api/kt` - Get all KTs (with filters: ?project=, ?category=, ?search=, ?sort=)
- `GET /api/kt/<id>` - Get specific KT
- `PUT /api/kt/<id>` - Update KT
- `DELETE /api/kt/<id>` - Delete KT
- `POST /api/kt/<id>/summarize` - Generate AI summary
- `GET /api/kt/<id>/export?format=pdf|markdown|csv` - Export KT
- `POST /api/kt/<id>/qa` - AI Q&A about KT

### Action Items
- `POST /api/kt/<id>/action-items` - Create action item
- `PUT /api/action-item/<id>` - Update action item
- `DELETE /api/action-item/<id>` - Delete action item

### Comments
- `POST /api/kt/<id>/comments` - Add comment
- `GET /api/kt/<id>/comments` - Get all comments

### Templates
- `GET /api/templates` - Get all templates
- `POST /api/templates` - Create template
- `GET /api/templates/<id>` - Get template
- `PUT /api/templates/<id>` - Update template
- `DELETE /api/templates/<id>` - Delete template

### Statistics
- `GET /api/stats` - Get dashboard statistics

