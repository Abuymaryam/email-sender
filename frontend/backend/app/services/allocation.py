"""The dispatcher: turns PENDING jobs into QUEUED jobs, each bound to a sender account and a
reserved send slot.

Safety properties
  * Only one dispatcher runs at a time (Postgres advisory lock).
  * Every sender account row is locked (SELECT ... FOR UPDATE) before capacity is read, so a
    second dispatcher or a test-email request can never take the same last slot.
  * Jobs are claimed with FOR UPDATE SKIP LOCKED.
  * Allocation is capacity-aware round robin: jobs are handed to the next account in rotation
    that still has room inside the planning horizon. Accounts without room are skipped; if no
    account has room the remaining jobs simply stay PENDING.
  * Unverified / disabled / disconnected accounts are never used.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    Campaign,
    CampaignSender,
    CampaignStatus,
    EmailJob,
    JobStatus,
    LogStatus,
    SenderAccount,
    SendSlot,
)
from app.services import capacity
from app.services.limits import SlotPlanner
from app.services.logs import write_log
from app.services.suppression import suppressed_subset
from app.utils.time import utcnow

log = logging.getLogger(__name__)
DISPATCH_LOCK_KEY = 7002


@dataclass
class DispatchResult:
    ran: bool = True
    assigned: list[tuple[int, datetime]] = field(default_factory=list)  # (job_id, send time)
    skipped_suppressed: int = 0
    campaigns: int = 0


def dispatch_once(db: Session, now: datetime | None = None) -> DispatchResult:
    """Runs one dispatch cycle inside the caller's transaction. The caller commits and then
    enqueues the returned jobs."""
    s = get_settings()
    now = now or utcnow()
    horizon_end = now + timedelta(seconds=s.dispatch_horizon_seconds)
    result = DispatchResult()

    if not db.scalar(text("SELECT pg_try_advisory_xact_lock(:k)"), {"k": DISPATCH_LOCK_KEY}):
        result.ran = False
        return result

    campaigns = list(
        db.scalars(
            select(Campaign).where(Campaign.status == CampaignStatus.RUNNING.value).order_by(Campaign.id).with_for_update()
        )
    )
    result.campaigns = len(campaigns)
    if not campaigns:
        return result

    campaign_ids = [c.id for c in campaigns]
    account_ids = sorted(
        set(db.scalars(select(CampaignSender.sender_account_id).where(CampaignSender.campaign_id.in_(campaign_ids))))
    )
    if not account_ids:
        return result

    # Lock accounts in id order (consistent order avoids deadlocks).
    accounts = {
        a.id: a
        for a in db.scalars(
            select(SenderAccount).where(SenderAccount.id.in_(account_ids)).order_by(SenderAccount.id).with_for_update(of=SenderAccount)
        ).unique()
    }
    planners: dict[int, SlotPlanner] = {}

    for campaign in campaigns:
        _dispatch_campaign(db, campaign, accounts, planners, now, horizon_end, s.dispatch_batch_size, result)

    for acct_id, planner in planners.items():
        accounts[acct_id].limit.next_free_at = planner.free_at
    db.flush()
    return result


def _dispatch_campaign(
    db: Session,
    campaign: Campaign,
    accounts: dict[int, SenderAccount],
    planners: dict[int, SlotPlanner],
    now: datetime,
    horizon_end: datetime,
    batch_size: int,
    result: DispatchResult,
) -> None:
    sender_ids = list(
        db.scalars(
            select(CampaignSender.sender_account_id).where(CampaignSender.campaign_id == campaign.id).order_by(CampaignSender.sender_account_id)
        )
    )
    eligible = [accounts[i] for i in sender_ids if i in accounts and capacity.is_eligible(accounts[i])]
    if not eligible:
        return

    jobs = list(
        db.scalars(
            select(EmailJob)
            .where(
                EmailJob.campaign_id == campaign.id,
                EmailJob.status == JobStatus.PENDING.value,
                EmailJob.next_attempt_at <= now,
            )
            .order_by(EmailJob.next_attempt_at, EmailJob.id)
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )
    )
    if not jobs:
        return

    suppressed = suppressed_subset(db, [j.recipient_email for j in jobs])
    n = len(eligible)
    cursor = campaign.rr_cursor % n

    for job in jobs:
        if job.recipient_email in suppressed:
            job.status = JobStatus.SKIPPED.value
            job.last_error = "Skipped: address is on the suppression list."
            write_log(db, job, LogStatus.SKIPPED, error=job.last_error)
            result.skipped_suppressed += 1
            continue

        assigned = False
        for step in range(n):
            idx = (cursor + step) % n
            account = eligible[idx]
            planner = planners.get(account.id)
            if planner is None:
                planner = planners[account.id] = capacity.make_planner(db, account, now)
            when = planner.plan_next(now, horizon_end)
            if when is None:
                continue  # this account has no room: try the next one
            planner.reserve(when)
            slot = SendSlot(sender_account_id=account.id, job_id=job.id, slot_time=when)
            db.add(slot)
            db.flush()
            job.status = JobStatus.QUEUED.value
            job.sender_account_id = account.id
            job.slot_id = slot.id
            job.scheduled_at = when
            result.assigned.append((job.id, when))
            cursor = (idx + 1) % n
            assigned = True
            break
        if not assigned:
            break  # nobody has capacity inside the horizon: keep the rest PENDING

    campaign.rr_cursor = cursor
