"""Initial, single-owner catalog and queue."""

from alembic import op

revision = "0001"
down_revision = None


def upgrade() -> None:
    for s in SQL.split(";"):
        if s.strip():
            op.get_bind().exec_driver_sql(s)


SQL = """
CREATE TABLE users(id INTEGER PRIMARY KEY CHECK(id=1),username TEXT UNIQUE,password TEXT NOT NULL,created TEXT NOT NULL);
CREATE TABLE sessions(token TEXT PRIMARY KEY,user_id INTEGER NOT NULL REFERENCES users(id),expires INTEGER NOT NULL);
CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE families(id INTEGER PRIMARY KEY,name TEXT NOT NULL,normalized TEXT NOT NULL,source TEXT NOT NULL,provider_key TEXT UNIQUE,
 active INTEGER REFERENCES releases(id),latest INTEGER REFERENCES releases(id),added TEXT NOT NULL,updated TEXT NOT NULL,
 missing INTEGER DEFAULT 0,ranking TEXT DEFAULT '{}',pinned INTEGER DEFAULT 0);
CREATE INDEX identity ON families(normalized,source);
CREATE TABLE releases(id INTEGER PRIMARY KEY,family_id INTEGER NOT NULL REFERENCES families(id),manifest TEXT NOT NULL,
 revision TEXT,version TEXT,category TEXT NOT NULL,designer TEXT,foundry TEXT,description TEXT,metadata TEXT NOT NULL,
 license TEXT,license_text TEXT,license_url TEXT,permissions TEXT NOT NULL,basis TEXT,created TEXT NOT NULL,
 UNIQUE(family_id,manifest));
CREATE TABLE files(id INTEGER PRIMARY KEY,hash TEXT NOT NULL UNIQUE,size INTEGER NOT NULL,format TEXT NOT NULL);
CREATE TABLE release_files(release_id INTEGER REFERENCES releases(id),file_id INTEGER REFERENCES files(id),name TEXT,role TEXT,PRIMARY KEY(release_id,file_id,name));
CREATE INDEX file_refs ON release_files(file_id);
CREATE TABLE faces(id INTEGER PRIMARY KEY, release_id INTEGER NOT NULL REFERENCES releases(id),file_id INTEGER NOT NULL REFERENCES files(id),
 idx INTEGER,style TEXT,weight INTEGER,width INTEGER,italic INTEGER,color INTEGER,axes TEXT,instances TEXT,features TEXT,scripts TEXT,
 coverage TEXT,fsType INTEGER,metadata TEXT,UNIQUE(release_id,file_id,idx));
CREATE INDEX faces_release ON faces(release_id,weight);
CREATE TABLE personal(family_id INTEGER PRIMARY KEY REFERENCES families(id),user_id INTEGER DEFAULT 1 REFERENCES users(id),
 display_name TEXT DEFAULT '',category TEXT DEFAULT '',favorite INTEGER DEFAULT 0,rating INTEGER CHECK (rating BETWEEN 1 AND 5),
 notes TEXT DEFAULT '',preferred_face INTEGER REFERENCES faces(id));
CREATE TABLE tags(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER DEFAULT 1 REFERENCES users(id),name TEXT,normalized TEXT UNIQUE,color TEXT,description TEXT DEFAULT '');
CREATE TABLE collections(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER DEFAULT 1 REFERENCES users(id),name TEXT,color TEXT,parent_id INTEGER REFERENCES collections(id) ON DELETE SET NULL);
CREATE UNIQUE INDEX collection_name ON collections(ifnull(parent_id,0),name COLLATE NOCASE);
CREATE TABLE font_tags(family_id INTEGER REFERENCES families(id),tag_id INTEGER REFERENCES tags(id) ON DELETE CASCADE,PRIMARY KEY(family_id,tag_id));
CREATE INDEX tag_members ON font_tags(tag_id,family_id);
CREATE TABLE collection_fonts(family_id INTEGER REFERENCES families(id),collection_id INTEGER REFERENCES collections(id) ON DELETE CASCADE,PRIMARY KEY(family_id,collection_id));
CREATE INDEX collection_members ON collection_fonts(collection_id,family_id);
CREATE TABLE smart(id INTEGER PRIMARY KEY,user_id INTEGER DEFAULT 1 REFERENCES users(id),name TEXT UNIQUE COLLATE NOCASE,rules TEXT);
CREATE TABLE presets(id INTEGER PRIMARY KEY,user_id INTEGER DEFAULT 1 REFERENCES users(id),name TEXT,data TEXT);
CREATE VIRTUAL TABLE search USING fts5(text,tokenize='unicode61 remove_diacritics 2');
CREATE TABLE jobs(id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT,state TEXT,phase TEXT,done INTEGER DEFAULT 0,total INTEGER DEFAULT 0,
 errors TEXT DEFAULT '[]',details TEXT DEFAULT '[]',params TEXT DEFAULT '{}',created TEXT,finished TEXT,heartbeat TEXT,cancel INTEGER DEFAULT 0);
CREATE INDEX job_queue ON jobs(state,id);
CREATE TABLE reviews(id INTEGER PRIMARY KEY,job_id INTEGER REFERENCES jobs(id),item TEXT,candidates TEXT);
CREATE TABLE inbox(path TEXT PRIMARY KEY,signature TEXT,observed INTEGER,imported TEXT);
"""
