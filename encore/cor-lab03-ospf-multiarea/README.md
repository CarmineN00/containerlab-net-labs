# OSPFv2 Multi-Area Lab: Area Types, Summarization and Filters

## Credits

This lab is based on "LAB03 - OSPFv2 multi-area: tipi di area, summarization e filtri" from the ENCOR Hands-On v1.0 course material
by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 5 Cisco IOL routers in three OSPF areas. The R1–R2–R3 triangle is the backbone. R2 is the ABR towards area 1, where R4 is also an ASBR because it redistributes two external networks. R3 becomes the ABR towards area 2, where R5 advertises four `/24` networks that can be summarized. The lab starts with R3 not running OSPF at all. It goes through router roles and LSA types, summarization on the ABR (`area range`) and on the ASBR (`summary-address`), the special area types (NSSA, totally stubby, totally NSSA) and the two ways of filtering routes (`area filter-list` on the ABR, `distribute-list in` on a single router).

![OSPF multi-area lab topology](images/ospf-multiarea_lab_topology.png)

- **Area 0** is the triangle R1–R2–R3 plus the Loopback0 of the three routers.
- **Area 1** is the R2–R4 link and R4's Loopback0. R4 redistributes its connected Loopback10 and Loopback11 (`192.168.40.0/24`, `192.168.41.0/24`), so they are external routes. In the final state area 1 is a **totally NSSA**, and R4 advertises the two networks as a single `/23`.
- **Area 2** is the R3–R5 link and R5's loopbacks. Loopback1-4 (`172.20.0.0/24`, `172.20.1.0/24`, `172.20.16.0/24`, `172.20.32.0/24`) have `ip ospf network point-to-point`, so they're advertised with their real `/24` mask instead of as `/32` host routes. In the final state area 2 is **totally stubby**, and R3 summarizes it as `172.20.0.0/18`.
- **OSPF process 1** on every router except **R3, which uses process 3**, enabled per interface with `ip ospf 3 area` and without any `network` command. Router IDs are `10.0.0.n`, the Loopback0 address.

| Config file | Hostname | Role | Loopback0 | Other loopbacks | Mgmt IP |
|---|---|---|---|---|---|
| `configs/r1.cfg` | R1 | internal, area 0 | 10.0.0.1/32 | — | 172.20.20.10 |
| `configs/r2.cfg` | R2 | ABR area 0 / area 1, NSSA translator | 10.0.0.2/32 | — | 172.20.20.20 |
| `configs/r3.cfg` | R3 | ABR area 0 / area 2 (process 3) | 10.0.0.3/32 | — | 172.20.20.30 |
| `configs/r4.cfg` | R4 | internal area 1, ASBR | 10.0.0.4/32 | Lo10 192.168.40.1/24, Lo11 192.168.41.1/24 | 172.20.20.40 |
| `configs/r5.cfg` | R5 | internal area 2 | 10.0.0.5/32 | Lo1-4 172.20.{0,1,16,32}.1/24 | 172.20.20.50 |

| Link | Subnet | Area | PDF subinterface |
|---|---|---|---|
| R1 Et0/1 ↔ R2 Et0/1 | 10.3.12.0/24 (.1, .2) | 0 | `Ethernet0/0.12` |
| R1 Et0/2 ↔ R3 Et0/1 | 10.3.13.0/24 (.1, .3) | 0 | `Ethernet0/0.13` |
| R2 Et0/2 ↔ R3 Et0/2 | 10.3.23.0/24 (.2, .3) | 0 | `Ethernet0/0.23` |
| R2 Et0/3 ↔ R4 Et0/1 | 10.3.24.0/24 (.2, .4) | 1 | `Ethernet0/0.24` |
| R3 Et0/3 ↔ R5 Et0/1 | 10.3.35.0/24 (.3, .5) | 2 | `Ethernet0/0.35` |

In the course PDF every link is an 802.1Q subinterface of `Ethernet0/0`. Here each link is a separate physical interface, so where the PDF says `Ethernet0/0.13`, `.23` and `.35` on R3, here they are `Ethernet0/1`, `Ethernet0/2` and `Ethernet0/3`. containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. It isn't part of the exercise. The PDF's VRF `LAB` and TFTP server don't exist here: task 1 (`configure replace` of the initial configs) is replaced by the startup configs. Every Ethernet link has OSPF cost 10 (reference bandwidth 100 Mbps, IOL bandwidth 10 Mbps) and every loopback cost 1.

