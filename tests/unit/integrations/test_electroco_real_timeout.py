"""Exercise the configured biller timeout against a live delayed mock server."""

import asyncio
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

from app.integrations.base_adapter import BillerTimeoutError
from app.integrations.electroco_adapter import ElectroCoAdapter

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


def _free_local_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_mock(base_url: str, process: subprocess.Popen) -> None:
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError("ElectroCo mock server exited before becoming ready")
        try:
            response = httpx.get(f"{base_url}/health", timeout=0.3)
            if response.status_code == 200:
                return
        except httpx.HTTPError:
            time.sleep(0.1)
    raise TimeoutError("ElectroCo mock server did not become ready in 8 seconds")


def test_electroco_12_second_mock_delay_exceeds_real_10_second_timeout():
    port = _free_local_port()
    base_url = f"http://127.0.0.1:{port}"
    environment = os.environ.copy()
    environment["PYTHONPATH"] = (
        str(REPOSITORY_ROOT) + os.pathsep + environment.get("PYTHONPATH", "")
    )
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.mocks.electroco:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "error",
        ],
        cwd=REPOSITORY_ROOT,
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        _wait_for_mock(base_url, process)
        adapter = ElectroCoAdapter(
            base_url,
            headers={"X-Mock-Delay-Ms": "12000"},
        )
        assert adapter.timeout == 10.0

        started = time.monotonic()
        with pytest.raises(BillerTimeoutError, match="10 seconds"):
            asyncio.run(adapter.inquire({"meter_number": "TIMEOUT-TEST"}))
        elapsed = time.monotonic() - started

        # A real TCP request should time out close to the configured 10 seconds,
        # while the mock intentionally waits for 12 seconds before responding.
        assert 9.0 <= elapsed < 11.5
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)
