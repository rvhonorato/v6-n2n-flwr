# v6-n2n-flwr

A vantage6 algorithm that runs Flower FedAvg (a linear model on synthetic data) through the vantage6 n2n relay. It is a proof of concept for node-to-node (n2n) connections.

- The central task `train` starts a Flower SuperLink, and creates a `supernode` subtask at each other organization.
- The SuperNodes connect to the SuperLink through the n2n gateways of their nodes and the relay at the hub.

## Image

Start the GitHub Actions workflow `image` by hand (Actions > image > Run workflow). It builds the latest commit of the selected branch and pushes it to `ghcr.io/<owner>/v6-n2n-flwr:<short sha>` (7 characters, for example `1a2b3c4`).


## Documentation

`docs/` is an mdBook. It tells what the n2n PoC changes in vantage6, with this algorithm as the example. Build it locally:

```sh
mdbook-mermaid install docs/
mdbook serve docs
```

The workflow `docs` publishes it to GitHub Pages on a push to `main` that changes `docs/`.
