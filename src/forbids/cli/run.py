"""Command line interface: `forbids init` and `forbids validate`."""

from __future__ import annotations

import argparse
import logging
import os
import sys

import bids
import coloredlogs

from ..init import initialize
from ..validation import process_validation

lgr = logging.getLogger(__name__)

DEBUG_FORMAT = "%(asctime)s,%(msecs)03d %(levelname)-8s [%(filename)s:%(lineno)d] %(message)s"
DEFAULT_FORMAT = "%(levelname)-8s %(message)s"


def setup_logging() -> None:
    """Configure logging.

    Verbose with source locations when the DEBUG environment variable is set;
    third-party libraries (pybids, bidsschematools) only report warnings.
    """
    debug = bool(os.environ.get("DEBUG", False))
    level = logging.DEBUG if debug else logging.INFO
    coloredlogs.install(level=level, fmt=DEBUG_FORMAT if debug else DEFAULT_FORMAT)
    logging.root.setLevel(logging.WARNING)
    logging.getLogger("forbids").setLevel(level)


def build_parser() -> argparse.ArgumentParser:
    """Build the argument parser with its `init` and `validate` subcommands."""
    parser = argparse.ArgumentParser(prog="forbids", description="forbids - setup and validate protocol compliance")
    commands = parser.add_subparsers(dest="command", required=True, metavar="{init,validate}")

    init = commands.add_parser(
        "init",
        help="generate the protocol schema in <bids_path>/.forbids from exemplar data",
        description="Generate the protocol schema in <bids_path>/.forbids from exemplar data.",
    )
    init.add_argument("bids_path", help="path to the BIDS dataset")
    init.add_argument(
        "--session-specific",
        action="store_true",
        default=False,
        help="build a different schema for each session, if the study design is not repeated measures",
    )
    init.add_argument(
        "--scanner-specific",
        action="store_true",
        default=False,
        help="allow schema to be scanner instance specific",
    )
    init.add_argument(
        "--version-specific",
        action="store_true",
        default=False,
        help="allow schema to be specific to the scanner software version",
    )

    validate = commands.add_parser(
        "validate",
        help="validate subjects/sessions against the protocol schema in <bids_path>/.forbids",
        description="Validate subjects/sessions against the protocol schema in <bids_path>/.forbids.",
    )
    validate.add_argument("bids_path", help="path to the BIDS dataset")
    validate.add_argument(
        "--participant-label",
        nargs="+",
        default=bids.layout.Query.ANY,
        metavar="LABEL",
        help="participant(s) to validate (default: all)",
    )
    validate.add_argument(
        "--session-label",
        nargs="+",
        default=[bids.layout.Query.NONE, bids.layout.Query.ANY],
        metavar="LABEL",
        help="session(s) to validate (default: all sessions, or the session-less data)",
    )
    return parser


def main() -> None:
    """Entry point: run the subcommand and exit with 0 on success, 1 otherwise."""
    args = build_parser().parse_args()
    setup_logging()
    layout = bids.BIDSLayout(os.path.abspath(args.bids_path))

    if args.command == "init":
        success = initialize(
            layout,
            uniform_sessions=not args.session_specific,
            uniform_instruments=not args.scanner_specific,
            version_specific=args.version_specific,
        )
    else:
        success = process_validation(layout, subject=args.participant_label, session=args.session_label)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
