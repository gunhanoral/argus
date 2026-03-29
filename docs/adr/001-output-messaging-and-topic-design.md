# ADR-001: Output Messaging and Topic Design

- **Status:** Proposed
- **Date:** 2026-03-28
- **Context:** Argus needs to publish collected telemetry to a message broker so that downstream processors can consume, transform, and re-publish data in a chained pipeline.

## Decision Drivers

- Users must be able to apply **multiple chained processors** to outputs (pipeline model).
- Streams must be identifiable by **arbitrary tags/labels** (e.g., device role, vendor, location, fabric).
- Processors should be **easy to author**, preferably as standalone Telegraf instances.
- Topic names must be **structured** so that processors can subscribe to relevant subsets without custom application logic.
- Each device must be **individually identifiable** in the topic namespace.

## Decision

### 1. Message Broker

**NATS** is the primary internal message bus. Its hierarchical subject naming with wildcard support (`*` for single-level, `>` for multi-level) is a natural fit for the routing model described below.

**Kafka** may be added later as an optional external sink for persistence, replay, and integration with existing data platforms.

### 2. Topic Naming Convention

All topics follow a dot-separated hierarchical structure with four segments:

```
argus.{stage}.{device_name}.{method}
```

| Segment       | Description                                                                 | Examples                                      |
|---------------|-----------------------------------------------------------------------------|-----------------------------------------------|
| `argus`       | Fixed prefix, namespaces all Argus traffic                                  | `argus`                                       |
| `stage`       | Processing stage; advances through the pipeline                             | `raw`, `normalized`, `enriched`               |
| `device_name` | The device's `name` field (human-readable, unique within an Argus instance) | `router01`, `switch05`                        |
| `method`      | Collection method                                                           | `gnmi`, `snmp`, `ping`, `dns`, `http`, `ssh`  |

**Examples:**

| Scenario                                  | Topic                              |
|-------------------------------------------|------------------------------------|
| Raw gNMI data from router01               | `argus.raw.router01.gnmi`          |
| Raw SNMP data from switch05               | `argus.raw.switch05.snmp`          |
| Normalized gNMI data from router01        | `argus.normalized.router01.gnmi`   |
| Enriched ping results from router01       | `argus.enriched.router01.ping`     |

**NATS wildcard subscription examples:**

| Intent                                   | Subject filter              |
|------------------------------------------|-----------------------------|
| All raw data                             | `argus.raw.>`               |
| All data from router01, any stage        | `argus.*.router01.>`        |
| All raw gNMI data, any device            | `argus.raw.*.gnmi`          |
| All enriched data                        | `argus.enriched.>`          |

### 3. Two-Layer Filtering Model

**Layer 1 — Topic name (coarse, structural):** Processors subscribe to topic patterns for broad selection. The fixed four-segment hierarchy covers stage, device, and method.

**Layer 2 — Labels in payload (fine, arbitrary):** Every message carries an open-ended `labels` dictionary. Processors use Telegraf's `tagpass`/`tagdrop` directives (or equivalent filtering) to select messages based on any label value.

This separation keeps topic names simple and stable while allowing unlimited filtering dimensions without schema changes.

#### Why two layers?

Topic-level filtering is **pre-delivery** — the broker only sends messages to matching subscribers. Label-based filtering is **post-delivery** — the message arrives, the processor inspects it, then drops it if it doesn't match.

At Argus's expected scale (tens to hundreds of devices), post-delivery filtering via labels is efficient enough. The topic structure provides the coarse-grained routing that matters most: stage (prevents processing loops), device (natural partition key), and method (fundamentally different data shapes).

### 4. Label Hierarchy and Merging

Labels are defined at three levels and merged at publish time using dict merge semantics (more specific wins):

```
Global labels  →  Device labels  →  Stream labels
```

- **Global labels** (`ArgusConfig.global_labels`): Apply to every message from the Argus instance. Example: `environment: production`, `region: emea`.
- **Device labels** (`DeviceConfig.labels`): Apply to every message from a specific device. Example: `device_role: core_router`, `location: london`.
- **Stream labels** (on `gNMIPath.labels`, `SNMPQuery.labels`, etc.): Apply to messages from a specific collection stream. Example: `interface_role: uplink`, `data_type: counters`.

