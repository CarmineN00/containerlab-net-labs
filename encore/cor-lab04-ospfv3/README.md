# OSPFv3 for IPv6 and Address Families Lab

## Credits

This lab is based on "LAB04 - OSPFv3 per IPv6 e address family" from the ENCOR Hands-On v1.0 course material
by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 3 dual-stack Cisco IOL routers in a row: R1 in area 0, R3 in area 1, and R2 as the ABR between them. The lab starts with IPv4 and IPv6 addresses but no routing protocol, and with IPv6 routing still disabled on R2. It then enables IPv6 routing, configures OSPFv3 for IPv6 in the traditional form (`ipv6 router ospf`), summarizes R3's IPv6 networks on the ABR, and migrates to the address-family form (`router ospfv3`), which carries IPv4 and IPv6 in the same process. Along the way it compares OSPFv3 with OSPFv2: link-local transport and next hops, the new LSAs of type 8 and 9, and the separation of topology from prefixes.

![OSPFv3 lab topology](images/ospfv3_lab_topology.png)

- **One process, two address families**: `router ospfv3 1` on all the routers, with `address-family ipv4 unicast` and `address-family ipv6 unicast`. Every OSPF interface has an `ospfv3 1 ipv6 area` and an `ospfv3 1 ipv4 area` line.
- **Area 0** is the R1–R2 link plus the Loopback0 of R1 and R2. **Area 1** is the R2–R3 link plus all of R3's loopbacks, and it's a **stub area** in both address families (final challenge).
- **R3's Loopback1-4** play the user LANs (`172.30.n.0/24`, `2001:DB8:3:n::/64`), with `ospfv3 network point-to-point` so they're advertised with their real mask.
- **R2** summarizes the four IPv6 LANs as `2001:DB8:3::/61`, inside the IPv6 address family only.
- **Router IDs are `0.0.0.n`** here, while the PDF uses `10.0.0.n`. The choice doesn't change anything in the lab, but the outputs show `0.0.0.n`.

| Config file | Hostname | Role | Loopback0 | Other loopbacks | Router ID | Mgmt IP |
|---|---|---|---|---|---|---|
| `configs/r1.cfg` | R1 | area 0 | 10.0.0.1/32, 2001:DB8:FFFF::1/128 | — | 0.0.0.1 | 172.20.20.10 |
| `configs/r2.cfg` | R2 | ABR area 0 / area 1 | 10.0.0.2/32, 2001:DB8:FFFF::2/128 | — | 0.0.0.2 | 172.20.20.20 |
| `configs/r3.cfg` | R3 | area 1 | 10.0.0.3/32, 2001:DB8:FFFF::3/128 | Lo1-4 172.30.n.1/24, 2001:DB8:3:n::1/64 | 0.0.0.3 | 172.20.20.30 |

| Link | IPv4 | IPv6 | Area | PDF subinterface |
|---|---|---|---|---|
| R1 Et0/1 ↔ R2 Et0/1 | 10.4.12.0/24 (.1, .2) | 2001:DB8:12::/64 (::1, ::2) | 0 | `Ethernet0/0.12` |
| R2 Et0/2 ↔ R3 Et0/1 | 10.4.23.0/24 (.2, .3) | 2001:DB8:23::/64 (::2, ::3) | 1 | `Ethernet0/0.23` |

In the course PDF every link is an 802.1Q subinterface of `Ethernet0/0`. Here each link is a separate physical interface, so where the PDF says `Ethernet0/0.12` on R2, here it's `Ethernet0/1`, and `Ethernet0/0.23` is R2 `Ethernet0/2` and R3 `Ethernet0/1`. containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. It isn't part of the exercise. The PDF's VRF `LAB` and TFTP server don't exist here: task 1 (`configure replace` of the initial configs) is replaced by the startup configs.

### Starting point

`configs/` holds the **final** state of the lab. The initial configs of the exercise are kept in [`magnetico-lab-templates/cor-lab04-ospfv3/configs/`](../../magnetico-lab-templates/cor-lab04-ospfv3/configs/): IPv4 and IPv6 addresses on every interface, no routing protocol, and no `ipv6 unicast-routing` on R2. That's the "missing command" of the PDF. In that state R1 can ping `2001:DB8:12::2`, which is on its own link, but not `2001:DB8:23::3`: R1 has no route to `2001:DB8:23::/64`, and even with one, R2 wouldn't forward the packet.

