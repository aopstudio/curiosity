"""Small operations CLI.

Usage (from the backend directory):
    python -m app.cli seed --reset     # rebuild the knowledge base
    python -m app.cli semantic         # recompute semantic topic links
    python -m app.cli warm             # pre-generate today's daily picks for all users
"""

from __future__ import annotations

import argparse

from .database import SessionLocal, init_db
from .services.seed import seed_database
from .services.semantic import build_semantic_relations


def main() -> None:
    parser = argparse.ArgumentParser(prog="curiosity", description="Curiosity maintenance CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    seed_cmd = sub.add_parser("seed", help="load the curated knowledge base")
    seed_cmd.add_argument("--reset", action="store_true", help="delete existing articles first")
    sub.add_parser("semantic", help="recompute semantic topic links")
    sub.add_parser("warm", help="pre-generate today's daily picks for every user")

    args = parser.parse_args()
    init_db()
    with SessionLocal() as db:
        if args.command == "seed":
            info = seed_database(db, force=args.reset)
            print(info)
        elif args.command == "semantic":
            count = build_semantic_relations(db, force=True)
            db.commit()
            print({"semantic_relations": count})
        elif args.command == "warm":
            from sqlalchemy import select

            from .models import User
            from .services.recommendation import get_daily

            users = db.execute(select(User)).scalars().all()
            for user in users:
                get_daily(db, user)
            print({"users_warmed": len(users)})


if __name__ == "__main__":
    main()
