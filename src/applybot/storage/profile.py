"""The user's saved inputs: base CVs, facts and instructions (same database as history)."""

import hashlib
from datetime import UTC, datetime

from sqlalchemy import Engine, func
from sqlmodel import Session, col, select

from applybot.storage.models import Cv, Fact, FactKind, Profile


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class ProfileStore:
    """Reads and writes the profile tables, sharing the history's database engine."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def session(self) -> Session:
        return Session(self.engine, expire_on_commit=False)

    # --- CVs ----------------------------------------------------------------------------

    def save_cv(self, tex: str, filename: str) -> Cv:
        """Store a CV, or return the stored copy if the same content was saved before."""
        digest = sha256(tex)
        with self.session() as session:
            existing = session.exec(select(Cv).where(Cv.sha256 == digest)).first()
            if existing is not None:
                return existing
            cv = Cv(sha256=digest, filename=filename, tex=tex, created_at=datetime.now(UTC))
            session.add(cv)
            session.commit()
            return cv

    def get_cv(self, cv_id: int) -> Cv | None:
        with self.session() as session:
            return session.get(Cv, cv_id)

    # --- Profile ------------------------------------------------------------------------

    def get_profile(self) -> Profile:
        """The profile row, created empty the first time."""
        with self.session() as session:
            profile = session.get(Profile, 1)
            if profile is None:
                profile = Profile()
                session.add(profile)
                session.commit()
            return profile

    def update_profile(self, **fields: object) -> Profile:
        self.get_profile()  # make sure the row exists
        with self.session() as session:
            profile = session.get(Profile, 1)
            assert profile is not None
            for name, value in fields.items():
                setattr(profile, name, value)
            session.add(profile)
            session.commit()
            return profile

    def active_cv(self) -> Cv | None:
        cv_id = self.get_profile().cv_id
        return self.get_cv(cv_id) if cv_id is not None else None

    # --- Facts --------------------------------------------------------------------------

    def list_facts(self) -> list[Fact]:
        query = select(Fact).order_by(col(Fact.position), col(Fact.id))
        with self.session() as session:
            return list(session.exec(query))

    def add_fact(self, kind: FactKind, text: str) -> Fact:
        """Add a fact at the end of the list."""
        with self.session() as session:
            last = session.exec(select(func.max(Fact.position))).one()
            fact = Fact(
                kind=kind,
                text=text,
                position=(last or 0) + 1,
                created_at=datetime.now(UTC),
            )
            session.add(fact)
            session.commit()
            return fact

    def update_fact(self, fact_id: int, kind: FactKind, text: str) -> Fact | None:
        with self.session() as session:
            fact = session.get(Fact, fact_id)
            if fact is None:
                return None
            fact.kind, fact.text = kind, text
            session.add(fact)
            session.commit()
            return fact

    def delete_fact(self, fact_id: int) -> bool:
        with self.session() as session:
            fact = session.get(Fact, fact_id)
            if fact is None:
                return False
            session.delete(fact)
            session.commit()
            return True