## Scenario 1: IPv6 routing and link-local addresses

### Link-local addresses

`show ipv6 interface brief` lists two addresses on every IPv6 interface: the global one that was configured, and a **link-local** `FE80::` address. IOS creates it automatically as soon as the interface has any IPv6 address (or `ipv6 enable`), using **EUI-64** from the interface MAC. R2's Et0/1 has MAC `aabb.cc00.0210`: IOS inserts `FFFE` in the middle (`aabb.ccff.fe00.0210`) and flips the universal/local bit of the first byte (`aa` → `a8`), which gives `FE80::A8BB:CCFF:FE00:210`. Loopbacks have no MAC, so they borrow the one of the first Ethernet interface: all of R3's loopbacks share `FE80::A8BB:CCFF:FE00:300`. That's not a problem, because a link-local address only has to be unique on its own link.

A link-local address never leaves its link: routers don't forward packets with a link-local source or destination. That's also why `traceroute` to a link-local address isn't accepted on IOS (`% Output interface required for link local address`), while `ping FE80::A8BB:CCFF:FE00:210` asks for the output interface and works. The reply comes from the link-local address of the neighbor, and the source is R1's own link-local (`FE80::A8BB:CCFF:FE00:110%Ethernet0/1`): a router picks a source address with the same scope as the destination.

### ipv6 unicast-routing

Task A enables IPv6 routing on R2:

```
! R2
ipv6 unicast-routing
```

IOS enables IPv4 routing by default (`ip routing`), but not IPv6. Without `ipv6 unicast-routing`, a router behaves as an **IPv6 host**: it has its addresses and answers ping and Neighbor Discovery for them, but it doesn't forward IPv6 packets, doesn't send Router Advertisements, and can't run IPv6 routing protocols (`ipv6 router ospf` is refused). With the command, R2 forwards packets, sends RAs (so hosts on its links could use SLAAC and pick it as default gateway), and joins the all-routers group.

![R2: show ipv6 interface Ethernet0/1 with link-local FE80::A8BB:CCFF:FE00:210 and joined groups FF02::1, FF02::2, FF02::5, FF02::6, FF02::1:FF00:2, FF02::1:FF00:210](images/r2_ipv6_multicast_groups.png)

The multicast groups of R2's Et0/1, captured in the final state:

| Group | Meaning | Why R2 is in it |
|---|---|---|
| `FF02::1` | all nodes | every IPv6 interface |
| `FF02::2` | all routers | only with `ipv6 unicast-routing` (task A) |
| `FF02::5` | all OSPF routers (AllSPFRouters) | OSPFv3 runs on the interface |
| `FF02::6` | DR and BDR (AllDRouters) | R2 is DR or BDR on this link |
| `FF02::1:FF00:2` | solicited-node of `2001:DB8:12::2` | Neighbor Discovery |
| `FF02::1:FF00:210` | solicited-node of `FE80::A8BB:CCFF:FE00:210` | Neighbor Discovery |

A **solicited-node** group is `FF02::1:FF` followed by the last 24 bits of a unicast address, and every interface joins one per address. Neighbor Discovery uses it instead of ARP: to learn R2's MAC, R1 sends a Neighbor Solicitation to `FF02::1:FF00:2`, with the multicast MAC `33:33:FF:00:00:02`. Only the interfaces that joined that group accept the frame, and the others drop it in hardware, without bothering the CPU. R2 answers with a unicast Neighbor Advertisement. The same group is used by **Duplicate Address Detection**: before using a new address, the router sends a Neighbor Solicitation for it from `::`, and if someone answers, the address is marked `[DUP]`.

A router that is neither DR nor BDR (`DROTHER`, for example with `ipv6 ospf priority 0`) doesn't join `FF02::6`. It sends its updates to the DR and BDR on `FF02::6`, but doesn't listen on it.

## Scenario 2: OSPFv3 in the traditional form

