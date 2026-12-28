import os, hmac, hashlib, smtplib, ssl
from datetime import datetime, timezone
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, JSON, DateTime, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

engine = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
Session = sessionmaker(engine, expire_on_commit=False)
now = lambda: datetime.now(timezone.utc)
TS = DateTime(timezone=True)

class Base(DeclarativeBase): pass

class Sender(Base):
    __tablename__ = "sender_accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str] = mapped_column(default="")
    host: Mapped[str]
    port: Mapped[int]
    security: Mapped[str]
    username: Mapped[str]
    secret: Mapped[str] = mapped_column(Text)
    daily_target: Mapped[int]
    verified_limit: Mapped[int]
    interval_seconds: Mapped[int]
    enabled: Mapped[bool] = mapped_column(default=True)
    status: Mapped[str] = mapped_column(default="disconnected")
    last_error: Mapped[str] = mapped_column(Text, default="")
    next_send_at: Mapped[datetime] = mapped_column(TS, default=now)

class Template(Base):
    __tablename__ = "email_templates"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    subject: Mapped[str]
    body: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(default=True)

class Campaign(Base):
    __tablename__ = "campaigns"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    status: Mapped[str] = mapped_column(default="draft")
    sender_ids: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(TS, default=now)

class Email(Base):
    __tablename__ = "campaign_recipients"
    __table_args__ = (UniqueConstraint("campaign_id", "address"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    campaign_id: Mapped[int] = mapped_column(index=True)
    address: Mapped[str]
    template_id: Mapped[int]
    subject: Mapped[str]
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(default="pending", index=True)
    sender_id: Mapped[int | None]
    attempts: Mapped[int] = mapped_column(default=0)
    next_try_at: Mapped[datetime] = mapped_column(TS, default=now)
    claimed_at: Mapped[datetime | None] = mapped_column(TS)
    sent_at: Mapped[datetime | None] = mapped_column(TS)
    error: Mapped[str] = mapped_column(Text, default="")

class Suppressed(Base):
    __tablename__ = "suppression_list"
    address: Mapped[str] = mapped_column(primary_key=True)

def encrypt(s): return Fernet(os.environ["FERNET_KEY"]).encrypt(s.encode()).decode()
def token(a): return hmac.new(os.environ["SECRET_KEY"].encode(), a.encode(), hashlib.sha256).hexdigest()

def connect(s):
    ctx = ssl.create_default_context()
    if s.security == "ssl":
        c = smtplib.SMTP_SSL(s.host, s.port, context=ctx, timeout=30)
    else:
        c = smtplib.SMTP(s.host, s.port, timeout=30)
        c.starttls(context=ctx)
    c.login(s.username, Fernet(os.environ["FERNET_KEY"]).decrypt(s.secret.encode()).decode())
    return c
