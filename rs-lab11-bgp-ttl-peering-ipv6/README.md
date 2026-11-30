# BGP TTL Control, Loopback Peering and IPv6 Lab

## Credits

This lab is based on "LAB11 - BGP: controllo del TTL, peering tra loopback e IPv6" from the ENARSI Hands-On v1.0 course material
by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 6 Cisco IOL routers, split into two independent parts. Each part reproduces one or more ENARSI exam questions about BGP sessions that don't come up. The causes are all different: the eBGP connected check, a filter on the path, and a neighbor that isn't activated in any address family. The lab also covers MP-BGP for IPv6 and, on paper, route flap dampening.

![BGP TTL control, loopback peering and IPv6 lab topology](images/bgp-ttl-peering-ipv6_lab_topology.png)

- **Top part, eBGP between three AS**: R1 (AS 100) and R2 (AS 200) peer between their Loopback0s over IPv4 (scenario 1) and on the link addresses over IPv6 (scenario 3). R6 (AS 6502) is an external partner reachable only over IPv6 (scenario 4). R2's Loopback10 (`10.140.217.0/24`) is the prefix used for the flapping scenario (scenario 5).
- **Bottom part, AS 65000**: PE1 and PE3 run iBGP between their Loopback0s through P2 (scenario 2). P2 doesn't run BGP: OSPF area 0, already configured in the initial state, carries the loopbacks. An ACL on P2 blocks the session.

| Config file | Hostname | Role | Loopbacks | AS | Mgmt IP |
|---|---|---|---|---|---|
| `configs/r1.cfg` | R1 | eBGP towards R2 | Lo0 10.1.1.1/32, 2001:DB8::1/128 | 100 | 172.20.20.10 |
| `configs/r2.cfg` | R2 | eBGP towards R1 and R6 | Lo0 10.1.1.2/32, 2001:DB8::2/128; Lo1 100A:0:100C::1/64; Lo2 200A:0:200C::1/64; Lo10 10.140.217.1/24 | 200 | 172.20.20.20 |
| `configs/pe1.cfg` | PE1 | iBGP towards PE3 | Lo0 10.255.255.1/32 | 65000 | 172.20.20.30 |
| `configs/p2.cfg` | P2 | core, OSPF only, ACL `FILTRO-CORE` | Lo0 10.255.255.2/32 | — | 172.20.20.40 |
| `configs/pe3.cfg` | PE3 | iBGP towards PE1 | Lo0 10.255.255.3/32 | 65000 | 172.20.20.50 |
| `configs/r6.cfg` | R6 | partner, IPv6 only, `bgp router-id 3.3.3.3` | Lo1 1001:ABC:2011:7::1/64 | 6502 | 172.20.20.60 |

| Link | IPv4 | IPv6 | Used for |
|---|---|---|---|
| R1 Et0/1 ↔ R2 Et0/1 | 192.168.1.0/24 (.1, .2) | 2001:DB8:12::/64 (::1, ::2) | eBGP IPv4 Lo0 ↔ Lo0, eBGP IPv6 |
| R2 Et0/2 ↔ R6 Et0/1 | — | AB01:2011:7:100::/64 (::1, ::3) | eBGP IPv6 |
| PE1 Et0/1 ↔ P2 Et0/1 | 10.0.12.0/24 (.1, .2) | — | OSPF area 0 |
| P2 Et0/2 ↔ PE3 Et0/1 | 10.0.23.0/24 (.2, .3) | — | OSPF area 0 |

In the course PDF every link is an 802.1Q subinterface of `Ethernet0/0` (`Ethernet0/0.12`, `.26`, `.34`, `.45`). Here each link is a separate physical interface: VLAN 12 is R1/R2 `Et0/1`, VLAN 26 is R2 `Et0/2` ↔ R6 `Et0/1`, VLAN 34 is PE1/P2 `Et0/1`, and VLAN 45 is P2 `Et0/2` ↔ PE3 `Et0/1`. So where the PDF says `Ethernet0/0.34` on P2, here it's `Ethernet0/1`. containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. The PDF calls R3, R4 and R5 by the hostnames of the exam question, PE1, P2 and PE3, and so does this lab.

### Starting point

