# Flower framework in vantage6

This repository runs Flower FedAvg as a vantage6 algorithm. The node does all the n2n setup, so the algorithm has no n2n code.

| Function | vantage6 | Flower |
|---|---|---|
| [`train`](#train) | [Central task](../overview/architecture.md#rules) | SuperLink (the server) |
| [`supernode`](#supernode) | Subtask at each other organization | SuperNode (a client) |

## A run, step by step

The example has three organizations, with one node each. Every node has `gateway.ports: [8000]`. The user creates the task `train` at organization 1.

```mermaid
sequenceDiagram
    participant N1 as Node 1
    participant G1 as Gateway 1
    participant R as Relay
    participant G2 as Gateway 2
    participant N2 as Node 2
    N1->>G1: expose port 8000 for the job
    G1->>R: listen
    Note over N1: start the SuperLink pod
    N2->>G2: forward port 20000 to organization 1, port 8000
    Note over N2: start the SuperNode pod
    G2->>R: dial
    R->>G1: incoming stream
    Note over G2,G1: bytes flow through the relay
```

1. **Node 1 exposes port 8000** for the job, before it starts the `train` pod. ([Node code](../changes.md#expose))
2. **`train` starts the SuperLink** and creates a `supernode` subtask at organizations 2 and 3.
3. **Nodes 2 and 3 forward a local port** (for example 20000) to organization 1, port 8000, and give the pod this address in `V6_N2N_PEERS`. ([Node code](../changes.md#forward))
4. **The SuperNodes connect** to the SuperLink through their gateway, the relay, and gateway 1.
5. **Flower trains** with FedAvg.
6. **The job ends.** `train` stops the SuperLink, the SuperNodes stop, and the nodes remove the job from their gateways. ([Node code](../changes.md#clean-up))

## `train`

Source: [`v6_flower/central.py`](https://github.com/rvhonorato/v6-n2n-flwr/blob/f930aac/v6_flower/central.py). The excerpt leaves out the logs and the helper bodies.

```python
PORT = 8000

@central
@algorithm_client
def train(client: AlgorithmClient) -> dict:
    # Only the other organizations: a subtask here cannot connect.
    peers = [
        org["id"]
        for org in client.organization.list()
        if org["id"] != client.organization_id
    ]
    # Listen on the n2n port. The node exposes it to the relay.
    superlink = subprocess.Popen([
        "flower-superlink", "--insecure",
        "--host", "0.0.0.0", "--port", str(PORT),
        "--disable-runtime-dependency-installation",
    ])
    try:
        _wait_for_superlink()  # TCP connect to 127.0.0.1:8000
        tasks = [
            client.task.create(
                method="supernode",
                # Tell the subtask which key of V6_N2N_PEERS to read.
                arguments={"superlink_org": client.organization_id, "port": PORT},
                organizations=[org_id],
                name="flower-supernode",
            )
            for org_id in peers
        ]
        _flwr_run(min_nodes=len(tasks))
    finally:
        # Stopping the SuperLink is the signal for the SuperNodes to end.
        superlink.terminate()
        superlink.wait()

    for task in tasks:
        client.wait_for_results(task_id=task["id"])
    model = np.load(MODEL_PATH)
    return {name: model[name].tolist() for name in model.files}
```

`_flwr_run` writes `$HOME/.flwr/config.toml` with the address `127.0.0.1:8000`, because `flwr run` takes only a connection name. Then it runs `flwr run /app v6 --run-config min-nodes=<n>`.

## `supernode`

Source: [`v6_flower/federated.py`](https://github.com/rvhonorato/v6-n2n-flwr/blob/f930aac/v6_flower/federated.py).

```python
CHECK_INTERVAL = 1
MAX_FAILED_CHECKS = 3

@federated
def supernode(superlink_org: int, port: int) -> dict:
    peers = json.loads(os.environ["V6_N2N_PEERS"])
    superlink = peers[str(superlink_org)][str(port)]
    node = subprocess.Popen(
        ["flower-supernode", "--insecure", "--superlink", superlink]
    )
    try:
        failed = 0
        while node.poll() is None and failed < MAX_FAILED_CHECKS:
            time.sleep(CHECK_INTERVAL)
            failed = 0 if _superlink_up(superlink) else failed + 1
    finally:
        node.terminate()
        node.wait()
    return {"status": "done"}


def _superlink_up(address: str) -> bool:
    try:
        with urllib.request.urlopen(f"http://{address}/health", timeout=2) as r:
            return r.status == HTTPStatus.OK
    except OSError:
        return False
```

The node does not stop a subtask when the central task ends, and a SuperNode does not exit when the SuperLink stops. So `supernode` checks the SuperLink itself. A TCP connect is not enough for this check (see [Things to know](#things-to-know)), so it requests the Flower route `/health`.

A relay or gateway outage of a few seconds (3 failed checks) also stops the SuperNodes.

## `V6_N2N_PEERS`

The node sets this env var when its `gateway.ports` is not empty. Otherwise the env var is missing. It is plain JSON, not base64 like the other vantage6 env vars.

| Run | `V6_N2N_PEERS` |
|---|---|
| `train` (no parent task) | `{}` |
| `supernode` created by organization 1 | `{"1": {"8000": "<gateway host>:20000"}}` |

## Things to know

- **A TCP connect does not prove that the SuperLink is up.** The gateway accepts a connection on a forward port also when the far side is down. The connection then closes:
  - at once, if no site offers the port.
  - after the relay pending timeout ([`relay.pendingTimeout`](../changes.md#relay-chart), 10 s by default), if the far pod does not accept.
- **The bytes are not encrypted.** The example runs Flower with `--insecure`, and the relay and the gateways carry the bytes as they are. Turn on TLS in Flower if the payload is sensitive.
- **A failed setup fails the run.** If the node cannot set up n2n, the run fails before the pod starts, with no algorithm log. The node log shows `n2n setup failed`.

## Flower app

| File | Content |
|---|---|
| [`server_app.py`](https://github.com/rvhonorato/v6-n2n-flwr/blob/f930aac/v6_flower/server_app.py) | FedAvg on a linear model `[w, b]`, 3 rounds. Saves `w` and `b` to `/tmp/final_model.npz`. |
| [`client_app.py`](https://github.com/rvhonorato/v6-n2n-flwr/blob/f930aac/v6_flower/client_app.py) | Each site samples 100 points on `y = 2x + 1` with noise, and runs 20 gradient steps. No real data. |
| [`pyproject.toml`](https://github.com/rvhonorato/v6-n2n-flwr/blob/f930aac/pyproject.toml) | The Flower app config. Uses the released `vantage6-algorithm-tools`. |

## Image

The [`Dockerfile`](https://github.com/rvhonorato/v6-n2n-flwr/blob/f930aac/Dockerfile) builds on the vantage6 `algorithm-base` image. It sets `FLWR_TELEMETRY_ENABLED=0` and turns off the Flower update check, because a data site must not call home. The image is `ghcr.io/rvhonorato/v6-n2n-flwr:<short sha>`.