### Starting point

`configs/` holds the **final** state of the lab. The initial configs of the exercise are kept in [`magnetico-lab-templates/cor-lab03-ospf-multiarea/configs/`](../../magnetico-lab-templates/cor-lab03-ospf-multiarea/configs/): OSPF process 1 on R1, R2, R4 and R5, all areas normal, R4 already redistributing its two loopbacks, and no OSPF on R3.

## Scenario 1: router roles and LSA types

Task 2 analyses the initial state. With R3 out of OSPF, R1 has only R2 as a neighbor and misses everything that would go through R3: R3's Loopback0, the R3–R5 link and all of area 2, because area 2 has no ABR and isn't connected to the backbone. `10.3.13.0/24` is still there, as a connected route. `10.3.23.0/24` is learned from R2.

The four roles of a multi-area domain:

- **Internal router**: all its interfaces in the same area (R1, R4, R5).
- **Backbone router**: at least one interface in area 0 (R1, R2, R3).
- **ABR**: interfaces in area 0 and in at least another area. It originates the type 3 LSAs for the networks of one area into the others, and the type 4 LSAs for the ASBRs (R2, and R3 after task A).
- **ASBR**: redistributes routes from another source into OSPF and originates type 5 LSAs, or type 7 in an NSSA (R4, and in the final state also R2, see scenario 4).

`show ip ospf` on R2 says it directly: `It is an area border router` at the start, `It is an area border and autonomous system boundary router` in the final state, with `Number of areas in this router is 2. 1 normal 0 stub 1 nssa`.

![R1: show ip ospf border-routers with 10.0.0.3 ABR and 10.0.0.2 ABR/ASBR, both [10] intra-area in area 0; show ip ospf database with Router Link States of 10.0.0.1-3, Net Link States 10.3.12.2, 10.3.13.3, 10.3.23.3, Summary Net Link States 10.0.0.4, 10.3.24.0 (adv 10.0.0.2), 10.3.35.0 and 172.20.0.0 (adv 10.0.0.3), and one Type-5 AS External 192.168.40.0 advertised by 10.0.0.2](images/r1_border_routers_lsdb.png)

`show ip ospf border-routers` is OSPF's internal routing table towards the **ABRs and ASBRs** the router can reach, never itself: each line has the cost, the next hop, the role, the area and whether the path is intra-area (`i`) or inter-area (`I`). The capture is from the final state, where R1 sees R3 as `ABR` and R2 as `ABR/ASBR`, both at cost 10 in area 0. The database of area 0 seen from R1:

- **Router Link States (type 1)**: one per router of the area, with its links. R1, R2 and R3 have `Link count 3`: two transit links and the loopback. Type 1 and 2 LSAs never leave their area.
- **Net Link States (type 2)**: one per broadcast segment with a DR, originated by the DR, with the DR's interface address as Link ID.
- **Summary Net Link States (type 3)**: originated by an ABR for every network of the other areas, with its own cost to that network as metric. R2 (`10.0.0.2`) advertises area 1, R3 (`10.0.0.3`) area 2. The ABR hides the topology of the other area and announces only "network X, at cost Y from me", like a distance vector.
- **Type-5 AS External**: the external networks, flooded unchanged in all the normal areas of the domain.

**Type 4 LSAs and the forward metric.** In the initial state the type 5 LSAs were originated by R4, in area 1, and R1 had no type 1 LSA of R4 to compute a path to it. R2 filled the gap with a **type 4 (Summary ASB) LSA**: "ASBR 10.0.0.4, at cost 10 from me". R1 added its own cost to R2 (10) and got **20**, which is the **forward metric** of the external routes, the internal cost to reach the ASBR: `show ip route 192.168.40.0` reported `metric 20, type extern 2, forward metric 20`, and `show ip ospf border-routers` listed R4 as an inter-area (`I`) ASBR at cost 20. The two 20s were a coincidence: `metric 20` is the external cost set by R4 (the default for redistribution into OSPF), and the forward metric is the internal one. The final state has no type 4 LSAs at all: after task C the type 5 LSAs are originated by R2, which is in area 0, and R1 finds it in R2's own type 1 LSA, with the E (ASBR) bit set.

