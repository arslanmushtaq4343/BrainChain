#!/usr/bin/env python3
"""
Migration script to convert image_path column to image_paths (JSON array)
Run this script to update the database schema and migrate existing data.
"""

import sqlite3
import os
import json
from app import app, db
from models import Resource

def migrate_image_path_to_paths():
    """Convert single image_path to image_paths JSON array"""
    with app.app_context():
        try:
            # Get database path
            db_uri = app.config['SQLALCHEMY_DATABASE_URI']
            if db_uri.startswith('sqlite:///'):
                db_path = db_uri.replace('sqlite:///', '')
                # Handle absolute paths
                if db_path.startswith('/'):
                    db_path = db_path[1:]
                # Handle relative paths
                if not os.path.isabs(db_path):
                    instance_path = os.path.join(os.getcwd(), 'instance', db_path)
                    if os.path.exists(instance_path):
                        db_path = instance_path
                    else:
                        db_path = os.path.join(os.getcwd(), db_path)
                
                print(f"Connecting to database: {db_path}")
                
                # First, check if image_paths column exists
                conn = sqlite3.connect(db_path)
                cursor = conn.cursor()
                
                cursor.execute("PRAGMA table_info(resource)")
                columns = [column[1] for column in cursor.fetchall()]
                
                if 'image_paths' not in columns:
                    print("Adding 'image_paths' column to resource table...")
                    cursor.execute("ALTER TABLE resource ADD COLUMN image_paths TEXT")
                    conn.commit()
                    print("Column 'image_paths' added successfully.")
                
                # Check if image_path column exists (old column)
                if 'image_path' in columns:
                    print("Migrating data from image_path to image_paths...")
                    
                    # Get all resources with image_path
                    cursor.execute("SELECT id, image_path FROM resource WHERE image_path IS NOT NULL AND image_path != ''")
                    resources_with_images = cursor.fetchall()
                    
                    for resource_id, image_path in resources_with_images:
                        # Convert single path to JSON array
                        image_paths_json = json.dumps([image_path], ensure_ascii=False)
                        cursor.execute("UPDATE resource SET image_paths = ? WHERE id = ?", (image_paths_json, resource_id))
                        print(f"Migrated resource {resource_id}: {image_path} -> {image_paths_json}")
                    
                    conn.commit()
                    print(f"Migrated {len(resources_with_images)} resources successfully.")
                else:
                    print("No image_path column found. Nothing to migrate.")
                
                conn.close()
                print("Migration completed successfully!")
                
        except Exception as e:
            print(f"Error during migration: {e}")
            import traceback
            traceback.print_exc()

if __name__ == '__main__':
    migrate_image_path_to_paths()

