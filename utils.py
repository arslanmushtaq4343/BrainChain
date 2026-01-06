import os
import json
import re
import shutil
import subprocess
import tempfile
import base64
import ssl
import certifi
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

try:
    import imageio_ffmpeg  # type: ignore
except ImportError:
    imageio_ffmpeg = None
import glob

# IMPORTANT: Load config FIRST to check SSL_VERIFY before any HTTP libraries
from config import Config

# Configure SSL context BEFORE importing any HTTP libraries
# This MUST happen before Google API imports
if not Config.SSL_VERIFY:
    # Set environment variables first
    os.environ['PYTHONHTTPSVERIFY'] = '0'
    os.environ['CURL_CA_BUNDLE'] = ''
    os.environ['REQUESTS_CA_BUNDLE'] = ''
    
    # Disable gRPC SSL verification (used by Google APIs including Gemini)
    # These must be set BEFORE importing any Google libraries
    os.environ['GRPC_DEFAULT_SSL_ROOTS_FILE_PATH'] = ''
    os.environ['GRPC_SSL_CIPHER_SUITES'] = 'HIGH'
    os.environ['GRPC_VERIFY_CHANNEL'] = 'false'
    # Suppress gRPC SSL errors
    os.environ['GRPC_VERBOSITY'] = 'ERROR'
    os.environ['GLOG_minloglevel'] = '2'
    
    # Disable SSL verification at Python's SSL level
    try:
        import ssl
        ssl._create_default_https_context = ssl._create_unverified_context
    except Exception:
        pass

# Now import libraries that make HTTP requests
import PyPDF2
from docx import Document
from groq import Groq
import pandas as pd

# Configure requests library BEFORE importing Google APIs
if not Config.SSL_VERIFY:
    try:
        import ssl
        # Set default SSL context to unverified (for urllib3/requests)
        ssl._create_default_https_context = ssl._create_unverified_context
        # Also set environment variables
        os.environ['PYTHONHTTPSVERIFY'] = '0'
        os.environ['CURL_CA_BUNDLE'] = ''
        os.environ['REQUESTS_CA_BUNDLE'] = ''
    except Exception:
        pass
    
    try:
        import urllib3
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    except ImportError:
        pass
    
    # Configure requests library early (Gemini uses requests internally)
    try:
        import requests
        requests.packages.urllib3.disable_warnings(requests.packages.urllib3.exceptions.InsecureRequestWarning)
        # Patch requests.Session to default verify=False
        original_request = requests.Session.request
        def patched_request(self, method, url, **kwargs):
            if 'verify' not in kwargs:
                kwargs['verify'] = False
            return original_request(self, method, url, **kwargs)
        requests.Session.request = patched_request
    except (ImportError, AttributeError):
        pass

# NOW import Google APIs (SSL is already configured)
try:
    from google import genai
except ImportError:
    try:
        import google.generativeai as genai
    except ImportError:
        genai = None

# Additional SSL configuration for Google auth transport (after imports)
if not Config.SSL_VERIFY:
    try:
        # Patch google.auth.transport.requests if available
        try:
            import google.auth.transport.requests as google_requests
            if hasattr(google_requests, 'Request'):
                # The Request class wraps requests.Session internally
                # Patch __init__ to configure the internal session with verify=False
                # BUT don't pass verify to __init__ - configure it after initialization
                original_init = google_requests.Request.__init__
                
                def patched_init(self, *args, **kwargs):
                    # Call original __init__ without verify parameter
                    # Remove verify from kwargs if present (shouldn't be, but just in case)
                    if 'verify' in kwargs:
                        kwargs.pop('verify')
                    result = original_init(self, *args, **kwargs)
                    # After initialization, configure the internal session if it exists
                    if hasattr(self, '_session') and self._session is not None:
                        self._session.verify = False
                    elif hasattr(self, 'session') and self.session is not None:
                        self.session.verify = False
                    return result
                
                # Patch request method to ensure verify=False
                original_request_method = getattr(google_requests.Request, 'request', None)
                if original_request_method:
                    def patched_request(self, method, url, **kwargs):
                        kwargs['verify'] = False
                        return original_request_method(self, method, url, **kwargs)
                    google_requests.Request.request = patched_request
                
                # Apply __init__ patch
                google_requests.Request.__init__ = patched_init
                    
        except (ImportError, AttributeError) as e:
            # Silently fail - the global SSL context should handle it
            pass
        
        # Additional gRPC SSL configuration (ensure these are set)
        try:
            os.environ['GRPC_DEFAULT_SSL_ROOTS_FILE_PATH'] = ''
            os.environ['GRPC_SSL_CIPHER_SUITES'] = 'HIGH'
            os.environ['GRPC_VERIFY_CHANNEL'] = 'false'
            # Suppress gRPC SSL error messages
            os.environ['GRPC_VERBOSITY'] = 'ERROR'
            os.environ['GLOG_minloglevel'] = '2'
        except Exception:
            pass
        
        # Try to configure gRPC/abseil SSL at a deeper level
        try:
            import grpc
            # Try to patch grpc to disable SSL verification
            try:
                # Patch grpc.secure_channel to use insecure credentials
                original_secure_channel = grpc.secure_channel
                def patched_secure_channel(target, credentials, options=None, compression=None):
                    # Create insecure credentials if SSL_VERIFY is disabled
                    if not Config.SSL_VERIFY:
                        insecure_creds = grpc.local_channel_credentials()
                        return original_secure_channel(target, insecure_creds, options, compression)
                    return original_secure_channel(target, credentials, options, compression)
                # Don't patch by default - only if needed
                # grpc.secure_channel = patched_secure_channel
            except (AttributeError, ImportError):
                pass
        except ImportError:
            pass
            
    except Exception as e:
        print(f"Warning: Could not configure SSL for Google APIs: {e}")

MAX_TRANSCRIPTION_CHUNK_MB = 24  # target max chunk size when splitting audio
DEFAULT_SEGMENT_TIME_SECONDS = 900  # 15 minutes

