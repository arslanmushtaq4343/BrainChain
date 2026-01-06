"""
Script to fix user account - update username or create new user
"""
from app import app, db
from models import User
from werkzeug.security import generate_password_hash

def fix_user():
    """Update existing user or create new one"""
    with app.app_context():
        db.create_all()
        
        # Check existing user
        existing = User.query.filter_by(username='arslan.ali').first()
        if existing:
            print(f"Found existing user: 'arslan.ali'")
            print(f"Email: {existing.email}")
            print("\nOptions:")
            print("1. Update username from 'arslan.ali' to 'arslan'")
            print("2. Create a new user with username 'arslan'")
            print("3. Do nothing")
            
            choice = input("\nEnter choice (1/2/3): ").strip()
            
            if choice == '1':
                existing.username = 'arslan'
                db.session.commit()
                print("Username updated to 'arslan'. You can now login with username 'arslan'")
            elif choice == '2':
                password = input("Enter password for new 'arslan' user: ").strip()
                if password:
                    new_user = User(
                        username='arslan',
                        email=input("Enter email: ").strip() or 'arslan@example.com',
                        password_hash=generate_password_hash(password)
                    )
                    db.session.add(new_user)
                    db.session.commit()
                    print("New user 'arslan' created successfully!")
                else:
                    print("Password required")
        else:
            print("No existing user found. Creating new user 'arslan'...")
            password = input("Enter password: ").strip()
            email = input("Enter email: ").strip() or 'arslan@example.com'
            
            if password:
                new_user = User(
                    username='arslan',
                    email=email,
                    password_hash=generate_password_hash(password)
                )
                db.session.add(new_user)
                db.session.commit()
                print("User 'arslan' created successfully!")

if __name__ == '__main__':
    fix_user()

