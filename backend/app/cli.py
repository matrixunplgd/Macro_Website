"""Administration commands.

    python -m app.cli init                     create the reference rows
    python -m app.cli demo                     load FICTIONAL demo data (empty database only)
    python -m app.cli admin EMAIL              give an existing account the admin role
    python -m app.cli sources                  list sources and licence status
    python -m app.cli approve-source KEY       publish a source after reading its terms
    python -m app.cli revoke-source KEY
    python -m app.cli import TABLE FILE.csv    observations | series | events | bank_updates
    python -m app.cli collect                  run the connectors once
    python -m app.cli recalculate
"""
import sys
from pathlib import Path

from sqlalchemy import select

from .catalog import SOURCES
from .collectors import collect_all
from .collectors.csv_import import import_csv
from .db import SessionLocal
from .models import Source, User, utcnow
from .services import pipeline


def init(db) -> None:
    reviewed_public_sources = {"boc", "ustreasury"}
    for key, (name, url, allowed) in SOURCES.items():
        source = db.get(Source, key)
        if source is None:
            source = Source(key=key, name=name, terms_url=url, redistribution_allowed=allowed,
                            checked_on=utcnow().date() if allowed else None)
            db.add(source)
        elif key in reviewed_public_sources:
            source.name, source.terms_url = name, url
            source.redistribution_allowed = allowed
            if allowed and source.checked_on is None:
                source.checked_on = utcnow().date()
    db.commit()


def main(argv: list[str]) -> None:
    if not argv:
        print(__doc__)
        return
    command, args = argv[0], argv[1:]
    with SessionLocal() as db:
        init(db)
        if command == "init":
            print("Ready.")
        elif command == "demo":
            from .demo import load
            load(db)
            print("Fictional demo data loaded. The site shows a DEMO banner.")
        elif command == "admin":
            user = db.scalar(select(User).where(User.email == args[0].lower()))
            if not user:
                sys.exit("No account with this email. Sign up first.")
            user.role, user.verified = "admin", True
            db.commit()
            print(f"{user.email} is now an administrator.")
        elif command == "sources":
            for s in db.scalars(select(Source)):
                print(f"{s.key:12} {'PUBLISHED' if s.redistribution_allowed else 'hidden':10} {s.name}  {s.terms_url}")
        elif command in ("approve-source", "revoke-source"):
            source = db.get(Source, args[0]) or sys.exit("Unknown source")
            source.redistribution_allowed = command == "approve-source"
            source.checked_on = utcnow().date()
            db.commit()
            print("Saved.")
        elif command == "import":
            print(f"{import_csv(db, args[0], Path(args[1]).read_text(encoding='utf-8'))} rows imported.")
        elif command == "collect":
            collect_all(db)
            for s in db.scalars(select(Source).where(Source.last_error.is_not(None))):
                print(f"{s.key}: {s.last_error}")
        elif command == "recalculate":
            pipeline.run(db)
            print("Recalculated.")
        else:
            sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