Task B advertises all the IPv6 prefixes with OSPFv3 process 1, configured the traditional way. There's no `network` command: OSPFv3 is enabled on each interface.

```
! R1 (R2 and R3 alike, with their own interfaces and areas)
ipv6 router ospf 1
 router-id 0.0.0.1
!
interface Loopback0
 ipv6 ospf 1 area 0
interface Ethernet0/1
 ipv6 ospf 1 area 0
```

The **router ID** is still a 32-bit number written like an IPv4 address. A router with at least one IPv4 address picks one automatically (the highest loopback, then the highest interface; `Et0/0` doesn't count because it's in the `clab-mgmt` VRF). A router with no IPv4 address at all needs a manual `router-id`, otherwise the process doesn't start. In the [ENARSI LAB10](../../enarsi/rs-lab10-ospfv3-af/README.md) one router is in exactly this situation.

With the adjacencies up:

- **`show ipv6 ospf neighbor`**: the `Neighbor ID` column is the neighbor's router ID, not an address. OSPFv3 identifies neighbors only by router ID. The `Interface ID` column is the neighbor's internal interface number, which OSPFv3 uses in its LSAs instead of an IP address.
- **Next hop**: on R1, R3's networks are `OI` routes via `FE80::A8BB:CCFF:FE00:210`, R2's link-local on Et0/1. OSPFv3 packets travel between link-local addresses, and the next hop of every OSPFv3 IPv6 route is the neighbor's link-local, learned from its type 8 LSA. They're `OI` and not `O` because they're in area 1 and R1 is in area 0.
- **Traceroute**: `traceroute 2001:DB8:3:4::1` from R1 shows `2001:DB8:12::2` and then `2001:DB8:23::3`, global addresses. Each hop answers with an ICMPv6 message addressed to R1's global address, so it picks a global source address (a link-local source would be dropped as soon as the packet left the link): the address of its interface towards R1. That's also true of R3, the destination, which answers from Et0/1 and not from `2001:DB8:3:4::1`. The link-local next hop in the routing table is only used on the link, to find R2's MAC with Neighbor Discovery.
- **R3's Loopback1-4 arrive as `/128`**: `2001:DB8:3:n::1/128 [110/20]`. A loopback has the OSPF network type `LOOPBACK`, and OSPF advertises it as a host route whatever its mask, as OSPFv2 does with a `/32`. Task D fixes it.

During the lab, R3's Loopback0 was first put in area 0 by mistake. R3 then had interfaces in two areas and considered itself an ABR, with `Area BACKBONE(0) (Inactive)` in `show ipv6 ospf`: its area 0 had no neighbors and wasn't connected to the real backbone. R3 advertised its Loopback0 into area 1 as a type 3 LSA, and R2 ignored it, because **an ABR only uses the type 3 LSAs received from the backbone**. It's the rule that prevents inter-area loops. With Loopback0 in area 1, as the PDF asks, R2 learned it.

### OSPFv3 LSAs: topology separated from prefixes

![R1: show ospfv3 ipv6 database for area 0, with Router LSAs of 0.0.0.1 (no bits) and 0.0.0.2 (bit B), a Net LSA of 0.0.0.2 Link ID 2, Inter Area Prefix LSAs 2001:DB8:23::/64, 2001:DB8:FFFF::3/128, 2001:DB8:3::/61, Link LSAs of 0.0.0.1 and 0.0.0.2 on Et0/1, Intra Area Prefix LSAs referencing 0x2001 and 0x2002](images/r1_ospfv3_ipv6_database.png)

The capture is from the final state, so it shows the AF form (`show ospfv3 ipv6 database`) and the `/61` summary of task C. The traditional `show ipv6 ospf database` lists the same LSAs. Area 0 seen from R1, section by section:

- **Router Link States (type 1, LS type 0x2001)**: one per router. They describe only the links to other routers, by interface ID, neighbor's interface ID and neighbor's router ID, **without any address or mask**. R1 and R2 have `Link count 1`, the transit link to the VLAN 12 network: the loopbacks aren't links here, while in OSPFv2 they would have been stub-network links in the Router LSA. Bit **B** marks R2 as an ABR (**E** would mark an ASBR, **V** the end of a virtual link). `Fragment ID` is there because in OSPFv3 a router's Router LSA can be split into several LSAs, and the Link State ID is just the fragment number, not the router ID.
- **Net Link States (type 2, 0x2002)**: originated by the DR of a broadcast segment. In this capture R2 is DR on VLAN 12 for IPv6. `Link ID 2` is the interface ID of the DR's interface (in OSPFv2 it was the DR's IP address), and `Rtr count 2` means R1 and R2 are attached. No mask, no prefix.
- **Inter Area Prefix (type 3, 0x2003)**: the old Summary LSA with a new name, originated by the ABR for the prefixes of the other area: VLAN 23, R3's Loopback0 and the `/61` summary.
- **Link (type 8, 0x0008)**: one per router per interface, with **link-local flooding scope**: it's sent only to the neighbors on that link, never further, which is why the `Interface` column is there and why R1 never sees R3's type 8 LSAs. It carries the router's link-local address (the next hop for the neighbors) and the prefixes configured on the interface.
- **Intra Area Prefix (type 9, 0x2009)**: the prefixes of the area. Each one is attached to a type 1 or type 2 LSA through `Ref-lstype` and `Ref-LSID` (plus the advertising router): R1's first entry references R1's own Router LSA (`0x2001`, `0`) and carries `2001:DB8:FFFF::1/128`, while R2's `Link ID 2048` references the Net LSA with Link State ID 2 (`0x2002`, `2`) and carries `2001:DB8:12::/64`.

The references work like a foreign key: an LSA is uniquely identified by type, Link State ID and advertising router, and the type 9 LSA names those three fields. SPF first builds the graph from types 1 and 2 only, with routers and transit networks as nodes, then hangs each type 9 prefix on the node it references. From R2, for example, R1 is at cost 10 (R2 → VLAN 12 network, 10; network → R1, 0), and R1's `2001:DB8:FFFF::1/128` gets cost 10 plus its prefix metric. A prefix whose referenced node isn't reachable is ignored.

Which type 9 carries a prefix depends on the link:

- **Router-referenced (`0x2001`)**: the router's own loopbacks, point-to-point links, and broadcast links without neighbors.
- **Network-referenced (`0x2002`)**: the prefix of a transit broadcast segment. Only the **DR** originates it, and it includes the prefixes of **every** router on the segment, which it learns from their type 8 LSAs. A second prefix added only to R3's Et0/1, where R2 is DR, would appear in R2's type 9 LSA, although R2 has no address in it.

That's the point of the new design: OSPFv3 **decouples the topology (types 1 and 2) from the prefixes (type 9)**, with type 8 carrying the per-link information. Adding a loopback changes only a type 9 LSA, so the SPF tree stays the same and only the leaves are recomputed (partial SPF), while in OSPFv2 a new prefix changed the Router LSA and triggered a full SPF. And since the topology carries no addresses, the same mechanism works for any address family, which is what task D uses.

## Scenario 3: IPv6 summarization on the ABR

Task C asks area 0 to receive R3's four LANs as a single prefix, as short as possible. `2001:DB8:3:1::/64` to `2001:DB8:3:4::/64` share the first 48 bits (`2001:DB8:3`) and differ only in the fourth group:

```
0001 → 0000 0000 0000 0001
0002 → 0000 0000 0000 0010
0003 → 0000 0000 0000 0011
0004 → 0000 0000 0000 0100
```

They share the first **13** bits of that group, so the summary is `2001:DB8:3::/61` (48 + 13). The leading zeros of a group can be omitted (`:1:` is `:0001:`), which isn't the same as `::`, which replaces one or more whole groups of zeros and can be used only once. The `/61` leaves 3 free bits, so it covers 8 `/64` networks, from `2001:DB8:3:0::` to `2001:DB8:3:7::`, four of which don't exist. The "nibble" summary `/60`, aligned to a hexadecimal digit, is easier to read but covers 16 networks (0 to F).

```
! R2
ipv6 router ospf 1
 area 1 range 2001:DB8:3::/61
```

