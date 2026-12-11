# Policy-Based Routing Lab

## Credits

This lab is based on "LAB07 - Policy-Based Routing" from the ENCOR Hands-On v1.0 course material
by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 5 Cisco IOL routers in OSPF area 0. A branch router (R1) has two exits towards the services router R5: a primary one through R2 and a secondary one through R3. OSPF sends everything through R2, because the R1–R3 link has cost 100. With policy-based routing (PBR), R1 moves **only part** of the traffic to R3, chosen by source and by application, which a destination-based routing table can't do. The lab also applies PBR to the traffic R1 generates itself, with `ip local policy`.

![PBR lab topology](images/pbr_lab_topology.png)

- **OSPF area 0** on every router, process 1, router IDs `10.0.0.n` (the Loopback0 address). All Ethernet links have cost 10 except R1–R3, which has `ip ospf cost 100` on both ends.
- **R4** simulates the hosts of the branch: Loopback10 (`10.7.10.0/24`) is VLAN 10, Loopback20 (`10.7.20.0/24`) is the guest network. They're used as the source of ping, traceroute and telnet.
- **R5** has `203.0.113.10/24` on Loopback1, the "web server", with `ip http server` enabled.
- **R1** holds all the PBR configuration: `PBR-FILIALE` inbound on the interface towards R4, and `PBR-LOCALE` as local policy.

| Config file | Hostname | Role | Loopback0 | Other loopbacks | Mgmt IP |
|---|---|---|---|---|---|
| `configs/r1.cfg` | R1 | branch router, PBR | 10.0.0.1/32 | — | 172.20.20.10 |
| `configs/r2.cfg` | R2 | primary exit | 10.0.0.2/32 | — | 172.20.20.20 |
| `configs/r3.cfg` | R3 | secondary exit | 10.0.0.3/32 | — | 172.20.20.30 |
| `configs/r4.cfg` | R4 | branch hosts | 10.0.0.4/32 | Lo10 10.7.10.1/24, Lo20 10.7.20.1/24 | 172.20.20.40 |
| `configs/r5.cfg` | R5 | services, HTTP server | 10.0.0.5/32 | Lo1 203.0.113.10/24 | 172.20.20.50 |

| Link | Subnet | OSPF cost | PDF subinterface |
|---|---|---|---|
| R4 Et0/1 ↔ R1 Et0/3 | 10.7.14.0/24 (.4, .1) | 10 | `Ethernet0/0.14` |
| R1 Et0/1 ↔ R2 Et0/1 | 10.7.12.0/24 (.1, .2) | 10 | `Ethernet0/0.12` |
| R1 Et0/2 ↔ R3 Et0/1 | 10.7.13.0/24 (.1, .3) | 100 | `Ethernet0/0.13` |
| R2 Et0/2 ↔ R5 Et0/1 | 10.7.25.0/24 (.2, .5) | 10 | `Ethernet0/0.25` |
| R3 Et0/2 ↔ R5 Et0/2 | 10.7.35.0/24 (.3, .5) | 10 | `Ethernet0/0.35` |

In the course PDF every link is an 802.1Q subinterface of `Ethernet0/0`. Here each link is a separate physical interface, so where the PDF says `Ethernet0/0.14` on R1 (the interface where the policy goes), here it is `Ethernet0/3`, and `Ethernet0/0.13` is `Ethernet0/2` on R1 and `Ethernet0/1` on R3. containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. It isn't part of the exercise. The PDF's VRF `LAB` and TFTP server don't exist here: task 1 (`configure replace` of the initial configs) is replaced by the startup configs.

### Starting point

`configs/` holds the **final** state of the lab. The initial configs of the exercise are kept in [`magnetico-lab-templates/cor-lab07-pbr/configs/`](../../magnetico-lab-templates/cor-lab07-pbr/configs/): OSPF and addressing only, no PBR. Tasks A, B and E were configured. Task C (`set ip default next-hop`), task D (IP SLA and `verify-availability`) and the final challenge weren't, and the [Notes](#notes) cover what they would show.

## Scenario 1: the initial state, one path chosen by OSPF

