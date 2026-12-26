import hashlib, hmac, os, secrets, time
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path
from fastapi import FastAPI, HTTPException, Depends, Header
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from . import db, fraud

IST = timezone(timedelta(hours=5, minutes=30))
START_BALANCE = 100_000 * 100  # paise (demo money)

def hash_pw(pw, salt=None):
    salt = salt or os.urandom(16)
    return salt.hex() + ":" + hashlib.scrypt(pw.encode(), salt=salt, n=2**14, r=8, p=1).hex()

def check_pw(pw, stored):
    return hmac.compare_digest(hash_pw(pw, bytes.fromhex(stored.split(":")[0])), stored)

def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

def log(con, uid, action):
    con.execute("INSERT INTO audit(user_id,action) VALUES(?,?)", (uid, action))

@asynccontextmanager
async def lifespan(app):
    db.init()
    admin_pw = os.getenv("ADMIN_PASSWORD")
    if admin_pw:
        with db.connect() as con:
            con.execute("INSERT OR IGNORE INTO users(username,pw,balance,is_admin) VALUES('admin',?,0,1)",
                        (hash_pw(admin_pw),))
    yield

app = FastAPI(title="SecureBank", lifespan=lifespan)

class Credentials(BaseModel):
    username: str = Field(pattern=r"^[a-z0-9_]{3,20}$")
    password: str = Field(min_length=8, max_length=64)

class Transfer(BaseModel):
    to: str
    amount: float = Field(gt=0, le=1_000_000)

def current_user(authorization: str = Header("")):
    token = authorization.removeprefix("Bearer ")
    with db.connect() as con:
        user = con.execute("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id "
                           "WHERE s.token=? AND s.expires>?", (digest(token), time.time())).fetchone()
    if not user:
        raise HTTPException(401, "Please log in")
    return dict(user)

@app.get("/")
def home():
    return FileResponse(Path(__file__).parent / "index.html")

@app.post("/register", status_code=201)
def register(c: Credentials):
    with db.connect() as con:
        if c.username == "admin" or con.execute("SELECT 1 FROM users WHERE username=?", (c.username,)).fetchone():
            raise HTTPException(409, "Username is taken")
        uid = con.execute("INSERT INTO users(username,pw,balance) VALUES(?,?,?)",
                          (c.username, hash_pw(c.password), START_BALANCE)).lastrowid
        log(con, uid, "register")
    return {"message": "Account created"}

@app.post("/login")
def login(c: Credentials):
    with db.connect() as con:
        u = con.execute("SELECT * FROM users WHERE username=?", (c.username,)).fetchone()
        if not u or not u["pw"] or not check_pw(c.password, u["pw"]):
            raise HTTPException(401, "Wrong username or password")
        token = secrets.token_urlsafe(32)
        con.execute("INSERT INTO sessions VALUES(?,?,?)", (digest(token), u["id"], time.time() + 3600))
        log(con, u["id"], "login")
    return {"token": token}

@app.get("/me")
def me(user=Depends(current_user)):
    with db.connect() as con:
        rows = con.execute(
            "SELECT t.id, s.username sender, r.username receiver, t.amount/100.0 amount, t.flagged "
            "FROM txns t JOIN users s ON s.id=t.sender JOIN users r ON r.id=t.receiver "
            "WHERE t.sender=? OR t.receiver=? ORDER BY t.id DESC", (user["id"], user["id"])).fetchall()
    return {"username": user["username"], "account": f"XXXXXX{user['id']:04d}",
            "balance": user["balance"] / 100, "is_admin": bool(user["is_admin"]),
            "transactions": [dict(r) for r in rows]}

@app.post("/transfer")
def transfer(t: Transfer, user=Depends(current_user)):
    paise = round(t.amount * 100)
    if paise < 1:
        raise HTTPException(400, "Amount is too small")
    now = time.time()
    with db.connect() as con:
        con.execute("BEGIN IMMEDIATE")
        r = con.execute("SELECT id FROM users WHERE username=? AND pw IS NOT NULL AND is_admin=0", (t.to,)).fetchone()
        if not r or r["id"] == user["id"]:
            raise HTTPException(400, "Choose a different, existing recipient")
        paid = con.execute("UPDATE users SET balance=balance-? WHERE id=? AND balance>=?",
                           (paise, user["id"], paise))
        if paid.rowcount == 0:
            raise HTTPException(400, "Not enough balance")
        new_payee = not con.execute("SELECT 1 FROM txns WHERE sender=? AND receiver=?",
                                    (user["id"], r["id"])).fetchone()
        recent = con.execute("SELECT COUNT(*) FROM txns WHERE sender=? AND created>?",
                             (user["id"], now - 3600)).fetchone()[0]
        risk = fraud.score(t.amount, datetime.now(IST).hour, int(new_payee), recent)
        flagged = risk >= 0.5
        con.execute("UPDATE users SET balance=balance+? WHERE id=?", (paise, r["id"]))
        con.execute("INSERT INTO txns(sender,receiver,amount,created,score,flagged) VALUES(?,?,?,?,?,?)",
                    (user["id"], r["id"], paise, now, risk, flagged))
        log(con, user["id"], "transfer")
    return {"flagged": flagged, "risk": round(risk, 2)}

@app.get("/admin/dashboard")
def dashboard(user=Depends(current_user)):
    if not user["is_admin"]:
        raise HTTPException(403, "Admins only")
    with db.connect() as con:
        total = con.execute("SELECT COUNT(*) FROM txns").fetchone()[0]
        rows = con.execute("SELECT id, amount/100.0 amount, ROUND(score,2) risk FROM txns "
                           "WHERE flagged=1 ORDER BY id DESC").fetchall()
    return {"total": total, "flagged": [dict(r) for r in rows]}

@app.delete("/me")
def delete_me(user=Depends(current_user)):
    """Anonymise personal data but keep transaction records."""
    if user["is_admin"]:
        raise HTTPException(400, "Admin cannot be deleted")
    with db.connect() as con:
        con.execute("UPDATE users SET username=?, pw=NULL WHERE id=?", (f"deleted-{user['id']}", user["id"]))
        con.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
        log(con, user["id"], "delete_account")
    return {"message": "Personal data removed"}
