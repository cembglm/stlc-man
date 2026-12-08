# Restricted SSH transport

Configure the actual endpoint locally. Set `IFARLAB_RESTRICTED_SSH_HOST` to its hostname or IP so the legacy SSH execution adapter rejects that destination. The restricted transport takes the endpoint, account, identity, and verified known-hosts file as explicit arguments.

```console
python scripts/ifarlab_transport.py --host restricted.example.invalid --user example --identity /path/to/private-key --known-hosts /path/to/known_hosts submit CODE.py CODE.manifest.json
```

Use the `mutant` subcommand with a mutant request JSON file. Obtain the host key from the deployment operator through a trusted channel before making a connection. The transport enforces strict SSH host-key verification.

The canonical bundle and local deployment evidence are separate from the source code. Supply the approved bundle and local configuration for your environment before relying on the readiness report.