![R1: show ip route 203.0.113.0 with Known via ospf 1, metric 21, a single descriptor block via 10.7.12.2 on Ethernet0/1; show ip ospf interface brief with cost 10 on Et0/3 and Et0/1 and cost 100 on Et0/2](images/r1_ospf_route_costs.png)

R1 has a single route to `203.0.113.0/24`, `metric 21` via `10.7.12.2` (R2). The OSPF cost of a route is the sum of the costs of the **outgoing** interfaces along the path, plus the cost of the interface where the destination network lives (Loopback1 on R5, cost 1). IOL Ethernet interfaces are 10 Mbps and the reference bandwidth is 100 Mbps, so their default cost is 10:

| Path | Computation | Total |
|---|---|---|
| via R2 | R1 Et0/1 (10) + R2 Et0/2 (10) + R5 Lo1 (1) | **21** |
| via R3 | R1 Et0/2 (100) + R3 Et0/2 (10) + R5 Lo1 (1) | **111** |

The path through R3 isn't in the routing table at all, not even as a backup. OSPF installs only the lowest-cost path, or several paths only if they have exactly the same cost (ECMP). The R3 path stays in the LSDB and is recomputed by SPF only if the R2 path fails. EIGRP, by contrast, keeps a feasible successor ready in its topology table. Since the cost 100 is configured on R3's Et0/1 too, R5 also prefers R2 to reach the branch networks, which matters for the return traffic in scenario 2.

Without PBR, the traceroutes from R4 with source Loopback10 and Loopback20 both go through `10.7.12.2`: the two sources go to the same destination, so they find the same route. That's the limit PBR is about.

## How PBR works

A PBR route-map is applied on the interface where the traffic **enters** the router (`ip policy route-map`), and it's evaluated for every packet before the routing table. The sequences are checked in order. At the first `permit` sequence whose `match` clauses fit, the `set` clauses are applied and the packet is forwarded where they say. If the matching sequence is a `deny`, or if no sequence matches, the packet isn't dropped: it's forwarded normally, by the routing table (in practice the CEF FIB, built from the RIB). PBR doesn't change the routing table and isn't advertised to anyone: it only affects forwarding on the router where it's configured.

**A route-map is a generic tool.** It's just "if match, then set". Whether it acts on packets or on routes depends on where it's applied:

| Use | Command | What it evaluates |
|---|---|---|
| PBR | `ip policy route-map` on the ingress interface | every packet entering the interface |
| Local PBR | `ip local policy route-map` | packets generated by the router itself |
| NAT | `ip nat inside source route-map ...` | the first packet of a flow, to choose whether and how to translate it |
| Redistribution | `redistribute ... route-map` | routes (prefixes) |
| BGP | `neighbor ... route-map in/out` | routes received or advertised |

The same `match ip address <ACL>` means different things in the two worlds. In PBR and NAT the ACL is compared with the fields of the **packet**: source, destination, protocol, ports. In redistribution and BGP it's compared with the **prefix** of the route, and ports have no meaning. A non-match also has different consequences: in PBR the packet is routed normally, in NAT it isn't translated, in redistribution the route isn't redistributed.

**ACLs only, no prefix lists.** PBR accepts standard ACLs (source only), extended ACLs, and several ACLs on the same `match` line (logical OR). A prefix list describes routes, not packets. IOS-XE 17.18 accepts `match ip address prefix-list` inside the route-map, but refuses to apply the route-map as a policy. This was tried on R2 with a test route-map and then removed:

```
R2(config-if)#ip policy route-map TESTPBR
% Can not apply route-map TESTPBR to this interface
  if match clause with prefix-list is configured
```

PBR can also match on `match length <min> <max>`, the packet length, another decision the routing table can't take.

## Scenario 2: the guest network on the secondary exit

Task A: all the traffic with source `10.7.20.0/24` must leave R1 towards R3, and everything else follows the routing table.

```
! R1
ip access-list extended OSPITI
 10 permit ip 10.7.20.0 0.0.0.255 any
!
route-map PBR-FILIALE permit 10
 match ip address OSPITI
 set ip next-hop 10.7.13.3
!
interface Ethernet0/3
 ip policy route-map PBR-FILIALE
```

