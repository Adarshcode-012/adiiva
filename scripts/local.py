"""Run a loopback-only API, worker and persistent PostgreSQL instance."""

import argparse
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def secret(path):
    if not path.exists():
        with path.open("x") as stream:
            stream.write(secrets.token_hex(32) + "\n")
        path.chmod(0o600)
    return path.read_text().strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db-port", type=int, default=55431)
    args = parser.parse_args()
    home = ROOT / ".local" / str(args.port)
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    stop = home / "stop"
    if stop.exists():
        stop.unlink()
    pgdir = os.getenv("PG_BIN")
    if not pgdir:
        found = shutil.which("pg_ctl")
        if not found:
            parser.error("Set PG_BIN to your PostgreSQL bin directory")
        pgdir = Path(found).parent

    def pg(program, *opts):
        suffix = ".exe" if os.name == "nt" else ""
        subprocess.run([Path(pgdir) / (program + suffix), "-D", home / "db", *opts], check=True)

    pw = secret(home / "db.password")
    env = dict(
        os.environ, DATABASE_URL=f"postgresql://adiiva:{pw}@127.0.0.1:{args.db_port}/postgres"
    )
    env["REVIEW_TOKEN"] = secret(home / "review.token")
    if not (home / "db" / "PG_VERSION").exists():
        pg(
            "initdb",
            "-U",
            "adiiva",
            f"--pwfile={home / 'db.password'}",
            "-A",
            "scram-sha-256",
            "--no-locale",
            "-E",
            "UTF8",
        )
    children = []
    pg(
        "pg_ctl",
        "-l",
        home / "postgres.log",
        "-o",
        f"-p {args.db_port} -h 127.0.0.1",
        "-w",
        "start",
    )
    try:
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True, cwd=ROOT
        )
        for command in [
            ("adiiva.jobs",),
            (
                "uvicorn",
                "adiiva.api:create_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                str(args.port),
            ),
        ]:
            children.append(subprocess.Popen([sys.executable, "-m", *command], cwd=ROOT, env=env))
        while not stop.exists():
            if any(proc.poll() is not None for proc in children):
                raise RuntimeError("An application process exited")
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        for proc in children:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=10)
        pg("pg_ctl", "-w", "stop", "-m", "fast")


if __name__ == "__main__":
    main()
