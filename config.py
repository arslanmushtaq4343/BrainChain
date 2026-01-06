import os
from dotenv import dotenv_values

# Load .env file with error handling for malformed entries
# Use dotenv_values instead of load_dotenv to have more control
try:
    env_vars = dotenv_values('.env')
    # Filter out invalid entries (those with null bytes or special characters in key)
    for key, value in env_vars.items():
        if key and isinstance(key, str):
            # Skip keys with null bytes or non-printable characters
            if '\x00' not in key and key.strip():
                try:
                    # Only set valid environment variables
                    clean_key = key.strip()
                    if value is not None:
                        clean_value = str(value).strip()
                        # Skip empty values that might cause issues
                        if clean_value or clean_key in ['SSL_VERIFY']:  # Allow empty for boolean flags
                            os.environ[clean_key] = clean_value
                except (OSError, ValueError) as e:
                    print(f"Warning: Skipping invalid .env entry: {key}={value} ({e})")
except Exception as e:
    print(f"Warning: Error loading .env file: {e}")
    print("Continuing with default configuration...")

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-secret-key-change-in-production'
    SQLALCHEMY_DATABASE_URI = os.environ.get('DATABASE_URL') or 'sqlite:///kt_database.db'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    GROQ_API_KEY = os.environ.get('GROQ_API_KEY') or ''
    GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY') or 'AIzaSyB2AMjkbXHeLM2QZYf4B5KEL0nIaA5O4xc'
    OPENROUTER_API_KEY = os.environ.get('OPENROUTER_API_KEY') or ''
    UPLOAD_FOLDER = 'static/uploads'
    MAX_UPLOAD_SIZE = 16 * 1024 * 1024  # 16MB

    DOCUMENT_EXTENSIONS = {'pdf', 'docx', 'txt', 'doc'}
    AUDIO_EXTENSIONS = {'mp3', 'wav', 'm4a', 'aac', 'ogg', 'flac'}
    VIDEO_EXTENSIONS = {'mp4', 'mov', 'mkv', 'avi', 'webm'}
    ALLOWED_EXTENSIONS = DOCUMENT_EXTENSIONS | AUDIO_EXTENSIONS | VIDEO_EXTENSIONS
    RESOURCE_FILE_EXTENSIONS = {'xlsx', 'xls', 'csv', 'pdf', 'docx', 'txt', 'doc', 'json', 'xml'}
    
    # Encryption key for credentials (should be set via environment variable in production)
    ENCRYPTION_KEY = os.environ.get('ENCRYPTION_KEY') or SECRET_KEY[:32].encode()  # Use first 32 bytes of SECRET_KEY

    PORT = int(os.environ.get('PORT', 8080))
    
    # SSL/TLS Configuration
    # Set SSL_VERIFY=false in .env file to disable SSL verification for Gemini API (development only)
    SSL_VERIFY = os.environ.get('SSL_VERIFY', 'true').lower() == 'true'  # Default: true (verify SSL certificates)