## Scenario 2: R3 with process 3 and per-interface configuration

Task A enables OSPF on R3 without `network` commands, and with a different process number:

```
! R3
router ospf 3
 router-id 10.0.0.3
!
interface Loopback0
 ip ospf 3 area 0
interface Ethernet0/1
 ip ospf 3 area 0
interface Ethernet0/2
 ip ospf 3 area 0
interface Ethernet0/3
 ip ospf 3 area 2
```

R3 becomes FULL with R1, R2 and R5. The process number is **local to the router**: it doesn't travel in the Hellos and doesn't have to match, unlike area ID, timers, subnet, authentication and the stub flag. R1 now receives the networks of area 2 as six `O IA` routes: R5's Loopback0, the R3–R5 link and the four `/24` networks. R5, on the other side, sees no type 1 LSA of R1 or R2, only type 3 LSAs from R3 (and the type 4 and 5 LSAs of the externals): every area knows the full topology only of itself.

## Scenario 3: inter-area summarization on the ABR

Task B asks area 0 to receive R5's networks as a single `/18`. The third octets are 0, 1, 16 and 32, in binary `00000000`, `00000001`, `00010000`, `00100000`: only the two highest bits are common, so the summary is `172.20.0.0/18` (16 + 2 bits), which covers the third octet from 0 to 63.

```
! R3
router ospf 3
 area 2 range 172.20.0.0 255.255.192.0
```

The summary goes on **R3**, because the ABR is the router that originates the type 3 LSAs for area 2's networks: `area 2 range` tells it to replace the specific type 3 LSAs that fall in the block with one. During the lab a `summary-address 172.20.0.0 255.255.0.0` was first tried on R5 and had no effect, because R5's networks are internal (type 1 LSAs, as R5 is not an ABR), and `summary-address` only applies to external routes on an ASBR.

![R1: show ip route ospf | include 172.20 with a single O IA 172.20.0.0/18 [110/21] via 10.3.13.3; show ip ospf database summary 172.20.0.0 with Advertising Router 10.0.0.3, Network Mask /18, Metric 11; traceroute 172.20.50.1 with hop 1 10.3.13.3 and hop 2 10.3.13.3 !H](images/r1_area2_summary_null0.png)

- **One route instead of four** on R1, R2 and R4: `O IA 172.20.0.0/18 [110/21]`. The type 3 LSA has `Network Mask: /18` and `Metric: 11`, R3's cost to R5's loopbacks (10 for the link plus 1 for the point-to-point loopback), and R1 adds its 10 to reach R3. RFC 2328 gives the summary the **highest** cost among the networks it contains, the old RFC 1583 the lowest. Here all four cost 11, so the two rules give the same value, and the `cost` option of `area range` can force a different one.
- **Inside area 2 nothing changes**: R5 doesn't receive its own summary back, and R3 still has the four `/24` routes as intra-area `O`, because it needs them to forward the traffic to R5.
- **The route to Null0.** R3 also installs `O 172.20.0.0/18 is a summary, Null0`. By advertising the `/18`, R3 attracts traffic for the whole block, including the parts that don't exist. For an existing network, longest match picks the `/24`. For `172.20.50.1`, which is inside the `/18` but isn't one of R5's networks, the `/18` to Null0 is the best match, and R3 drops the packet and answers with an ICMP unreachable: the traceroute from R1 stops at R3 with `!H`. Without it, if R3 had a default route or any less specific route pointing back towards area 0, the packet would bounce between R3 and the backbone until the TTL expired. In this lab R3 has no such route and would drop the packet anyway, but IOS always installs the discard route, because the router that announces a block takes responsibility for all of it. The same happens with `summary-address` on an ASBR, EIGRP summaries and BGP's `aggregate-address`.

## Scenario 4: NSSA and external summarization

Task C asks that area 1 receive no type 5 LSAs, while R4 keeps redistributing its networks, advertised as a single `/23`.