Merge order: `global_labels | device.labels | stream.labels` (Python dict merge — right side wins on key conflicts).

**Example configuration:**

```yaml
global_labels:
  environment: production
  region: emea

devices:
  - name: router01
    host: 10.0.0.1
    vendor: cisco_iosxe
    labels:
      device_role: core_router
      location: london
      device_model: modelname01
      fabric: fabricname01
      fabric_type: thirdpartydevices
      pod: "4"

    gnmi:
      host: 10.0.0.1
      port: 57400
      paths:
        - path: /interfaces/interface/state/counters
          operation: subscribe
          interval: 10
          stream_name: interface_counters
          labels:
            interface_role: uplink
            data_type: counters
```

**Merged label set in the published message:**

```json
{
  "environment": "production",
  "region": "emea",
  "device_role": "core_router",
  "location": "london",
  "device_model": "modelname01",
  "fabric": "fabricname01",
  "fabric_type": "thirdpartydevices",
  "pod": "4",
  "interface_role": "uplink",
  "data_type": "counters"
}
```

### 5. Stream Naming

Each collection item (gNMI path, SNMP query, ping target, etc.) may define a `stream_name` field. If omitted, Argus derives a default:

| Method | Default derivation                                         | Example                                              |
|--------|------------------------------------------------------------|------------------------------------------------------|
| gNMI   | Slugified XPath                                            | `/interfaces/interface/state/counters` → `interfaces_state_counters` |
| SNMP   | OID name if resolvable, else dotted OID with dots replaced | `1.3.6.1.2.1.1.3` → `sysUpTime`                     |
| Ping   | `reachability`                                             | `reachability`                                       |
| DNS    | `dns_{record_type}_{name}`                                 | `dns_a_example_com`                                  |
| HTTP   | Slugified URL path                                         | `/api/v1/health` → `api_v1_health`                   |
| SSH    | Slugified command                                          | `show ip bgp summary` → `show_ip_bgp_summary`        |

#### Device-level stream name suffix

`DeviceConfig.stream_name_suffix` is appended (with a hyphen `-` as joiner) to every stream name from that device. This allows injecting contextual information into all stream names without repeating it on each path/query.

If `stream_name_suffix` is null or empty, nothing is appended.

Example: device has `stream_name_suffix: "core"`, path has `stream_name: "interface_counters"` → effective stream in the payload: `interface_counters-core`.

