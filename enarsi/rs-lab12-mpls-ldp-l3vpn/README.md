# MPLS LDP and L3VPN Lab

## Credits

This lab is based on "LAB12 - MPLS: trasporto con LDP e servizio L3VPN" from the ENARSI Hands-On v1.0 course material
by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 5 Cisco IOL routers. A provider (AS 12874) runs an MPLS core of three routers, PE1, P and PE2, and connects two sites of the same customer, CPE1 and CE2, with an **MPLS Layer 3 VPN**. The lab builds the service in layers: first the MPLS transport inside the core (OSPF + LDP), then the MP-BGP VPNv4 session between the PEs, and finally the customer routes in the VRF, verified end to end with the two-label stack.

![MPLS LDP and L3VPN lab topology](images/mpls-ldp-l3vpn_lab_topology.png)

- **Provider core**: OSPF area 0 carries the three Loopback0s (`172.31.255.1`, `.2`, `.3`) and the core links, and `mpls ip` is enabled on the core links. Each router allocates labels from its own range (`mpls label range`: PE1 100–199, P 200–299, PE2 300–399), so the owner of a label is obvious at a glance in every output.
- **VRF CUSTOMER** on the PEs (RD `12874:100`, RT import/export `12874:1000`), with the interface towards the customer inside it.
- **Customer sites**: CPE1 and CE2 only have their link to the PE, a default route towards it and, from task 9 on, a LAN simulated by Loopback1.

| Config file | Hostname | Role | Loopbacks | Labels | Mgmt IP |
|---|---|---|---|---|---|
| `configs/cpe1.cfg` | CPE1 | customer site 1 (CE) | Lo1 192.168.1.1/24 | — | 172.20.20.10 |
| `configs/pe1.cfg` | PE1 | provider edge | Lo0 172.31.255.1/32 | 100–199 | 172.20.20.20 |
| `configs/p.cfg` | P | provider core, no BGP | Lo0 172.31.255.2/32 | 200–299 | 172.20.20.30 |
| `configs/pe2.cfg` | PE2 | provider edge | Lo0 172.31.255.3/32 | 300–399 | 172.20.20.40 |
| `configs/ce2.cfg` | CE2 | customer site 2 (CE) | Lo1 192.168.2.1/24 | — | 172.20.20.50 |

| Link | Subnet | Table on the PE |
|---|---|---|
| CPE1 Et0/1 ↔ PE1 Et0/1 | 198.51.100.0/30 (.1, .2) | VRF CUSTOMER |
| PE1 Et0/2 ↔ P Et0/1 | 10.0.23.0/30 (.1, .2) | global, `mpls ip` |
| P Et0/2 ↔ PE2 Et0/1 | 10.0.34.0/30 (.1, .2) | global, `mpls ip` |
| PE2 Et0/2 ↔ CE2 Et0/1 | 198.51.100.4/30 (.6, .5) | VRF CUSTOMER |

In the course PDF every link is an 802.1Q subinterface of `Ethernet0/0` (`Ethernet0/0.12`, `.23`, `.34`, `.45`). Here each link is a separate physical interface: VLAN 12 is CPE1/PE1 `Et0/1`, VLAN 23 is PE1 `Et0/2` ↔ P `Et0/1`, VLAN 34 is P `Et0/2` ↔ PE2 `Et0/1`, and VLAN 45 is PE2 `Et0/2` ↔ CE2 `Et0/1`. So where the PDF says `Ethernet0/0.34` on P, here it's `Ethernet0/2`. containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. It isn't part of the exercise. The PDF also mentions a VRF called `LAB` on the PEs, which doesn't exist in these configs.

### Starting point

`configs/` holds the **final** state of the lab. The initial configs of the exercise are kept in [`magnetico-lab-templates/rs-lab12-mpls-ldp-l3vpn/configs/`](../../magnetico-lab-templates/rs-lab12-mpls-ldp-l3vpn/configs/). In that state the core already works: OSPF is up, the loopbacks are reachable as `/32`, and LDP has built its sessions. The customer sites, however, can't talk to each other.

