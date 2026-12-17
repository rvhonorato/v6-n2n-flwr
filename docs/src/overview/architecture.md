# Architecture

```mermaid
flowchart BT
    subgraph siteA[Site A: central task]
        algoA[SuperLink pod]
        nodeA[Node]
        gwA[Gateway]
    end
    subgraph siteB[Site B: subtask]
        gwB[Gateway]
        nodeB[Node]
        algoB[SuperNode pod]
    end
    subgraph hub[Hub]
        hq[HQ]
        relay[Relay]
    end
    algoA --- gwA
    algoB --- gwB
    nodeA -.->|configures| gwA
    nodeB -.->|configures| gwB
    gwA --> relay
    gwB --> relay
```

Each gateway connects outbound to the relay, and the relay joins the two connections into one stream. The node configures its gateway for each job. The node also connects to HQ, as in vantage6 5.x (not shown).

For details, see the [Changes in vantage6](../changes.md) section.

## Rules

A **central task** is the task that the user creates. A **subtask** is a task that the central task creates. The central task and its subtasks belong to one **job**.

- **Who connects to whom.** Each subtask can connect to the central task. Subtasks cannot connect to each other. Flower fits this shape. Protocols that need a connection between all sites, such as many secure multiparty computation (MPC) protocols, do not fit.
- **Not at the same site.** A subtask at the organization of the central task cannot connect, because the relay refuses a connection from a site to itself.
- **Which ports.** The central task listens on the ports in the node setting [`gateway.ports`](../changes.md#site-config). The algorithm cannot choose other ports.
- **Who sets it up.** The node opens the connection before it starts the pod, and closes it when the job ends. The algorithm only reads the address of the central task from [`V6_N2N_PEERS`](./flower.md#v6_n2n_peers).
- **Only inside a job.** The relay and the gateways connect only the pods of the same job.
- **Not encrypted.** The relay copies the bytes and does not read them. But the bytes are not encrypted. Use TLS in the algorithm if the data is sensitive.