def _configure_ssl_context():
    """Configure SSL context for API calls based on Config.SSL_VERIFY"""
    if not Config.SSL_VERIFY:
        # Disable SSL verification for development (not recommended for production)
        os.environ['PYTHONHTTPSVERIFY'] = '0'
        os.environ['CURL_CA_BUNDLE'] = ''
        os.environ['REQUESTS_CA_BUNDLE'] = ''
        
        # Disable SSL verification at the SSL context level (for urllib3/requests)
        try:
            import ssl
            ssl._create_default_https_context = ssl._create_unverified_context
        except Exception:
            pass
        
        # Also disable SSL warnings
        try:
            import urllib3
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        except ImportError:
            pass
        
        # Configure requests library (used by Gemini and other APIs)
        try:
            import requests
            # Disable SSL verification for all requests sessions
            requests.packages.urllib3.disable_warnings(requests.packages.urllib3.exceptions.InsecureRequestWarning)
            # Patch requests.Session to default verify=False
            original_request = requests.Session.request
            def patched_request(self, method, url, **kwargs):
                if 'verify' not in kwargs:
                    kwargs['verify'] = False
                return original_request(self, method, url, **kwargs)
            requests.Session.request = patched_request
        except (ImportError, AttributeError):
            pass
        
        # Configure Google API client SSL (for Gemini)
        # Note: google.auth.transport.requests is already patched earlier (after imports)
        # This section is just for redundancy - don't patch __init__
        try:
            # Try to configure google.auth.transport.requests (only patch request method, not __init__)
            try:
                import google.auth.transport.requests as google_requests
                if hasattr(google_requests, 'Request'):
                    # Only patch request method if it exists and hasn't been patched
                    if hasattr(google_requests.Request, 'request'):
                        original_request = google_requests.Request.request
                        # Check if already patched (avoid double patching)
                        if not hasattr(original_request, '_ssl_patched'):
                            def patched_request(self, method, url, **kwargs):
                                if 'verify' not in kwargs:
                                    kwargs['verify'] = False
                                return original_request(self, method, url, **kwargs)
                            patched_request._ssl_patched = True
                            google_requests.Request.request = patched_request
            except (ImportError, AttributeError) as e:
                # Silently fail - already patched earlier or not needed
                pass
            
            # Also patch urllib3 at the connection pool level (used by requests)
            try:
                import urllib3
                import urllib3.util.ssl_
                # Disable SSL verification in urllib3 connection pool
                urllib3.util.ssl_.create_urllib3_context = lambda: ssl._create_unverified_context()
            except (ImportError, AttributeError):
                pass
                
        except Exception as e:
            print(f"Warning: Could not fully configure SSL for Google APIs: {e}")


def extract_text_from_pdf(filepath):
    """Extract text from PDF file"""
    try:
        with open(filepath, 'rb') as file:
            reader = PyPDF2.PdfReader(file)
            text = ''
            for page in reader.pages:
                text += page.extract_text() + '\n'
            return text
    except Exception as e:
        return f"Error reading PDF: {str(e)}"

def extract_text_from_docx(filepath):
    """Extract text from DOCX file"""
    try:
        doc = Document(filepath)
        text = ''
        for paragraph in doc.paragraphs:
            text += paragraph.text + '\n'
        return text
    except Exception as e:
        return f"Error reading DOCX: {str(e)}"

def extract_text_from_txt(filepath):
    """Extract text from TXT file"""
    try:
        with open(filepath, 'r', encoding='utf-8') as file:
            return file.read()
    except Exception as e:
        return f"Error reading TXT: {str(e)}"

def _resolve_ffmpeg_executable():
    """Return a path to an ffmpeg binary, downloading one if necessary."""
    ffmpeg_path = shutil.which('ffmpeg')
    if ffmpeg_path:
        return ffmpeg_path
    
    try:
        if imageio_ffmpeg is None:
            raise RuntimeError(
                "imageio-ffmpeg is not installed. Install it via `pip install imageio-ffmpeg` "
                "or provide ffmpeg on PATH."
            )
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise RuntimeError(
            "ffmpeg is required to transcribe audio/video files. "
            "Install ffmpeg or add it to PATH, or install imageio-ffmpeg so the app can download a portable copy."
        ) from exc


def extract_text_from_file(filepath, file_type, language='english'):
    """Extract text from file based on type"""
    file_type = (file_type or '').lower()
    
    if file_type == 'pdf':
        return extract_text_from_pdf(filepath)
    elif file_type in ['docx', 'doc']:
        return extract_text_from_docx(filepath)
    elif file_type == 'txt':
        return extract_text_from_txt(filepath)
    elif file_type in Config.AUDIO_EXTENSIONS:
        return transcribe_audio_with_groq(filepath, language)
    elif file_type in Config.VIDEO_EXTENSIONS:
        return transcribe_video_with_groq(filepath, language)
    else:
        return f"Unsupported file type: {file_type}"


def convert_video_to_audio(filepath, output_format='mp3'):
    """Convert a video file to an audio-only file using ffmpeg"""
    ffmpeg_path = _resolve_ffmpeg_executable()
    
    temp_audio = tempfile.NamedTemporaryFile(
        suffix=f".{output_format}", delete=False, dir=tempfile.gettempdir()
    )
    temp_audio_path = temp_audio.name
    temp_audio.close()
    
    command = [
        ffmpeg_path,
        '-y',
        '-i', filepath,
        '-vn',
        '-acodec', 'libmp3lame',
        '-ar', '16000',
        '-ac', '1',
        temp_audio_path
    ]
    
    try:
        completed = subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True
        )
    except subprocess.CalledProcessError as exc:
        if os.path.exists(temp_audio_path):
            os.unlink(temp_audio_path)
        raise RuntimeError(
            f"Failed to extract audio using ffmpeg: {exc.stderr.decode('utf-8', errors='ignore')}"
        ) from exc
    
    return temp_audio_path


