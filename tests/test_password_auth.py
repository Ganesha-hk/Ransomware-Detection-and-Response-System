import re
import sqlite3
from fastapi.testclient import TestClient
from app.api.main import create_app


def submit(client, path, identity='localuser', password='River!Cedar72Moon'):
    page = client.get(path)
    csrf = re.search(r'name="csrf" value="([^"]+)"', page.text)[1]
    return client.post(path, data={'identity': identity, 'password': password, 'csrf': csrf}, headers={'Origin': 'http://127.0.0.1:8000'}, follow_redirects=False)


def test_local_accounts(config_path, monkeypatch):
    monkeypatch.setenv('RDRS_AUTH_MODE', 'password')
    app = create_app(config_path)
    with TestClient(app) as c:
        assert c.get('/status').status_code == 401
        assert submit(c, '/signup', password='short').status_code == 400
        assert submit(c, '/signup').headers['location'] == '/login?created=1'
        assert submit(c, '/signup', identity='LOCALUSER').status_code == 400
        assert submit(c, '/login', password='incorrect-password').status_code == 400
        assert submit(c, '/login').headers['location'] == '/'
        assert c.get('/status').status_code == 200
        user = c.get('/auth/me').json()['user']
        assert c.post('/auth/logout').status_code == 403
        cookie = c.cookies.get('rdrs_session')
        assert c.post('/auth/logout', headers={'Origin': 'http://127.0.0.1:8000', 'X-CSRF-Token': user['csrf']}).status_code == 200
        c.cookies.set('rdrs_session', cookie)
        assert c.get('/status').status_code == 401
    from pathlib import Path
    with sqlite3.connect(Path(app.state.runtime.config.database.path).parent / 'accounts.db') as db:
        salt, digest = db.execute('SELECT salt,digest FROM local_users').fetchone()
        assert len(salt) == 16 and digest != b'River!Cedar72Moon'
    with TestClient(create_app(config_path)) as c:
        assert submit(c, '/login').status_code == 303


def test_form_csrf_and_throttle(config_path, monkeypatch):
    monkeypatch.setenv('RDRS_AUTH_MODE', 'password')
    with TestClient(create_app(config_path)) as c:
        assert c.post('/signup', data={'identity': 'someone', 'password': 'long-password'}).status_code == 403
        assert submit(c, '/signup', identity='someone@gmail.com').status_code == 303
        for _ in range(19):
            assert submit(c, '/login', password='wrong-password').status_code == 400
        assert submit(c, '/login').status_code == 429


def test_strong_password_policy():
    from app.api.auth import password_policy_error
    for password in ['Short1!', 'alllowercase72!', 'ALLUPPERCASE72!', 'NoNumbersHere!', 'NoSymbolsHere72', 'Password12345!', 'Localuser!2736', 'Aa1!Aa1!Aa1!']:
        assert password_policy_error(password, 'localuser')
    assert password_policy_error('Cedar!River72Moon', 'localuser') is None
    assert password_policy_error('Name!Example72', 'name@example.com')
    assert password_policy_error('Aa7!' + 'x' * 125, 'localuser')


def test_signup_enforces_policy_and_old_accounts_still_login(config_path, monkeypatch):
    import hashlib
    from pathlib import Path
    monkeypatch.setenv('RDRS_AUTH_MODE', 'password')
    app = create_app(config_path)
    with TestClient(app) as c:
        assert submit(c, '/signup', password='password123456').status_code == 400
        assert submit(c, '/signup').status_code == 303
        database = Path(app.state.runtime.config.database.path).parent / 'accounts.db'
        with sqlite3.connect(database) as db:
            salt = b'0123456789abcdef'
            digest = hashlib.scrypt(b'old-password', salt=salt, n=16384, r=8, p=1)
            db.execute('INSERT INTO local_users VALUES (?,?,?)', ('legacyuser', salt, digest))
        assert submit(c, '/login', identity='legacyuser', password='old-password').headers['location'] == '/'