**Why not stub.** A type 5 LSA is not bound to an area: it's flooded unchanged across the whole domain, into every normal area, including the one where it was born. Removing type 5 LSAs from area 1 is what a stub area does, but a stub area also **can't contain an ASBR**, so R4 couldn't redistribute any more. An **NSSA** (not-so-stubby area) solves it: no type 4 or 5 LSAs come in, but an ASBR inside the area can originate **type 7** LSAs, which stay inside the NSSA. The ABR **translates** them into type 5 LSAs for the rest of the domain.

```
! R2 and R4 (the stub/NSSA flag travels in the Hellos, so every router of the area needs it)
router ospf 1
 area 1 nssa
!
! R4, the summary of the external networks
router ospf 1
 summary-address 192.168.40.0 255.255.254.0
```

`192.168.40.0/24` and `192.168.41.0/24` differ only in the last bit of the third octet (`00101000`, `00101001`), so the summary is `192.168.40.0/23`. An external route can only be summarized where it's born: **`summary-address` on the ASBR**, because type 5 LSAs cross the ABRs unchanged and no ABR regenerates them. `area range` doesn't work on external routes, only on the type 3 LSAs the ABR generates. The NSSA adds an exception: the translating ABR **becomes the originator** of the type 5 LSAs, so `summary-address` could also be configured on R2. With the summary on R4, as in the PDF, the `/23` already exists as a type 7 inside area 1. With the summary on R2, area 1 would keep the two `/24` type 7 LSAs, and only area 0 would see the `/23`. During the lab a `/16` was tried first on R4: it works, but it attracts all of `192.168.0.0/16`, including networks that aren't behind R4.

![R3: show ip route 192.168.40.0 255.255.254.0 with Known via ospf 3, metric 20, type extern 2, forward metric 21, from 10.0.0.2; show ip ospf database external with Link State ID 192.168.40.0, Advertising Router 10.0.0.2, Network Mask /23, Metric Type 2, Metric 20, Forward Address 10.0.0.4](images/r3_e2_forward_metric_type5.png)

The `/23` follows the path type 7 → translation → type 5:

- **Inside area 1** (R4, R2): a type 7 LSA with Advertising Router `10.0.0.4`, the option `Type 7/5 translation` (the **P bit**, set by default by an ASBR inside an NSSA) and `Forward Address: 10.0.0.4`. On R2 the route is `O N2 192.168.40.0/23`, with `forward metric 11`, R2's cost to R4's Loopback0.
- **Outside area 1** (R3 in the capture): a type 5 LSA with **Advertising Router `10.0.0.2`**, because R2 translated it, and the same **Forward Address `10.0.0.4`**, copied from the type 7. The code is `E2` again. The forward address tells the other routers where the real exit is: R4, not R2.
- **The forward metric is now 21**, not 20. With a forward address of `0.0.0.0`, as before the NSSA, a router computes the cost to the ASBR itself. With a non-zero forward address it computes the cost to that address, here R4's Loopback0 `10.0.0.4/32`: 10 + 10 + 1 = 21 from R3. The forward address must be reachable through an intra-area or inter-area OSPF route, otherwise the external route isn't installed. Scenario 6 shows what happens when it isn't.
- If an NSSA had more than one ABR, only one would translate: the one with the highest router ID.

### E1 and E2

The final challenge asked to advertise R4's networks as E1 and compare the metrics seen by R1 and R3. It wasn't configured, but the difference between the two types is the point of the comparison. An external route carries two costs, both visible in `show ip route <prefix>`:

- **`metric`**, the **external cost**, from the ASBR to the destination outside OSPF. The ASBR sets it (20 by default, or `redistribute ... metric X`), it travels in the type 5 or 7 LSA, and no router changes it.
- **`forward metric`**, the **internal cost**, from this router to the ASBR (or to the forward address). Every router computes it for itself with SPF, plus the type 4 LSAs if the ASBR is in another area, so it changes from router to router (11 on R2, 21 on R3).

| | E2 / N2 (default) | E1 / N1 |
|---|---|---|
| Metric in the routing table | external cost only, the same on every router | external cost + forward metric, it grows with the distance from the ASBR |
| Choice between several ASBRs for the same prefix | lowest external cost first, the forward metric only as a tie-breaker | lowest sum: a closer ASBR can win against a lower external cost |
| Typical use | one exit, or the exit chosen by the external cost | several equivalent exits, each router uses the closest one |