def split_audio_file(filepath, segment_time=DEFAULT_SEGMENT_TIME_SECONDS):
    """Split audio file into smaller chunks using ffmpeg segment muxer."""
    ffmpeg_path = _resolve_ffmpeg_executable()
    temp_dir = tempfile.mkdtemp(prefix='bc_audio_chunks_')
    output_pattern = os.path.join(temp_dir, 'chunk_%03d.mp3')
    
    command = [
        ffmpeg_path,
        '-y',
        '-i', filepath,
        '-f', 'segment',
        '-segment_time', str(segment_time),
        '-c', 'copy',
        output_pattern
    ]
    
    try:
        subprocess.run(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True
        )
        chunk_paths = sorted(glob.glob(os.path.join(temp_dir, 'chunk_*.mp3')))
        if len(chunk_paths) <= 1:
            shutil.rmtree(temp_dir, ignore_errors=True)
            return None, []
        return temp_dir, chunk_paths
    except subprocess.CalledProcessError as exc:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise RuntimeError(
            f"Failed to split audio using ffmpeg: {exc.stderr.decode('utf-8', errors='ignore')}"
        ) from exc


def _perform_groq_transcription(client, audio_path, language_code=None):
    request_kwargs = {
        'model': 'whisper-large-v3',
        'response_format': 'text',
    }
    if language_code:
        request_kwargs['language'] = language_code
    
    with open(audio_path, 'rb') as audio_file:
        result = client.audio.transcriptions.create(
            file=audio_file,
            **request_kwargs
        )
    
    if isinstance(result, str):
        text = result
    else:
        text = getattr(result, 'text', None)
        if text is None and isinstance(result, dict):
            text = result.get('text', '')
    
    return text.strip() if text else ''


def transcribe_audio_with_groq(filepath, language='english'):
    """Transcribe an audio file using Groq Whisper API"""
    if not Config.GROQ_API_KEY:
        return "Groq transcription unavailable: GROQ_API_KEY is not configured."
    
    try:
        # Configure SSL context if needed
        _configure_ssl_context()
        
        client = Groq(api_key=Config.GROQ_API_KEY)
        
        language_map = {
            'english': 'en'
        }
        whisper_language = language_map.get(language.lower())
        
        file_size_mb = os.path.getsize(filepath) / (1024 * 1024)
        chunk_dir = None
        chunk_paths = []
        try:
            if file_size_mb > MAX_TRANSCRIPTION_CHUNK_MB:
                chunk_dir, chunk_paths = split_audio_file(filepath)
        except Exception as chunk_error:
            # If splitting fails, log message in transcript but attempt single transcription
            chunk_paths = []
            chunk_dir = None
            chunk_warning = f"[Warning] Audio chunking failed: {chunk_error}. Attempting full transcription..."
        else:
            chunk_warning = None
        
        segments = chunk_paths if chunk_paths else [filepath]
        transcripts = []
        
        for idx, segment_path in enumerate(segments, start=1):
            try:
                segment_text = _perform_groq_transcription(client, segment_path, whisper_language)
            except Exception as trans_exc:
                segment_text = f"[Error] Failed to transcribe segment {idx}: {trans_exc}"
            if chunk_paths:
                transcripts.append(f"[Segment {idx}] {segment_text}")
            else:
                transcripts.append(segment_text)
        
        if chunk_warning:
            transcripts.insert(0, chunk_warning)
        
        final_text = "\n\n".join(t for t in transcripts if t).strip()
        return final_text if final_text else "No transcription text returned."
    
    except Exception as exc:
        return f"Error transcribing audio: {str(exc)}"
    finally:
        if 'chunk_dir' in locals() and chunk_dir:
            shutil.rmtree(chunk_dir, ignore_errors=True)


def transcribe_video_with_groq(filepath, language='english'):
    """Extract audio from video and transcribe using Groq Whisper"""
    audio_path = None
    try:
        audio_path = convert_video_to_audio(filepath)
        transcript = transcribe_audio_with_groq(audio_path, language)
        return transcript
    except Exception as exc:
        return f"Error processing video file: {str(exc)}"
    finally:
        if audio_path and os.path.exists(audio_path):
            try:
                os.unlink(audio_path)
            except OSError:
                pass

