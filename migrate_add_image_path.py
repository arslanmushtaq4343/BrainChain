#!/usr/bin/env python3
"""
Migration script to add image_path column to resource table
Run this script to update the database schema.
"""

import sqlite3
import os

def migrate_image_path_column():
    """Add image_path column to resource table if it doesn't exist"""
    from app import app, db
    from models import Resource
    
    with app.app_context():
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
            
            if not os.path.exists(db_path):
                print(f"Database file not found at: {db_path}")
                print("Creating new database with all tables...")
                db.create_all()
                print("Database created successfully!")
                return
            
            print(f"Connecting to database: {db_path}")
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        # First, check what tables exist
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row[0] for row in cursor.fetchall()]
        print(f"Found tables: {tables}")
        
        # Try different possible table names
        table_name = None
        for name in ['resource', 'Resource', 'resources']:
            if name in tables:
                table_name = name
                break
        
        if not table_name:
            print("Could not find resource table. Available tables:", tables)
            return
        
        print(f"Using table name: {table_name}")
        
        # Check if column already exists
        cursor.execute(f"PRAGMA table_info({table_name})")
        columns = [column[1] for column in cursor.fetchall()]
        
        if 'image_path' in columns:
            print("Column 'image_path' already exists. No migration needed.")
        else:
            print(f"Adding 'image_path' column to {table_name} table...")
            cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN image_path VARCHAR(500)")
            conn.commit()
            print(f"Successfully added 'image_path' column to {table_name} table.")
    except sqlite3.Error as e:
        print(f"Error during migration: {e}")
        conn.rollback()
    finally:
        conn.close()

if __name__ == '__main__':
    migrate_image_path_column()

