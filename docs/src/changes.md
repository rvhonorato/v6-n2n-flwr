# Changes in vantage6

The branch `feat/n2n` makes three changes to vantage6:

1. **A new [relay](#relay) and [gateway](#gateway)**, in Rust, in the new folder `vantage6-relay/`, with a small [protocol](#relay-protocol).
2. **Charts:** the hub chart can run the relay, and the [node chart](#node-chart) runs a gateway next to every node.
3. **[Node code](#node-code):** the node sets up n2n for each run, and cleans it up when the job ends.

HQ, the algorithm store, the UI, the Python client and the algorithm tools do not change.

## Configure n2n

All n2n settings are manual in the PoC. The relay and the gateway use one image: build it from the fork ([details](#relay-image)), and push it to a registry that the hub and the sites can pull from.

### Hub config

Turn on the relay in the hub config. The sites must reach the relay port, so use a `NodePort` or `LoadBalancer` Service.

```yaml
relay:
  enabled: true
  relay:
    image: <registry>/vantage6-relay:<tag>
    service:
      type: NodePort
      nodePort: 30770
```

### Site config

Set these values in the `gateway:` section of the node config:

| Key | Example | Set it to |
|---|---|---|
| `image` | `<registry>/vantage6-relay:<tag>` | The relay and gateway image. |
| `relay` | `relay.example.org:30770` | The address of the relay. |
| `nodeId` | `2` | The **organization id** of this node, not the node id. |
| `ports` | `[8000]` | The n2n ports. The same at all sites of a collaboration. |

> **Warning:** a wrong `nodeId` gives no error at start. The other sites cannot connect, and their gateway log shows `no such listener`.

To check the setup, the node chart has an echo test (`helm test`). See the comment of `gateway.jobs` in [`values.yaml`](https://github.com/rvhonorato/vantage6/blob/ae4e868/charts/node/values.yaml#L116-L120).

## Relay

The relay runs at the hub. It joins the outbound connections of two gateways into one stream, and copies the bytes. It does not read or log the payload.

Source: [`vantage6-relay/src/relay.rs`](https://github.com/rvhonorato/vantage6/blob/ae4e868/vantage6-relay/src/relay.rs).

- It keeps all state in memory, so it runs as one replica.
- It waits `pendingTimeout` seconds for the far gateway to accept a stream.

### Relay image

[`docker/relay.Dockerfile`](https://github.com/rvhonorato/vantage6/blob/ae4e868/docker/relay.Dockerfile) builds one image for the relay and the gateway. Each pod starts `/relay` or `/gateway`.

### Relay chart

The new chart [`charts/relay/`](https://github.com/rvhonorato/vantage6/tree/ae4e868/charts/relay) is a subchart of the hub chart, off by default. Put the values under `relay.relay:` in the hub config.

| Value | Default |
|---|---|
| `image` | `vantage6-relay:dev` |
| `port` | `7700` |
| `pendingTimeout` | `10` |
| `service.type` | `ClusterIP` |

## Gateway

The gateway runs next to each node. It is the only part of a site that connects to the relay. The node gives it the jobs at run time.

Source: [`vantage6-relay/src/gateway.rs`](https://github.com/rvhonorato/vantage6/blob/ae4e868/vantage6-relay/src/gateway.rs).

A job has two lists:

- **expose:** make a port of a local pod available to the other sites of the job.
- **forward:** open a local port that leads to an exposed port at another site.

A forward port accepts a connection also when the far side is down. See [Things to know](./overview/flower.md#things-to-know).

### Control API

The node uses this HTTP API on port 7710. It has no authentication: a network rule lets only the node reach it.

| Request | Result |
|---|---|
| `GET /jobs` | The list of job ids. |
| `PUT /jobs` | Add or replace a job. |
| `DELETE /jobs/{job_id}` | Remove a job. |

A job:

```json
{
  "job_id": 7,
  "expose": [{"port": 8000, "target": "<service>:8000"}],
  "forward": [{"listen": "0.0.0.0:20000", "peer_node": 1, "port": 8000}]
}
```

## Relay protocol

A gateway sends one line of JSON when it connects, and the relay replies. Then a `dial` or `accept` connection carries raw bytes. There is no authentication in the PoC.

Source: [`msg.rs`](https://github.com/rvhonorato/vantage6/blob/ae4e868/vantage6-relay/src/msg.rs).

| Message | Sent by | Meaning |
|---|---|---|
| `listen` | The gateway that exposes | Offer a port to the other sites of the job. |
| `dial` | The gateway that forwards | Open a stream to a port at another site. |
| `accept` | The gateway that exposes | Take one incoming stream. |

```mermaid
sequenceDiagram
    participant A as Gateway A (forward)
    participant R as Relay
    participant B as Gateway B (expose)
    B->>R: listen
    A->>R: dial
    R-->>B: incoming
    B->>R: accept
    Note over A,B: raw bytes, both directions
```

Common errors in the gateway log:

| Error | Cause |
|---|---|
| `no such listener` | No site exposes that port for the job. Often a wrong `nodeId`. |
| `cannot dial own node` | A subtask at the organization of the central task. |
| `peer did not accept` | The far pod did not accept in time. |

## Node chart

The node chart now runs a gateway pod next to every node, and lets the node manage the network rules of its jobs. n2n is off while `gateway.ports` is empty.

### Node chart values

The new section `gateway:` in [`charts/node/values.yaml`](https://github.com/rvhonorato/vantage6/blob/ae4e868/charts/node/values.yaml). The values that a site must set are on [Configure n2n](#site-config).

| Key | Default |
|---|---|
| `image` | `vantage6-relay:dev` |
| `relay` | `""` |
| `nodeId` | `0` |
| `ports` | `[]` |
| `controlPort` | `7710` |
| `forwardPorts.first`, `.last` | `20000`, `20999` |

### Node chart templates

In [`charts/node/templates/`](https://github.com/rvhonorato/vantage6/tree/ae4e868/charts/node/templates):

| Template | What it makes |
|---|---|
| `gateway-deployment.yml` | The gateway pod. |
| `gateway-service.yml` | A headless Service for the gateway. |
| `gateway-network-policy.yml` | Only the node reaches the control API. Only job pods reach the forward ports. |
| `gateway-configmap.yml` | The static gateway config. |
| `gateway-test.yml` | The echo test for `helm test`. |
| `node-create-algorithm-role.yml` (changed) | The node can manage NetworkPolicies in the task namespace. |
| `node-deployment.yml` (changed) | The `V6_N2N_*` env vars of the node. |

## Node code

The node sets up n2n before it starts a pod, and cleans it up when the job ends. The algorithm asks the node for nothing.

Source: [`k8s/n2n.py`](https://github.com/rvhonorato/vantage6/blob/ae4e868/vantage6-node/vantage6/node/k8s/n2n.py) (new) and [`k8s/container_manager.py`](https://github.com/rvhonorato/vantage6/blob/ae4e868/vantage6-node/vantage6/node/k8s/container_manager.py).

### Node setup

- **A run with no parent** exposes the ports in `gateway.ports`.
- **A subtask** forwards the ports to the organization that created it.

The pod gets the addresses in [`V6_N2N_PEERS`](./overview/flower.md#v6_n2n_peers). If the setup fails, the run fails before the pod starts.

#### Expose

1. Make a Service for the pod.
2. Let the gateway reach the pod (NetworkPolicy).
3. Send the job to the gateway (`PUT /jobs`).

#### Forward

1. Pick a free port on the gateway.
2. Let the pods of the job reach that port (NetworkPolicy).
3. Send the job to the gateway (`PUT /jobs`).

### Clean up

When the last run of a job at the node ends, the node removes the job from the gateway, and deletes its Services and NetworkPolicies.

### Why the organization id is the address

A node cannot look up the other nodes at HQ, but it knows the organization that created a task. A collaboration has one node for each organization. So the gateway `nodeId` is the organization id.