The policy goes on **Ethernet0/3** (PDF `Ethernet0/0.14`), the interface where the users' traffic enters R1. On Et0/1 or Et0/2 it would never see those packets, because they're exit interfaces for that traffic. The destination is `any` on purpose: the requirement covers all the guest traffic, and with `host 203.0.113.10` the policy would move only the traffic to the server. `set ip next-hop` takes precedence over the routing table as long as the next hop is usable: directly connected, on an interface that is up.

![R4: traceroute 203.0.113.10 source Loopback20 through 10.7.14.1, 10.7.13.3, 10.7.35.5; traceroute 203.0.113.10 source Loopback10 through 10.7.14.1, 10.7.12.2, 10.7.25.5; ping 203.0.113.10 source Loopback10 5/5; telnet 203.0.113.10 80 /source-interface Loopback10 Connection refused by remote host](images/r4_traceroutes_web_telnet.png)

The two traceroutes now differ at the second hop: Loopback20 goes through `10.7.13.3` (R3) and `10.7.35.5`, Loopback10 still through `10.7.12.2` (R2) and `10.7.25.5`. Same destination, different source, different path. The `*` on the last hop isn't a loss: the IOS traceroute sends UDP probes, R5 answers with ICMP port unreachable, and IOS rate-limits unreachables (`ip icmp rate-limit unreachable`, one every 500 ms by default), so one of the three answers is suppressed. The rest of this capture belongs to scenario 3.

`debug ip policy` on R1 shows the decision for each packet: `policy match` when a packet matches a `permit` sequence, then `policy routed` with the next hop it's sent to. Traffic that doesn't match is reported as rejected, and goes to normal forwarding. It's a per-packet debug, so it must be used carefully on a production router. While documenting the lab, with the local policy of scenario 4 also configured, its output kept the SSH session busy, so it has no capture here.

### The return traffic is asymmetric

![R5: traceroute 10.7.20.1 source Loopback1 through 10.7.25.2, 10.7.12.1, 10.7.14.4](images/r5_return_traceroute_via_r2.png)

R5 knows nothing about R1's policy. It answers `10.7.20.1` using its own routing table, the OSPF path through R2, because the R3–R1 link costs 100 from R3's side too. The guest traffic goes R4 → R1 → R3 → R5 and comes back R5 → R2 → R1 → R4. The consequences:

- **A stateful firewall** on one of the two paths would see only half of each session and drop it.
- **uRPF in strict mode** would drop the guest traffic: with `ip verify unicast source reachable-via rx` on R5's Et0/2 (towards R3), the packets from `10.7.20.1` arrive on Et0/2, but R5's best route back to `10.7.20.0/24` leaves from Et0/1. With PBR, uRPF has to be in loose mode, or the path has to be made symmetric.
- **Making it symmetric** is the third point of the final challenge: a policy on R5 that sends the traffic destined to `10.7.20.0/24` to R3 (`10.7.35.3`). It wasn't configured. In this lab the "server" is R5's own Loopback1, so its replies are generated by R5 itself and need `ip local policy route-map` (scenario 4). With a real server behind R5, it would be an `ip policy` on the interface towards the server.

## Scenario 3: the web traffic of VLAN 10 on the secondary exit

Task B: from VLAN 10, only web traffic (TCP 80) to the services network must use R3. The rest of VLAN 10 stays on R2. This is the case where PBR is really needed: the decision depends on the protocol and the port, fields that the routing table never looks at.

```
! R1
ip access-list extended WEB-LAN10
 10 permit tcp 10.7.10.0 0.0.0.255 host 203.0.113.10 eq www
!
route-map PBR-FILIALE permit 20
 match ip address WEB-LAN10
 set ip next-hop 10.7.13.3
```

A separate sequence with its own ACL, instead of another line in `OSPITI`, keeps the two rules apart: `show route-map` then has a counter for each. The ACL here is called `WEB-LAN10` (the PDF calls it `WEB-VLAN10`) and matches `host 203.0.113.10`. The PDF's requirement is the whole `203.0.113.0/24`, `203.0.113.0 0.0.0.255`, which would also cover other servers on that network. With only one server, the result is the same. The route-map is already applied on Et0/3, so the new sequence needs nothing else.

