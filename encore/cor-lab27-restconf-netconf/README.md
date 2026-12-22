# Programmability Lab: YANG, JSON, RESTCONF, NETCONF and Python

## Credits

This lab is based on "LAB27 - Programmabilità: YANG, JSON, RESTCONF, NETCONF e Python" from the ENCOR Hands-On v1.0 course material by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

**This lab has no containerlab topology, because the container image used in the other labs doesn't support RESTCONF and NETCONF.** That image is Cisco IOL, which only runs the IOS process. RESTCONF and NETCONF need other processes of a full IOS XE system, like `nginx`, `ncsshd` and `confd` (see [Task 1](#task-1-check-that-the-router-is-ready)), and IOL doesn't have them.

The PDF solves this with a Catalyst 8000V virtual machine in GNS3. Here the router is a **Catalyst 8000V hosted by Cisco**, in the [Cisco DevNet Sandbox](https://devnetsandbox.cisco.com): it isn't a local node, and it's reached over the Internet. The Python code runs on a PC or on Google Colab.

![A PC or Google Colab reaches the Catalyst 8000V of the DevNet Sandbox with RESTCONF, NETCONF and SSH](images/restconf-netconf_lab_topology.png)

| PDF | Here |
|---|---|
| C8KV, a VM in GNS3 | `devnetsandboxiosxec8k.cisco.com`, IOS XE 17.15.4c |
| `admin` / `ENCOR-2026` | credentials generated for each user when the sandbox is launched |
| the router is configured by hand | RESTCONF and NETCONF are already enabled |

The Always-On sandbox is managed by Cisco and **shared**: other people use the same router at the same time, and it can't be rebuilt like a containerlab node when something is broken. The scripts only touch their own loopback, and delete it at the end.

### What was done

| Task | Status |
|---|---|
| 1. Check that the router is ready | done on the router |
| A. Read a JSON payload | done, on paper |
| B. RESTCONF with curl | **not run**: studied from the PDF |
| C. RESTCONF with Python | **not run**: script written, results taken from the PDF |
| D. NETCONF with ncclient | **not run**: script written, results taken from the PDF |

RESTCONF couldn't be used because the HTTPS server of the Cisco sandbox had a certificate problem, described in [Troubleshooting](#troubleshooting-restconf-is-enabled-but-https-fails). The final challenge wasn't attempted. The logic of `restconf_lab.py` was only tested against a small fake server on the PC, and `netconf_lab.py` has never talked to a real NETCONF server.

## Language, model, encoding, protocol

These words are easy to mix up. Each one is a different layer:

| Layer | What it does | Examples |
|---|---|---|
| Language | is used to write the models | YANG (RFC 7950) |
| Model | says which data exist, and their structure | `ietf-interfaces`, `Cisco-IOS-XE-native` |
| Encoding | writes the data as text | XML, JSON |
| Protocol | carries the data and defines the operations | NETCONF (RFC 6241), RESTCONF (RFC 8040) |

YANG itself doesn't travel on the network. What travels is XML or JSON that follows the structure of a YANG model.

### Reading a YANG tree

```
module: ietf-interfaces
  +--rw interfaces
     +--rw interface* [name]
        +--rw name           string
        +--rw description?   string
        +--rw type           identityref
        +--rw enabled?       boolean
        +--ro oper-status    enumeration
```

- A **container** (`interfaces`) groups other nodes. A **list** (`interface*`) has many entries, each one identified by its key (`[name]`). A **leaf** is a single value, a **leaf-list** a series of simple values.
- `rw` is configuration, `ro` is state and can only be read.
- `?` is an optional node.

A module can add nodes to another one with `augment`. `ietf-ip` does it to add the IPv4 addresses to `ietf-interfaces`, and that's why the prefix `ietf-ip:` appears in the middle of the data.

### Standard and native models

The same interface can be reached with two models:

| | `ietf-interfaces` | `Cisco-IOS-XE-native` |
|---|---|---|
| Written by | IETF, for every vendor | Cisco, only for IOS XE |
| Covers | interfaces | almost the whole running-config, but no state |
| Path | `ietf-interfaces:interfaces/interface=GigabitEthernet1` | `Cisco-IOS-XE-native:native/interface/GigabitEthernet=1` |
| Interface shut down | `"enabled": false` | the `shutdown` node is present |

They are two views of the same configuration: a change made with one is visible with the other. The path is different because the structure of the model is different, and the body changes with it. The state is in other modules, like `Cisco-IOS-XE-arp-oper`.

There is no need to learn the paths by heart. They can be found in the [YANG models on GitHub](https://github.com/YangModels/yang/tree/main/vendor/cisco/xe), or in the [IOS XE Swagger pages](https://ciscodevnet.github.io/cisco-ios-xe-openapi-swagger/). OpenAPI is only used there to document the API: RESTCONF doesn't need it.

## Task 1: check that the router is ready

```
lab_placide#show running-config | include restconf|netconf-yang|ip http
ip http server
ip http authentication aaa login-authentication default
ip http secure-server
netconf-yang
restconf
```

`restconf` needs `ip http secure-server`, because it works on HTTPS. `netconf-yang` opens its own SSH server on port 830. The PDF uses `ip http authentication local`, while here the users are checked by AAA.

```
lab_placide#show platform software yang-management process
confd            : Running
nesd             : Running
syncfd           : Running
ncsshd           : Running
dmiauthd         : Running
nginx            : Running
ndbmand          : Running
pubd             : Running
```

`nginx` is the web server that receives the RESTCONF requests, and `ncsshd` is the SSH server of NETCONF. `confd` is used by both. So if `nginx` stops, RESTCONF stops too, but NETCONF still works.

## Task A: read a JSON payload

```json
{
  "ietf-interfaces:interface": {
    "name": "GigabitEthernet2",
    "description": "verso la filiale",
    "type": "iana-if-type:ethernetCsmacd",
    "enabled": false,
    "ietf-ip:ipv4": {
      "address": [
        {"ip": "10.27.2.1", "netmask": "255.255.255.0"},
        {"ip": "10.27.20.1", "netmask": "255.255.255.0"}
      ]
    },
    "ietf-ip:ipv6": {}
  }
}
```

- There are **6 objects** (`{}`, the two addresses and the empty `ipv6` included), **1 array** (`[]`) and 12 key-value pairs.
- `enabled` is a **boolean**, and it's false: the interface is administratively down.
- The interface has two IPv4 addresses.

In Python an object becomes a dictionary and an array becomes a list, so the second address is:

```python
dati["ietf-interfaces:interface"]["ietf-ip:ipv4"]["address"][1]["ip"]
```

JSON only accepts double quotes, has no comma after the last element, and writes `true`, `false` and `null` in lower case. In Python they are `True`, `False` and `None`: writing `false` in the script gives a `NameError`.

## Task B: RESTCONF with curl

A RESTCONF request has a method, a URI, some headers and, when it writes, a body:

```
https://<host>/restconf/data/<module>:<container>/<list>=<key>/<leaf>
```

```bash
HOST=devnetsandboxiosxec8k.cisco.com
ACCEPT="Accept: application/yang-data+json"

# all the interfaces, then only one, then the hostname with the native model
curl -k -u <user> -H "$ACCEPT" https://$HOST/restconf/data/ietf-interfaces:interfaces
curl -k -u <user> -H "$ACCEPT" https://$HOST/restconf/data/ietf-interfaces:interfaces/interface=GigabitEthernet1
curl -k -u <user> -H "$ACCEPT" https://$HOST/restconf/data/Cisco-IOS-XE-native:native/hostname

# an interface that doesn't exist, with the status code
curl -k -u <user> -H "$ACCEPT" -w "%{http_code}\n" https://$HOST/restconf/data/ietf-interfaces:interfaces/interface=Loopback999
```

curl asks for the password, so it doesn't stay in the shell history. `-k` accepts the self-signed certificate. A `/` in the key must be written as `%2F`: `GigabitEthernet1%2F0%2F1`.

`Accept` is the format we want to receive, and `Content-Type` the format of the body we send. With `application/yang-data+xml` the same data arrive in XML, with the namespaces in place of the module prefixes.

The authentication is HTTP Basic: user and password are only encoded in Base64, not encrypted. HTTPS is what protects them.

### Methods and status codes

| Method | Goes to | What it does | Expected code |
|---|---|---|---|
| GET | the resource | reads | 200 |
| POST | the **parent** | creates, fails if it already exists | 201, or 409 |
| PUT | the resource | creates, or **replaces everything** | 201, or 204 |
| PATCH | the resource | merges only the fields sent | 204 |
| DELETE | the resource | deletes | 204 |

| Code | Meaning |
|---|---|
| 200 OK | success, with data in the response |
| 201 Created | the resource has been created |
| 204 No Content | success, without data in the response |
| 400 Bad Request | malformed request, for example wrong JSON |
| 401 Unauthorized | not authenticated: wrong user or password |
| 403 Forbidden | authenticated, but without the permissions |
| 404 Not Found | the resource doesn't exist |
| 405 Method Not Allowed | the resource doesn't support that method |
| 409 Conflict | the resource already exists |
| 500 Internal Server Error | error of the server |

The 4xx codes are errors of the client, the 5xx of the server.

## Task C: RESTCONF with Python

[`restconf_lab.py`](restconf_lab.py) lists the interfaces, then creates, modifies and deletes Loopback100. These are the expected codes, according to the PDF:

| Request | Code | Why |
|---|---|---|
| `GET .../interfaces` | 200 | the list of the interfaces |
| `POST .../interfaces` | 201 | Loopback100 is created |
| the same `POST` again | 409 | now it exists |
| `PATCH .../interface=Loopback100` | 204 | only the description changes |
| `DELETE .../interface=Loopback100` | 204 | deleted |
| `GET .../interface=Loopback100` | 404 | it isn't there anymore |

This line avoids an error with the interfaces that have no IPv4 address:

```python
ipv4 = intf.get("ietf-ip:ipv4", {}).get("address", [])
```

If the key is missing, the first `get` returns an empty dictionary and the second one an empty list, which counts as false in the `if`.

There are two differences from the PDF. The password is asked with `getpass`, instead of being written in the file. And if the first POST isn't a 201 the script stops, because on a shared router that loopback may belong to somebody else.

## Task D: NETCONF with ncclient

NETCONF uses SSH only as a transport. There is no CLI inside: client and server exchange XML messages. The session starts with a **hello**, where each side declares its **capabilities**, that is the protocol versions and the supported YANG modules. To see it without Python:

```bash
ssh -p 830 <user>@devnetsandboxiosxec8k.cisco.com -s netconf
```

[`netconf_lab.py`](netconf_lab.py) reads GigabitEthernet1, then creates and deletes Loopback101. The filter has the same structure as the YANG tree:

```xml
<filter>
  <interfaces xmlns="urn:ietf:params:xml:ns:yang:ietf-interfaces">
    <interface><name>GigabitEthernet1</name></interface>
  </interfaces>
</filter>
```

`xmlns` says which module the tags belong to, like the prefix in a RESTCONF URI. An empty tag selects a whole branch, while a tag with a value is a condition: here, only the interface with that name.

| Operation | What it does |
|---|---|
| `get-config` | reads only the configuration, from a datastore |
| `get` | reads configuration **and state**, so also `oper-status` |
| `edit-config` | changes a datastore |
| `lock` / `unlock` | keeps the other sessions from changing it |
| `commit` | applies the `candidate` datastore to `running` |

The PDF uses `edit-config` with its default behaviour, `merge`, which would also change an existing Loopback101. The script uses `operation="create"`, which fails if the interface is already there, and then removes it with `operation="delete"`.

## Troubleshooting: RESTCONF is enabled but HTTPS fails

The first GET, sent from Colab to the router in the Cisco sandbox, never got an HTTP status code:

```
SSLError: [SSL: TLSV1_ALERT_INTERNAL_ERROR] tlsv1 alert internal error
```

The alert comes from the router during the TLS handshake, before the credentials are sent. So the URI, the headers and the password can't be the reason, and `verify=False` doesn't help: it skips the check of the certificate, but the handshake must still succeed. `openssl s_client` gave the same error from the PC, with both TLS 1.2 and TLS 1.3, while ports 22 and 830 were open.

The next step was to look at the certificate used by the HTTPS server (output shortened):

```
lab_placide#show ip http server secure status
HTTP secure server status: Enabled
HTTP secure server port: 443
HTTP secure server TLS version:  TLSv1.3 TLSv1.2
HTTP secure server trustpoint: TP-self-signed-2996086467

lab_placide#show crypto pki trustpoints status
Trustpoint SLA-TrustPoint:
...
Trustpoint TP-SELF:
...
```

A **trustpoint** is the container where IOS keeps the keys and the certificates of an identity. The HTTPS server points to `TP-self-signed-2996086467`, but the router only has `SLA-TrustPoint` and `TP-SELF`. Very likely it has no certificate to present, and closes the connection.

The fix would be to use the trustpoint that exists, whose certificate is still valid:

```
ip http secure-trustpoint TP-SELF
no ip http secure-server
ip http secure-server
```

It was **not applied**, because the router belongs to Cisco and is shared with other users, so the cause isn't proven. The lesson is that `restconf` in the configuration and `nginx` in `Running` aren't enough: HTTPS also needs a valid certificate. NETCONF doesn't depend on it, because it uses the SSH keys.

## Notes

### NETCONF, RESTCONF and SNMP

| | NETCONF | RESTCONF | SNMP |
|---|---|---|---|
| Transport | SSH, TCP 830 | HTTPS, TCP 443 | UDP 161, traps on 162 |
| Data model | YANG | YANG | MIB, written in SMI |
| Encoding | XML | XML or JSON | binary (BER) |
| Resource | XML tags | URI | OID |
| Lock, candidate, commit | yes, candidate if enabled | no | no |

NETCONF and RESTCONF can both read and write. RESTCONF is simpler and works with any HTTP client, while NETCONF is safer for large changes, thanks to locks and transactions. SNMP can write too, but it's mostly used for monitoring: see the [diagnostics lab](../cor-lab20-diagnostica-syslog-snmp/).

### Northbound, southbound, east/west

The direction is seen from the controller, for example Catalyst Center:

- **northbound**: towards the applications, usually REST with JSON;
- **southbound**: towards the devices, with NETCONF, RESTCONF, gRPC, SNMP or the CLI;
- **east/west**: towards other controllers or systems of the same level, like ISE.

RESTCONF follows the REST style, but a controller uses it southbound. In this lab there is no controller: the scripts talk directly to the router.

### Tools with and without an agent

Ansible is **agentless**: it connects with SSH or an API and uses YAML files. Puppet and Chef normally use an **agent** on the device, which contacts a server.

### Security Group Tag (not in the PDF)

An SGT is a 16-bit number that identifies the **group** of a user or device, and is the base of Cisco TrustSec. The policies use the groups instead of the IP addresses, so they stay valid when a user moves. There are three steps:

1. **classification**: the tag is assigned, by ISE after the authentication or statically;
2. **propagation**: the tag travels inside the frame, or the IP-SGT mappings are sent with SXP;
3. **enforcement**: an SGACL permits or denies the traffic, normally near the destination.

In SD-Access the SGT is carried in the VXLAN header. The virtual networks (VRFs) give the macro-segmentation, the SGTs the micro-segmentation.

## Running the lab

1. Log in to the [DevNet Sandbox](https://devnetsandbox.cisco.com), and launch the Always-On sandbox of the Catalyst 8000V. The page of the sandbox shows the host and your credentials.
2. Check that `HOST` in the two scripts is the host of your sandbox.
3. Install the packages and run the scripts:

```bash
# from the cor-lab27-restconf-netconf directory
python3 -m venv venv
venv/bin/pip install -r requirements.txt

venv/bin/python restconf_lab.py
venv/bin/python netconf_lab.py
```

Both scripts ask for user and password. On Google Colab, run `!pip install ncclient` and paste the code in a cell. The sandboxes that must be reserved usually need a VPN, so they work from the PC but not from Colab.

If a script stops halfway, remove its loopback by hand:

```
no interface Loopback100
no interface Loopback101
```
