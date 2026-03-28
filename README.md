# Argus

Argus is a **network monitoring** project. It is intended to orchestrate and wrap proven collectors—**gNMIc**, **Telegraf**, and in the future **custom Python programs**—so you can observe network devices from one coherent place.

## Goals

- **Monitor network devices** using multiple probe types (see [Supported connection methods](#supported-connection-methods)).
- **Discover or load device inventory** from:
  - **Files** (static or generated definitions)
  - **Nautobot**, **NetBox**, or **InfraHub** (planned)
- **Publish gathered telemetry** to messaging systems—**NATS** and/or **Kafka** (planned).

The codebase is early; models and layout will evolve as wiring to gNMIc, Telegraf, inventory sources, and brokers is implemented.

## Project layout

| Item | Role |
|------|------|
| `models.py` | Pydantic models for devices and per-method monitoring configuration |
| `main.py` | Application entry point (placeholder) |

Dependencies are declared in `pyproject.toml` (Python ≥ 3.14, Pydantic).

## Supported connection methods

Configuration shapes live in `models.py`. A full device is represented by `DeviceConfig`, which extends a base `Device` with optional blocks for each method.

### Base device (`Device`)

Common fields: identity (`id`, `name`, `description`), default `host`, optional `username` / `password`, and `insecure` for TLS behavior where applicable.

### gNMI (`gNMIConfig`)

- **Paths**: each path has an XPath, `operation` of `get` or `subscribe`, and optional `interval`, `timeout`, and label.
- **Target**: `host`, `port`.
- **Auth / TLS**: username/password; `insecure`; file paths or PEM strings for cert, key, and CA.

### SNMP (`SNMPConfig`)

- **Queries**: dotted OIDs with `operation` `get`, `get_next`, `walk`, or `bulk_walk` (read-only; no SNMP SET).
- **Agent**: `host`, `port` (default 161).
- **SNMPv2c**: `community`.
- **SNMPv3**: security name, optional auth/privacy protocols and passphrases (`md5`, `sha`, `sha224`, … / `des`, `aes`, …), context, engine ID, timeouts, retries.

### ICMP (`PingConfig`)

Reachability: `host`, probe `count`, `interval`, optional timeout, packet size, TTL, source address.

### DNS (`DNSConfig`)

Resolve against a `nameserver`: FQDN, record type (`A`, `AAAA`, `CNAME`, `MX`, `NS`, `PTR`, `SOA`, `SRV`, `TXT`), port, timeout, TCP vs UDP.

### HTTP (`HTTPConfig`)

`GET`, `HEAD`, or `POST` to a URL; optional headers, query params, body; optional `commands` for executor mapping; TLS verify, redirects, timeout.

### SSH (`SSHConfig`)

SSH to `host` with password and/or key paths, `known_hosts`, strict host key checking.

- **Platforms** (scrapli drivers): `arista_eos`, `cisco_iosxe`, `cisco_nxos`.
- **Collection**: list of remote `commands`; stdout/stderr are the monitored payload. Optional session/connect timeouts and environment.

### Combining methods on one device

`DeviceConfig` allows any subset of: `gnmi`, `snmp`, `ping`, `dns`, `http`, and `ssh` (the list-based methods support multiple targets per device).

## Development

```bash
uv sync
python main.py
```

---

*Argus* (Ἄργος) — the many-eyed watchman. This project aims to keep a steady eye on the network.
