"""One portable Unicode login identity for creation, lookup and migration."""
import unicodedata

MAX_USERNAME_KEY_LENGTH = 150


def canonical_username(value):
    return unicodedata.normalize('NFKC', value or '').strip().casefold()


def migrate_username_keys(connection):
    """Preflight collisions before DDL; never rename or remove existing accounts."""
    from sqlalchemy import inspect, text
    inspector = inspect(connection)
    if not inspector.has_table('users'):
        return
    columns = {c['name'] for c in inspector.get_columns('users')}
    if 'username' not in columns:
        return
    rows = connection.execute(text('SELECT id, username FROM users ORDER BY id')).all()
    groups = {}
    for identity, username in rows:
        key = canonical_username(username)
        if not key:
            raise RuntimeError(f'Empty canonical username; user ID={identity}')
        if len(key) > MAX_USERNAME_KEY_LENGTH:
            raise RuntimeError(f'Canonical username key too long; resolve user ID={identity} before migration')
        groups.setdefault(key, []).append(identity)
    collisions = [ids for ids in groups.values() if len(ids) > 1]
    if collisions:
        raise RuntimeError(f'Canonical username collision; resolve user IDs before migration: {collisions}')
    if 'username_key' not in columns:
        # Nullable on upgraded DBs for old-release rollback compatibility.
        # New schema and all application writes require a populated key.
        connection.execute(text('ALTER TABLE users ADD COLUMN username_key VARCHAR(150)'))
    for key, ids in groups.items():
        connection.execute(text('UPDATE users SET username_key=:key WHERE id=:id '
            'AND (username_key IS NULL OR username_key<>:key)'), {'key':key, 'id':ids[0]})
    connection.execute(text('CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username_key ON users(username_key)'))
