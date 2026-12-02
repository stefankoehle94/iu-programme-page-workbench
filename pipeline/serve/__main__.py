"""python -m pipeline.serve [--port N]: serve the local test pages (Handover §6.1)."""
from __future__ import annotations

import argparse

from pipeline.serve.server import make_server
from pipeline.tracking.events import ROOT, load_tracking_config


def main(argv=None) -> None:
    cfg = load_tracking_config()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=cfg["server"]["port"])
    args = parser.parse_args(argv)
    server = make_server(cfg, root=ROOT, port=args.port)
    print(f"Local test pages: http://127.0.0.1:{server.server_address[1]}/  (Ctrl+C stops)")
    print(f"Events go to {cfg['events_file']}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
