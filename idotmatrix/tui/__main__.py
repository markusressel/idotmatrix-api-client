import argparse
import sys
from pathlib import Path


LOG_FILE = "tui.log"


def setup_logging(path: Path, debug: bool = False) -> Path | None:
    """Logs to a file (the terminal belongs to the UI), at most 1 MB and one older file. Returns the path, or None if
    the file cannot be written."""
    import logging
    from logging.handlers import RotatingFileHandler
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(path, maxBytes=1_000_000, backupCount=1, encoding="utf-8")
    except OSError:
        return None
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.DEBUG if debug else logging.INFO)
    logging.getLogger("bleak").setLevel(logging.DEBUG if debug else logging.WARNING)
    logging.getLogger("PIL").setLevel(logging.WARNING)
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="idotmatrix-tui",
        description="Pick pictures and animations in a terminal and show them on an iDotMatrix display.")
    parser.add_argument("folder", nargs="?", type=Path, help="the folder to open (default: the last one)")
    parser.add_argument("--address", help="Bluetooth address of the display (default: the last one, or search)")
    parser.add_argument("--choose", action="store_true",
                        help="open the list of displays at the start instead of connecting to the last one")
    parser.add_argument("--debug", action="store_true", help="log everything, with the Bluetooth traffic of the library")
    args = parser.parse_args(argv)
    try:
        from idotmatrix.tui.app import IDotMatrixApp
    except ImportError as e:
        print(f"The terminal UI needs textual: pip install 'idotmatrix-api-client[tui]' ({e})", file=sys.stderr)
        return 1
    folder = args.folder.expanduser().resolve() if args.folder else None
    if folder is not None and not folder.is_dir():
        print(f"{folder} is not a folder", file=sys.stderr)
        return 1
    from idotmatrix.tui.preview import detect_pixel_image
    from idotmatrix.tui.settings import Session
    log_path = setup_logging(Session.default_path().parent / LOG_FILE, debug=args.debug)
    if log_path is not None:
        print(f"log: {log_path}", file=sys.stderr)
    IDotMatrixApp(folder=folder, address=args.address, choose_device=args.choose,
                  pixel_image=detect_pixel_image()).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