With the simplified four-segment topic structure, the stream name lives in the message payload (not in the topic). This means `stream_name_suffix` has no broker character restrictions, but we still enforce the safe character set (see [Character Restrictions](#7-character-restrictions-and-validation)) for consistency and forward compatibility.

### 6. Message Payload Structure

Every message published by Argus carries this envelope:

```json
{
  "device_id": "550e8400-e29b-41d4-a716-446655440000",
  "device_name": "router01",
  "vendor": "cisco_iosxe",
  "method": "gnmi",
  "stream": "interface_counters-core",
  "stage": "raw",
  "labels": {
    "environment": "production",
    "region": "emea",
    "device_role": "core_router",
    "location": "london",
    "device_model": "modelname01",
    "fabric": "fabricname01",
    "fabric_type": "thirdpartydevices",
    "pod": "4",
    "interface_role": "uplink",
    "data_type": "counters"
  },
  "timestamp": "2026-03-28T10:30:00Z",
  "data": {
    "interface": "GigabitEthernet0/0/0",
    "in_octets": 123456789,
    "out_octets": 987654321
  }
}
```

- **Fixed top-level fields** (`device_id`, `device_name`, `vendor`, `method`, `stream`, `stage`, `timestamp`): Always present, well-known schema.
- **`labels`**: Open-ended `dict[str, str]` for arbitrary user-defined metadata.
- **`data`**: The actual collected payload, structure varies by method.

### 7. Character Restrictions and Validation

NATS and Kafka impose different character restrictions on topic/subject names. Argus enforces the safe intersection to ensure compatibility with both brokers.

#### Broker constraints

| Constraint         | NATS Subjects                                                                 | Kafka Topics                                      |
|--------------------|-------------------------------------------------------------------------------|----------------------------------------------------|
| Allowed characters | Alphanumeric, `.` (separator), `-`, `_`, most printable ASCII                 | Alphanumeric, `.`, `_`, `-` only                   |
| Reserved           | `.` (token separator), `*` and `>` (wildcards), spaces, tabs, newlines        | `__` prefix (Kafka internals), `.` and `..` as full names |
| Max length         | ~256 characters (recommended)                                                  | **249 characters** (hard limit)                     |
| Other gotchas      | No leading/trailing `.`, no consecutive `..`                                   | Avoid mixing `.` and `_` (internal metric collision risk) |

#### Safe character set

For any user-defined value that could appear in a topic segment (`device_name`, `stream_name`, `stream_name_suffix`):

| Rule                          | Reason                                                    |
|-------------------------------|-----------------------------------------------------------|
| Only `[a-zA-Z0-9_-]` allowed | Safe intersection of NATS and Kafka                       |
| No `.`                        | Would create unintended sub-segments in NATS              |
| No `*` or `>`                 | NATS wildcard characters                                  |
| No spaces or whitespace       | Forbidden in both brokers                                 |
| Max 60 characters per segment | With 4 segments + prefix, worst case stays well under 249 |
| Non-empty                     | Both brokers require non-empty names                      |

For **label keys and values** (which live inside the JSON payload, never in the topic), there are no broker-imposed restrictions. However, sticking to `[a-zA-Z0-9_-]` for label keys is recommended for compatibility with Telegraf tag names.

Argus must validate these constraints at configuration load time and reject invalid values with clear error messages.

### 8. Processing Pipeline

Processors are standalone Telegraf instances, each with a single-purpose configuration. Each processor:

1. **Subscribes** to a topic pattern at a given stage.
2. **Filters** on labels using `tagpass`/`tagdrop`.
3. **Transforms** the data using Telegraf processor plugins.
4. **Publishes** to the next stage, preserving or modifying labels.

The `stage` segment in the topic is what enables chaining without loops. No central orchestrator is needed — processors are fully decoupled and communicate only through the broker.

```
Argus → argus.raw.*.* → [Processor A] → argus.normalized.*.* → [Processor B] → argus.enriched.*.*
```

**Example: Telegraf processor for London core routers:**

```toml
[[inputs.nats_consumer]]
  servers = ["nats://localhost:4222"]
  subjects = ["argus.raw.>"]
  data_format = "json_v2"

  [[inputs.nats_consumer.json_v2]]
    [[inputs.nats_consumer.json_v2.tag]]
      path = "labels.device_role"
    [[inputs.nats_consumer.json_v2.tag]]
      path = "labels.location"
    [[inputs.nats_consumer.json_v2.tag]]
      path = "labels.vendor"
    [[inputs.nats_consumer.json_v2.tag]]
      path = "device_name"
    [[inputs.nats_consumer.json_v2.tag]]
      path = "method"
    [[inputs.nats_consumer.json_v2.tag]]
      path = "stream"

  [inputs.nats_consumer.tagpass]
    device_role = ["core_router"]
    location = ["london"]

[[processors.rename]]
  [[processors.rename.replace]]
    field = "openconfig-interfaces:counters/in-octets"
    dest  = "in_octets"

[[outputs.nats]]
  servers = ["nats://localhost:4222"]
  subject = 'argus.normalized.{{ .Tag "device_name" }}.{{ .Tag "method" }}'
```

**Example: Telegraf processor filtering by fabric and pod:**

```toml
[[inputs.nats_consumer]]
  servers = ["nats://localhost:4222"]
  subjects = ["argus.raw.>"]
  data_format = "json_v2"

  [[inputs.nats_consumer.json_v2]]
    [[inputs.nats_consumer.json_v2.tag]]
      path = "labels.fabric"
    [[inputs.nats_consumer.json_v2.tag]]
      path = "labels.pod"

  [inputs.nats_consumer.tagpass]
    fabric = ["fabricname01"]
    pod = ["4"]
```

### 9. Model Changes Required

**New fields on existing models:**

- `Device`: add `vendor: Optional[str]`, `labels: dict[str, str]`, `stream_name_suffix: Optional[str]`
- `gNMIPath`: add `stream_name: Optional[str]`, `labels: dict[str, str]`
- `SNMPQuery`: add `stream_name: Optional[str]`, `labels: dict[str, str]`
- `PingConfig`: add `stream_name: str` (default `"reachability"`), `labels: dict[str, str]`
- `DNSConfig`: add `stream_name: Optional[str]`, `labels: dict[str, str]`
- `HTTPConfig`: add `stream_name: Optional[str]`, `labels: dict[str, str]`
- `SSHConfig`: add `stream_name: Optional[str]`, `labels: dict[str, str]`

All `stream_name`, `stream_name_suffix`, and `device_name` fields must be validated against the safe character set `[a-zA-Z0-9_-]` with a max length of 60 characters.

**New models:**

- `BrokerConfig`: `type` (`nats` | `kafka`), `servers`, `topic_prefix` (default `"argus"`), `credentials`
- `ArgusConfig`: `global_labels: dict[str, str]`, `broker: BrokerConfig`, `devices: List[DeviceConfig]`

## Rejected Alternatives

### Six-segment topic structure

An earlier design used six segments:

```
argus.{stage}.{vendor}.{device_name}.{method}.{stream}
```

This was rejected because:

- **`vendor` in the topic is redundant with labels.** It's a device attribute, not a structural concern. Processors that need vendor-based filtering can use `tagpass` on the `vendor` label. At Argus's expected scale, the post-delivery filtering cost is negligible.
- **`stream` in the topic is too granular.** Most processors work on all streams from a method, not one specific stream. Putting it in the topic would force processors to use multi-level wildcards for common subscription patterns.
- **More segments = more rigidity.** Adding or removing a structural dimension later would be a breaking change to all topic subscriptions. Four segments covers the dimensions that matter for routing; everything else is metadata.

### Encoding all metadata in the topic

Considered encoding dimensions like `device_role`, `location`, `fabric`, and `pod` directly into the topic name. Rejected because:

- The set of useful metadata dimensions is open-ended and varies per deployment.
- Topic names would become extremely long and unwieldy.
- Any new dimension would require a topic structure migration.
- Labels in the payload with `tagpass`/`tagdrop` handle this cleanly without structural changes.

### Kafka as the primary broker

Kafka was considered as the primary internal bus. Rejected in favor of NATS because:

- Kafka topic names are flat — no hierarchical wildcard support. Subscribers must use regex patterns, which are less expressive and harder to reason about than NATS `*`/`>` wildcards.
- Kafka's strength (durable log, replay, partitioning) is more relevant for external consumers than for the internal processing pipeline.
- NATS is operationally simpler (single binary, no ZooKeeper/KRaft dependency).
- Kafka remains available as an optional external sink for persistence and integration use cases.

## Consequences

### Positive

- **Unlimited filtering dimensions** without topic name changes — new labels require zero code changes.
- **Decoupled pipeline** — processors are independent Telegraf instances that can be added, removed, or reordered without modifying Argus.
- **Native NATS wildcard support** makes subscription patterns expressive and efficient.
- **Three-tier label merging** reduces repetition in configuration while allowing per-stream overrides.
- **Telegraf `tagpass`/`tagdrop`** is a proven, well-documented mechanism for tag-based filtering.
- **Simple topic structure** (four segments) is easy to reason about and unlikely to need breaking changes.

### Negative

- **Label-based filtering is post-delivery.** A processor subscribed to `argus.raw.>` receives all raw messages even if it only cares about `location: london`. Acceptable at expected scale but may need revisiting if Argus manages thousands of high-throughput devices.
- **NATS as primary broker** means Kafka users need a bridge or dual-publish setup. The `BrokerConfig` abstraction supports this but adds operational complexity.

### Risks

- **Device name uniqueness** is assumed within an Argus instance. Duplicate device names would cause topic collisions. Argus must validate uniqueness at configuration load time.
- **Label key consistency** depends on user discipline. Misspelling `device_role` as `deviceRole` would silently bypass filters. Future improvement: a recommended label schema or validation against a configurable allow-list.
