"""Command-line entry points for schema-kit."""

from __future__ import annotations

import argparse
import logging
from collections.abc import Sequence

from schema_kit.config import load_config


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="schema-kit")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="build enriched schema artifacts")
    build.add_argument("--config", default="config/azraq.yaml")
    build.add_argument("--skip-describe", action="store_true", help="development only; output is incomplete")
    build.add_argument("--profile-only", action="store_true", help="development only; output is incomplete")
    build.add_argument("--allow-table-count-change", action="store_true", help="explicitly accept a changed table count")
    validate = commands.add_parser("validate", help="validate existing artifacts")
    validate.add_argument("--config", default="config/azraq.yaml")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = _parser().parse_args(argv)
    try:
        config = load_config(args.config)
        if args.command == "build":
            from schema_kit.pipeline import build_dataset

            build_dataset(
                config,
                skip_describe=args.skip_describe,
                profile_only=args.profile_only,
                allow_table_count_change=args.allow_table_count_change,
            )
        else:
            from schema_kit.pipeline import validate_dataset

            validate_dataset(config)
    except Exception as exc:
        logging.error("%s", exc)
        return 2
    return 0
