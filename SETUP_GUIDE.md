# ClassMind — Complete Setup Guide (Database Integration)
## From Zero to Running in Under 15 Minutes

This guide works on a clean machine. Every command is explained.

---

## What You Are Setting Up

```
Your Computer
├── PostgreSQL (the database server — stores everything permanently)
└── ClassMind Backend (FastAPI Python app — your classroom system)
        ├── main.py          (API + WebSocket server)
        ├── database.py      (connects to PostgreSQL)
        ├── models.py        (defines all database tables)
        ├── db_ops.py        (reads/writes to database)
        ├── store.py         (in-memory cache + DB sync)
        └── migrations/      (database table creation scripts)
```

---

## PART 1 — Install PostgreSQL

### On Ubuntu / Debian (Linux)

```bash
# Step 1: Update your package list
sudo apt update

# Step 2: Install PostgreSQL
sudo apt install -y postgresql postgresql-contrib

# Step 3: Start PostgreSQL and enable it to start on boot
sudo systemctl start postgresql
sudo systemctl enable postgresql

# Step 4: Verify PostgreSQL is running
sudo systemctl status postgresql
# You should see "active (running)" in green
```

### On macOS

```bash
# Install Homebrew first if you don't have it
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"

# Install PostgreSQL
brew install postgresql@16

# Start PostgreSQL
brew services start postgresql@16

# Add psql to your PATH (run this and restart your terminal)
echo 'export PATH="/opt/homebrew/opt/postgresql@16/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc
```

### On Windows

1. Download the installer from: https://www.postgresql.org/download/windows/
2. Run the installer, choose version 16
3. During installation:
   - Remember the **password** you set for the `postgres` user
   - Keep the default port: **5432**
4. After installation, open **SQL Shell (psql)** from the Start Menu

---

## PART 2 — Create the ClassMind Database and User

Open a terminal and run these commands one by one.

**On Linux:**
```bash
# Switch to the postgres system user
sudo -u postgres psql
```

**On macOS:**
```bash
psql postgres
```

**On Windows:** Open SQL Shell (psql) from Start Menu, press Enter for all prompts except password.

You are now inside the PostgreSQL prompt (`postgres=#`). Run these SQL commands:

```sql
-- Create a dedicated user for ClassMind
CREATE USER classmind WITH PASSWORD 'classmind';

-- Create the database
CREATE DATABASE classmind OWNER classmind;

-- Give the user full permissions on the database
GRANT ALL PRIVILEGES ON DATABASE classmind TO classmind;

-- Exit the PostgreSQL prompt
\q
```

**Verify it worked:**
```bash
# Try logging in as the new user
psql -U classmind -d classmind -h localhost

# You should see: classmind=#
# Type \q and press Enter to exit
\q
```

---

## PART 3 — Set Up the Python Project

### Step 1: Make sure Python 3.11+ is installed

```bash
python3 --version
# Should show: Python 3.11.x or 3.12.x
```

If not installed:
- Ubuntu: `sudo apt install python3.11 python3.11-venv python3-pip`
- macOS: `brew install python@3.12`
- Windows: Download from https://python.org

### Step 2: Navigate to your ClassMind project folder

```bash
# Replace /path/to/classmind with your actual folder
cd /path/to/classmind

# Verify your files are there
ls
# You should see: main.py, database.py, models.py, db_ops.py, store.py, etc.
```

### Step 3: Create a virtual environment

A virtual environment keeps ClassMind's Python packages separate from your system.

```bash
# Create the virtual environment
python3 -m venv venv

# Activate it (you must do this every time you open a new terminal)
# On Linux/macOS:
source venv/bin/activate

# On Windows:
venv\Scripts\activate

# Your terminal prompt should now show (venv) at the start
```

### Step 4: Install all dependencies

```bash
pip install -r requirements.txt
```

This installs:
- `fastapi` — the web framework
- `uvicorn` — the server that runs FastAPI
- `sqlalchemy` — talks to PostgreSQL from Python
- `asyncpg` — fast async PostgreSQL driver
- `alembic` — runs database migrations

---

## PART 4 — Configure Environment Variables

Environment variables tell ClassMind where your database is.

### Step 1: Create your .env file

```bash
# Copy the template
cp .env.example .env
```

### Step 2: Edit .env with your settings

```bash
# Open with any text editor
nano .env
# Or: code .env  (VS Code)
# Or: notepad .env  (Windows)
```

The file should look like this:

```
DATABASE_URL=postgresql+asyncpg://classmind:classmind@localhost:5432/classmind
HOST=0.0.0.0
PORT=8000
```

**Understanding the DATABASE_URL:**
```
postgresql+asyncpg://  classmind  :  classmind  @  localhost  :  5432  /  classmind
                       ─────────    ─────────      ─────────    ────    ─────────
                       username     password        hostname    port    database name
```

If you used a different password in Part 2, update `classmind` (the password part) here.

### Step 3: Load environment variables

```bash
# On Linux/macOS — add this to your terminal session
export $(cat .env | xargs)

# On Windows (PowerShell)
Get-Content .env | ForEach-Object {
    if ($_ -match '^([^=]+)=(.*)$') {
        [System.Environment]::SetEnvironmentVariable($matches[1], $matches[2])
    }
}
```

---

## PART 5 — Run Database Migrations

Migrations create all the database tables (sessions, students, tasks, responses, etc.).

### Option A: Automatic (recommended — tables created at startup)

ClassMind automatically creates all tables when it starts. You don't need to do anything extra. Just proceed to Part 6.

### Option B: Manual with Alembic (gives you version control over schema)