The type is chosen by the ASBR, with `metric-type 1` on the `redistribute` command. With E1, R2 would see 20 + 11 = 31 and R3 20 + 21 = 41, while with E2 they all see 20. For the same prefix, OSPF compares the route type before the metric: intra-area beats inter-area, which beats E1, which beats E2, whatever the costs. That's also the rule for **equal-cost load balancing**: two paths go into the routing table together (up to `maximum-paths`, 4 by default) only if they have the same route type and the same cost, and for E2 routes the same external cost **and** the same forward metric.

### Default route in an NSSA

After task C, R4 still has all the `O IA` routes of the other areas, but **no default route**: a plain NSSA doesn't get one automatically, unlike a stub area. It's added on the ABR with `area 1 nssa default-information-originate`, which injects a type 7 default: R4 sees it as `O*N2 0.0.0.0/0 [110/1]`, metric 1. On an ABR this works even if R2 has no default route itself. R2 knows every route of the OSPF domain, so "send me everything you don't know" is correct, and R2 drops what nobody knows. An ASBR inside the NSSA can originate the same default with the same command, but only if it already has a default in its own routing table. This was done in the lab as an extra test, and it's still in R2's config (scenario 7).

## Scenario 5: area 2 totally stubby

Task D asks that R5 know only the networks of its own area and a default route.

```
! R5
router ospf 1
 area 2 stub
!
! R3
router ospf 3
 area 2 stub no-summary
```

The stub flag (the **E bit** in the options of the Hello) must match between neighbors. With `area 2 stub` only on R5, the adjacency with R3 went down and didn't come back, and `debug ip ospf hello` (with `terminal monitor`, to see the debug in an SSH session) is the command that shows the Hellos being rejected for the mismatched stub option. A router that thinks the area is stub must not form an adjacency with one that would bring type 5 LSAs into it. With the command on R3 too, the adjacency came back. `no-summary` goes **only on the ABR**, because the ABR is the only router that originates type 3 LSAs into the area. On R5 it wouldn't change anything.

![R5: show ip route ospf with gateway of last resort 10.3.35.3 and a single O*IA 0.0.0.0/0 [110/11] via 10.3.35.3; show ip ospf database with Router Link States of 10.0.0.3 and 10.0.0.5, Net Link State 10.3.35.5, and one Summary Net Link State 0.0.0.0 advertised by 10.0.0.3](images/r5_totally_stubby.png)

- **Before**, R5 had nine OSPF routes: eight `O IA` routes for the networks of areas 0 and 1, and the `O E2 192.168.40.0/23`. Its own networks are connected, and `172.20.0.0/18` was never there, because an ABR doesn't send an area's summary back into the same area.
- **After**, there's a single `O*IA 0.0.0.0/0 [110/11]`: R3 advertises the default with cost 1 (`area 2 default-cost`), and R5 adds 10 for the link.
- **The database** has only type 1 (R3 and R5), type 2 (the `10.3.35.0` segment) and **one** type 3, the default. `no-summary` blocks all the type 3 LSAs except the one it uses to bring the default, and `stub` blocks types 4 and 5.
- **Traffic follows the default**: `ping 192.168.40.1 source Loopback1` works, and `traceroute 10.0.0.4` goes `10.3.35.3` → `10.3.23.2` → `10.3.24.4`. R5 only picks the first hop with the default. From R3 on, the specific routes decide. The return traffic from R4 to `172.20.0.1` follows the `/18` advertised by R3.

## Scenario 6: filters, area filter-list and distribute-list

Task E has two requirements with two different tools. Inside an area every router must have the **same LSDB**, otherwise SPF would give inconsistent results, so OSPF can't drop an LSA halfway through an area. It can only decide what to generate **at the border**, or what to install in a single router's routing table.

```
! R3: R5's Loopback0 must not leave area 2
ip prefix-list NO-R5 seq 5 deny 10.0.0.5/32
ip prefix-list NO-R5 seq 10 permit 0.0.0.0/0 le 32
!
router ospf 3
 area 2 filter-list prefix NO-R5 out
!
! R1: R1 must not install R4's Loopback0, without changing anyone else's LSDB
ip prefix-list NO-R4 seq 5 deny 10.0.0.4/32
ip prefix-list NO-R4 seq 10 permit 0.0.0.0/0 le 32
!
router ospf 1
 distribute-list prefix NO-R4 in
```