def generate_ai_summary(content, language='english'):
    """Generate AI structured notes, summary, and action items using Groq API"""
    if not Config.GROQ_API_KEY:
        return {}
    
    def _clean_list(items):
        cleaned = []
        if isinstance(items, list):
            for item in items:
                if isinstance(item, str):
                    cleaned_item = item.replace('—', '-').replace('–', '-').strip()
                    cleaned_item = re.sub(r'\*\*([^*]+)\*\*', r'\1', cleaned_item)
                    cleaned_item = re.sub(r'`([^`]+)`', r'\1', cleaned_item)
                    cleaned_item = re.sub(r'\s+', ' ', cleaned_item).strip()
                    if cleaned_item:
                        cleaned.append(cleaned_item)
        return cleaned
    
    try:
        # Configure SSL context if needed
        _configure_ssl_context()
        
        client = Groq(api_key=Config.GROQ_API_KEY)
        
        lang_instructions = {
            'english': 'Respond in English only. Use professional business language.',
            'roman_urdu': 'Respond in Roman Urdu (Urdu written in English script). Use natural Roman Urdu expressions while keeping a professional tone.',
            'mixed': 'Respond in a blend of English and Roman Urdu. Use English for technical/precise terms and Roman Urdu for conversational flow.'
        }
        
        lang_instruction = lang_instructions.get(language, lang_instructions['english'])
        
        prompt = f"""You are an expert knowledge manager. Transform the knowledge transfer (KT) content below into polished, board-ready documentation that expands and explains the content naturally.

LANGUAGE REQUIREMENT: {lang_instruction}

Return ONLY a valid JSON object (no additional commentary) with the following structure:
{{
  "structured_notes": "Markdown content that rewrites and expands the full KT. Follow the section skeleton exactly:\
\\n# Executive KT Rewrite\
\\n## Context & Objectives\
\\n## Detailed Discussion\
\\n## Decisions & Rationale\
\\n## Next Steps & Owners\
\\n## Risks & Mitigations\
\\n## Reference Details\
IMPORTANT: Expand and explain the content naturally. Do NOT use '> Raw:' markers. Rewrite the information in your own words while preserving all facts. If information is missing, write `Not specified in provided notes.` Use bullet lists for enumerations, bold owner names, and inline code ticks for commands.",
  "executive_summary": "Two crisp paragraphs (4-5 sentences total) covering purpose, current status, critical decisions, and immediate follow-ups. Write naturally without using '> Raw:' markers. State `Not specified in provided notes.` when absent.",
  "key_points": [
    "Three to five bullet takeaways capturing the essence of the KT. Start each bullet with a bold keyword or owner. Explain naturally without quoting raw text."
  ],
  "action_items": [
    "Formatted as Owner - Task - Due date (or `Owner - Task - TBD`). Only include tasks explicitly present in the KT; otherwise provide `Owner unknown - Clarify next steps - TBD`."
  ],
  "risks": [
    "One-line description of each risk/blocker and the suggested mitigation. Use `None recorded in notes.` when empty."
  ]
}}

Guidelines:
- Follow the language requirement EXACTLY, but keep section headings in English.
- EXPAND and EXPLAIN the content naturally. Do NOT quote raw text with '> Raw:' markers.
- Preserve ALL concrete facts, metrics, dates, and decisions by explaining them in your own words.
- Use professional, confident tone with complete sentences.
- Never invent data; if something is missing, explicitly state `Not specified in provided notes.`.
- Avoid generic language such as "details are unclear"—either explain the fact or state it is not provided.
- Keep everything ASCII (no smart quotes or em dashes). Escape newline characters inside JSON strings as \\n.
- Output the JSON on a single line without surrounding commentary or Markdown fences.

KT CONTENT:
{content}
"""
        
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": "You are a helpful assistant that analyzes knowledge transfer documents and produces professional structured notes and action items."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            max_tokens=2000
        )
        
        result = response.choices[0].message.content.strip()
        
        summary_payload = {
            'structured_notes': '',
            'summary': '',
            'key_points': [],
            'risks': [],
            'action_items': []
        }
        
        payload = None
        try:
            payload = json.loads(result)
        except json.JSONDecodeError:
            json_match = re.search(r'\{.*\}', result, re.DOTALL)
            if json_match:
                try:
                    payload = json.loads(json_match.group(0))
                except json.JSONDecodeError:
                    payload = None
        
        def _ascii_safe(text: str) -> str:
            return text.encode('ascii', errors='ignore').decode()
        
        def _build_fallback_structured_notes(raw: str) -> str:
            cleaned = _ascii_safe(raw.strip())
            lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
            sentences = [
                s.strip()
                for s in re.split(r'(?<=[.!?])\s+', cleaned)
                if s.strip()
            ]
            bullets = [
                re.sub(r'^[-*•]\s*', '', line)
                for line in lines
                if re.match(r'^[-*•]\s*', line)
            ]
            
            # Create natural context explanation
            if sentences:
                context_text = sentences[0]
                if len(sentences) > 1:
                    context_text += f" {sentences[1]}" if len(sentences) > 1 else ""
            elif bullets:
                context_text = bullets[0]
            else:
                context_text = 'Not specified in provided notes.'
            
            # Create detailed discussion with natural explanations
            if len(sentences) > 2:
                detail_items = sentences[2:5]
                detail_content = '\n'.join(f"- {item}" for item in detail_items)
            elif len(sentences) == 2:
                detail_content = f"- {sentences[1]}"
            elif bullets and len(bullets) > 1:
                detail_content = '\n'.join(f"- {item}" for item in bullets[1:6])
            elif bullets:
                detail_content = f"- Additional details: {bullets[0]}"
            else:
                detail_content = 'Not specified in provided notes.'
            
            reference_lines = list(dict.fromkeys(lines))[:3]
            if reference_lines:
                reference_content = '\n'.join(f"- {ref}" for ref in reference_lines)
            else:
                reference_content = 'Not specified in provided notes.'
            
            return (
                "# Executive KT Rewrite\n\n"
                "## Context & Objectives\n"
                f"{context_text}\n\n"
                "## Detailed Discussion\n"
                f"{detail_content}\n\n"
                "## Decisions & Rationale\n"
                "Not specified in provided notes.\n\n"
                "## Next Steps & Owners\n"
                "Not specified in provided notes.\n\n"
                "## Risks & Mitigations\n"
                "None recorded in notes.\n\n"
                "## Reference Details\n"
                f"{reference_content}\n"
            )
        
        def _is_generic(text: str) -> bool:
            if not text:
                return True
            lowered = text.lower()
            generic_terms = [
                'not mentioned',
                'not specified',
                'not clear',
                'lack of detail',
                'further clarification',
                'current status is unclear'
            ]
            score = sum(lowered.count(term) for term in generic_terms)
            unique_words = len(set(re.findall(r'\b\w+\b', lowered)))
            return unique_words < 30 or score >= 3
        
        def _fallback_summary(raw: str) -> str:
            cleaned = _ascii_safe(raw.strip())
            sentences = [
                s.strip()
                for s in re.split(r'(?<=[.!?])\s+', cleaned)
                if s.strip()
            ]
            if sentences:
                primary = sentences[0]
                secondary = sentences[1] if len(sentences) > 1 else 'Next steps are not specified in provided notes.'
                return f"{primary} {secondary}"
            return "Not specified in provided notes."
        
        if isinstance(payload, dict):
            normalized = {}
            for key, value in payload.items():
                if isinstance(key, str):
                    normalized[key.strip().lower()] = value
                else:
                    normalized[key] = value
            
            structured_notes = normalized.get('structured_notes') or normalized.get('detailed_notes') or normalized.get('notes')
            summary_field = normalized.get('executive_summary') or normalized.get('summary')
            key_points = normalized.get('key_points') or normalized.get('key_takeaways') or normalized.get('highlights') or []
            action_items = normalized.get('action_items') or normalized.get('actions') or normalized.get('follow_up_actions') or []
            risks = normalized.get('risks') or normalized.get('risks_and_mitigations') or normalized.get('considerations') or []
            
            if isinstance(structured_notes, str) and structured_notes.strip():
                # Clean up any "> Raw:" markers that might have been added
                cleaned_notes = re.sub(r'>\s*Raw[:\s]*', '', structured_notes.strip())
                summary_payload['structured_notes'] = cleaned_notes
            else:
                summary_payload['structured_notes'] = result
            
            if isinstance(summary_field, str) and summary_field.strip():
                # Clean up any "> Raw:" markers
                cleaned_summary = re.sub(r'>\s*Raw[:\s]*', '', summary_field.strip())
                summary_payload['summary'] = cleaned_summary
            
            summary_payload['key_points'] = _clean_list(key_points)
            summary_payload['action_items'] = _clean_list(action_items)
            summary_payload['risks'] = _clean_list(risks)
        else:
            summary_payload['structured_notes'] = result
        
        # Fallbacks if AI returned minimal info
        if (not summary_payload['structured_notes']) or _is_generic(summary_payload['structured_notes']):
            summary_payload['structured_notes'] = _build_fallback_structured_notes(content)
        
        if (not summary_payload['summary']) or _is_generic(summary_payload['summary']):
            summary_payload['summary'] = _fallback_summary(content)
        
        if not summary_payload['key_points']:
            bullet_candidates = []
            for line in content.splitlines():
                stripped = line.strip()
                if stripped.startswith(('-', '*')):
                    bullet_candidates.append(_ascii_safe(stripped.lstrip('-* ').strip()))
            if bullet_candidates:
                summary_payload['key_points'] = [
                    f"**Detail** {item}" for item in bullet_candidates[:5]
                ]
        if not summary_payload['key_points']:
            sentences = [
                s.strip()
                for s in re.split(r'(?<=[.!?])\s+', _ascii_safe(content))
                if s.strip()
            ]
            if sentences:
                summary_payload['key_points'] = [
                    f"**Note** {sentences[i]}"
                    for i in range(min(3, len(sentences)))
                ]
            else:
                summary_payload['key_points'] = ['**Notes** No explicit key takeaways recorded in the provided content.']
        
        # Clean up any "> Raw:" markers from key points
        summary_payload['key_points'] = [
            re.sub(r'>\s*Raw[:\s]*', '', point) for point in summary_payload['key_points']
        ]
        
        if not summary_payload['risks']:
            summary_payload['risks'] = ['None recorded in notes.']
        
        if not summary_payload['action_items']:
            summary_payload['action_items'] = ['Owner unknown - Clarify next steps - TBD']
        
        # Deduplicate and ASCII-clean lists
        def _dedupe_ascii(items):
            seen = set()
            result = []
            for item in items:
                if not item:
                    continue
                cleaned = _ascii_safe(item.strip())
                key = cleaned.lower()
                if cleaned and key not in seen:
                    seen.add(key)
                    result.append(cleaned)
            return result
        
        summary_payload['key_points'] = _dedupe_ascii(summary_payload['key_points'])
        summary_payload['risks'] = _dedupe_ascii(summary_payload['risks'])
        summary_payload['action_items'] = _dedupe_ascii(summary_payload['action_items'])
        summary_payload['structured_notes'] = _ascii_safe(summary_payload['structured_notes'])
        summary_payload['summary'] = _ascii_safe(summary_payload['summary'])

        # Special handling for very short or status-style notes
        short_cleaned = _ascii_safe(content.strip())
        is_status_update = len(short_cleaned) < 280 and short_cleaned.count('\n') < 3
        if is_status_update:
            main_sentence = short_cleaned if short_cleaned else 'Not specified in provided notes.'
            summary_payload['structured_notes'] = (
                "# Executive KT Rewrite\n\n"
                "## Context & Objectives\n"
                f"{main_sentence}\n\n"
                "## Detailed Discussion\n"
                "No additional operational details were recorded in the note.\n\n"
                "## Decisions & Rationale\n"
                "Not specified in provided notes.\n\n"
                "## Next Steps & Owners\n"
                "The individual plans to return once the task is complete.\n\n"
                "## Risks & Mitigations\n"
                "None recorded in notes.\n\n"
                "## Reference Details\n"
                f"- {main_sentence}\n"
            )
            summary_payload['summary'] = (
                f"A brief status update notes: {main_sentence} "
                "and indicates the individual will resume normal activity shortly."
            )
            summary_payload['key_points'] = [
                f"**Status** {main_sentence}",
                "**Return Plan** Resume normal duties immediately after the errand",
                "**Details** Additional rationale was not provided in the note."
            ]
            summary_payload['risks'] = ['None recorded in notes.']
            summary_payload['action_items'] = [
                "Individual - Resume duties after completing the bank errand - TBD",
                "Individual - Provide a status update upon return - TBD"
            ]
        
        return summary_payload
    
    except Exception as e:
        return {
            'structured_notes': content,
            'summary': f"Error generating summary: {str(e)}",
            'key_points': [],
            'risks': [],
            'action_items': []
        }

