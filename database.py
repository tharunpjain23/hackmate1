import sqlite3, hashlib, os
DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hackmate.db')
def conn(path=None):
    c = sqlite3.connect(path or DB); c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys = ON'); c.execute('PRAGMA synchronous = NORMAL'); return c
def hash_pw(p, salt=None):
    salt = salt or os.urandom(8).hex()
    return salt + '$' + hashlib.pbkdf2_hmac('sha256', p.encode(), salt.encode(), 50000).hex()
def check_pw(p, h): return hash_pw(p, h.split('$')[0]) == h
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, email TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL,
 anonymous_username TEXT UNIQUE NOT NULL, college TEXT, skills TEXT DEFAULT '[]', bio TEXT DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS hackathons(id INTEGER PRIMARY KEY, title TEXT NOT NULL, description TEXT, college_name TEXT, location TEXT, city TEXT,
 latitude REAL, longitude REAL, event_date TEXT NOT NULL, duration TEXT, registration_deadline TEXT NOT NULL, min_team_size INTEGER DEFAULT 1,
 max_team_size INTEGER DEFAULT 4, eligibility TEXT, poster_url TEXT, instructions TEXT, created_by INTEGER NOT NULL REFERENCES users(id), created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS registrations(id INTEGER PRIMARY KEY, hackathon_id INTEGER NOT NULL REFERENCES hackathons(id) ON DELETE CASCADE,
 user_id INTEGER NOT NULL REFERENCES users(id), team_status_option TEXT CHECK(team_status_option IN('A','B','C','D')), team_status_details TEXT DEFAULT '{}',
 registered_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(hackathon_id,user_id));
CREATE TABLE IF NOT EXISTS teams(id INTEGER PRIMARY KEY, hackathon_id INTEGER NOT NULL REFERENCES hackathons(id) ON DELETE CASCADE, name TEXT NOT NULL,
 creator_id INTEGER NOT NULL REFERENCES users(id), required_skills TEXT DEFAULT '[]', max_size INTEGER NOT NULL, is_complete INTEGER DEFAULT 0,
 created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(hackathon_id,name));
CREATE TABLE IF NOT EXISTS team_members(id INTEGER PRIMARY KEY, team_id INTEGER NOT NULL REFERENCES teams(id) ON DELETE CASCADE,
 user_id INTEGER NOT NULL REFERENCES users(id), role TEXT DEFAULT 'member' CHECK(role IN('leader','member')),
 status TEXT DEFAULT 'pending' CHECK(status IN('pending','accepted','rejected','join_request')), created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(team_id,user_id));
CREATE TABLE IF NOT EXISTS conversations(id INTEGER PRIMARY KEY, hackathon_id INTEGER NOT NULL REFERENCES hackathons(id) ON DELETE CASCADE,
 user1_id INTEGER NOT NULL REFERENCES users(id), user2_id INTEGER NOT NULL REFERENCES users(id), updated_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(hackathon_id,user1_id,user2_id));
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
 sender_id INTEGER NOT NULL REFERENCES users(id), text TEXT NOT NULL, is_read INTEGER DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS blocks(id INTEGER PRIMARY KEY, blocker_id INTEGER NOT NULL REFERENCES users(id), blocked_id INTEGER NOT NULL REFERENCES users(id),
 created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(blocker_id,blocked_id));
CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY, reporter_id INTEGER NOT NULL REFERENCES users(id), reported_id INTEGER NOT NULL REFERENCES users(id),
 hackathon_id INTEGER REFERENCES hackathons(id), reason TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
"""
def init(path=None):
    c = conn(path); c.execute('PRAGMA journal_mode = WAL'); c.executescript(SCHEMA); c.commit(); c.close()
