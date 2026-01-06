"""
Migration script to add language column to existing KT records
Run this once after updating the code to add multilingual support
"""
from app import app, db
from models import KT
import sqlite3
import os

def migrate_language_column():
    """Add language column to existing KTs"""
    with app.app_context():
        try:
            # Get database path
            db_uri = app.config['SQLALCHEMY_DATABASE_URI']
            if db_uri.startswith('sqlite:///'):
                db_path = db_uri.replace('sqlite:///', '')
                # Handle absolute paths (sqlite:////path/to/db)
                if db_path.startswith('/'):
                    db_path = db_path[1:]
                # Handle relative paths
                if not os.path.isabs(db_path):
                    # Check if it's in instance folder (Flask default)
                    instance_path = os.path.join(os.getcwd(), 'instance', db_path)
                    if os.path.exists(instance_path):
                        db_path = instance_path
                    else:
                        db_path = os.path.join(os.getcwd(), db_path)
                
                # Connect directly to SQLite to add column
                conn = sqlite3.connect(db_path)
                cursor = conn.cursor()
                
                # Check if column exists
                cursor.execute("PRAGMA table_info(kt)")
                columns = [column[1] for column in cursor.fetchall()]
                
                if 'language' not in columns:
                    print("Adding 'language' column to kt table...")
                    cursor.execute("ALTER TABLE kt ADD COLUMN language VARCHAR(20) DEFAULT 'english'")
                    conn.commit()
                    print("Column added successfully!")
                else:
                    print("Column 'language' already exists.")
                
                conn.close()
            
            # Now update existing records that might have NULL language
            kts_without_language = KT.query.filter(
                (KT.language.is_(None)) | (KT.language == '')
            ).all()
            
            if kts_without_language:
                print(f"Found {len(kts_without_language)} KTs without language setting...")
                for kt in kts_without_language:
                    kt.language = 'english'  # Default to English for existing records
                
                db.session.commit()
                print(f"Updated {len(kts_without_language)} KTs with default language (English)")
            else:
                print("All KTs already have language setting.")
            
            print("Migration completed successfully!")
            
        except Exception as e:
            print(f"Error during migration: {e}")
            import traceback
            traceback.print_exc()
            db.session.rollback()

if __name__ == '__main__':
    migrate_language_column()