![R1: show ip policy with local PBR-LOCALE and Ethernet0/3 PBR-FILIALE; show route-map PBR-FILIALE with sequence 10 OSPITI 9 packets 540 bytes and sequence 20 WEB-LAN10 1 packets 66 bytes, both with set ip next-hop 10.7.13.3](images/r1_pbr_filiale_counters.png)

The counters were cleared (`clear route-map counters PBR-FILIALE`) before the R4 tests of the previous capture:

- **Sequence 10, 9 packets of 60 bytes**: the probes of the guest traceroute, 3 per hop. 60 bytes is the size of an IOS traceroute probe. The default ping is 100 bytes.
- **Sequence 20, 1 packet of 66 bytes**: the TCP SYN of the telnet to port 80 from Loopback10. The ping from Loopback10 isn't counted anywhere: it's ICMP, it matches neither ACL, and it's routed normally through R2.

**The HTTP server of R5 refuses the connections.** R5 has `ip http server`, and `show tcp brief all` shows port 80 in `LISTEN`, but the connection is refused from R4, from R2, from R5 itself and from the management network, HTTPS included. Toggling `ip http server` didn't help. In this IOL image the HTTP service doesn't answer, so the PDF's `GET /` can't be done. For the PBR it doesn't matter: `Connection refused` means that the SYN reached R5 and R5 answered with a TCP RST. The SYN is a TCP packet to port 80, so it matches `WEB-LAN10` and is policy-routed. Only one packet is counted because the session ends right there.

### Why the traceroute isn't enough here

The IOS traceroute uses **UDP** probes to high ports (from 33434 up), not TCP to port 80. Its probes never match `WEB-LAN10`, so they always follow R2: the traceroute would show a path that the web traffic doesn't take. A policy based on the application has to be verified by generating that application's traffic (the telnet to port 80) and reading the counters. The traceroute probes and the answers to them, by implementation:

| | Probes sent | Answer from intermediate routers | Answer from the destination |
|---|---|---|---|
| **IOS** `traceroute` | UDP, ports from 33434 up | ICMP time exceeded | ICMP port unreachable |
| **Linux** `traceroute` (default) | UDP, ports from 33434 up | ICMP time exceeded | ICMP port unreachable |
| **Windows** `tracert` | ICMP echo request | ICMP time exceeded | ICMP echo reply |

The mechanism is always the same, a TTL that starts from 1 and grows. Only the probe changes, and therefore the way the destination says "you're here". Linux can choose the probe: `traceroute -I` uses ICMP like Windows, and `traceroute -T -p 80` sends **TCP SYNs to port 80**. From a Linux host in VLAN 10, that traceroute would match `WEB-LAN10` and show the real path through R3. The IOS traceroute can't do it: its `port` option changes the destination port, but the probes stay UDP. In the other direction, a firewall that blocks high UDP ports or ICMP breaks the traceroute while the application traffic passes.

## Scenario 4: traffic generated by the router

Task E: pings from R1 with source Loopback0 to `203.0.113.10` must go through R3. Traffic generated by R1 itself (ping, traceroute and telnet from its CLI, routing protocol packets) doesn't **enter** any interface, so the `ip policy` on Et0/3 never sees it. It needs a **global** command, `ip local policy route-map`, which isn't configured under an interface and covers all the traffic the router originates.

```
! R1
ip access-list extended LOCALE
 10 permit icmp host 10.0.0.1 host 203.0.113.10
 20 permit udp host 10.0.0.1 host 203.0.113.10
!
route-map PBR-LOCALE permit 10
 match ip address LOCALE
 set ip next-hop 10.7.13.3
!
ip local policy route-map PBR-LOCALE
```

The PDF's ACL has only the ICMP line, with destination `any`. With ICMP only, the ping from Loopback0 is policy-routed but the traceroute isn't, because its probes are UDP. The IOS traceroute has no option to send ICMP probes: the extended traceroute (`traceroute` and Enter) asks for protocol, source, DSCP, timeout, probe count, TTL, port and IP options, and the probes are always UDP. The `egress <interface>` option forces the exit interface bypassing the routing table, but it bypasses PBR too, so it doesn't test the policy. The fix is the other way round: the second ACL line matches the UDP probes. Without ports it matches any UDP from Loopback0 to the server, which is fine with source and destination this narrow. A stricter version would add `range 33434 33534`.

