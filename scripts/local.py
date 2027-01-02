"""Run a loopback-only API, worker and persistent PostgreSQL instance."""

import argparse
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]


def secret(path):
    if not path.exists():
        with path.open("x") as stream:
            stream.write(secrets.token_hex(32) + "\n")
        path.chmod(0o600)
    return path.read_text().strip()


def runtime_urls(home, admin, port):
    urls = {}
    with psycopg.connect(admin) as db:
        for name in ("adiiva_api", "adiiva_worker"):
            password = secret(home / f"{name}.password")
            if not db.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (name,)).fetchone():
                db.execute(
                    sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                        sql.Identifier(name), sql.Literal(password)
                    )
                )
            urls[name] = f"postgresql://{name}:{password}@127.0.0.1:{port}/postgres"
        db.execute((ROOT / "scripts/runtime.sql").read_text(encoding="utf-8"))
    return urls


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db-port", type=int, default=55431)
    parser.add_argument("--gateway", action="store_true", help="Build and run the Go fetch gateway")
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=1)
    args = parser.parse_args()
    home = ROOT / ".local" / str(args.port)
    home.mkdir(parents=True, exist_ok=True, mode=0o700)
    api_port = args.port
    if args.gateway:
        api_port = args.port + 1
        binary = home / ("gateway.exe" if os.name == "nt" else "gateway")
        subprocess.run(["go", "build", "-o", str(binary), "."], cwd=ROOT / "gateway", check=True)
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
    env.setdefault("ADIIVA_JOBS_PER_MINUTE", "120")
    reader_secret = secret(home / "reader.key")
    token = secret(home / "review.token")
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
        f"-p {args.db_port} -h 127.0.0.1 -c shared_buffers=256MB -c max_connections=40",
        "-w",
        "start",
    )
    try:
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"], env=env, check=True, cwd=ROOT
        )
        urls = runtime_urls(home, env["DATABASE_URL"], args.db_port)
        for command in [
            *([("adiiva.jobs",)] * args.workers),
            (
                "uvicorn",
                "adiiva.api:create_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                str(api_port),
            ),
        ]:
            if command[0] == "adiiva.jobs":
                env["DATABASE_URL"] = urls["adiiva_worker"]
                env.pop("REVIEW_TOKEN", None)
            else:
                env["DATABASE_URL"] = urls["adiiva_api"]
                env.pop("GROQ_API_KEY", None)
                env["ADIIVA_READER_SECRET"] = reader_secret
                env["REVIEW_TOKEN"] = token
            children.append(subprocess.Popen([sys.executable, "-m", *command], cwd=ROOT, env=env))
        if args.gateway:
            sys.path.insert(0, str(ROOT))
            from adiiva.topics import ALIASES

            env.pop("REVIEW_TOKEN", None)
            env.update(
                UPSTREAM=f"http://127.0.0.1:{api_port}",
                PORT=str(args.port),
                TOPIC_ALIASES=json.dumps(ALIASES),
                DATABASE_URL=urls["adiiva_api"] + "?pool_max_conns=8",
            )
            children.append(subprocess.Popen([str(binary)], env=env, cwd=ROOT))
        print(f"ADIIVA listening at http://127.0.0.1:{args.port}", flush=True)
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
