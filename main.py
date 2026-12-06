"""Kjør fra prosjektmappen med python main.py --help."""
import argparse
from datetime import date

from monitor.api import DataError
from monitor.core import ROOT
from monitor.service import run


def main():
    parser = argparse.ArgumentParser(description="Hent Doffin-kunngjøringer og lag rapport.")
    parser.add_argument("--date", type=date.fromisoformat, help="Én dag, ÅÅÅÅ-MM-DD")
    parser.add_argument("--from-date", type=date.fromisoformat, help="Første dato")
    parser.add_argument("--to-date", type=date.fromisoformat, help="Siste dato")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Lagre rapporten lokalt (standard)")
    mode.add_argument("--send", action="store_true", help="Send rapporten fra Gmail-kontoen som har godkjent sending")
    parser.add_argument("--no-catch-up", action="store_true", help="Begrens standardsøket til i dag")
    parser.add_argument("--once-per-day", action="store_true", help="Hopp over dagens rapport hvis Gmail allerede har bekreftet sending")
    parser.add_argument("--demo", action="store_true", help="Lag eksempel med syntetiske data")
    args = parser.parse_args()
    if args.once_per_day and (not args.send or args.date or args.from_date or args.to_date):
        parser.error("--once-per-day krever --send uten valgte datoer.")
    if args.date and (args.from_date or args.to_date) or bool(args.from_date) != bool(args.to_date):
        parser.error("Velg enten --date eller både --from-date og --to-date.")
    if args.demo and (args.send or args.date or args.from_date):
        parser.error("Eksempelet har en fast testperiode og lokal levering.")
    try:
        if args.demo:
            from monitor.demo import generate
            folder = ROOT / "eksempel"
            report = generate(folder)
        else:
            report, folder = run(args.date or args.from_date, args.date or args.to_date,
                                 send=args.send, catch_up=not args.no_catch_up, once_per_day=args.once_per_day)
            if report is None:
                print("Dagens rapport er allerede sendt. Hopper over henting og sending.")
                return 0
    except (DataError, OSError, ValueError) as exc:
        print(str(exc) if isinstance(exc, DataError) else "Sjekk konfigurasjon, lokal lagringsplass og filtilgang.")
        return 1
    print(f"{len(report['records'])} relevante. {len(report['errors'])} avvik. Rapport: {folder}")
    for error in report["errors"]:
        print(error)
    return 0 if report["complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