The second line of each prefix list is required: a prefix list ends with an **implicit deny**, and without `permit 0.0.0.0/0 le 32` (any prefix, any length from `/0` to `/32`) the filter would block every network, including the `/18`.

![R1: show ip ospf database summary 10.0.0.5 with no LSA; show ip ospf database summary 10.0.0.4 with the type 3 LSA from 10.0.0.2, Network Mask /32, Metric 11; show ip route 10.0.0.4 Subnet not in table; show ip route 192.168.40.0 255.255.254.0 Network not in table](images/r1_filter_list_vs_distribute_list.png)

- **`area 2 filter-list prefix NO-R5 out` on R3**: R3 doesn't generate the type 3 LSA for `10.0.0.5/32` at all, so it disappears from the LSDB **and** the routing table of every router outside area 2 (R1, R2, and R4 too, because R2 has nothing to regenerate into area 1). R3 itself keeps the route as intra-area, from R5's type 1 LSA, and `show ip ospf` on R3 shows `Area-filter NO-R5 out` under area 2.
- **`distribute-list prefix NO-R4 in` on R1**: the type 3 LSA for `10.0.0.4/32` is still in R1's LSDB, from `10.0.0.2` with metric 11, identical to R2's and R3's. R1 runs SPF as usual, but doesn't install the result: `show ip route 10.0.0.4` answers `% Subnet not in table`, while R2 and R3 still have the route. The filter only affects R1.

The two tools compared:

| | `area X filter-list prefix L in/out` | `distribute-list prefix L in` |
|---|---|---|
| Where | ABR only (on any other router it's accepted but does nothing) | any router |
| What it filters | type 3 LSAs only, not types 1, 2, 4, 5 or 7 | routes installed by OSPF |
| LSDB | changes for every router downstream | unchanged |
| Effect | the whole domain beyond the ABR | that router only |

`out` and `in` of `area filter-list` are relative to **area X**. `area 2 ... out` filters the type 3 LSAs generated from area 2's networks towards all the other areas. `area 0 ... in` would filter what enters area 0, and would leave area 1 untouched. The two directions of `distribute-list` are two different tools instead. `in` is the local filter above, on any router. `out`, in OSPF, only works on an ASBR and filters which redistributed routes enter OSPF as type 5 or 7 LSAs.

**A side effect of `distribute-list in`: R1 lost the external routes too.** The last command of the capture shows that R1 has **no route to `192.168.40.0/23`**, although the type 5 LSA is in its database (scenario 1 capture). The LSA has `Forward Address: 10.0.0.4`, and an external route with a non-zero forward address is installed only if the forward address is reachable through an intra-area or inter-area OSPF route. The distribute-list removed exactly `10.0.0.4/32`: it's missing from R1's OSPF local RIB too (`show ip ospf rib`), so the forward address can't be resolved and the external route is dropped. R3, without the filter, has the same route as `E2` with `forward metric 21`. A filter meant for a single loopback took R4's external networks away from R1. The second risk of `distribute-list in` is a black hole: the other routers don't know that R1 dropped a route, and if R1 were a transit router towards that network, they would keep sending it traffic that R1 discards. In this lab R1 isn't on the path to R4, so that doesn't happen.

## Scenario 7: final challenge, area 1 totally NSSA

The first point of the challenge removes the type 3 LSAs from area 1 too, leaving only a default. A **totally NSSA** is an NSSA where the ABR doesn't generate type 3 LSAs, except the default: `no-summary` goes only on R2, and R4 keeps `area 1 nssa`.

```
! R2 (final config, with the default-information-originate of the earlier test still there)
router ospf 1
 area 1 nssa default-information-originate no-summary
```

![R4: show ip route ospf with gateway of last resort 10.3.24.2, O*IA 0.0.0.0/0 [110/11] and O 192.168.40.0/23 is a summary, Null0; show ip ospf database with Router Link States 10.0.0.2 and 10.0.0.4, Net Link State 10.3.24.4, one Summary Net Link State 0.0.0.0 from 10.0.0.2, and Type-7 AS External 0.0.0.0 from 10.0.0.2 and 192.168.40.0 from 10.0.0.4](images/r4_totally_nssa.png)

- **The routing table** of R4 has only the default and its own `/23` towards Null0, the discard route created by `summary-address`. The default is now `O*IA [110/11]`, cost 1 from R2 plus 10, while before it was `O*N2 [110/1]`.
- **The database** has **two defaults**, both from R2. The **type 3** one (`Summary Net Link States`, `0.0.0.0`) comes from `no-summary`, which generates it automatically. The **type 7** one comes from `default-information-originate`, still in the config from the earlier test. R4 installs the **inter-area** one: the route type is compared before the cost, and `IA` beats `N2`. In a totally NSSA `default-information-originate` is redundant, and without it only the type 3 default would be left.
- **R4's type 7** for the `/23` is still there: the area doesn't receive external or inter-area routes, but R4 is still an ASBR and keeps redistributing.

## Notes

These go beyond what the lab configures.

- **The area types and their LSAs.** The flag goes on every router of the area, because it travels in the Hellos. `no-summary` only goes on the ABR.

  | Area | Command | LSAs inside the area | Default route |
  |---|---|---|---|
  | normal | — | 1, 2, 3, 4, 5 | no |
  | stub | `area X stub` | 1, 2, 3 | automatic, type 3 |
  | totally stubby | `area X stub no-summary` on the ABR | 1, 2, type 3 default only | automatic, type 3 |
  | NSSA | `area X nssa` | 1, 2, 3, 7 | not automatic: `area X nssa default-information-originate` on the ABR, type 7 |
  | totally NSSA | `area X nssa no-summary` on the ABR | 1, 2, type 3 default only, 7 | automatic, type 3 |

  A stub or totally stubby area can't contain an ASBR. Area 0 can't be any of these. The type 7 LSAs never leave the NSSA: the ABR translates them into type 5 LSAs, if the P bit is set. The [OSPFv3 lab](../cor-lab04-ospfv3/README.md#notes) has the same table for OSPFv3.
- **Route codes.** `O` intra-area, `O IA` inter-area, `O E1` / `O E2` external from type 5 LSAs, `O N1` / `O N2` external from type 7 LSAs (only inside the NSSA). The order of preference for the same prefix is intra-area, inter-area, E1 (N1), E2 (N2), whatever the metric.
- **Where you can act on LSAs.** The same principle holds for summarization and filtering: OSPF lets you change LSAs only where they are born. Type 3 LSAs are changed on the ABR (`area range`, `area range ... not-advertise`, `area filter-list`). External LSAs are changed on the ASBR (`summary-address`, `summary-address ... not-advertise`, route-map on `redistribute`, `distribute-list out`), or on the translating ABR for an NSSA. Every other router can only refuse to install a route (`distribute-list in`).
- **Implicit deny everywhere.** Prefix lists, ACLs and route-maps all end with an implicit deny. A route-map used for filtering (redistribution, BGP, `distribute-list route-map`) drops what matches no sequence, and a `permit` sequence without any `match` is the usual way to let the rest through. A route-map used for **policy-based routing** behaves differently: a packet that matches no sequence isn't dropped, it's routed normally with the routing table ([ENARSI LAB08](../../enarsi/rs-lab08-pbr-route-redistribution/README.md)).
- **Splitting the `/18` (third point of the challenge, not configured).** The `/18` covers 64 `/24` networks for 4 real ones. 0, 1 and 16 are all below 32, so they fit in `172.20.0.0/19` (0-31), and 32 needs `172.20.32.0/20` (32-47). Two `area 2 range` commands on R3 would advertise 32 + 16 = 48 `/24` networks instead of 64. The PDF asks for exactly a `/20` and a `/19`: going further (`172.20.0.0/23` for 0-1, plus `/24`s for 16 and 32) would advertise only what exists, at the cost of more LSAs.

## Running the lab

```bash
# deploy / destroy (from the cor-lab03-ospf-multiarea directory)
clab deploy
clab destroy --cleanup
```

The nodes `r1`–`r5` are reachable via containerlab console/exec or SSH on 172.20.20.10–50 (user `admin`). The management addresses are the same as the other labs, so only one of them can run at a time. `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every router at once (`open-sessions`).
