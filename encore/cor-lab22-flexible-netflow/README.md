# Flexible NetFlow Lab: record, exporter, monitor and sampler

## Credits

This lab is based on "LAB22 - Flexible NetFlow: record, exporter, monitor e sampler" from the ENCOR Hands-On v1.0 course material by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 6 Cisco IOL nodes. The network manager wants to know who uses the link between the branch and the data center, with which applications and how much. R1, the branch router, runs Flexible NetFlow: it collects the flows that come from the users, shows them locally and exports them to a collector in the data center.

![Flexible NetFlow lab topology](images/flexible-netflow_lab_topology.png)

- **Routing**: OSPF area 0 between R1 and R2. The user and data center LANs are passive interfaces.
- **Traffic**: H1 and H2 are users. SRV is the server they reach, with telnet (password `ENCOR`) and HTTP.
- **NetFlow**: everything is configured on R1. COLL only plays the collector: it receives the export packets on UDP 2055, but doesn't analyse them.

| Config file | Hostname | Role | Addresses | Mgmt IP |
|---|---|---|---|---|
| `configs/r1.cfg` | R1 | branch router, Flexible NetFlow | Lo0 10.0.0.1/32, Et0/1 10.22.1.1/24, Et0/2 10.22.12.1/24 | 172.20.20.10 |
| `configs/r2.cfg` | R2 | data center router | Lo0 10.0.0.2/32, Et0/1 10.22.12.2/24, Et0/2 10.22.2.1/24 | 172.20.20.20 |
| `configs/h1.cfg` | H1 | user | Et0/1 10.22.1.10/24 | 172.20.20.30 |
| `configs/h2.cfg` | H2 | user | Et0/1 10.22.1.20/24 | 172.20.20.40 |
| `configs/srv.cfg` | SRV | server (telnet, HTTP) | Et0/1 10.22.2.100/24 | 172.20.20.50 |
| `configs/coll.cfg` | COLL | NetFlow collector | Et0/1 10.22.2.200/24 | 172.20.20.60 |

In the course PDF every link is an 802.1Q subinterface of `Ethernet0/0`. Here they are physical interfaces, and the two LANs are Linux bridges created by containerlab (`br-cor22-v10`, `br-cor22-v20`):

| PDF | Here |
|---|---|
| `Ethernet0/0.10` (VLAN 10, users) | R1 `Et0/1`, H1 and H2 `Et0/1` |
| `Ethernet0/0.12` (R1–R2) | R1 `Et0/2` – R2 `Et0/1` |
| `Ethernet0/0.20` (VLAN 20, data center) | R2 `Et0/2`, SRV and COLL `Et0/1` |

containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. It isn't part of the exercise.

### What was done

