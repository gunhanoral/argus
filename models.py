from pydantic import BaseModel, Field
from typing import List, Literal, Optional
from uuid import uuid4, UUID

class Device(BaseModel):
    id: UUID = Field(default_factory=uuid4, description="The ID of the device")
    name: str = Field(..., description="The name of the device")
    description: Optional[str] = Field(None, description="The description of the device")
    host: str = Field(..., description="Default host of the device")
    username: Optional[str] = Field(None, description="Default username of the device")
    password: Optional[str] = Field(None, description="Default password of the device")
    insecure: bool = Field(False, description="Default insecure of the device")

class gNMIPath(BaseModel):
    name: Optional[str] = Field(None, description="Model name")
    path: str = Field(..., description="Model path")
    operation: Literal["get", "subscribe"] = Field(..., description="Model operation")
    interval: Optional[int] = Field(None, description="Model interval in seconds")
    timeout: Optional[int] = Field(None, description="Model timeout in seconds")

class gNMIConfig(BaseModel):
    paths: List[gNMIPath] = Field(..., description="List of gNMI paths")
    host: str = Field(..., description="gNMI host")
    port: int = Field(..., description="gNMI port")
    username: Optional[str] = Field(None, description="gNMI username")
    password: Optional[str] = Field(None, description="gNMI password")
    insecure: bool = Field(False, description="gNMI insecure")
    cert_path: Optional[str] = Field(None, description="gNMI cert path")
    key_path: Optional[str] = Field(None, description="gNMI key path")
    ca_path: Optional[str] = Field(None, description="gNMI ca path")
    cert_pem: Optional[str] = Field(None, description="gNMI cert pem")
    key_pem: Optional[str] = Field(None, description="gNMI key pem")
    ca_pem: Optional[str] = Field(None, description="gNMI ca pem")


class SNMPQuery(BaseModel):
    name: Optional[str] = Field(None, description="Optional label for this query")
    oid: str = Field(..., description="Dotted OID string")
    operation: Literal["get", "get_next", "walk", "bulk_walk"] = Field(
        ..., description="Read-only SNMP operation (no SET)"
    )
    timeout: Optional[int] = Field(None, description="Per-query timeout override in seconds")
    max_repetitions: Optional[int] = Field(
        None, description="For bulk_walk, SNMP max-repetitions per request"
    )


class SNMPConfig(BaseModel):
    queries: List[SNMPQuery] = Field(..., description="SNMP read queries")
    host: str = Field(..., description="SNMP agent host")
    port: int = Field(161, description="SNMP port")
    version: Literal["v2c", "v3"] = Field(..., description="SNMP version")
    community: Optional[str] = Field(None, description="SNMPv2c community string")
    username: Optional[str] = Field(None, description="SNMPv3 security name")
    auth_protocol: Optional[
        Literal["none", "md5", "sha", "sha224", "sha256", "sha384", "sha512"]
    ] = Field(None, description="SNMPv3 authentication protocol")
    auth_password: Optional[str] = Field(None, description="SNMPv3 authentication passphrase")
    priv_protocol: Optional[Literal["none", "des", "aes", "aes192", "aes256"]] = Field(
        None, description="SNMPv3 privacy protocol"
    )
    priv_password: Optional[str] = Field(None, description="SNMPv3 privacy passphrase")
    context_name: Optional[str] = Field(None, description="SNMPv3 context name")
    engine_id: Optional[str] = Field(None, description="SNMPv3 authoritative engine ID (hex)")
    timeout: Optional[int] = Field(None, description="Default timeout in seconds")
    retries: Optional[int] = Field(None, description="Retry count")


class PingConfig(BaseModel):
    host: str = Field(..., description="Target host or address to ping")
    count: int = Field(4, description="Number of probes")
    interval: float = Field(1.0, description="Seconds between probes")
    timeout: Optional[float] = Field(None, description="Per-probe timeout in seconds")
    packet_size: Optional[int] = Field(None, description="Payload size in bytes")
    ttl: Optional[int] = Field(None, description="IP time-to-live")
    source: Optional[str] = Field(None, description="Source / bind address")


class DNSConfig(BaseModel):
    nameserver: str = Field(..., description="DNS server to query")
    name: str = Field(..., description="FQDN or name to resolve")
    record_type: Literal["A", "AAAA", "CNAME", "MX", "NS", "PTR", "SOA", "SRV", "TXT"] = Field(
        ..., description="DNS record type"
    )
    port: int = Field(53, description="DNS server port")
    timeout: Optional[float] = Field(None, description="Query timeout in seconds")
    tcp: bool = Field(False, description="Use TCP instead of UDP")


class HTTPConfig(BaseModel):
    url: str = Field(..., description="Request URL")
    method: Literal["GET", "HEAD", "POST"] = Field(..., description="HTTP method")
    headers: Optional[dict[str, str]] = Field(None, description="Request headers")
    query_params: Optional[dict[str, str]] = Field(None, description="Query string parameters")
    body: Optional[str] = Field(None, description="Request body (e.g. for POST)")
    commands: Optional[List[str]] = Field(
        None,
        description="Optional command strings for the executor to map into the request (e.g. query or body)",
    )
    timeout: Optional[float] = Field(None, description="Request timeout in seconds")
    verify_tls: bool = Field(True, description="Verify TLS certificates")
    follow_redirects: bool = Field(True, description="Follow HTTP redirects")


class SSHConfig(BaseModel):
    host: str = Field(..., description="SSH server host")
    port: int = Field(22, description="SSH port")
    username: str = Field(..., description="SSH username")
    password: Optional[str] = Field(None, description="SSH password")
    private_key_path: Optional[str] = Field(None, description="Path to private key file")
    public_key_path: Optional[str] = Field(None, description="Path to public key file")
    known_hosts_path: Optional[str] = Field(None, description="Path to known_hosts file")
    strict_host_key_checking: bool = Field(True, description="Enforce known_hosts verification")
    platform: Optional[Literal["arista_eos", "cisco_iosxe", "cisco_nxos"]] = Field(
        None, description="scrapli network driver platform"
    )
    commands: List[str] = Field(
        ...,
        min_length=1,
        description="Remote commands to run; stdout/stderr are the collected data",
    )
    timeout: Optional[float] = Field(None, description="Session/command timeout in seconds")
    connect_timeout: Optional[float] = Field(None, description="TCP connect timeout in seconds")
    environment: Optional[dict[str, str]] = Field(
        None, description="Environment variables for the remote session"
    )


class DeviceConfig(Device):
    gnmi: Optional[gNMIConfig] = Field(None, description="gNMI monitoring")
    snmp: Optional[SNMPConfig] = Field(None, description="SNMP monitoring")
    ping: Optional[List[PingConfig]] = Field(None, description="ICMP reachability checks")
    dns: Optional[List[DNSConfig]] = Field(None, description="DNS resolution checks")
    http: Optional[List[HTTPConfig]] = Field(None, description="HTTP checks")
    ssh: Optional[List[SSHConfig]] = Field(None, description="SSH command checks")