`configs/` holds the **final** state of the lab. The initial configs of the exercise are kept in [`magnetico-lab-templates/rs-lab11-bgp-ttl-peering-ipv6/configs/`](../magnetico-lab-templates/rs-lab11-bgp-ttl-peering-ipv6/configs/). In that state none of the three BGP sessions comes up, each for a different reason:

| Session | Initial state | Cause |
|---|---|---|
| R1–R2, IPv4 between loopbacks | `Idle` on both | no route to the neighbor's loopback, no `update-source`, connected check |
| PE1–PE3, iBGP between loopbacks | `Idle` / `Active` | ACL on P2 dropping TCP port 179 |
| R2–R6, IPv6 on the link | `Idle` on R2, missing on R6 | R6 doesn't activate the neighbor in any address family |

A neighbor appearing in `show ip bgp summary` only means it's configured. A session is up (Established) when the `State/PfxRcd` column shows a **number**, the received prefixes, instead of a state name like `Idle` or `Active`.

## Scenario 1: eBGP between loopbacks and the connected check

R1 and R2 start with the exam configuration: only `neighbor 10.1.1.2 remote-as 200` on R1 and `neighbor 10.1.1.1 remote-as 100` on R2. Three separate problems stand between this and a working session, and they have to be solved in order.

**1. A route to the neighbor's loopback.** Without it BGP doesn't even try to open TCP. Between two different AS an IGP isn't an option (it would mean sharing internal topology), so the usual answer is a static route:

```
! R1
ip route 10.1.1.2 255.255.255.255 192.168.1.2
! R2
ip route 10.1.1.1 255.255.255.255 192.168.1.1
```

**2. The source address.** Without `update-source`, a router opens the TCP connection from the IP of its outgoing interface, `192.168.1.1` on R1. R2 only accepts connections from an address configured as a neighbor (`10.1.1.1`), so the session would be refused. `neighbor ... update-source Loopback0` is needed on both sides. On IOS it doesn't show up in `show ip bgp neighbors` until a TCP connection exists, when the `Local host` / `Foreign host` lines appear.

**3. The connected check.** With the route and the source in place, the session is still `Idle`, and the ping between the loopbacks works. `show ip bgp neighbors 10.1.1.2` on R1 explains why:

```
  BGP state = Idle, down for never
  Address tracking is enabled, the RIB does have a route to 10.1.1.2
  External BGP neighbor not directly connected.
  External BGP neighbor configured for connected checks (single-hop no-disable-connected-check)
  Interface associated: (none) (peering address NOT in same link)
  No active TCP connection
```

By default IOS sends eBGP packets with TTL 1 and, before opening the session, checks that the neighbor's address is on a directly connected network. `10.1.1.2/32` is reached through a static route, so the check fails and R1 doesn't even send a SYN: there's `No active TCP connection`.

**The TTL itself isn't the problem.** The two routers are adjacent: a packet from R1's Loopback0 to R2's Loopback0 crosses the link and is delivered locally, without being forwarded by any router, so its TTL never decreases. `ping` on IOS has no TTL option, but `traceroute` does, and it stops at the first hop even when it's allowed to go to TTL 2:

```
R1#traceroute 10.1.1.2 source loopback 0 ttl 1 2
Tracing the route to 10.1.1.2
  1 192.168.1.2 1 msec *  1 msec
```

### Three ways to turn off the check

The exercise compares three solutions. All three were tested in this lab, on both routers, one at a time:

| Command | Connected check | Outgoing TTL | Incoming TTL check | Session |
|---|---|---|---|---|
| `neighbor ... ebgp-multihop 2` | off, as a side effect | 2 | none | Established |
| `neighbor ... disable-connected-check` | off, and nothing else | 1 | none | Established |
| `neighbor ... ttl-security hops 1` | **still on** | 255 | ≥ 254 | stays `Idle` |
| `neighbor ... ttl-security hops 2` | off | 255 | ≥ 253 | Established |