`area 1` names the area the networks come **from**, and the summary is advertised into the other areas. On R1 the four routes become one: `OI 2001:DB8:3::/61`, and area 0 has a single type 3 LSA for it (the capture above). VLAN 23 and R3's Loopback0 aren't in the block and are still advertised separately.

![R2: show ipv6 route ospf with 2001:DB8:3::/61 via Null0, the four 2001:DB8:3:n::/64 via FE80::A8BB:CCFF:FE00:310 on Ethernet0/2, and show ipv6 route 2001:DB8:3::/61 directly connected via Null0, metric 11](images/r2_ipv6_summary_null0.png)

R2 keeps the four specific routes, which it needs to forward the traffic to R3, and adds the summary **towards Null0** (the *discard route*). The capture is from the final state, with point-to-point loopbacks, so the specifics are `/64` and the metric is 11. Longest match decides: `2001:DB8:3:1::1` follows its `/64` to R3, while `2001:DB8:3:6::1`, which is inside the summary but doesn't exist, only matches the `/61` and is dropped: `traceroute 2001:DB8:3:6::1` from R1 stops at R2 with `2001:DB8:12::2 !X`, R2's ICMPv6 Destination Unreachable. Without the Null0 route, if R2 had a default or any less specific route pointing back to R1, the packet would bounce between R1 and R2 until the hop limit expired. In this lab R2 has no such route, so it would drop the packet anyway, but the discard route keeps the behaviour correct whatever routes appear later. The router that announces a block takes responsibility for all of it: it forwards or drops, it never sends it back. IOS installs it automatically, and `no discard-route internal` under the process would remove it.

## Scenario 4: address families and IPv4 over OSPFv3

Task D replaces the traditional process with `router ospfv3 1`, keeping areas and summary, and uses the same process for IPv4. Removing the old process with `no ipv6 router ospf 1` also removes all the `ipv6 ospf 1 area` lines from the interfaces (and anything else configured under the process, such as a `passive-interface`), so the interfaces have to be enabled again with the new syntax:

```
! R2 (R1 and R3 alike, with their own interfaces, and without the range)
router ospfv3 1
 router-id 0.0.0.2
 address-family ipv4 unicast
 exit-address-family
 address-family ipv6 unicast
  area 1 range 2001:DB8:3::/61
 exit-address-family
!
interface Loopback0
 ospfv3 1 ipv6 area 0
 ospfv3 1 ipv4 area 0
interface Ethernet0/1
 ospfv3 1 ipv6 area 0
 ospfv3 1 ipv4 area 0
interface Ethernet0/2
 ospfv3 1 ipv6 area 1
 ospfv3 1 ipv4 area 1
!
! R3, Loopback1-4
interface Loopback1
 ospfv3 network point-to-point
 ospfv3 1 ipv6 area 1
 ospfv3 1 ipv4 area 1
```

Each address family has its own `area` commands: the `range` goes inside the IPv6 AF and only summarizes IPv6. In theory an interface could even be in different areas for the two families, which shows that they're two separate OSPF instances sharing only the process and the router ID. The first attempt in the lab only had the `ipv6` lines on the interfaces: the IPv4 AF existed under the process, but with no interface it formed no adjacency and installed no route.

![R2: show ospfv3 neighbor with two blocks, address-family ipv4 with 0.0.0.1 FULL/DR on Ethernet0/1 and 0.0.0.3 FULL/DR on Ethernet0/2, address-family ipv6 with 0.0.0.1 FULL/BDR and 0.0.0.3 FULL/DR](images/r2_ospfv3_neighbors_per_af.png)

Every link now has **two adjacencies**, one per address family: **instance ID 0** for IPv6 and **instance ID 64** for IPv4 (`show ospfv3 interface` prints the instance ID). The instance ID field in the OSPFv3 header is what allows several instances on the same link: with address families, 0-31 is IPv6 and 64-95 is IPv4. The two instances elect their DR and BDR independently: on Et0/1, R1 is DR for IPv4 and BDR for IPv6.

![R1: show ip route ospfv3 with O 10.0.0.2/32 and O IA 10.0.0.3/32, 10.4.23.0/24 and 172.30.1-4.0/24 [110/21], all via 10.4.12.2 on Ethernet0/1; ping 172.30.1.1 source Loopback0 100 percent](images/r1_ipv4_routes_over_ospfv3.png)