The initial analysis and tasks A to D of the PDF. The final challenge was not configured, and is only mentioned in the [Notes](#notes). Two parts of the PDF don't work on this IOL image: the `cache` commands of the flow monitor, and the HTTP server of SRV. Both are explained where they come up.

## NetFlow in short

NetFlow doesn't save the packets. It keeps a summary of who talks to whom, how much and how. The unit is the **flow**: the set of packets that have the same values in the **key fields**. In traditional NetFlow the keys are seven: source and destination address, source and destination port, protocol, ToS and input interface. If even one of them changes, the packet belongs to another flow.

For every flow the router keeps an entry in the **cache**. The key fields are written once, when the flow is created. The **non-key fields** are only updated in the same entry: the byte and packet counters are summed, the timestamps record the first and the last packet, the TCP flags are accumulated (so you can see if there was a SYN or a FIN).

An entry leaves the cache, and is exported, when:

- **inactive timeout** (default 15 s): no packet for that time, so the flow is considered finished;
- **active timeout** (default 1800 s): the flow is still alive, but it's exported anyway, so a long transfer isn't seen by the collector only at its end;
- a TCP flow ends with FIN or RST;
- the cache is full, and the oldest entries have to make room.

What reaches the **collector** isn't the traffic, but one record per flow, with the keys and the collected fields. The collector stores and analyses them: top talkers, applications, capacity planning, anomalies like scans or DDoS. NetFlow only observes. It doesn't block or change anything: to act on the traffic you use other tools, like ACLs or QoS.

### Export versions

| Version | Format | Notes |
|---|---|---|
| NetFlow v5 | fixed | IPv4 only, predefined fields. Still very common |
| NetFlow v9 (RFC 3954) | template based | any combination of fields, IPv6, MPLS. Default of the IOS exporter |
| IPFIX (RFC 7011) | template based | the IETF standard derived from v9, version number 10 in the header, variable-length fields |

A **template** is the description of the fields that the data records contain: which fields, in which order, how long. The router sends it periodically, so a collector that has just started, or that has lost it, can decode the data again. v5 doesn't need templates, because its format is always the same, but for the same reason it can't carry fields chosen by you. That's why Flexible NetFlow exports with v9 or IPFIX.

NetFlow was born at Cisco, and the IETF took v9 as the base of IPFIX, which today is supported by many vendors. v5 and v9 only travel on UDP. IPFIX also allows TCP and SCTP, but on Cisco routers it normally uses UDP too.

### Flexible NetFlow

In traditional NetFlow the keys are fixed. Flexible NetFlow lets you choose both the key fields and the collected ones, and splits the configuration into reusable objects:

- **flow record**: which fields are keys (`match`) and which are collected (`collect`). There are predefined records, like `netflow ipv4 original-input`, that reproduce traditional NetFlow.
- **flow exporter**: where and how to export: destination, source, transport and port, version, template timeout.
- **flow monitor**: joins a record, one or more exporters and the cache parameters. It's the object you apply to an interface.
- **sampler**: looks at one packet every N, to reduce the load on fast interfaces.

A monitor is applied to an interface in one direction, `input` or `output`. On the same interface you can have more monitors, each with its own record.

## Initial state

Before any configuration, a telnet from H1 and a ping from H2 cross R1, but `show flow monitor` on R1 shows nothing. No monitor exists, so nothing is counted.

`show flow record` instead shows a long list: these are the predefined records of the system. `netflow ipv4 original-input` has the seven traditional keys (`tos`, `protocol`, source and destination address, source and destination port, `interface input`), plus `match flow sampler`. Among its collected fields there are also the source and destination AS, the next hop and the masks. The `peer` variants collect the AS of the BGP neighbor instead of the origin AS. The others are aggregation records, which group the traffic more coarsely (by prefix, by protocol and port...). A record is only a definition: it does nothing until a monitor uses it and the monitor is applied to an interface.

## Task A: flow record

Requirement: a flow is identified by source, destination, protocol, ports and input interface. For each flow R1 collects bytes, packets, output interface, and the time of the first and of the last packet.

```
! R1
flow record ENCOR-REC
 match ipv4 source address
 match ipv4 destination address
 match ipv4 protocol
 match transport source-port
 match transport destination-port
 match interface input
 collect interface output
 collect counter bytes long
 collect counter packets long
 collect timestamp sys-uptime first
 collect timestamp sys-uptime last
```

It is the traditional NetFlow key set without the ToS: six keys instead of seven. A new record starts empty, and needs at least one `match`, otherwise the router couldn't tell the flows apart. The addresses and the protocol are under `ipv4`, the ports under `transport`.

- **`long` counters** are 64 bits. A 32-bit counter wraps after about 4 GB, which on a fast link a long flow passes quickly, and the numbers become wrong.
- **The input interface is a key, the output interface is collected.** The monitor will be applied in input, where the input interface is known as soon as the packet arrives. The output interface is only known after the routing decision.
- **`sys-uptime` timestamps** are milliseconds since the router booted, not the time of day. The collector converts them using the uptime that the router sends in the export header.

![show flow record ENCOR-REC and show flow exporter ENCOR-EXP on R1](images/r1_flow_record_exporter.png)

IOS has reordered the fields: first the keys (with `protocol` at the top), then the collected fields. The order in which you type them doesn't matter. `Total field space: 45 bytes` is the size of each cache entry and of each exported record: the keys take 1 + 4 + 4 + 2 + 2 + 4 = 17 bytes, the collected fields 4 + 8 + 8 + 4 + 4 = 28. More fields mean more memory in the cache and more bandwidth for the export.

`No. of users: 1` is the number of monitors that use the record. Right after task A it was `0`: this counter is what blocks the change attempted in [task D](#modifying-a-record-in-use).

## Task B: flow exporter

Requirement: export with NetFlow v9 to COLL, UDP port 2055, from the address of Loopback0, sending the templates every 60 seconds.

```
! R1
flow exporter ENCOR-EXP
 destination 10.22.2.200
 source Loopback0
 transport udp 2055
 export-protocol netflow-v9
 template data timeout 60
```

`export-protocol netflow-v9` doesn't appear in the running-config, because v9 is already the default. The screenshot of [task A](#task-a-flow-record) also shows `show flow exporter ENCOR-EXP`: `Export protocol: NetFlow Version 9`, `Source IP address: 10.0.0.1`, `Destination Port: 2055`.

- **Loopback0 as source.** The collector recognizes the exporting router by the source address of the packets. A loopback is always up and always the same address, whichever physical interface the packets leave from. Loopback0 doesn't receive anything: it's only the source address.
- **Source Port** (`60302` here) is an ephemeral port chosen by the router. Only the destination port has to match the one the collector listens on.
- **`template data timeout 60`**: every 60 seconds the template, the description of all the fields of the record (keys and collected fields), is sent again. A collector that restarts can decode the data again within one minute.

## Task C: flow monitor and application

Requirement: monitor the traffic that enters from the user network, with an active timeout of 60 seconds and an inactive timeout of 15.

```
! R1
flow monitor ENCOR-MON
 record ENCOR-REC
 exporter ENCOR-EXP
!
interface Ethernet0/1
 ip flow monitor ENCOR-MON input
```

The traffic of H1 and H2 towards SRV **enters** R1 from `Et0/1`, so the monitor goes there in `input`. A monitor in `output` on `Et0/2` would also see that traffic, but it would measure something else: everything that leaves towards R2, also from other networks. It would also miss the user traffic sent elsewhere or dropped by R1.

### The cache commands on IOL

The PDF also configures the cache timeouts inside the monitor:

```
flow monitor ENCOR-MON
 cache timeout active 60
 cache timeout inactive 15
```

On this IOL image (IOS XE 17.18.2) the `cache` command doesn't exist. Inside `flow monitor` the only options are `collect`, `description`, `exporter`, `record` and `statistics`. On real routers (ISR, CSR, Catalyst 8000) the two commands are there, and they are the ones to remember for the exam. Here the monitor keeps the defaults: `Inactive Timeout: 15 secs`, which is already the value requested, and `Active Timeout: 1800 secs`, which can't be lowered to 60. For this lab it changes little, because the test flows are short and the inactive timeout closes them long before the active one.

Until the monitor is applied to an interface, `show flow monitor ENCOR-MON` shows the cache as `not allocated` and the exporter as `(inactive)`: the cache doesn't even exist in memory. After `ip flow monitor` they become `allocated` and active, and `show flow interface` shows `Ethernet0/1`, monitor `ENCOR-MON`, direction `Input`, `traffic(ip): on`.

### Reading the cache

The PDF generates traffic with `telnet 10.22.2.100 80` from H1, followed by a `GET /`, and with a ping from H2. On this IOL image the HTTP server of SRV refuses the connection (`% Connection refused by remote host`) even with `ip http server` configured, the same limit seen in [cor-lab07](../cor-lab07-pbr/README.md). For NetFlow it doesn't matter: the SYN of H1 still crosses R1 and creates a flow.

```
! H1
telnet 10.22.2.100 80
! H2
ping 10.22.2.100 repeat 500
```

![show flow monitor ENCOR-MON cache on R1, with the TCP flow to port 80 and the ICMP flow](images/r1_encor_mon_cache.png)

The default format of `show flow monitor ... cache` prints one block per flow. `cache format table` prints one line per flow, easier to read but more than 180 columns wide.

- **TCP flow to port 80**: `IP PROTOCOL: 6`, source port `32770` (ephemeral, chosen by H1), destination port `80`, `counter packets long: 1` and 52 bytes. It's the SYN alone (20 bytes of IP header plus 32 of TCP with options), so `timestamp first` and `timestamp last` are the same. Many flows of one packet towards different ports are what a port scan looks like in NetFlow.
- **ICMP flow**: all the 500 echo requests are a single flow, because they have the same keys. `counter packets long: 500`, 50000 bytes, about 300 ms between first and last packet.
- **ICMP in the port fields**: ICMP has no ports. The source port is `0`, and in the destination port the router writes type × 256 + code. The echo request is type 8, code 0: 8 × 256 = `2048`, `0x0800` in hexadecimal. For protocols without ports and without this convention (OSPF, GRE) both fields stay at 0.
- **Only one direction**: the answers of SRV (the RST and the echo replies) don't appear. They enter R1 from `Et0/2`, where no monitor is applied in input. To see them you would need a monitor in input on `Et0/2`, or in output on `Et0/1`.
- **`interface output: Et0/2`**: the collected field, filled after the routing decision.

The protocol numbers to remember: `1` ICMP, `6` TCP, `17` UDP. A telnet to port 23 would also be a single flow, because source, destination and ports stay the same for the whole session.

The entries stay in the cache only for 15 seconds after their last packet. That's why the show has to be run while the traffic runs, or right after.

### Statistics and export

![show flow monitor ENCOR-MON statistics and show flow exporter statistics on R1](images/r1_encor_mon_export_statistics.png)

- **`show flow monitor ENCOR-MON statistics`**: `Flows added: 17` and `Flows aged: 17`, all of them by `Inactive timeout (15 secs)`. Added are the flows created in the cache, aged the ones removed and exported. With the two numbers equal, the cache is now empty (`Current entries: 0`).
- **`show flow exporter statistics`**: `Successfully sent: 82` is the number of UDP packets sent to COLL. One packet can carry several flow records and templates, so this number doesn't match the flows. It also grows by itself, without traffic, every time the 60-second template refresh fires.
- **Client send statistics**: here the records are counted per monitor. ENCOR-MON has `Records added: 17` and `sent: 17`, the 17 aged flows. `Bytes added: 765` is 17 × 45 bytes, the field space of ENCOR-REC. ENCOR-MON-OUT, from task D, has 8 records and 400 bytes, 50 bytes each, the field space of `netflow ipv4 original-output`.

`Successfully sent` only means that the packets left R1, not that they arrived. The export is UDP, without acknowledgements, so the counters grow even though COLL never answers and doesn't analyse anything.

## Task D: predefined record, output direction and sampler

Requirement: a second monitor on the traffic that leaves towards the data center, with the traditional record and a sampling of 1 packet out of 10.

```
! R1
sampler ENCOR-SAMP
 mode random 1 out-of 10
!
flow monitor ENCOR-MON-OUT
 record netflow ipv4 original-output
 exporter ENCOR-EXP
!
interface Ethernet0/2
 ip flow monitor ENCOR-MON-OUT sampler ENCOR-SAMP output
```

- **Predefined record**: `record netflow ipv4 ?` lists the records ready to use (`as`, `as-tos`, ..., `original-input`, `original-output`). `original-output` is traditional NetFlow for the outgoing traffic: its keys include `tos`, `interface output` and `flow sampler`, and its counters aren't `long`.
- **Same exporter**: ENCOR-EXP is used by two monitors. Exporters, records and samplers are reusable objects.
- **The ping crosses both monitors**: it enters `Et0/1` (ENCOR-MON, input, no sampler) and leaves `Et0/2` (ENCOR-MON-OUT, output, with the sampler).

### What the sampler does

The sampler works on the interface and direction where its monitor is applied, not per flow. It decides **before** looking at the packet, with a counter or a random number, so the decision costs almost nothing. Only the chosen packets go on to the expensive part: reading the headers, extracting the keys, looking them up in the cache and updating the counters. The other nine are only forwarded, and NetFlow doesn't see them at all.

So the sampler doesn't spare the collector, which still receives one record per flow. It spares the CPU of the router on fast interfaces. The price is that the counters become an estimate, and the collector multiplies them by the sampling rate. Small flows of few packets may never be sampled at all.

- **`random`** gives every packet the same probability of being chosen.
- **`deterministic`** takes exactly the 10th, the 20th, the 30th... If the traffic has a regular rhythm, it can always pick the same kind of packet and miss the rest.

The sampler only applies to the monitor named in the same `ip flow monitor` command. ENCOR-MON on `Et0/1` keeps seeing every packet.

```
! H2
ping 10.22.2.100 repeat 500
```

![ICMP flow of ENCOR-MON-OUT and show sampler ENCOR-SAMP on R1](images/r1_sampler_mon_out.png)

- **ENCOR-MON-OUT** counts `counter packets: 50` and 5000 bytes for the ICMP flow: one packet out of ten of the 500 sent. The collector multiplies by 10 and estimates the real 500. `FLOW SAMPLER ID: 2` is the `Export ID` of the sampler, so the collector knows which rate to apply. In the same moment ENCOR-MON, without sampler, counts all the 500 packets (see the cache of task C).
- **`show sampler ENCOR-SAMP`**: `Samples: 350` out of `Requests: 3504`. These counters are cumulative, since the sampler was created: they include every packet that left `Et0/2`, not only this ping. The ratio is still 1 out of 10. `Users (1)` lists the monitors that use the sampler, with interface and direction: `flow monitor ENCOR-MON-OUT (ip,Et0/2,Output)`. Applying it to another monitor would add a line there.

### Modifying a record in use

The last step tries to add a field to ENCOR-REC:

```
! R1
flow record ENCOR-REC
 collect ipv4 tos
```

![collect ipv4 tos refused on ENCOR-REC, which is in use](images/r1_record_in_use.png)

The router refuses with `% Flow Record: Failed to field add: Object is in use`, and the record is unchanged. `No. of users: 1`: ENCOR-MON uses it and is applied to `Et0/1`, and the cache is built on those fields. In the same way, a monitor can only be changed when it isn't applied to any interface. To change the record you remove `ip flow monitor` from the interfaces, remove the monitor, change the record and rebuild everything.

The ToS could be a key or a collected field, depending on what you need. As a `match`, packets with different ToS end up in separate flows. As a `collect`, the flow stays one and the ToS is only recorded.

## Notes

### Verification commands

| Command | Shows |
|---|---|
| `show flow record [name]` | the definition of a record: keys, collected fields, users, field space |
| `show flow exporter [name]` | destination, source, port and version of an exporter |
| `show flow monitor [name]` | record, exporters, cache state and timeouts |
| `show flow monitor <name> cache [format table]` | the flows now in the cache |
| `show flow monitor <name> statistics` | flows added and aged, with the reason |
| `show flow interface` | which monitors are applied where, in which direction |
| `show flow exporter statistics` | packets sent and records per monitor |
| `show sampler [name]` | type, rate, samples and users of a sampler |

`show flow monitor <name> cache filter ...` selects the flows by any field, for example `filter ipv4 protocol 1` for ICMP only.

### Not configured: final challenge

The PDF also proposes:

- a second exporter towards a free NetFlow collector on the PC, reached through the management VRF (`vrf` inside the exporter);
- a record for IPv6, applied with `ipv6 flow monitor`. An IPv4 monitor only sees IPv4 traffic, so IPv6 needs its own monitor;
- a record with only `match ipv4 destination address` as key. All the traffic to the same destination would become one flow, so there would be far fewer flows than with ENCOR-REC, and no detail on sources, ports or protocols.

## Running the lab

```bash
# from the cor-lab22-flexible-netflow directory
clab deploy
clab destroy --cleanup
```

The nodes are reachable via containerlab console/exec or SSH on their management addresses, 172.20.20.10 to 172.20.20.60 (user `admin`). The management addresses are the same as the other labs, so only one of them can run at a time. `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every node at once (`open-sessions`).

The lab starts in the final state, with both monitors applied on R1. To see the flows, generate traffic from the users and look at the cache within 15 seconds:

```
! H1
telnet 10.22.2.100
! H2
ping 10.22.2.100 repeat 500
! R1
show flow monitor ENCOR-MON cache
show flow monitor ENCOR-MON-OUT cache
```
