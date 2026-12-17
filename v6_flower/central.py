import socket
import subprocess
import time
from pathlib import Path

import numpy as np

from vantage6.algorithm.tools.util import info

from vantage6.algorithm.client import AlgorithmClient
from vantage6.algorithm.decorator.action import central
from vantage6.algorithm.decorator.algorithm_client import algorithm_client

PORT = 8000
# The Dockerfile copies the Flower app here; `flwr run` needs its pyproject.toml.
APP_DIR = "/app"
MODEL_PATH = "/tmp/final_model.npz"


@central
@algorithm_client
def train(client: AlgorithmClient) -> dict:
    """Run a Flower SuperLink here and a SuperNode at each other organization.

    The SuperNodes reach the SuperLink through the n2n gateways of the nodes.
    """
    peers = [
        org["id"]
        for org in client.organization.list()
        if org["id"] != client.organization_id
    ]
    client.n2n.expose(PORT)
    # TODO: harden this subprocess
    superlink = subprocess.Popen(
        [
            "flower-superlink",
            "--insecure",
            "--host",
            "0.0.0.0",
            "--port",
            str(PORT),
            "--disable-runtime-dependency-installation",
        ]
    )
    try:
        _wait_for_superlink()
        tasks = [
            client.task.create(
                method="supernode",
                arguments={"superlink_org": client.organization_id, "port": PORT},
                organizations=[org_id],
                name="flower-supernode",
            )
            for org_id in peers
        ]
        info(f"Started {len(tasks)} SuperNode subtasks")
        _flwr_run(min_nodes=len(tasks))
    finally:
        # Stopping the SuperLink is the signal for the SuperNodes to end.
        superlink.terminate()
        superlink.wait()

    for task in tasks:
        client.wait_for_results(task_id=task["id"])
    model = np.load(MODEL_PATH)
    return {name: model[name].tolist() for name in model.files}


def _flwr_run(min_nodes: int) -> None:
    # `flwr run` only takes a connection name, and reads its address from here.
    flwr_home = Path.home() / ".flwr"
    flwr_home.mkdir(exist_ok=True)
    (flwr_home / "config.toml").write_text(
        '[superlink]\ndefault = "v6"\n\n'
        f'[superlink.v6]\naddress = "127.0.0.1:{PORT}"\ninsecure = true\n'
    )
    subprocess.run(
        [
            "flwr",
            "run",
            APP_DIR,
            "v6",
            "--stream",
            "--run-config",
            f"min-nodes={min_nodes}",
        ],
        check=True,
    )


def _wait_for_superlink(timeout: float = 30) -> None:
    deadline = time.monotonic() + timeout
    while True:
        try:
            socket.create_connection(("127.0.0.1", PORT), timeout=1).close()
            return
        except OSError:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.5)