- **OSPF doesn't see the customer interface.** Every PE has `network 0.0.0.0 255.255.255.255 area 0`, yet `show ip ospf interface brief` on PE1 lists only Lo0 and Et0/2. An OSPF process belongs to one routing table: `router ospf 1` is bound to the global table, and an interface with `vrf forwarding CUSTOMER` doesn't exist for it, however wide the wildcard is. Running OSPF towards a customer needs a process inside the VRF (`router ospf <n> vrf CUSTOMER`).
- **The PE-CE subnet lives only in the VRF.** On PE1, `198.51.100.0/30` is in `show ip route vrf CUSTOMER` and missing from `show ip route`, so `ping vrf CUSTOMER 198.51.100.1` works and `ping 198.51.100.1` doesn't. Customer routes stay in the VRF and core routes stay in the global table: the whole L3VPN is built on this separation.
- **The customer's traffic stops at PE1.** A ping from CPE1 to `198.51.100.5` reaches PE1 through the default route. PE1 looks it up in VRF CUSTOMER, which only holds its own connected `/30`, and drops it. Nothing carries VRF routes from one PE to the other yet. That's the job of MP-BGP (scenarios 2 and 3), which in turn needs the MPLS transport of scenario 1.

## Scenario 1: MPLS transport with LDP

### LDP sessions