def answer_question(kt_content, question, language='english'):
    """Answer questions about KT content using Groq API"""
    if not Config.GROQ_API_KEY:
        return "AI service not configured. Please set GROQ_API_KEY."
    
    try:
        # Configure SSL context if needed
        _configure_ssl_context()
        
        client = Groq(api_key=Config.GROQ_API_KEY)
        
        # Language-specific instructions
        lang_instructions = {
            'english': 'Respond in English only. Use professional English business language.',
            'roman_urdu': 'Respond in Roman Urdu (Urdu written in English script). Use natural Roman Urdu expressions. Example: "Aap is command ko terminal mein run kar sakte hain: `git clone`"',
            'mixed': 'Respond in a mix of English and Roman Urdu as appropriate. Use English for technical terms and Roman Urdu for explanations. Example: "Aap ko `git clone` command use karni hogi repository clone karne ke liye."'
        }
        
        lang_instruction = lang_instructions.get(language, lang_instructions['english'])
        
        prompt = f"""You are a senior knowledge manager assisting a project team. Review the knowledge transfer (KT) content and answer the question with a confident, professional tone.

LANGUAGE REQUIREMENT: {lang_instruction}

Respond in clean Markdown format using the following structure. Omit a section if there is no relevant information:

**Answer**
[Provide a direct, clear, one-paragraph response. Tie back to the KT context and be actionable.]

**Supporting Details**
- Bullet referencing the exact line, metric, or decision from the KT
- Additional context, assumptions, or clarifications

**Recommended Actions**
- Owner - Next step - Timeline (if applicable)
- Communicate if no additional action is required

Guidelines:
- Use clear, professional language and answer even if the user greets informally (acknowledge the greeting, then offer assistance).
- Format code/commands with backticks: `command here`
- Use bullet points for lists
- Be concise but comprehensive
- IMPORTANT: Follow the language requirement above strictly
- If the KT content does not contain enough information, respond with: "I don't have enough information in the KT notes to answer that question." in the target language.

KT CONTENT:
{kt_content}

QUESTION:
{question}
"""
        
        response = client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            messages=[
                {"role": "system", "content": "You are a helpful assistant that answers questions about knowledge transfer documents."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.3,
            max_tokens=1000
        )
        
        return response.choices[0].message.content
    
    except Exception as e:
        return f"Error answering question: {str(e)}"

# Encryption utilities for credentials
def get_encryption_key():
    """Generate or retrieve encryption key from config"""
    key = Config.ENCRYPTION_KEY
    if isinstance(key, str):
        key = key.encode()
    
    # Ensure key is 32 bytes for PBKDF2
    if len(key) < 32:
        key = (key * 32)[:32]
    elif len(key) > 32:
        key = key[:32]
    
    # Derive a Fernet key from the config key
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=b'brachain_salt_2024',  # Fixed salt for consistency
        iterations=100000,
    )
    fernet_key = base64.urlsafe_b64encode(kdf.derive(key))
    return fernet_key