![R1: traceroute 203.0.113.10 source Loopback0 through 10.7.13.3 and 10.7.35.5; traceroute 203.0.113.10 without source through 10.7.12.2 and 10.7.25.5; show route-map PBR-LOCALE with 6 packets, 330 bytes](images/r1_local_policy_traceroutes.png)

- **With `source Loopback0`** the first hop is `10.7.13.3`: the probes have source `10.0.0.1`, match `LOCALE` and are sent to R3. `show ip policy` (scenario 3 capture) lists the local policy as `local PBR-LOCALE`.
- **Without a source** the first hop is `10.7.12.2`. A packet generated by the router takes as source the address of the exit interface chosen by the routing table, here Et0/1, `10.7.12.1`. That doesn't match `host 10.0.0.1`, so the packet is routed normally.
- **The counter** has 6 packets, the probes of the first traceroute only (2 hops, 3 probes each).

Two differences from the interface policy. There's **only one** local policy per router, because it's a global command: more rules mean more sequences in the same route-map. And its ACL must be **narrow**: the locally generated traffic also includes OSPF hellos, BGP sessions and keepalives, and a broad match like `permit ip any any` with a `set ip next-hop` could divert them too. Typical real uses are management traffic (syslog, SNMP traps, NTP, TACACS/RADIUS) that must leave through a specific link, and IP SLA probes that must measure a specific exit even when the routing table prefers the other one.

## Notes

These go beyond what the lab configures.

- **`set ip next-hop` vs `set ip default next-hop` (task C, not configured).** `set ip next-hop` is used whatever the routing table contains, as long as the next hop is usable. If it isn't, IOS tries the next address of the list, and then falls back to the routing table. `set ip default next-hop` checks the routing table **first**: if there's an **explicit** route for the destination, it's used and the `set` is ignored. If there's only the default route `0.0.0.0/0`, or no route at all, the policy's next hop is used, because the default route doesn't count as explicit. It works as a default route only for the selected sources. In this lab, with `set ip default next-hop 10.7.13.3` in sequence 10, the guest traffic to `203.0.113.10` would go back through R2, because R1 has an OSPF route for `203.0.113.0/24`, while the traffic to `198.18.0.1`, which nobody knows, would be sent to R3. R3 has no route for it either, so it would stop there.
- **`set interface` and `set default interface`** choose the exit interface instead of the next hop, with the same "always" and "only if there's no explicit route" logic. They make sense only on point-to-point links: on Ethernet the router still needs to know which neighbor to send the frame to.
- **`verify-availability` (task D, not configured).** `set ip next-hop` checks only that the next hop is on a connected subnet with the interface up. If R3 dies but the R1–R3 link stays up (a switch in between, or R3 shutting down its own interface), `10.7.13.3` still looks valid, ARP fails, and the guest traffic is lost instead of returning to the routing table. `set ip next-hop verify-availability 10.7.13.3 1 track 1`, with a track object following an IP SLA ICMP probe to `10.7.13.3`, uses the next hop only while the track is up. Otherwise it moves to the next sequence number of the list, or to the routing table.
- **A `deny` sequence in a PBR route-map** doesn't drop anything. It excludes the matching packets from the policy, and they're routed normally. The second point of the challenge would use it to keep guest traffic to `10.0.0.0/8` on the routing table: a `route-map PBR-FILIALE deny 5` matching an ACL with `permit ip 10.7.20.0 0.0.0.255 10.0.0.0 0.255.255.255`, before sequence 10. The same exclusion can be done with a `deny` line at the top of the ACL, as in the [ENARSI PBR lab](../../enarsi/rs-lab08-pbr-route-redistribution/README.md#policy-based-routing).
- **PBR and CEF.** With CEF the policy is part of the fast forwarding path, and on switches with ASICs it's programmed in TCAM and runs in hardware. The ACL hit counters aren't reliable with PBR: check `Policy routing matches` in `show route-map`.

## Running the lab

```bash
# deploy / destroy (from the cor-lab07-pbr directory)
clab deploy
clab destroy --cleanup
```

The nodes `r1`–`r5` are reachable via containerlab console/exec or SSH on 172.20.20.10–50 (user `admin`). The management addresses are the same as the other labs, so only one of them can run at a time. `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every router at once (`open-sessions`).