- **`ebgp-multihop 2`** raises the outgoing TTL and, since a neighbor "up to 2 hops away" can't be on a connected network, disables the check. On R1 the neighbor shows `External BGP neighbor may be up to 2 hops away` and `NOT configured for connected checks (multi-hop no-disable-connected-check)`. It's the check that unblocks the session, not the higher TTL, which isn't needed here.
- **`disable-connected-check`** only turns the check off and leaves the outgoing TTL at 1. It's the most precise fix for two adjacent routers peering between loopbacks, and it's the answer to the exam question. It's needed on **both** sides: configured only on R1, R1 moves to `Active` and sends its SYN, but R2 still has the check on, keeps the neighbor in `Idle`, and a BGP speaker in `Idle` refuses incoming connections. The session only comes up when R2 has it too.
- **`ttl-security hops <n>`** (GTSM, RFC 5082) works the other way round: it sends BGP packets with TTL 255 and accepts only those that arrive with TTL ≥ 255 − n, so a spoofed packet from a router further away can't reach the session. It's mutually exclusive with `ebgp-multihop`: configuring both on the same neighbor returns `Remove ttl-security before configuring ebgp-multihop`. With `hops 1` IOS treats the neighbor as single-hop and **keeps the connected check**, so the loopback session stays `Idle`. With `hops 2` the check is off and the session comes up.

`ttl-security hops 2` was the last solution tried, and it's the one left in `configs/` (together with the static route and `update-source Loopback0` on both routers):

```
! R1 (R2 is the mirror image towards 10.1.1.1)
router bgp 100
 neighbor 10.1.1.2 remote-as 200
 neighbor 10.1.1.2 ttl-security hops 2
 neighbor 10.1.1.2 update-source Loopback0
!
ip route 10.1.1.2 255.255.255.255 192.168.1.2
```

The session is Established and R1 receives R2's `10.140.217.0/24` with next hop `10.1.1.2`. The neighbor output shows all the pieces: the check is off (`multi-hop`), the TCP connection goes from `10.1.1.1` to `10.1.1.2:179` thanks to `update-source`, and GTSM sends with `Outgoing TTL 255` and accepts down to `Mininum incoming TTL 253` (sic, that's how IOS spells it):

![R1: eBGP neighbor 10.1.1.2 with ttl-security hops 2, update-source and static route, Established, outgoing TTL 255, minimum incoming TTL 253, prefix 10.140.217.0/24 received](images/r1_ebgp_loopback_ttl_security.png)

As a rule of thumb: between two eBGP routers with a single link, peering on the interface addresses is simpler and loses nothing. Loopback peering pays off with several parallel links, and then `disable-connected-check` (or `ttl-security hops 2`, for the extra protection) is the right tool. `ebgp-multihop` is for neighbors that are really several hops away.

## Scenario 2: iBGP through a filtering core router

PE1 and PE3 have everything an iBGP session between loopbacks needs: OSPF carries `10.255.255.1/32` and `10.255.255.3/32`, the ping between the loopbacks works, and both use `update-source Loopback0`. iBGP sends with TTL 255 and has no connected check. Yet the session doesn't come up. `debug ip tcp transactions` and `debug ip icmp` on PE1, followed by `clear ip bgp *`, show what happens to each attempt:

```
TCP: sending SYN, seq 49822855, ack 0
TCP0: Connection to 10.255.255.3:179, advertising MSS 1460
TCP0: state was CLOSED -> SYNSENT [27236 -> 10.255.255.3(179)]
ICMP: dst (10.255.255.1) administratively prohibited unreachable rcv from 10.0.12.2
TCP0: ICMP destination unreachable received
TCP0: state was SYNSENT -> CLOSED [27236 -> 10.255.255.3(179)]
```

The SYN leaves from the loopback, but instead of a SYN-ACK PE1 gets an ICMP unreachable with code **administratively prohibited**, which means "a filter dropped your packet". It comes from `10.0.12.2`, P2's address towards PE1: the SYN never reached PE3. P2 has an inbound ACL on both core interfaces:

```
! P2 (initial)
ip access-list extended FILTRO-CORE
 deny tcp any any eq bgp
 deny tcp any eq bgp any
 permit ip any any
!
interface Ethernet0/1
 ip access-group FILTRO-CORE in
interface Ethernet0/2
 ip access-group FILTRO-CORE in
```

The first line drops every packet *to* port 179, the second every packet *from* port 179, and the last one lets everything else through, including OSPF and ICMP. That's why the ping works and BGP doesn't. P2 doesn't need BGP to carry the session: for P2 these are ordinary TCP packets between two addresses it knows through OSPF.