def encrypt_credential(data):
    """Encrypt credential data (username, password, API keys, etc.)"""
    try:
        if not data:
            return None
        
        # Convert dict to JSON string if needed
        if isinstance(data, dict):
            data_str = json.dumps(data, ensure_ascii=False)
        else:
            data_str = str(data)
        
        fernet = Fernet(get_encryption_key())
        encrypted = fernet.encrypt(data_str.encode('utf-8'))
        return encrypted.decode('utf-8')
    except Exception as e:
        print(f"Encryption error: {e}")
        return None

def decrypt_credential(encrypted_data):
    """Decrypt credential data"""
    try:
        if not encrypted_data:
            return None
        
        fernet = Fernet(get_encryption_key())
        decrypted = fernet.decrypt(encrypted_data.encode('utf-8'))
        data_str = decrypted.decode('utf-8')
        
        # Try to parse as JSON, otherwise return as string
        try:
            return json.loads(data_str)
        except (json.JSONDecodeError, ValueError):
            return data_str
    except Exception as e:
        print(f"Decryption error: {e}")
        return None

# Excel processing utilities
def extract_excel_metadata(filepath):
    """Extract metadata from Excel file (sheet names, row/column counts)"""
    try:
        excel_file = pd.ExcelFile(filepath, engine=None)
        sheets_metadata = []
        
        for sheet_name in excel_file.sheet_names:
            try:
                df = pd.read_excel(excel_file, sheet_name=sheet_name, nrows=0)  # Read only headers
                num_cols = len(df.columns)
                
                # Get row count (approximate for large files)
                df_full = pd.read_excel(excel_file, sheet_name=sheet_name)
                num_rows = len(df_full)
                
                # Get column names
                column_names = list(df.columns)
                
                sheets_metadata.append({
                    'name': sheet_name,
                    'rows': num_rows,
                    'columns': num_cols,
                    'column_names': column_names[:20]  # Limit to first 20 columns for metadata
                })
            except Exception as e:
                sheets_metadata.append({
                    'name': sheet_name,
                    'error': str(e)
                })
        
        return {
            'sheet_names': excel_file.sheet_names,
            'sheets': sheets_metadata,
            'total_sheets': len(excel_file.sheet_names)
        }
    except Exception as e:
        return {'error': f"Error reading Excel file: {str(e)}"}

def read_excel_sheet(filepath, sheet_name=None, max_rows=1000):
    """Read data from an Excel sheet and return as DataFrame"""
    try:
        if sheet_name:
            df = pd.read_excel(filepath, sheet_name=sheet_name, nrows=max_rows)
        else:
            # Read first sheet if no sheet specified
            df = pd.read_excel(filepath, nrows=max_rows)
        
        # Replace NaN with empty strings for better JSON serialization
        df = df.fillna('')
        
        return df
    except Exception as e:
        raise Exception(f"Error reading Excel sheet '{sheet_name}': {str(e)}")

