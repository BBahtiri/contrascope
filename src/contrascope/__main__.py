"""Command line: `contrascope demo`."""

import argparse

from contrascope.demo import play_demo


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="contrascope",
        description="Which skipped checks would have changed your agent's decision?",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="audit a scripted agent, without an API key")
    parser.parse_args()
    play_demo()


if __name__ == "__main__":
    main()