- **The IPv4 next hop is an IPv4 address**, `10.4.12.2`, not an `FE80::`, although the OSPFv3 packets still travel over IPv6. In the IPv4 instance, the type 8 LSA carries the **interface's IPv4 address** in the field that holds the link-local address in IPv6 (`show ospfv3 ipv4 database link` shows `10.4.12.2` as R2's link-local address).
- **The LSAs are the OSPFv3 ones**, not the OSPFv2 ones (RFC 5838). Types 1 and 2 are identical, because they contain no addresses. Types 3, 9, 5 and 7 have the same format, with IPv4 prefixes in the prefix fields. Each AF has its **own LSDB**, its own SPF and its own adjacencies: `show ospfv3 database` shows a section for each.
- **`ospfv3 network point-to-point`** on R3's Loopback1-4 makes OSPF advertise the subnets with their real mask: `172.30.n.0/24` on R1, and `2001:DB8:3:n::/64` on R2 (R1 still only sees the `/61`). The PDF calls them the user networks: a real `/24` LAN has other hosts, and the whole subnet must be reachable. The command has no process or AF keyword, so it applies to both families. The cost went from 20 to **21**: a `LOOPBACK` host route is advertised with metric 0, while a point-to-point loopback is a normal network and adds its interface cost of 1. The same happened to the `/61`.
- **Why the IPv4 AF needs IPv6 on the interface**: OSPFv3 packets are always IPv6 packets (next header 89), sent from the interface's link-local address to `FF02::5`, `FF02::6` or the neighbor's link-local, whatever family they carry. Without IPv6 the interface has no link-local address and can't send or receive Hellos, so there's no adjacency for IPv4 either. A link-local address is enough: `ipv6 enable` creates one without any global address. The [ENARSI LAB10](../../enarsi/rs-lab10-ospfv3-af/README.md#the-exam-scenario-ipv4-over-ospfv3-without-ipv6) reproduces the exam question built on this.

## Scenario 5: final challenge, stub area 1

The first point of the challenge makes area 1 stub in both address families, on R2 and R3, the routers with interfaces in area 1:

```
! R2 and R3
router ospfv3 1
 address-family ipv4 unicast
  area 1 stub
 exit-address-family
 address-family ipv6 unicast
  area 1 stub
 exit-address-family
```

The stub flag (the **E** bit in the options) travels in the Hellos and must match. While only one side was configured, the adjacency between R2 and R3 went down, and it came back when both had the command.

![R3: show ipv6 route ospf with OI ::/0 [110/11] via FE80::A8BB:CCFF:FE00:220 plus OI 2001:DB8:12::/64, 2001:DB8:FFFF::1/128 and ::2/128; show ip route ospfv3 with gateway of last resort 10.4.23.2, O*IA 0.0.0.0/0 [110/11] and O IA 10.0.0.1/32, 10.0.0.2/32, 10.4.12.0/24](images/r3_stub_default_routes.png)

R3 now has a default route in both families, generated by R2 as a type 3 LSA: `OI ::/0` and `O*IA 0.0.0.0/0`, both with cost **11**, R2's default cost of 1 (`area 1 default-cost`) plus the 10 of the link. The IPv6 next hop is `FE80::A8BB:CCFF:FE00:220`, R2's link-local on Et0/2: each interface has its own MAC, so it ends in `:220` and not in `:210` as on Et0/1.

Nothing else changed: there's no redistribution in the lab, so there were no type 5 LSAs to block, and the inter-area routes (`OI` and `O IA`) are still there. The stub area would protect R3 if R1 became an ASBR (with a `redistribute connected`, for example): the external routes would reach area 0, but not area 1. **Totally stubby** (`area 1 stub no-summary`, only on R2) would also remove the inter-area routes and leave R3 with the default only. It isn't asked by the PDF and wasn't done.

The other two points of the challenge weren't configured:

- **IPsec authentication of area 0** (`area 0 authentication ipsec spi 256 sha1 <40 hex digits>` under `router ospfv3 1`) was skipped. OSPFv3 has no authentication field of its own, unlike OSPFv2, and relies on IPsec (AH or ESP) or, in recent versions, on the authentication trailer.
- **A new network `2001:DB8:3:10::/64` on R3** was only worked out on paper. The fourth group `0010` is hexadecimal, so it's 16, not 10: `0000 0000 0001 0000`. The bit set to 1 falls inside the 13 bits fixed by the `/61` (which covers 0-7), and even the nibble `/60` (0-F) doesn't contain it. R2 would advertise it as a separate type 3 LSA, next to the `/61`: an `area range` only summarizes what it contains, and everything else passes unchanged. The shortest summary containing all five networks shares 11 bits of the fourth group, `2001:DB8:3::/59`, which covers 0-1F: 32 `/64` networks for 5 real ones, the other 27 ending in R2's Null0 route.

## Notes

These go beyond what the lab configures.

- **Stub, totally stubby and NSSA.** A stub area receives no external LSAs (types 4 and 5) and gets a default route from the ABR as a type 3 LSA instead. It makes sense when the area has a single exit, or doesn't need to choose the exit for external destinations. All the routers of the area must agree (E bit in the Hellos), area 0 can't be stub, and a stub area can't contain an ASBR. Totally stubby (`no-summary`, configured only on the ABR, which is the one generating the type 3 LSAs) also blocks the type 3 LSAs except the default. An NSSA allows an ASBR inside the area: it originates type 7 LSAs, flooded only inside the NSSA, and the ABR translates them into type 5 for the rest of the domain. Type 5 LSAs from outside still don't enter. A plain NSSA gets no automatic default (`area X nssa default-information-originate` adds one), while a totally NSSA (`nssa no-summary`) gets it automatically, as a type 3. "Summary" in `no-summary` is the OSPFv2 name of the type 3 LSA.

  | Area | Type 3 | Types 4 / 5 | Default from ABR | ASBR inside |
  |---|---|---|---|---|
  | normal | yes | yes | no | yes |
  | stub | yes | no | yes (type 3) | no |
  | totally stubby | default only | no | yes | no |
  | NSSA | yes | no, type 7 inside | optional | yes |
  | totally NSSA | default only | no, type 7 inside | yes | yes |

- **Inter-Area-Prefix and Inter-Area-Router LSAs.** Types 3 and 4 behave as in OSPFv2: originated by the ABR, with area scope, regenerated in every area, used by the ABR only when received from the backbone, filtered by stub and totally stubby areas, and shown as `OI`. The format changes, again to keep addresses out of the identifying fields. The Link State ID is an arbitrary number chosen by the ABR, not the network address. The prefix is in the body as prefix length, prefix options and a variable-length prefix. Type 4 carries the ASBR's router ID in a *Destination Router ID* field, not in the Link State ID, so types 3 and 4 no longer share the same format. Note the names: **inter**-area prefix (type 3, other areas, `OI`) and **intra**-area prefix (type 9, this area, `O`). Type 3 kept its OSPFv2 number, while type 9 is new: in OSPFv2 the intra-area prefixes were inside the type 1 and 2 LSAs.
- **Prefix options.** Every prefix in a type 3, 9 or 5 LSA has options: **LA** (local address, the prefix is an address of the router itself, as for the `/128` of a loopback), **NU** (no unicast), **P** (propagate, for the NSSA 7 → 5 translation, as the OSPFv2 P bit) and **DN** (loop prevention with MPLS VPNs).
- **Flooding scope in the LS type.** The high bits of the OSPFv3 LS type field encode the flooding scope, which is why IOS prints types like `0x2001`. `0x2000` is area scope (types 1, 2, 3, 4, 7, 9), `0x0000` is link-local scope (type 8, `0x0008`), and `0x4000` is AS scope (type 5, `0x4005`).

## Running the lab

```bash
# deploy / destroy (from the cor-lab04-ospfv3 directory)
clab deploy
clab destroy --cleanup
```

The nodes `r1`–`r3` are reachable via containerlab console/exec or SSH on 172.20.20.10–30 (user `admin`). The management addresses are the same as the other labs, so only one of them can run at a time. `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every router at once (`open-sessions`).