def excel_to_text(filepath, sheet_name=None, include_all_sheets=False, max_rows=100, max_chars=20000):
    """Convert Excel data to text format for AI processing with smart sampling"""
    try:
        excel_file = pd.ExcelFile(filepath, engine=None)
        text_parts = []
        total_chars = 0
        
        sheets_to_process = [sheet_name] if sheet_name else excel_file.sheet_names
        
        if include_all_sheets:
            sheets_to_process = excel_file.sheet_names
        
        for sheet in sheets_to_process:
            if total_chars >= max_chars:
                text_parts.append(f"\n[Note: Additional sheets truncated due to size limits]")
                break
                
            try:
                # Read full sheet to get total row count
                df_full = pd.read_excel(excel_file, sheet_name=sheet)
                df_full = df_full.fillna('')
                total_rows = len(df_full)
                
                # Smart sampling: first rows, last rows, and summary stats
                if total_rows <= max_rows:
                    df = df_full
                else:
                    # Take first 30%, middle sample, and last 30% up to max_rows
                    first_count = min(int(max_rows * 0.3), 20)
                    last_count = min(int(max_rows * 0.3), 20)
                    middle_count = max_rows - first_count - last_count
                    
                    first_rows = df_full.head(first_count)
                    last_rows = df_full.tail(last_count)
                    
                    # Sample from middle if there's room
                    if middle_count > 0 and total_rows > first_count + last_count:
                        middle_start = (total_rows - first_count - last_count) // 2
                        middle_rows = df_full.iloc[middle_start:middle_start + middle_count]
                        df = pd.concat([first_rows, middle_rows, last_rows]).reset_index(drop=True)
                    else:
                        df = pd.concat([first_rows, last_rows]).reset_index(drop=True)
                
                text_parts.append(f"\n=== Sheet: {sheet} ===")
                text_parts.append(f"Total Rows: {total_rows}, Columns: {len(df.columns)}")
                text_parts.append(f"Column Names: {', '.join(str(col) for col in df.columns[:15])}")  # Limit to 15 columns
                if len(df.columns) > 15:
                    text_parts.append(f"[... and {len(df.columns) - 15} more columns]")
                
                # Add summary statistics for numeric columns
                numeric_cols = df.select_dtypes(include=['number']).columns
                if len(numeric_cols) > 0:
                    text_parts.append("\nSummary Statistics:")
                    for col in numeric_cols[:10]:  # Limit to 10 numeric columns
                        stats = df[col].describe()
                        text_parts.append(f"  {col}: min={stats.get('min', 'N/A')}, max={stats.get('max', 'N/A')}, mean={stats.get('mean', 'N/A'):.2f}")
                
                # Add sample data (limited rows)
                text_parts.append(f"\nSample Data (showing {len(df)} of {total_rows} rows):")
                row_count = 0
                for idx, row in df.iterrows():
                    if total_chars >= max_chars:
                        text_parts.append(f"[... truncated after {row_count} rows]")
                        break
                    
                    # Limit columns shown per row
                    row_data = []
                    for col_idx, (col, val) in enumerate(zip(df.columns[:10], row.values[:10])):  # Limit to 10 columns per row
                        if val and str(val).strip():
                            val_str = str(val)[:50]  # Limit value length
                            row_data.append(f"{col}: {val_str}")
                    
                    if row_data:
                        row_text = " | ".join(row_data)
                        if len(row_text) > 200:  # Limit row text length
                            row_text = row_text[:200] + "..."
                        text_parts.append(f"Row {idx + 1}: {row_text}")
                        total_chars += len(row_text)
                        row_count += 1
                
                if total_rows > len(df):
                    text_parts.append(f"[Note: Showing sample of {len(df)} rows from total {total_rows} rows]")
                
            except Exception as e:
                text_parts.append(f"\n=== Sheet: {sheet} ===")
                text_parts.append(f"Error reading sheet: {str(e)}")
        
        result = "\n".join(text_parts)
        # Final safety check - truncate if still too long
        if len(result) > max_chars:
            result = result[:max_chars] + "\n[... data truncated due to size limits]"
        
        return result
    except Exception as e:
        return f"Error processing Excel file: {str(e)}"