`mpls ip` on an interface is all it takes to enable MPLS on it. CEF (`ip cef`) and global `mpls ip` are on by default, and LDP is the default label distribution protocol (`show mpls interfaces` shows `Yes (ldp)` on P's two core interfaces). LDP then works in two phases, both on port 646:

| Phase | Transport | Destination | Shown by |
|---|---|---|---|
| Discovery (hello) | UDP 646 | multicast 224.0.0.2, on each link | `show mpls ldp discovery` (per interface) |
| Session (label bindings) | TCP 646 | unicast, between the transport addresses | `show mpls ldp neighbor` (per neighbor) |

The **LDP Id** is `router-id:label space`, for example `172.31.255.2:0`. Without `mpls ldp router-id` the router picks it the same way as OSPF: the highest IP among the up loopbacks, otherwise the highest IP among the physical interfaces. The **transport address**, the address the TCP session is opened to, is the router-id by default. That's why it has to be a loopback announced in the IGP: if the neighbor had no route to it, the hellos (link-local multicast, no routing needed) would still be exchanged, and the neighbor would appear in `show mpls ldp discovery`, but the TCP session would never come up and it would be missing from `show mpls ldp neighbor`. No session means no bindings and a broken LSP.

In production the router-id is pinned instead of left to the automatic choice (task 4):

```
! PE1, P, PE2
mpls ldp router-id Loopback0 force
```

`force` applies the change immediately by restarting LDP. Without it, the new router-id only takes effect at the next LDP restart. Here the router-id was already Loopback0, so the sessions didn't drop when the command was first entered.

![P: LDP sessions to PE2 (opened by PE2, 172.31.255.3.36656 to 172.31.255.2.646) and to PE1 (opened by P, 172.31.255.2.25597 to 172.31.255.1.646), state Oper, addresses bound to each peer](images/p_ldp_neighbors.png)

The `TCP connection` line shows who opened each session: the side on port **646** received it, the side on a random port opened it. P ↔ PE2 was opened by PE2 (`172.31.255.3.36656 - 172.31.255.2.646`) and P ↔ PE1 by P (`172.31.255.1.646 - 172.31.255.2.25597`). The rule is that the router with the **higher transport address** takes the active role: `.3` beats `.2`, and `.2` beats `.1`. The P–PE1 session has a shorter `Up time` because PE1's `mpls ldp router-id Loopback0 force` was re-entered later, which restarted it.

`Downstream` is the *unsolicited downstream* mode: each router advertises its labels to every neighbor without being asked. `Addresses bound to peer LDP Ident` lists all the IP addresses of the neighbor, sent with an LDP **Address** message as soon as the session comes up. They're needed below, to choose which label to use.

### LIB, LFIB and penultimate hop popping

Every router assigns a **local label** to each prefix of its global routing table (OSPF and connected routes) and advertises it to all its LDP neighbors. Labels are locally significant: a label is only meaningful to the router that assigned it, and it's swapped at every hop, so two routers can use the same number for different prefixes without any conflict. The only constraint is that a router can't bind one local label to two prefixes. Labels 0–15 are reserved, and the different ranges in this lab are only there to make outputs easier to read.

For prefixes a router owns (its connected networks and its loopback), it advertises **implicit null** (label 3), which means "remove the label before sending me the packet": the penultimate router pops it (**PHP**, penultimate hop popping) and the last router does a single IP lookup instead of an MPLS lookup followed by an IP lookup.

![P: LIB entry for 172.31.255.3/32 with local label 200, imp-null from PE2 and 100 from PE1; LFIB with 200 Pop Label towards 10.0.34.2 and 203 Pop Label towards 10.0.23.1; no route to 192.168.2.0](images/p_lib_lfib_php.png)

The two tables answer different questions:

| Table | Command | Contents |
|---|---|---|
| LIB (control plane) | `show mpls ldp bindings` | the local label and the label received from **every** neighbor |
| LFIB (data plane) | `show mpls forwarding-table` | the local label and **one** outgoing label |

For `172.31.255.3/32`, P's LIB holds its local label **200** (what PE1 must put on packets for PE2), PE2's **imp-null**, and PE1's **100**. The remote binding that ends up in the LFIB is the one from the neighbor that owns the **IGP next hop**: OSPF says `10.0.34.2`, `Addresses bound to peer LDP Ident` says that `10.0.34.2` belongs to `172.31.255.3:0`, so P uses PE2's `imp-null`, which shows up in the LFIB as **`Pop Label`**. PE1's 100 stays in the LIB unused (*liberal label retention*): if OSPF moved the next hop to PE1, P would swap 200 → 100 immediately, without asking PE1 again. LDP never chooses a path, it follows the IGP.

P's LFIB has only two entries out of five prefixes in its LIB. Its connected links and its own loopback get a local `imp-null`, so nobody sends it labelled packets for them and no LFIB entry is needed.

Putting the three LFIBs side by side, the **LSP** (Label Switched Path) towards PE2's loopback is:

| Router | Local | Outgoing | Action |
|---|---|---|---|
| PE1 (ingress) | 100 | **200** | push 200 towards P |
| P (transit) | 200 | **Pop Label** | pop, deliver plain IP to PE2 |
| PE2 (egress) | — | — | no entry: it's its own prefix |

The outgoing label of each router is the local label of the next one. An LSP is unidirectional: the opposite one, from PE2 to PE1's loopback, is `304 → 203` on PE2 and `203 → Pop` on P.

### The ingress router: FIB

PE1 doesn't use the LFIB for traffic it originates or receives as plain IP: it does an IP lookup in the **FIB**, which tells it which label to push. `show ip cef 172.31.255.3 detail` on PE1 returns `nexthop 10.0.23.2 Ethernet0/2 label 200-(local:100)` (screenshot in [scenario 3](#data-plane)). FIB and LFIB hold the same result for this prefix, out 200 on Et0/2 towards `10.0.23.2`, because CEF computes it once from the RIB and the LIB, then indexes it by destination IP in the FIB and by incoming label in the LFIB.

### Traceroute in the core

```
PE1#traceroute 172.31.255.3 source Loopback0
  1 10.0.23.2 [MPLS: Label 200 Exp 0] 458 msec 475 msec 453 msec
  2 10.0.34.2 439 msec *  513 msec

PE1#traceroute 10.0.34.2 source Loopback0
  1 10.0.23.2 454 msec 425 msec 463 msec
  2 10.0.34.2 447 msec *  506 msec
```

When the TTL expires on a labelled packet, IOS adds the received label stack to the ICMP time exceeded message (RFC 4950), so the traceroute shows that P received the probe with label **200**. PE2 receives it without a label, because P popped it. Towards `10.0.34.2` instead, PE1 sends the packet with no label at all: `10.0.34.0/30` is connected to P, P advertises `imp-null` for it, and `show mpls forwarding-table 10.0.34.0 30` on PE1 shows `102 Pop Label`. The packet is addressed to PE2's interface, but the LSP for that FEC ends on P: `imp-null` means "the LSP for this prefix ends here", not "you've reached the destination".

The timings of IOL in containerlab are erratic (hundreds of milliseconds for a single hop), and they aren't meaningful in this lab. The `*` on the last hop is the IOS rate limit on ICMP unreachables, not a lost packet.

## Scenario 2: MP-BGP VPNv4 between the PEs

The PEs exchange the customer routes over an **iBGP** session in AS 12874, between their loopbacks:

```
! PE1 (PE2 is the mirror image towards 172.31.255.1, with router-id 172.31.255.3)
router bgp 12874
 bgp router-id 172.31.255.1
 no bgp default ipv4-unicast
 neighbor 172.31.255.3 remote-as 12874
 neighbor 172.31.255.3 update-source Loopback0
 !
 address-family vpnv4
  neighbor 172.31.255.3 activate
  neighbor 172.31.255.3 send-community extended
```

- **`no bgp default ipv4-unicast`**: by default IOS activates every neighbor in IPv4 unicast. Between the PEs only VPNv4 is needed. The same mechanism is described in [LAB11](../rs-lab11-bgp-ttl-peering-ipv6/README.md#scenario-3-mp-bgp-for-ipv6). Parameters of the TCP session (`remote-as`, `update-source`) live outside the address families, parameters of what is exchanged (`activate`, `send-community`) inside them. Activating the neighbor under `address-family ipv4` by mistake instead of `vpnv4` gives an Established session that carries no VPN routes at all. The empty `address-family ipv4` block left in `configs/` is the trace of that correction, and it's harmless.
- **`address-family vpnv4` + `activate`** makes the session multiprotocol: the two PEs negotiate the capability `Address family VPNv4 Unicast: advertised and received` (in `show bgp vpnv4 unicast all neighbors 172.31.255.3`).
- **Commands that name an interface follow it.** Deleting `Loopback0` with `no interface Loopback0` also removes every line that refers to it, here `neighbor 172.31.255.3 update-source Loopback0` and `mpls ldp router-id Loopback0 force`, and recreating the interface doesn't bring them back. It happened on PE1 during the lab: the session stayed up only because PE2, which still had `update-source`, opened it.
- **`send-community extended`**: IOS strips communities from updates by default, and the route targets are extended communities. On IOS, `activate` in the VPNv4 family adds this line automatically.

`show ip bgp neighbors` prints nothing on the PEs: it's short for `show bgp ipv4 unicast neighbors`, and the neighbor isn't active in that family. The VPNv4 commands are `show bgp vpnv4 unicast all summary` or `show bgp all summary`. Right after the configuration the session is Established with **0 prefixes**: the VRF has a connected route, but nothing has told BGP to take routes from it yet (scenario 3).

**Why P doesn't need BGP.** P never looks at the customer's IP header. A customer packet crosses the core with two labels, and P only reads the outer one, the transport label towards the egress PE's loopback, which it knows from OSPF + LDP. This is the *BGP-free core*: `show ip route 192.168.2.0` on P returns `% Network not in table` (screenshot above), and traffic between the sites still crosses it.

**Why the loopbacks.** Besides the usual iBGP reason (a loopback doesn't go down with a single link), the address the session runs from becomes the **next hop** of the VPN routes. PE1 has to reach that next hop through an LSP, with a transport label for its `/32`. Peering from PE2's interface `10.0.34.2` would make the next hop fall in `10.0.34.0/30`, for which P advertises `imp-null`: PE1 would send the packet with the VPN label on top, and P would drop it, since that label was assigned by PE2 and means nothing to P. The loopback `/32` guarantees that the LSP ends exactly on the PE that assigned the VPN label.

## Scenario 3: VRF and static PE-CE routing

### Control plane

The customer LANs are Loopback1 on CPE1 (`192.168.1.1/24`) and CE2 (`192.168.2.1/24`). The CEs only need their default route. On the PEs, a static route in the VRF points to the LAN, and the VRF's routes are redistributed into MP-BGP:

```
! PE1 (PE2: 192.168.2.0/24 via 198.51.100.5)
ip route vrf CUSTOMER 192.168.1.0 255.255.255.0 198.51.100.1
!
router bgp 12874
 address-family ipv4 vrf CUSTOMER
  redistribute connected
  redistribute static
```

Changes to the static routes are picked up by the redistribution automatically: BGP sends an update or a withdraw, with no `clear ip bgp` needed. A clear (soft) is only needed after changing a policy such as a route-map. A mask typo (`255.255.255.255`) shows up in BGP as `192.168.1.0/32` instead of the `/24`.

The VRF is defined on each PE:

```
vrf definition CUSTOMER
 rd 12874:100
 route-target export 12874:1000
 route-target import 12874:1000
 !
 address-family ipv4
```

- The **route distinguisher** (64 bits) is prepended to every prefix of the VRF when it enters BGP, making it a 96-bit VPNv4 prefix (`12874:100:192.168.2.0/24`). It keeps the prefixes of different customers using the same addresses apart. It does **not** decide which VRF a route goes into. Using the same RD on PE1 and PE2 is fine here, because the two sites have different prefixes. It would matter if the same prefix came from two PEs (a multihomed site): with one RD BGP would see a single VPNv4 prefix and keep only one path, which is why many providers use a different RD per PE.
- The **route targets** are BGP extended communities. `export` attaches `RT:12874:1000` to the routes leaving the VRF, and `import` installs into the VRF the VPNv4 routes carrying it. A PE drops VPNv4 routes that match no imported RT. Equal import and export values give a full-mesh VPN. Different values build other topologies (hub and spoke, shared services).
- By convention both start with the provider's AS number (`ASN:nn`, or `IP:nn`), which keeps them unique across providers. The second part is chosen by the provider. The router doesn't check any of it.

`show vrf detail CUSTOMER` on PE1 shows `default RD 12874:100`, `Interfaces: Et0/1`, export and import `RT:12874:1000`, and `VRF label allocation mode: per-prefix`.

Once both PEs redistribute, each has four prefixes under `Route Distinguisher: 12874:100`. The local ones have weight 32768 and next hop `198.51.100.1` (the static route) or `0.0.0.0` (connected). The remote ones have `*>i`, local preference 100, and next hop the other PE's loopback. The origin is `?` (incomplete), as for every redistributed route. The detail of a remote route shows the whole VPN control plane:

![PE1: BGP entry 12874:100:192.168.2.0/24 with next hop 172.31.255.3 (metric 21, via default), RT:12874:1000, mpls labels in/out nolabel/302; VRF routing table with S 192.168.1.0/24 and B 192.168.2.0/24 via 172.31.255.3](images/pe1_vpnv4_route_rt_label.png)

- `table CUSTOMER`: the route was imported into the VRF because `RT:12874:1000` matches the VRF's import.
- `172.31.255.3 (metric 21) (via default)`: the next hop is PE2's loopback, at OSPF cost 21 (10 + 10 + 1), and it's resolved in the **global** table. It's the one point where the VRF relies on the core.
- `Local`: an empty AS path, since the route never left AS 12874. `Not advertised to any peer`: an iBGP-learned route isn't sent to other iBGP peers, and there are no CE neighbors in BGP yet.
- `mpls labels in/out nolabel/302`: PE1 assigned no label of its own (it isn't its prefix), and PE2 asked for **302**, from the 300–399 range. The **egress** PE assigns the VPN label, because it's the one that has to interpret it.

In the VRF routing table the remote prefixes are `B ... [200/0] via 172.31.255.3`, with the iBGP administrative distance of 200 and a next hop that doesn't exist in the VRF. Customer routes are in no other table: `show ip route` on PE1 has no `192.168.x.x`, and P has no VRF at all.

### Data plane

PE1 resolves the customer route recursively. The VRF says "next hop 172.31.255.3, VPN label 302", and the global table says "172.31.255.3 is out of Et0/2 with transport label 200". The VRF's CEF entry reuses the global one, the same `label 200-(local:100)` seen in scenario 1:

![PE1: CEF for 172.31.255.3 with label 200; CEF in VRF CUSTOMER for 192.168.2.0/24, recursive via 172.31.255.3 label 302, nexthop 10.0.23.2 Ethernet0/2 label 200](images/pe1_cef_vpn_label_stack.png)

So PE1 pushes the stack **[200 | 302]**. Each label was requested by a different router, with a different protocol, and is read by a different router:

| Label | Requested by | With | Read by | Purpose |
|---|---|---|---|---|
| 200 (outer) | P | LDP | P | carry the packet to PE2's loopback |
| 302 (inner) | PE2 | MP-BGP | PE2 | tell PE2 which VRF and prefix |

P swaps or pops the outer label only, here it pops it because PE2 advertised `imp-null` for its loopback, and the 302 travels untouched from PE1 to PE2. Without the inner label, PE2 would receive a plain IP packet, look it up in the global table, where `192.168.2.0/24` doesn't exist, and drop it.

On PE2, `show bgp vpnv4 unicast all labels` lists the labels it assigned (`In`) and the ones received from PE1 (`Out`, in the 100–199 range), and the VRF part of its LFIB shows what each VPN label does:

![PE2: VPNv4 labels, 302 assigned to 192.168.2.0, 305 to 198.51.100.4/30, 105 and 104 received from PE1; LFIB of VRF CUSTOMER with 302 No Label out Et0/2 to 198.51.100.5 and 305 No Label aggregate/CUSTOMER](images/pe2_vpn_labels_vrf_lfib.png)

- **302 → `No Label`, Et0/2, 198.51.100.5**: PE2 removes the label and sends plain IP to CE2, with no IP lookup at all, because the label already identifies the outgoing interface and next hop. This is the per-prefix mode, and `show mpls forwarding-table labels 302 detail` adds `VPN route: CUSTOMER`.
- **305 → `aggregate/CUSTOMER`**: for the connected `/30` the label only identifies the VRF, and PE2 then does an IP lookup in it, since the next hop depends on which host of the subnet the packet is for.

The end-to-end test from site 1:

![CPE1: ping to 192.168.2.1 from Loopback1 successful; traceroute with PE1, P with labels 200/302, PE2 with label 302, and CE2](images/cpe1_vpn_ping_traceroute.png)

The traceroute shows the stack in flight: no label to PE1, **200/302** on P, only **302** on PE2 after PHP, plain IP to CE2.

There's one more subtlety. P has no route to `192.168.1.1`, so how does its *time exceeded* message reach CPE1? When the TTL of a labelled packet expires, P builds the ICMP message and sends it **forward along the same LSP**, with the original label stack. It reaches PE2, which finds `192.168.1.1` in VRF CUSTOMER and sends it back as a normal VPN packet, with the stack [203 | 105] towards PE1. P relies on the egress PE for anything that concerns the customer. In theory P's hop should show about the same delay as PE2's, since the reply makes the round trip through PE2, but here the IOL timings are too noisy to see it.

## Scenario 4: troubleshooting the LSP (not configured)

The fourth scenario wasn't run in this lab. It removes `mpls ip` from P's interface towards PE2 (`Ethernet0/2` here). OSPF keeps working on that link, so the loopbacks stay reachable and the VPNv4 session between them stays Established. The LDP session P ↔ PE2 drops instead, and P no longer has a label from PE2 for `172.31.255.3/32`: in `show mpls forwarding-table 172.31.255.3 32` the outgoing label becomes **`No Label`**.

With `No Label`, P removes the **whole** stack, VPN label included, and forwards plain IP to PE2. PE2 looks up `192.168.2.1` in the global table, where it doesn't exist, and drops the packet. The result is the classic MPLS VPN failure: ping between the PE loopbacks works, BGP is up, and the customer's ping between the sites fails. Restoring `mpls ip` brings the LDP session back (`show mpls ldp neighbor`) and the VPN with it.

## Scenario 5: eBGP PE-CE routing and as-override (not configured)

In the fifth scenario the static routes are replaced by eBGP, and both sites use AS 65100. The PE-CE sessions come up, but CPE1 receives `192.168.2.0/24` with AS path `12874 65100`, finds its own AS in it, and drops the route as a loop (`debug ip bgp updates` reports the AS path loop). There are two fixes:

| Fix | Configured on | Managed by | Effect |
|---|---|---|---|
| `neighbor <CE> as-override` in `address-family ipv4 vrf CUSTOMER` | PE | provider | the PE replaces 65100 with 12874 in the AS path sent to the CE |
| `neighbor <PE> allowas-in` | CE | customer | the CE accepts routes carrying its own AS |

## Scenario 6: end-to-end verification

`show bgp vpnv4 unicast all labels` and the traceroute from CPE1 were covered in scenario 3. The optional task 17, `no mpls ip propagate-ttl forwarded` on the PEs, wasn't done. It stops copying the IP TTL into the label for customer traffic, so the core hops disappear from the customer's traceroute (CPE1 would see PE1, PE2 and CE2), while a traceroute started by the PE itself, such as PE1's to `172.31.255.3`, still shows P.

## Notes

- **Implicit null and explicit null.** By default the egress router advertises implicit null (label 3) for its own prefixes, and the penultimate router pops the label (`Pop Label`). With `mpls ldp explicit-null` it advertises **explicit null** (label 0) instead: the penultimate router swaps to label 0 (`explicit-n` in its LFIB) and the egress router removes it. The packet keeps a label up to the last hop, which preserves the EXP (QoS) bits, at the cost of the extra lookup PHP is meant to save.
- **No `mpls ip` towards the CEs.** The CEs speak plain IP: MPLS stops at the PE, which pushes the labels on the way in and delivers IP on the way out. Enabling `mpls ip` on the PE-CE interfaces adds nothing, and it wouldn't fix a missing route in a VRF, which is a control plane problem.
- **No `next-hop-self` between the PEs.** The routes a PE puts into VPNv4 from its VRF are local to it, so it advertises them with its own update-source address, the Loopback0, as next hop. The next-hop rewrite that iBGP sometimes needs doesn't apply here.

## Running the lab

```bash
# deploy / destroy (from the rs-lab12-mpls-ldp-l3vpn directory)
clab deploy
clab destroy --cleanup
```

The nodes `cpe1`, `pe1`, `p`, `pe2` and `ce2` are reachable via containerlab console/exec or SSH on 172.20.20.10–50 (user `admin`). The management addresses are the same as the other labs, so only one of them can run at a time. `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every router at once (`open-sessions`).
