import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv('TOPFORCE_DB', str(ROOT / 'backend/data/topforce.db')))
FIXTURE = ROOT / 'backend/fixtures/topforce.json'

def now():
    return datetime.now(timezone.utc).isoformat().replace('+00:00', 'Z')

def password_hash(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return salt + ':' + digest

def password_matches(password, encoded):
    return hmac.compare_digest(password_hash(password, encoded.split(':')[0]), encoded)

@contextmanager
def transaction():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys=ON')
    try:
        db.execute('BEGIN IMMEDIATE')
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

def put(db, table, key, data, site=None, usecase=None):
    if table not in {'sites', 'cameras', 'alerts', 'requests', 'events', 'settings', 'locations'}:
        raise ValueError('Invalid entity')
    db.execute(f'INSERT INTO {table}(id,site,usecase,data) VALUES(?,?,?,?) ON CONFLICT(id) DO UPDATE SET site=excluded.site,usecase=excluded.usecase,data=excluded.data', (key, site, usecase, json.dumps(data)))

def get(db, table, key):
    if table not in {'sites', 'cameras', 'alerts', 'requests', 'events', 'settings', 'locations'}:
        raise ValueError('Invalid entity')
    row = db.execute(f'SELECT data FROM {table} WHERE id=?', (key,)).fetchone()
    return json.loads(row['data']) if row else None

def all_rows(db, table):
    if table not in {'sites', 'cameras', 'alerts', 'requests', 'events', 'settings', 'locations'}:
        raise ValueError('Invalid entity')
    return [json.loads(r['data']) for r in db.execute(f'SELECT data FROM {table}')]

def initialize():
    with transaction() as db:
        db.execute('CREATE TABLE IF NOT EXISTS schema_version(version INTEGER PRIMARY KEY)')
        db.execute('CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,username TEXT UNIQUE COLLATE NOCASE NOT NULL,password TEXT NOT NULL,data TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY,user_id TEXT REFERENCES users(id),expires_at TEXT NOT NULL,last_seen TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS audit(id TEXT PRIMARY KEY,time TEXT NOT NULL,site TEXT,actor_id TEXT,action TEXT NOT NULL,data TEXT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS login_attempts(username TEXT PRIMARY KEY,failures INTEGER NOT NULL,blocked_until TEXT)')
        for table in ['sites', 'cameras', 'alerts', 'requests', 'events', 'settings', 'locations']:
            db.execute(f'CREATE TABLE IF NOT EXISTS {table}(id TEXT PRIMARY KEY,site TEXT,usecase TEXT,data TEXT NOT NULL)')
            db.execute(f'CREATE INDEX IF NOT EXISTS idx_{table}_scope ON {table}(site,usecase)')
        db.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_pending_alert ON requests(json_extract(data,\'$.alertId\')) WHERE json_extract(data,\'$.status\')=\'Pending\'')
        if db.execute('SELECT 1 FROM schema_version').fetchone():
            return
        fixture = json.loads(FIXTURE.read_text(encoding='utf-8'))
        for user in fixture['users']:
            user = {**user, 'lastLogin': None, 'createdAt': now()}
            db.execute('INSERT INTO users VALUES(?,?,?,?)', (user['id'],user['username'], password_hash(fixture['passwords'][user['username']]),json.dumps(user)))
        original_max = max(datetime.fromisoformat(a['timestamp'].replace('Z','+00:00')) for a in fixture['alerts'])
        shift = datetime.now(timezone.utc) - original_max - timedelta(minutes=2)
        for alert in fixture['alerts']:
            alert['timestamp'] = (datetime.fromisoformat(alert['timestamp'].replace('Z','+00:00')) + shift).isoformat().replace('+00:00','Z')
            alert['snapshot_path'] = 'demo-evidence.png'
            put(db,'alerts',alert['id'],alert,alert['site'],alert['usecase'])
        for site, cameras in fixture['configuration']['cameras'].items():
            put(db,'sites',site,{'id':site,'name':'Mindspace Airoli East' if site=='MSA' else 'Mindspace Gigaplex','timezone':'Asia/Kolkata','enabled':True},site)
            for camera in cameras:
                put(db,'cameras',camera['id'],camera,site)
        for request in fixture['workflow']['requests']:
            request['createdAt'] = now()
            put(db,'requests',request['id'],request,request['site'],request['usecase'])
        rules=[{'severity':s,'l1':'Shift operator','l1mins':[0,5,15][i],'l2':'Security supervisor','l2mins':[5,15,30][i],'l3':'Campus manager','l3mins':[15,30,60][i],'report':'Daily summary'} for i,s in enumerate(['High','Medium','Low'])]
        for site in ['MSA','MSG']:
            put(db,'settings','escalation:'+site,{'site':site,'rules':rules},site)
        db.execute('INSERT INTO schema_version VALUES(1)')
