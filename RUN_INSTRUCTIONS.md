# How to Run BrainChain

## Quick Start

### Step 1: Install Dependencies
```bash
pip install -r requirements.txt
```

### Step 2: Create .env File
Create a file named `.env` in the root directory with:
```
GROQ_API_KEY=your_groq_api_key_here
SECRET_KEY=your_secret_key_here
DATABASE_URL=sqlite:///kt_database.db
```

### Step 3: Initialize Database
```bash
python setup.py
```

### Step 4: Run the Application
```bash
python app.py
```

### Step 5: Access the Application
Open your web browser and go to:

**http://localhost:8080**

---

## What You'll See

1. **Login Page** - First time users should click "Sign up" to create an account
2. **Dashboard** - After logging in, you'll see your dashboard with statistics
3. **Create KT** - Click "New KT" to create your first Knowledge Transfer

---

## Alternative: Docker

If you prefer Docker:

```bash
# Build and run
docker-compose up -d

# Initialize database (first time only)
docker-compose exec web python setup.py

# Access at
http://localhost:8080
```

---

## Troubleshooting

- **Port already in use?** Change the port in `app.py` or set `PORT` environment variable
- **Module not found?** Run `pip install -r requirements.txt`
- **Database errors?** Run `python setup.py` again