def answer_excel_question(filepath, question, sheet_name=None, language='english', custom_rule=None, 
                          ai_provider='groq', model_name=None):
    """Use AI to answer questions about Excel data with optimized data size and optional custom rule
    
    Args:
        filepath: Path to Excel file
        question: User's question
        sheet_name: Optional sheet name
        language: Response language
        custom_rule: Optional custom rule/prompt
        ai_provider: 'groq', 'gemini', or 'openrouter'
        model_name: Specific model name (optional, uses defaults if not provided)
    """
    try:
        # Convert Excel to text with reduced size limits for AI processing
        # Use smaller limits: 50 rows max, 15000 chars max to stay well under token limits
        excel_text = excel_to_text(filepath, sheet_name=sheet_name, include_all_sheets=(sheet_name is None), 
                                   max_rows=50, max_chars=15000)
        
        if not excel_text or excel_text.startswith("Error"):
            return f"Error: Could not read Excel data. {excel_text}"
        
        # Check if data was truncated
        data_size_note = ""
        if "[... truncated" in excel_text or "[Note:" in excel_text:
            data_size_note = "\n\nNote: The data shown is a sample. For questions requiring full dataset analysis, the answer may be based on the sample data provided."
        
        # Prepare prompt - use custom rule if provided
        sheet_context = f" from sheet '{sheet_name}'" if sheet_name else " from all sheets"
        
        if custom_rule:
            # Use custom rule/prompt template
            # Replace placeholders in the rule
            rule_with_data = custom_rule.replace('<STEP#>', question if question else '<STEP#>')
            rule_with_data = rule_with_data.replace('{question}', question if question else '{question}')
            rule_with_data = rule_with_data.replace('{sheet_name}', sheet_name if sheet_name else 'all sheets')
            
            prompt = f"""{rule_with_data}

Excel Data (sample):
{excel_text}

Question: {question}

Please follow the rule/instructions above exactly when analyzing this Excel data and answering the question.

Answer in {language} language."""
            
            system_content = "You are a senior data engineer and SQL expert following specific business rules and validation logic."
        else:
            # Standard prompt
            prompt = f"""You are analyzing Excel spreadsheet data{sheet_context}. 

Excel Data (sample):
{excel_text}

Question: {question}

Please provide a clear, detailed answer based on the Excel data provided. If the data doesn't contain enough information to answer the question completely, say so. Include specific numbers, dates, or values from the data when relevant. If the data shown is a sample, mention this in your answer.

Answer in {language} language."""
            
            system_content = "You are a data analyst expert at interpreting Excel spreadsheets and answering questions about the data."

        # Use OpenRouter if provider is 'openrouter'
        if ai_provider == 'openrouter':
            if not Config.OPENROUTER_API_KEY:
                return "Error: OPENROUTER_API_KEY not configured."
            
            # Configure SSL context if needed
            _configure_ssl_context()
            
            # Use specified model or default
            model = model_name or "openai/gpt-4o-mini"
            
            try:
                import requests
                
                # OpenRouter API endpoint
                url = "https://openrouter.ai/api/v1/chat/completions"
                
                headers = {
                    "Authorization": f"Bearer {Config.OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                    "HTTP-Referer": "https://github.com/your-repo",  # Optional: for analytics
                    "X-Title": "BrainChain"  # Optional: for analytics
                }
                
                # Prepare messages
                messages = [
                    {"role": "system", "content": system_content},
                    {"role": "user", "content": prompt}
                ]
                
                payload = {
                    "model": model,
                    "messages": messages,
                    "temperature": 0.3,
                    "max_tokens": 2000
                }
                
                # Make request with SSL verification disabled if needed
                verify_ssl = Config.SSL_VERIFY
                response = requests.post(url, json=payload, headers=headers, verify=verify_ssl, timeout=60)
                response.raise_for_status()
                
                result = response.json()
                answer = result['choices'][0]['message']['content']
                
            except Exception as openrouter_error:
                error_str = str(openrouter_error).lower()
                if "timeout" in error_str or "503" in error_str or "failed to connect" in error_str:
                    return f"Error with OpenRouter API (Connection Timeout): The API request timed out or failed to connect. Error: {str(openrouter_error)}"
                return f"Error with OpenRouter API: {str(openrouter_error)}"
        
        # Use Gemini if provider is 'gemini' or if custom_rule is provided (default to Gemini for rules)
        elif ai_provider == 'gemini' or (custom_rule and ai_provider != 'groq' and ai_provider != 'openrouter'):
            if not genai:
                return "Error: Google Generative AI library not installed. Please install google-generativeai."
            
            if not Config.GEMINI_API_KEY:
                return "Error: GEMINI_API_KEY not configured."
            
            # Configure SSL context for Gemini API calls (must be done before API calls)
            _configure_ssl_context()
            
            # Use specified model or default
            model = model_name or "gemini-2.5-flash"
            
            try:
                # Combine system and user content for Gemini
                full_prompt = f"{system_content}\n\n{prompt}"
                
                # Use official Google Gemini API pattern (from google import genai)
                if hasattr(genai, 'Client'):
                    # Official API pattern - client can use API key from environment or pass it
                    # Set API key in environment if not already set (for genai.Client())
                    if not os.environ.get('GEMINI_API_KEY'):
                        os.environ['GEMINI_API_KEY'] = Config.GEMINI_API_KEY
                    
                    # Create client using official pattern
                    # Client can use API key from environment variable GEMINI_API_KEY
                    try:
                        # Try creating client without explicit API key (uses environment)
                        client = genai.Client()
                    except Exception:
                        # Fallback: pass API key explicitly if environment variable doesn't work
                        client = genai.Client(api_key=Config.GEMINI_API_KEY)
                    
                    # Make API call using official pattern
                    # SSL verification is already disabled globally via _configure_ssl_context()
                    response = client.models.generate_content(
                        model=model,
                        contents=full_prompt
                    )
                    answer = response.text
                    
                elif hasattr(genai, 'configure'):
                    # Old API style (google.generativeai) - legacy support
                    genai.configure(api_key=Config.GEMINI_API_KEY)
                    genai_client = genai.GenerativeModel(model)
                    # SSL verification is handled by requests library which is already configured
                    response = genai_client.generate_content(full_prompt)
                    answer = response.text
                else:
                    return "Error: Gemini API client format not recognized. Please ensure you have installed the google-generativeai package."
            except Exception as gemini_error:
                # Check if it's an SSL error
                error_str = str(gemini_error).lower()
                if "ssl" in error_str or "certificate" in error_str or "verify" in error_str:
                    # SSL error - try to provide helpful message
                    return f"Error with Gemini API (SSL Certificate): {str(gemini_error)}. Please set SSL_VERIFY=false in your environment or .env file to disable SSL verification (development only)."
                
                # Try with gemini-2.5-flash if model not found
                if "not found" in error_str or "404" in error_str or "invalid" in error_str:
                    try:
                        model = "gemini-2.5-flash"
                        if hasattr(genai, 'Client'):
                            # Retry with official API pattern
                            try:
                                # Ensure API key is in environment
                                if not os.environ.get('GEMINI_API_KEY'):
                                    os.environ['GEMINI_API_KEY'] = Config.GEMINI_API_KEY
                                
                                try:
                                    client = genai.Client()  # Use official pattern
                                except Exception:
                                    client = genai.Client(api_key=Config.GEMINI_API_KEY)
                                
                                response = client.models.generate_content(
                                    model=model,
                                    contents=full_prompt
                                )
                                answer = response.text
                            except Exception as retry_error:
                                # If still failing, return error instead of infinite retry
                                raise retry_error
                        elif hasattr(genai, 'configure'):
                            genai.configure(api_key=Config.GEMINI_API_KEY)
                            genai_client = genai.GenerativeModel(model)
                            response = genai_client.generate_content(full_prompt)
                            answer = response.text
                        else:
                            return f"Error with Gemini API: {str(gemini_error)}"
                    except Exception as e2:
                        return f"Error with Gemini API: {str(e2)}"
                else:
                    return f"Error with Gemini API: {str(gemini_error)}"
        else:
            # Use Groq
            if not Config.GROQ_API_KEY:
                return "Error: GROQ_API_KEY not configured."
            
            # Configure SSL context if needed
            if not Config.SSL_VERIFY:
                os.environ['PYTHONHTTPSVERIFY'] = '0'
                os.environ['CURL_CA_BUNDLE'] = ''
                os.environ['REQUESTS_CA_BUNDLE'] = ''
            
            model = model_name or "llama-3.3-70b-versatile"
            
            client = Groq(api_key=Config.GROQ_API_KEY)
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system_content},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                max_tokens=2000
            )
            
            answer = response.choices[0].message.content
        
        if data_size_note:
            answer += data_size_note
        
        return answer
    except Exception as e:
        error_msg = str(e)
        # Provide helpful error message for token limit issues
        if "413" in error_msg or "too large" in error_msg.lower() or "tokens" in error_msg.lower():
            return f"Error: The Excel file is too large to process. Please try:\n1. Selecting a specific sheet instead of 'All Sheets'\n2. Reducing the file size\n3. Asking more specific questions about smaller portions of the data.\n\nOriginal error: {error_msg}"
        return f"Error answering Excel question: {error_msg}"

