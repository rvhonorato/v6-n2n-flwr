# Introduction

This book describes a proof of concept (PoC) for node-to-node (n2n) communication in vantage6. It shows what changes in vantage6, with one example: a [Flower](https://flower.ai) training in which the algorithm pods at the sites talk to each other.

> **Warning:** the relay and the gateway use plain TCP with no authentication. Use them only in a lab.

## The problem

In vantage6 5.x, an algorithm pod talks only to its own node. All data between organizations goes through HQ, as task input and task results. So algorithms that need a live connection between sites, such as Flower, cannot run.

## The approach

A site must not open an inbound port, for security reasons. In the current version (v5) a node only connects outbound to HQ, and n2n keeps this rule. So the PoC adds a **relay** at the hub, next to HQ, and a **gateway** next to each node.

**Each gateway connects outbound to the relay, and the relay joins the connections of two sites into one stream. So the algorithm pods at two sites can talk to each other. The node opens the n2n ports of a job when it starts a run, and closes them when the job ends.**

## Not in the PoC ⚠️

- Credentials from HQ. The gateway has no proof of which job it serves, so the relay accepts any gateway.
- Separate clusters. The tests run all sites in one Kubernetes cluster, in a `v6 sandbox` on minikube.

## Source code

| Code | Where |
|---|---|
| vantage6 with n2n | fork `rvhonorato/vantage6`, branch `feat/n2n`, at [`ae4e868`](https://github.com/rvhonorato/vantage6/commit/ae4e868) (based on vantage6 5.2.0) |
| Flower algorithm | this repository, at [`f930aac`](https://github.com/rvhonorato/v6-n2n-flwr/commit/f930aac) |

The source links in this book point to these commits.

## Where to start

- **Everyone:** [Architecture](./overview/architecture.md).
- **Algorithm developers:** [Using the Flower framework in vantage6](./overview/flower.md).
- **Hub and site administrators:** [Configure n2n](./changes.md).
- **vantage6 developers:** the pages under "Changes in vantage6", starting with the [Summary](./changes.md).
