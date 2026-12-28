import os, smtplib
from datetime import timedelta
from email.message import EmailMessage
from email.utils import formataddr, make_msgid, formatdate
from urllib.parse import urlencode
from zoneinfo import ZoneInfo
from celery import Celery
from sqlalchemy import select, func, update
from .db import *

celery = Celery(broker=os.environ["REDIS_URL"])
celery.conf.beat_schedule = {"tick": {"task": "tick", "schedule": 10.0, "options": {"expires": 9}}}

def message(s, to, subject, body):
    link = f"{os.environ['PUBLIC_URL']}/unsubscribe?" + urlencode({"a": to, "t": token(to)})
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = formataddr((s.name, s.email)), to, subject
    m["Date"], m["Message-ID"] = formatdate(), make_msgid(domain=s.email.split("@")[1])
    m["List-Unsubscribe"] = f"<{link}>"
    m["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    m.set_content(f"{body}\n\n--\n{os.getenv('POSTAL_ADDRESS','')}\nUnsubscribe: {link}\n")
    return m

def claim(sender_id):
    with Session.begin() as db:
        s = db.scalar(select(Sender).where(Sender.id == sender_id, Sender.enabled, Sender.status == "connected",
            Sender.next_send_at <= now()).with_for_update(skip_locked=True))
        if not s: return None
        used = lambda since: db.scalar(select(func.count()).select_from(Email).where(Email.sender_id == s.id,
            Email.claimed_at >= since, Email.status.in_(["sending","sent","uncertain","failed"])))
        midnight = now().astimezone(ZoneInfo(os.getenv("TIMEZONE","UTC"))).replace(hour=0,minute=0,second=0,microsecond=0)
        cap = min(s.daily_target, s.verified_limit)
        if used(midnight) >= cap or used(now() - timedelta(hours=24)) >= s.verified_limit: return None
        running = [c.id for c in db.scalars(select(Campaign).where(Campaign.status == "running")) if s.id in c.sender_ids]
        e = db.scalar(select(Email).where(Email.campaign_id.in_(running), Email.status == "pending",
            Email.next_try_at <= now()).order_by(Email.id).limit(1).with_for_update(skip_locked=True))
        if not e: return None
        if db.get(Suppressed, e.address):
            e.status = "skipped"; return None
        e.status, e.sender_id, e.claimed_at = "sending", s.id, now()
        e.attempts += 1
        s.next_send_at = now() + timedelta(seconds=s.interval_seconds)
        return s, e

def finish(model, id, **values):
    with Session.begin() as db: db.execute(update(model).where(model.id == id).values(**values))

def retry(e, err):
    status = "pending" if e.attempts < 4 else "failed"
    finish(Email, e.id, status=status, error=err, next_try_at=now() + timedelta(minutes=5 * 2 ** e.attempts))

def send(s, e):
    try:
        c = connect(s)
    except smtplib.SMTPAuthenticationError as x:
        finish(Sender, s.id, status="auth_failed", last_error=str(x)[:300])
        return finish(Email, e.id, status="pending", attempts=e.attempts - 1)
    except Exception as x:
        finish(Sender, s.id, next_send_at=now() + timedelta(minutes=10), last_error=str(x)[:300])
        return finish(Email, e.id, status="pending", attempts=e.attempts - 1)
    backoff = lambda: finish(Sender, s.id, next_send_at=now() + timedelta(hours=1))
    try:
        c.send_message(message(s, e.address, e.subject, e.body))
        finish(Email, e.id, status="sent", sent_at=now(), error="")
    except smtplib.SMTPRecipientsRefused as x:
        code, text = next(iter(x.recipients.values()))
        err = f"{code} {text!r}"[:300]
        if code >= 500: finish(Email, e.id, status="failed", error=err)
        else: retry(e, err)
        if b"limit" in text.lower(): backoff()
    except (smtplib.SMTPSenderRefused, smtplib.SMTPDataError) as x:
        backoff()
        if x.smtp_code >= 500: finish(Email, e.id, status="failed", error=str(x)[:300])
        else: retry(e, str(x)[:300])
    except Exception as x:
        finish(Email, e.id, status="uncertain", error=str(x)[:300])
    finally:
        c.close()

@celery.task(name="tick")
def tick():
    with Session.begin() as db:
        db.execute(update(Email).where(Email.status == "sending", Email.claimed_at < now() - timedelta(minutes=10)).values(status="uncertain"))
        ids = list(db.scalars(select(Sender.id).order_by(Sender.next_send_at)))
    for i in ids:
        job = claim(i)
        if job: send(*job)
    with Session.begin() as db:
        for c in db.scalars(select(Campaign).where(Campaign.status == "running")):
            if not db.scalar(select(Email.id).where(Email.campaign_id == c.id, Email.status.in_(["pending","sending"])).limit(1)):
                c.status = "completed"