The minimal fix keeps the policy and opens a hole only for the PE1–PE3 session, before the `deny` lines. A TCP session has packets in both directions: one line isn't enough. With only the first line, PE1's SYNs passed, but PE3's SYN-ACKs (source port 179) hit the second `deny`, and the two counters grew together. While waiting for an answer that never came, PE1 showed the neighbor in `Active` instead of `Idle`. Two lines are needed:

```
! P2
ip access-list extended FILTRO-CORE
 5 permit tcp host 10.255.255.1 host 10.255.255.3 eq bgp
 6 permit tcp host 10.255.255.3 eq bgp host 10.255.255.1
```

Line 5 carries PE1's packets to PE3's port 179, line 6 PE3's answers from port 179. The session comes up, opened by PE1 (`Local port` random, `Foreign port: 179`):

![PE1: iBGP neighbor 10.255.255.3 Established, TCP from 10.255.255.1 to 10.255.255.3 port 179, ping between the loopbacks](images/pe1_ibgp_established_through_p2.png)

On P2 the BGP traffic now matches lines 5 and 6, and line 10 almost stops growing:

![P2: FILTRO-CORE inbound on Et0/1 and Et0/2, the two permit lines for the PE1-PE3 session above the deny lines with their counters](images/p2_filtro_core_acl_bgp_permit.png)

These two lines only cover a session opened by PE1. If PE3 were the one opening it (for example after a reload of PE1), its SYN to `10.255.255.1:179` would hit line 10. Covering both directions takes two more lines, the mirror image of 5 and 6 (`permit tcp host 10.255.255.3 host 10.255.255.1 eq bgp` and `permit tcp host 10.255.255.1 eq bgp host 10.255.255.3`). They aren't configured in this lab, and the 2 matches on line 10 are probably PE3's own attempts.

The optional test in the PDF, `no ip unreachables` on P2 with the original filter, wasn't done. It would only change the symptom: without the ICMP message PE1 would stay in `Active` until the TCP timeout instead of giving up at once, and the session would still be blocked.

## Scenario 3: MP-BGP for IPv6

The same BGP process carries IPv4 and IPv6 in separate **address families**. A neighbor is defined once, at the process level, with `remote-as` (that defines the TCP session), and then **activated** in each address family whose prefixes it should exchange. Here the session runs over IPv6, between the global addresses of the R1–R2 link:

```
! R1 (R2 is the mirror image towards 2001:DB8:12::1, announcing 2001:DB8::2/128)
router bgp 100
 neighbor 2001:DB8:12::2 remote-as 200
 !
 address-family ipv4
  no neighbor 2001:DB8:12::2 activate
 exit-address-family
 !
 address-family ipv6
  network 2001:DB8::1/128
  neighbor 2001:DB8:12::2 activate
 exit-address-family
```

- **`no neighbor ... activate` in the IPv4 family.** IOS has `bgp default ipv4-unicast` on by default, which automatically activates *every* neighbor in the IPv4 unicast family, IPv6 neighbors included. That's why it was never needed for the IPv4 sessions in scenarios 1 and 2, and why, without the `no ... activate` line, the IPv6 neighbor would also show up in `show bgp ipv4 unicast summary`. For any other family (IPv6, VPNv4...) `activate` is always required. Many configurations use `no bgp default ipv4-unicast` and activate every neighbor by hand, as R6 does.
- **`network` in IPv6** takes the prefix with its length (`2001:DB8::1/128`) and, as in IPv4, the prefix has to be in the routing table. A typo with the link prefix (`2001:DB8:12::1/128`) is accepted on R1 too, because IOS installs a `/128` local route for every interface address, so R1 would announce its link address instead of its loopback.

R1 receives four prefixes from R2: R2's loopback, its two IPv6 LANs, and R6's `1001:ABC:2011:7::/64` once scenario 4 is fixed (AS path `200 6502`). In the BGP table the next hop is R2's **global** address on the link, `2001:DB8:12::2`. In the routing table it's R2's **link-local** address: on a shared link an IPv6 eBGP neighbor advertises both next hops in the same update, and IOS forwards through the link-local one (`show bgp ipv6 unicast 2001:DB8::2/128` lists both, `2001:DB8:12::2 (FE80::A8BB:CCFF:FE00:510)`). The pings from R1's Loopback0 reach R2's loopback and R6's Loopback1, two AS away:

![R1: IPv6 neighbor 2001:DB8:12::2 with 4 prefixes, BGP next hop 2001:DB8:12::2, routing table next hop FE80::A8BB:CCFF:FE00:510, pings to 2001:DB8::2 and 1001:ABC:2011:7::1](images/r1_mpbgp_ipv6_routes.png)

### IPv6 prefixes over an IPv4 session (not configured)

The optional task 13 wasn't done in this lab. The idea is that the transport of the session and the prefixes it carries are independent: activating the IPv4 neighbor `10.1.1.2` in `address-family ipv6` makes the loopback session carry IPv6 prefixes too. The problem is the next hop. An IPv6 prefix needs an IPv6 next hop, and R2's session address is IPv4, so R2 advertises the **IPv4-mapped** address `::FFFF:10.1.1.2`. R1 has no IPv6 route to it, so the prefix is inaccessible (no `>`, not installed). The fix is an outbound route-map on R2 that sets a real IPv6 next hop:

```
! R2
route-map V6-NH permit 10
 set ipv6 next-hop 2001:DB8:12::2
!
router bgp 200
 address-family ipv6
  neighbor 10.1.1.1 activate
  neighbor 10.1.1.1 route-map V6-NH out
```

The same principle, with MPLS labels instead of a route-map, is what 6PE uses to carry IPv6 across an IPv4-only MPLS core.

## Scenario 4: an IPv6 neighbor that isn't activated

R2 and R6 are directly connected on `AB01:2011:7:100::/64` and the ping between them works, but R2 sees the partner in `Idle`. `debug ip bgp all` on R2 after `clear bgp ipv6 unicast *`:

```
BGP: AB01:2011:7:100::3 active went from Idle to Active
BGP: AB01:2011:7:100::3 open active, local address AB01:2011:7:100::1
BGP: AB01:2011:7:100::3 open failed: Connection refused by remote host
```

`Connection refused by remote host` means R6 received the SYN and answered with a TCP RST, a millisecond later. The difference with scenario 2 is who answers: there a router in the middle sent an ICMP and the SYN never arrived, here the neighbor itself received it and refused the session. R6's initial config shows why:

```
! R6 (initial)
router bgp 6502
 bgp router-id 3.3.3.3
 no bgp default ipv4-unicast
 neighbor AB01:2011:7:100::1 remote-as 200
 !
 address-family ipv6
  network 1001:ABC:2011:7::/64
 exit-address-family
```

The neighbor is defined with `remote-as`, but with `no bgp default ipv4-unicast` it isn't activated in IPv4 automatically, and nothing activates it in IPv6. A neighbor that isn't active in any address family doesn't open a session and refuses incoming connections. It doesn't even appear in R6's `show bgp ipv6 unicast summary`. R6 also needs `bgp router-id`: the BGP router ID is a 32-bit value, and R6 has no IPv4 address to take it from.

The minimal fix is one line on R6, inside the address family (`remote-as` stays at the process level, where it belongs):

```
! R6
router bgp 6502
 address-family ipv6
  neighbor AB01:2011:7:100::1 activate
```

R2's debug then shows the BGP state machine going through `OpenSent` → `OpenConfirm` → `Established`, after checking the AS in R6's OPEN message (`rcvd OPEN w/ remote AS 6502`). R6 receives 4 prefixes from R2, `100A:0:100C::/64`, `200A:0:200C::/64`, `2001:DB8::2/128` and R1's `2001:DB8::1/128` with AS path `200 100`, and R1's ping to `1001:ABC:2011:7::1` above crosses three AS:

![R6: no bgp default ipv4-unicast, neighbor AB01:2011:7:100::1 activated in the IPv6 address family, session Established with 4 prefixes](images/r6_ipv6_neighbor_activated.png)

`ebgp-multihop` isn't needed here: the peering uses the link addresses, so the neighbor is directly connected, TTL 1 is enough, and the SYN does reach R6. A TTL problem would never produce a `Connection refused`.

## Scenario 5: route flap dampening (not configured)

