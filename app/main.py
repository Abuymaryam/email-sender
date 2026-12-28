import os, io, re, csv, random, secrets, hmac
from html import escape
from typing import Literal
from fastapi import FastAPI, Depends, HTTPException, UploadFile, Form
from fastapi.responses import HTMLResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel, Field, EmailStr
from email_validator import validate_email, EmailNotValidError
from openpyxl import load_workbook
from sqlalchemy import select, func, update
from .db import *
from .worker import message

app = FastAPI(title="Email Sender")
Base.metadata.create_all(engine)
basic = HTTPBasic()

def admin(c: HTTPBasicCredentials = Depends(basic)):
    ok = secrets.compare_digest(c.password.encode(), os.environ["ADMIN_PASSWORD"].encode())
    if c.username != "admin" or not ok:
        raise HTTPException(401, "Bad login", {"WWW-Authenticate": "Basic"})
A = [Depends(admin)]
def need(ok, msg):
    if not ok: raise HTTPException(400, msg)
def row(o): return {k: getattr(o, k) for k in o.__table__.columns.keys() if k != "secret"}

class SenderIn(BaseModel):
    email: EmailStr
    password: str
    verified_limit: int = Field(gt=0, description="Your plan's real daily limit")
    name: str = ""
    host: str = "smtp.hostinger.com"
    port: Literal[465, 587] = 465
    security: Literal["ssl", "starttls"] = "ssl"
    username: str = ""
    daily_target: int = Field(500, gt=0)
    interval_seconds: int = Field(90, ge=30)

@app.post("/senders", dependencies=A)
def add_sender(d: SenderIn):
    with Session.begin() as db:
        need(not db.scalar(select(Sender).where(Sender.email == d.email)), "Already added")
        v = d.model_dump(exclude={"password"}); v["username"] = d.username or d.email
        s = Sender(**v, secret=encrypt(d.password)); db.add(s); db.flush()
        return row(s)

@app.get("/senders", dependencies=A)
def senders():
    with Session() as db: return [row(s) for s in db.scalars(select(Sender))]

@app.post("/senders/{id}/test", dependencies=A)
def test_sender(id: int, send_to: EmailStr | None = None):
    with Session.begin() as db:
        s = db.get(Sender, id); need(s, "Not found")
        try:
            c = connect(s)
            s.status, s.last_error = "connected", ""
            if send_to:
                c.send_message(message(s, send_to, "SMTP test", "This is a test."))
            c.close()
        except Exception as x:
            s.status, s.last_error = "error", str(x)[:300]
        return row(s)

@app.post("/senders/{id}/enabled", dependencies=A)
def enable(id: int, value: bool):
    with Session.begin() as db: db.execute(update(Sender).where(Sender.id == id).values(enabled=value))

class TemplateIn(BaseModel):
    name: str
    subject: str = Field(pattern=r"^[^\r\n]+$")
    body: str
    active: bool = True

@app.post("/templates", dependencies=A)
def add_template(d: TemplateIn):
    with Session.begin() as db:
        need(db.scalar(select(func.count()).select_from(Template)) < 10, "Maximum 10 templates")
        t = Template(**d.model_dump()); db.add(t); db.flush(); return row(t)

@app.get("/templates", dependencies=A)
def templates():
    with Session() as db: return [row(t) for t in db.scalars(select(Template))]

@app.put("/templates/{id}", dependencies=A)
def edit_template(id: int, d: TemplateIn):
    with Session.begin() as db:
        need(db.get(Template, id), "Not found")
        db.execute(update(Template).where(Template.id == id).values(**d.model_dump()))

@app.delete("/templates/{id}", dependencies=A)
def del_template(id: int):
    with Session.begin() as db:
        t = db.get(Template, id); need(t, "Not found"); db.delete(t)

def parse(text, file, sheet, column):
    raw = [x for x in re.split(r"[,;\n]", text) if x.strip()]
    if file and file.filename:
        data = file.file.read(5_000_001); need(len(data) <= 5_000_000, "File too large")
        if file.filename.lower().endswith(".xlsx"):
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            need(not sheet or sheet in wb.sheetnames, f"Sheets: {wb.sheetnames}")
            rows = list((wb[sheet] if sheet else wb.worksheets[0]).iter_rows(values_only=True))
        else:
            rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig", "replace"))))
        need(rows, "Empty file")
        head = [str(h or "").strip().lower() for h in rows[0]]
        need(column.lower() in head, f"Choose a column from: {head}")
        i = head.index(column.lower())
        raw += [str(r[i]) for r in rows[1:] if len(r) > i and r[i]]
    valid, invalid, dupes = {}, [], []
    for x in raw:
        try:
            a = validate_email(x.strip(), check_deliverability=False).normalized.lower()
            if a in valid: dupes.append(a)
            valid[a] = 1
        except EmailNotValidError:
            invalid.append(x.strip())
    return list(valid), invalid, dupes