```bash
# Make sure your virtual environment is active
source venv/bin/activate   # Linux/macOS
# venv\Scripts\activate    # Windows

# Initialize Alembic (only needed the very first time)
# The migrations/ folder is already included — skip this if it exists
# alembic init migrations   ← only if migrations/ folder is missing

# Run the migration to create all tables
alembic upgrade head
```

You should see output like:
```
INFO  [alembic.runtime.migration] Context impl PostgreSQLImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade  -> 0001_initial, Initial ClassMind schema
```

**Verify tables were created:**
```bash
# Log into the database
psql -U classmind -d classmind -h localhost

# List all tables
\dt

# You should see:
#  sessions, students, tasks, task_deliveries, responses,
#  chat_messages, doubts, events
\q
```

---

## PART 6 — Start the ClassMind Backend

```bash
# Make sure your virtual environment is active
source venv/bin/activate

# Make sure DATABASE_URL is set
echo $DATABASE_URL
# Should print: postgresql+asyncpg://classmind:classmind@localhost:5432/classmind

# Start the server
python main.py
```

You should see startup output like:

```
INFO  [classmind.db] Database connection OK.
INFO  [classmind.db] Database tables verified / created.
INFO  [classmind] Database ready.
INFO  [classmind] ClassMind starting…
INFO:     Started server process [12345]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8000
```

---

## PART 7 — Verify Everything Works

### Test 1: Check the server is running

```bash
curl http://localhost:8000/
```
Expected: `{"message": "ClassMind backend is live"}`

### Test 2: Check the database connection

```bash
curl http://localhost:8000/api/db/health
```
Expected: `{"db_connected": true, "sessions_in_memory": 0}`

### Test 3: Create a test session and verify it saves to DB

```bash
# Create a session
curl -X POST http://localhost:8000/api/session/create \
     -H "Content-Type: application/json" \
     -d '{"teacher_name": "Test Teacher"}'
```
Expected: `{"session_code": "123456", "teacher_name": "Test Teacher"}`

Copy the `session_code` from the response, then:

```bash
# Verify the session is in the database
psql -U classmind -d classmind -h localhost \
     -c "SELECT session_code, teacher_name, status FROM sessions;"
```
You should see the session you just created in the table.

### Test 4: Open the ClassMind UI

Open `classmind_enhanced.html` in your browser. Create a session — then check:

```sql
-- In psql terminal
SELECT * FROM sessions;
SELECT * FROM students;
```

As students join and answer questions, rows will appear in real time.

---

## PART 8 — Run in Production (Optional)

For a production server, use Gunicorn with Uvicorn workers:

```bash
pip install gunicorn

gunicorn main:app \
  --workers 4 \
  --worker-class uvicorn.workers.UvicornWorker \
  --bind 0.0.0.0:8000 \
  --timeout 120
```

For a proper production deployment, also:
1. Use a strong, random database password
2. Set `DB_ECHO=false` in your .env
3. Place Nginx in front of Gunicorn
4. Use a process manager like `systemd` or `supervisor`

---

## Troubleshooting

### "Connection refused" when starting the app

PostgreSQL is not running. Fix:
```bash
# Linux
sudo systemctl start postgresql

# macOS
brew services start postgresql@16
```

### "password authentication failed for user classmind"

Wrong password in DATABASE_URL. Check your .env file. The password must match what you used in the `CREATE USER` SQL command.

### "database classmind does not exist"

You forgot to create the database. Run Part 2 again.

### "ModuleNotFoundError: No module named 'asyncpg'"

Your virtual environment is not active, or you didn't install dependencies. Run:
```bash
source venv/bin/activate
pip install -r requirements.txt
```

### "Cannot generate unique code" error on session create

The in-memory sessions dict is out of sync. This usually means the server was restarted but memory was lost. This is normal — the DB still has the old sessions. New sessions will generate fine.

### Tables already exist error during migration

The tables were already created at startup. This is fine. Alembic will skip them:
```bash
alembic stamp head   # Tell Alembic "we're already at latest version"
```

---

## What Gets Saved to the Database

| Action | Saved Immediately |
|---|---|
| Teacher creates a session | ✅ sessions table |
| Student joins (waiting room) | ✅ students table |
| Teacher approves student | ✅ students table (status update) |
| Teacher creates a question | ✅ tasks table |
| Teacher uploads bulk questions | ✅ tasks table (all) |
| Teacher sends a task to students | ✅ task_deliveries table |
| Student submits an answer | ✅ responses + students table |
| Student sends a chat message | ✅ chat_messages table |
| Student raises hand | ✅ events table |
| Student submits a doubt | ✅ doubts table |
| Teacher resolves a doubt | ✅ doubts table (updated) |
| Teacher ends the session | ✅ sessions table (ended_at) |
| Student kicked | ✅ students + events tables |

---

## Architecture Summary

```
HTTP Request / WebSocket Message
        │
        ▼
   main.py (FastAPI)
        │
        ├─── reads from ──► sessions{} dict (RAM — fast, always live)
        │
        └─── writes to ───► sessions{} dict (RAM)
                  │
                  └── fire-and-forget asyncio.create_task()
                              │
                              ▼
                         db_ops.py
                              │
                              ▼
                       database.py (SQLAlchemy async)
                              │
                              ▼
                        PostgreSQL (permanent storage)
```

**Key design principle:** The in-memory dict is always the source of truth during a live session. The database is written to asynchronously in the background — it never slows down your WebSocket responses. After a server restart, historical data can be loaded from the DB via `/api/history/session/{code}`.
