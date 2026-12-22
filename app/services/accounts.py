from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clock import utc_now_naive
from app.models import Account, Athlete, Registration
from app.services.access import not_found
from app.services.firebase_auth import FirebaseIdentity
from app.services.text_search import fold, matching

MAX_ATHLETES_PER_ACCOUNT = 200


def _account_by_uid(db: Session, uid: str) -> Account | None:
    return db.scalar(select(Account).where(Account.firebase_uid == uid))


def account_for_identity(db: Session, identity: FirebaseIdentity) -> Account:
    account = _account_by_uid(db, identity.uid)
    if account is None:
        try:
            with db.begin_nested():
                account = Account(firebase_uid=identity.uid, email=identity.email, name=identity.name, created_at=utc_now_naive())
                db.add(account)
        except IntegrityError:
            account = _account_by_uid(db, identity.uid)
    account.email, account.name = identity.email, identity.name
    db.flush()
    return account


def owned_athlete_or_404(db: Session, account: Account, athlete_id: int) -> Athlete:
    athlete = db.scalar(select(Athlete).where(Athlete.id == athlete_id, Athlete.account_id == account.id))
    if athlete is None:
        raise not_found(Athlete)
    return athlete


def owned_registration_or_404(db: Session, account: Account, registration_id: int) -> Registration:
    registration = db.scalar(
        select(Registration)
        .join(Athlete, Registration.athlete_id == Athlete.id)
        .where(Registration.id == registration_id, Athlete.account_id == account.id)
    )
    if registration is None:
        raise not_found(Registration)
    return registration


def lock_account_with_room_for_one_more_athlete(db: Session, account: Account) -> None:
    db.refresh(account, with_for_update=True)
    owned = db.scalar(select(func.count()).select_from(Athlete).where(Athlete.account_id == account.id))
    if owned >= MAX_ATHLETES_PER_ACCOUNT:
        raise HTTPException(422, f"Una cuenta puede tener hasta {MAX_ATHLETES_PER_ACCOUNT} atletas")


def search_accounts(db: Session, query: str | None) -> list[Account]:
    accounts = sorted(db.scalars(select(Account)).all(), key=lambda a: (fold(a.email), a.id))
    return matching(accounts, query, lambda a: (a.email, a.name))