@app.post("/recipients/preview", dependencies=A)
def preview(file: UploadFile | None = None, emails: str = Form(""), sheet: str = Form(""), column: str = Form("email")):
    valid, invalid, dupes = parse(emails, file, sheet, column)
    with Session() as db:
        blocked = [a for a in valid if db.get(Suppressed, a)]
    return {"valid_count": len(valid) - len(blocked), "valid": [a for a in valid if a not in blocked],
            "invalid": invalid, "duplicates": dupes, "suppressed": blocked}

@app.post("/campaigns", dependencies=A)
def create_campaign(name: str = Form(), sender_ids: str = Form(description="e.g. 1,2"), recipients_opted_in: bool = Form(),
        file: UploadFile | None = None, emails: str = Form(""), sheet: str = Form(""), column: str = Form("email")):
    need(recipients_opted_in, "Only send to people who opted in")
    valid = parse(emails, file, sheet, column)[0]
    with Session.begin() as db:
        ts = list(db.scalars(select(Template).where(Template.active))); need(ts, "No active template")
        ids = [int(x) for x in sender_ids.split(",") if x.strip().isdigit()]
        need(ids and all(db.get(Sender, i) for i in ids), "Unknown sender id")
        valid = [a for a in valid if not db.get(Suppressed, a)]; need(valid, "No sendable recipients")
        c = Campaign(name=name, sender_ids=ids); db.add(c); db.flush()
        for a in valid:
            t = random.choice(ts)
            db.add(Email(campaign_id=c.id, address=a, template_id=t.id, subject=t.subject, body=t.body))
        return {**row(c), "total": len(valid)}

@app.post("/campaigns/{id}/{action}", dependencies=A)
def control(id: int, action: Literal["start", "pause", "resume", "cancel"]):
    moves = {"start": (["draft"], "running"), "pause": (["running"], "paused"),
             "resume": (["paused"], "running"), "cancel": (["draft","running","paused"], "cancelled")}
    with Session.begin() as db:
        c = db.get(Campaign, id); need(c, "Not found")
        before, after = moves[action]; need(c.status in before, f"Campaign is {c.status}")
        if after == "running":
            need(os.getenv("POSTAL_ADDRESS") and os.environ["PUBLIC_URL"].startswith("https://"),
                 "Set POSTAL_ADDRESS and a public https PUBLIC_URL first")
        c.status = after
        if after == "cancelled":
            db.execute(update(Email).where(Email.campaign_id == id, Email.status == "pending").values(status="cancelled"))
        return row(c)

@app.get("/stats", dependencies=A)
def stats():
    with Session() as db:
        g = db.execute(select(Email.campaign_id, Email.status, func.count()).group_by(Email.campaign_id, Email.status)).all()
        a = db.execute(select(Email.sender_id, func.count()).where(Email.status == "sent",
            Email.sent_at >= func.now() - text_interval()).group_by(Email.sender_id)).all()
        return {"campaigns": [{**row(c), "counts": {s: n for i, s, n in g if i == c.id}} for c in db.scalars(select(Campaign))],
                "sent_last_24h_by_sender": {str(i): n for i, n in a}}

def text_interval():
    from datetime import timedelta
    return timedelta(hours=24)

@app.get("/emails", dependencies=A)
def emails(status: str | None = None, page: int = 1):
    q = select(Email).order_by(Email.id).offset((max(page,1) - 1) * 100).limit(100)
    if status: q = q.where(Email.status == status)
    with Session() as db: return [row(e) for e in db.scalars(q)]

@app.post("/suppressions", dependencies=A)
def suppress(address: EmailStr):
    with Session.begin() as db: db.merge(Suppressed(address=address.lower()))

def check(a, t): need(hmac.compare_digest(t.encode(), token(a).encode()), "Invalid link")

@app.get("/unsubscribe", response_class=HTMLResponse)
def unsub_page(a: str, t: str):
    check(a, t)
    return f'<form method="post"><p>Unsubscribe {escape(a)}?</p><button>Unsubscribe</button></form>'

@app.post("/unsubscribe", response_class=HTMLResponse)
def unsub(a: str, t: str):
    check(a, t)
    with Session.begin() as db: db.merge(Suppressed(address=a.lower()))
    return "You have been unsubscribed."

@app.get("/health")
def health(): return {"ok": True}