The last scenario wasn't run in this lab. In it, R2's Loopback10 is shut and unshut a few times about 10 seconds apart. Every time it goes down R2 sends R1 a **withdraw**, and every time it comes back an **update**. On R1, `show ip bgp 10.140.217.0/24` alternates between `% Network not in table` and the route, exactly like in the exam question. In a large network each flap is propagated to every BGP speaker downstream.

**Route flap dampening** (`bgp dampening` under `address-family ipv4` on R1) gives each prefix a penalty that grows with every flap and decays over time. IOS defaults:

| Parameter | Default | Meaning |
|---|---|---|
| Penalty per flap | 1000 | added every time the prefix is withdrawn |
| Suppress limit | 2000 | above this value the prefix is suppressed: not used and not advertised |
| Half-life | 15 min | the penalty halves every 15 minutes |
| Reuse limit | 750 | below this value the prefix is usable again |
| Max suppress time | 60 min | upper bound on how long a prefix stays suppressed |

After two or three flaps in a row the penalty crosses 2000 and R1 stops using the prefix. In `show ip bgp` a withdrawn prefix whose history is being kept is marked `h` (history), a suppressed one `d` (damped). `show ip bgp dampening flap-statistics` and `show ip bgp dampening dampened-paths` show the counters. R2 keeps advertising the prefix (`show ip bgp neighbors 10.1.1.1 advertised-routes`): suppression is a local decision on R1, which ignores the prefix until the penalty decays below 750, or until it's released by hand with `clear ip bgp dampening 10.140.217.0 255.255.255.0`. Dampening doesn't remove the cause of the instability, the flapping interface. It protects R1's neighbors from the churn by hiding an unstable prefix for a while.

## Exam questions

**Question 1** (scenario 1): R1 and R2 peer between loopbacks with only `remote-as` configured. The two correct answers are the ones with the static route, `update-source Loopback0` and **`disable-connected-check`**, on R1 towards `10.1.1.2` and on R2 towards `10.1.1.1`.

- The two `ttl-security hops 1` options don't work: with `hops 1` the connected check stays on and the loopback session stays `Idle`, as tested above. `hops 2` would work.
- The last option is labelled R2 but configures `router bgp 100` and a route to R2's own loopback.

**Question 2** (scenario 2): the PE1–PE3 iBGP session doesn't come up, while the ping between the loopbacks works and PE1 receives an *administratively prohibited* ICMP from `10.0.12.2`. The answer is **"Remove the traffic filtering rules on P2 blocking the BGP communication between PE1 and PE3"**.

- PE3 already uses its loopback as source, so "Ensure that the PE3 loopback address is used as a source" changes nothing.
- "Disable sending ICMP unreachables on P2" only hides the symptom: the filter still drops the SYNs.
- "P2 must have a route to PE3" is already true through OSPF, and P2 doesn't need BGP to forward the session.

**Question 3** (scenario 4): R1 (here R2) sees the partner R3 (here R6) in `Idle` with `Connection refused by remote host`, while the ping works. The answer is **"R3: router bgp 6502, address-family ipv6, neighbor AB01:2011:7:100::1 activate"**.

- The local router already has the neighbor activated: it's the side that tries to connect.
- Both `ebgp-multihop 255` options are wrong: the routers are directly connected, the SYN arrives, and the refusal is an RST from the neighbor, not a TTL problem.

**Question 4** (scenario 5): a prefix is repeatedly withdrawn and re-advertised. The answer is **`router bgp 100`, `bgp dampening`**.

- `neighbor ... transport multi-session` uses a separate TCP session per address family, and has nothing to do with unstable prefixes.
- `neighbor ... transport connection-mode passive` makes the router wait for the neighbor to open the TCP connection. It only changes who starts the session.
- `bgp graceful-restart` keeps routes while a neighbor's BGP process restarts. It's about a session going down, not a single prefix flapping.

## Running the lab

```bash
# deploy / destroy (from the rs-lab11-bgp-ttl-peering-ipv6 directory)
clab deploy
clab destroy --cleanup
```

The nodes `r1`, `r2`, `pe1`, `p2`, `pe3` and `r6` are reachable via containerlab console/exec or SSH on 172.20.20.10–60 (user `admin`). `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every router at once (`open-sessions`).
