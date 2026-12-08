"""CLI wrapper for the SeatLock hold expiry worker. Run from backend/."""
import logging
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.workers.expiry_worker import expire_batch, run_loop

__all__ = ["expire_batch", "run_loop"]

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    run_loop()
