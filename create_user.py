"""
Script to create a user in the database
Usage: python create_user.py
"""
from app import app, db
from models import User
from werkzeug.security import generate_password_hash

def create_user():
    """Create a user in the database"""
    with app.app_context():
        # Check if database tables exist
        try:
            db.create_all()
        except Exception as e:
            print(f"Error creating tables: {e}")
        
        # Get user input
        username = input("Enter username: ").strip()
        email = input("Enter email: ").strip()
        password = input("Enter password: ").strip()
        
        if not username or not email or not password:
            print("Error: All fields are required")
            return
        
        # Check if user already exists
        existing_user = User.query.filter_by(username=username).first()
        if existing_user:
            print(f"User '{username}' already exists!")
            update = input("Do you want to update the password? (y/n): ").strip().lower()
            if update == 'y':
                existing_user.password_hash = generate_password_hash(password)
                db.session.commit()
                print(f"Password updated for user '{username}'")
            return
        
        # Check if email already exists
        existing_email = User.query.filter_by(email=email).first()
        if existing_email:
            print(f"Email '{email}' is already registered!")
            return
        
        # Create new user
        user = User(
            username=username,
            email=email,
            password_hash=generate_password_hash(password)
        )
        
        try:
            db.session.add(user)
            db.session.commit()
            print(f"\nUser '{username}' created successfully!")
            print(f"Email: {email}")
            print("\nYou can now login with these credentials.")
        except Exception as e:
            db.session.rollback()
            print(f"Error creating user: {e}")

def list_users():
    """List all users in the database"""
    with app.app_context():
        users = User.query.all()
        if not users:
            print("No users found in the database.")
            return
        
        print("\nUsers in database:")
        print("-" * 50)
        for user in users:
            print(f"ID: {user.id}")
            print(f"Username: {user.username}")
            print(f"Email: {user.email}")
            print(f"Created: {user.created_at}")
            print("-" * 50)

if __name__ == '__main__':
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == 'list':
        list_users()
    else:
        print("Create a new user account")
        print("=" * 50)
        create_user()
        print("\nTo list all users, run: python create_user.py list")

