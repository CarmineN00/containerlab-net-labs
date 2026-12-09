# EIGRP and OSPF Compared Lab

## Credits

This lab is based on "LAB01 - EIGRP e OSPF a confronto: metriche, percorsi e load balancing" from the ENCOR Hands-On v1.0 course material
by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 4 Cisco IOL routers. They form two parallel paths between R1 and R4, one through R2 and one through R3. The lab starts with classic-mode EIGRP AS 100 on every link, then adds OSPF on the same links, so the two protocols can be compared on the same destination, R4's Loopback1 `172.16.4.0/24`. It covers the EIGRP composite metric, successors and feasible successors, unequal-cost load balancing with `variance`, MD5 authentication with a key chain, and how OSPF picks paths with its cost.

![EIGRP and OSPF lab topology](images/eigrp-ospf_lab_topology.png)

- **EIGRP AS 100**, classic mode, on every interface (`network 10.0.0.0`), plus `172.16.4.0/24` on R4. Router IDs are `0.0.0.n`.
- **OSPF process 1, area 0**, on the same interfaces (task D), with router-id `10.0.0.n`, the Loopback0 address.
- **All links are identical**: IOL Ethernet interfaces have `BW 10000 Kbit/sec` and `DLY 1000 usec`, the same values the PDF uses for its subinterfaces. Before any tuning, the two paths cost the same in both protocols.
- **R1 is the router that compares the paths.** The tuning is all on its side: `delay 200` and `ip ospf cost 50` on Et0/2 towards R3, `variance 2` and `distance eigrp 130 170` under EIGRP, and the MD5 key chain on Et0/1 towards R2 (R2 has the same key chain).

| Config file | Hostname | Loopback0 | Other loopbacks | EIGRP router-id | OSPF router-id | Mgmt IP |
|---|---|---|---|---|---|---|
| `configs/r1.cfg` | R1 | 10.0.0.1/32 | — | 0.0.0.1 | 10.0.0.1 | 172.20.20.10 |
| `configs/r2.cfg` | R2 | 10.0.0.2/32 | — | 0.0.0.2 | 10.0.0.2 | 172.20.20.20 |
| `configs/r3.cfg` | R3 | 10.0.0.3/32 | — | 0.0.0.3 | 10.0.0.3 | 172.20.20.30 |
| `configs/r4.cfg` | R4 | 10.0.0.4/32 | Lo1 172.16.4.1/24 | 0.0.0.4 | 10.0.0.4 | 172.20.20.40 |

| Link | Subnet | PDF subinterface |
|---|---|---|
| R1 Et0/1 ↔ R2 Et0/1 | 10.1.12.0/24 (.1, .2) | `Ethernet0/0.12` |
| R1 Et0/2 ↔ R3 Et0/1 | 10.1.13.0/24 (.1, .3) | `Ethernet0/0.13` |
| R2 Et0/2 ↔ R4 Et0/1 | 10.1.24.0/24 (.2, .4) | `Ethernet0/0.24` |
| R3 Et0/2 ↔ R4 Et0/2 | 10.1.34.0/24 (.3, .4) | `Ethernet0/0.34` |

In the course PDF every link is an 802.1Q subinterface of `Ethernet0/0`. Here each link is a separate physical interface, so where the PDF says `Ethernet0/0.13` on R1, here it's `Ethernet0/2`. containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. It isn't part of the exercise. The PDF's VRF `LAB` and TFTP server don't exist here: task 1 (`configure replace` of the initial configs) is replaced by the startup configs.

### Starting point

`configs/` holds the **final** state of the lab. The initial configs of the exercise are kept in [`magnetico-lab-templates/cor-lab01-eigrp-ospf/configs/`](../../magnetico-lab-templates/cor-lab01-eigrp-ospf/configs/): EIGRP AS 100 on all the routers, no OSPF, no tuning. In that state R1 has two equal-cost EIGRP paths to `172.16.4.0/24` (`[90/435200]` via R2 and via R3), and both neighbors are successors.

The startup configs use `network 10.0.0.0 0.255.255.255`, but `show running-config` prints `network 10.0.0.0`. IOS drops the wildcard when it matches the classful mask of the network, so the two forms are the same thing.

## Scenario 1: EIGRP metric, successor and feasible successor

### The composite metric

With the default K values (`K1=1, K2=0, K3=1, K4=0, K5=0`, in `show ip protocols`) the classic EIGRP metric only depends on bandwidth and delay:

```
metric = 256 × ( 10^7 / minimum bandwidth in kbit/s  +  sum of delays in tens of µs )
```

Bandwidth and delay can't be added as physical quantities. EIGRP turns both into unitless scores first, where a higher score means a worse path, and the metric is their weighted sum:

- **Bandwidth**: only the **lowest** bandwidth along the path counts, once. Every link here is 10000 kbit/s, so the term is 10^7 / 10000 = **1000**. R4's Loopback1 has `BW 8000000 Kbit/sec`, so it never becomes the minimum.
- **Delay**: the delays of **all** the outgoing interfaces along the path are **added**, then divided by 10. An IOL Ethernet interface is `DLY 1000 usec` (100), a loopback is `DLY 5000 usec` (500).

For `172.16.4.0/24` seen from R1 through R2, the outgoing interfaces are R1 Et0/1, R2 Et0/2 and R4 Lo1: (1000 + 1000 + 5000) / 10 = 700, so the metric is 256 × (1000 + 700) = **435200**. There's no need to log in to every router to collect the values: `show ip eigrp topology 172.16.4.0/24` prints `Minimum bandwidth` and `Total delay` for each path.

### FD, RD and the feasibility condition

A neighbor doesn't advertise a finished metric. It advertises the **components** (minimum bandwidth, total delay, reliability, load, MTU, hop count), and the receiving router computes two numbers from them:

- **Reported distance (RD)**: the formula applied to the components as received, which is the neighbor's own metric. R2 counts only its Et0/2 and R4's Lo1: 256 × (1000 + 600) = **409600**.
- **Computed distance through the neighbor**: the formula after adding the delay of R1's own outgoing interface (and lowering the minimum bandwidth if that interface were slower): **435200**.

The **feasible distance (FD)** is the lowest computed distance for the destination, and the neighbor that provides it is the **successor**. Because the receiver computes the RD from the neighbor's components, both routers must use the same K values, otherwise the RD would differ from the neighbor's real metric. That's why a K-value mismatch prevents the adjacency.

A neighbor whose path isn't the best is a **feasible successor** if it passes the **feasibility condition**: its RD must be **strictly lower** than the FD. If the neighbor's path went back through us, its distance would be at least our FD plus the link between us, so an RD below our FD guarantees that it doesn't. A feasible successor is a loop-free backup, used immediately if the successor fails, without sending any Query. Without one, the route goes **active** and the router queries its neighbors. The condition is sufficient but not necessary: some loop-free paths fail it, and DUAL simply doesn't use them as backups.

### Making R2 the preferred path

Task 3 asks R1 to prefer R2 and keep R3 as a ready backup, by changing only the delay of R1's interface towards R3:

```
! R1
interface Ethernet0/2
 ! in tens of microseconds: 200 = 2000 us (show interfaces prints DLY 2000 usec)
 delay 200
```

`bandwidth` and `delay` are configuration values, not measurements: they don't change how fast the link is, only the metrics computed from them. The path through R3 now has a total delay of 2000 + 1000 + 5000 = 8000 µs, so its distance is 256 × (1000 + 800) = **460800**. R3's RD doesn't change, because R3 computes it from its own interfaces only.

![R1: EIGRP topology for 172.16.4.0/24 with FD 435200, via 10.1.12.2 (435200/409600) delay 7000 and via 10.1.13.3 (460800/409600) delay 8000; for 10.1.24.0/24 the topology shows only R2, all-links also shows R3 with (358400/307200)](images/r1_eigrp_topology_feasible_successor.png)

- **172.16.4.0/24**: `FD is 435200`, from R2. R3's RD (**409600**) is lower than the FD (435200), so R3 is a feasible successor. `Total delay` shows 7000 and 8000 microseconds, the values computed by hand. The screenshot was taken with `variance 2` already configured (scenario 2), which is why it says `2 Successor(s)`. With `variance 1`, R3 would only be a feasible successor and R1 would install just the path through R2: `[90/435200] via 10.1.12.2`.
- **10.1.24.0/24**, the R2–R4 link: `show ip eigrp topology` lists only R2, while `show ip eigrp topology all-links` also lists R3 with `(358400/307200)`. R3's RD is **equal** to the FD (307200), not lower, so it fails the feasibility condition. The default view only shows successors and feasible successors. `all-links` shows every path received. If R2 failed, this route would go active, while `172.16.4.0/24` would switch to R3 immediately.

The PDF verifies the failover with `debug eigrp fsm` on R1 while shutting down R2's interface towards R1: for `172.16.4.0/24` DUAL installs the feasible successor without going active.

## Scenario 2: unequal-cost load balancing with variance

Task 4 asks R1 to use both paths without removing the delay:

```
! R1
router eigrp 100
 variance 2
```

With `variance n` EIGRP also installs paths whose distance is up to n times the FD. A path is installed only if **both** conditions hold:

1. it's a feasible successor (RD < FD): 409600 < 435200 ✓
2. its distance is within the multiplier: 460800 ≤ 2 × 435200 = 870400 ✓

`variance 2` is enough because 460800 / 435200 ≈ 1.06, and the value is an integer. `variance 1`, the default, means equal cost only. A path that fails the feasibility condition is **never** installed, whatever the variance, because without RD < FD there's no guarantee that the neighbor won't send the traffic back.

![R1: show ip route 172.16.4.0 via EIGRP with distance 90, metric 435200, two paths: via 10.1.13.3 metric 460800 traffic share count 227, via 10.1.12.2 metric 435200 traffic share count 240](images/r1_eigrp_variance_traffic_share.png)

The routing table now has both paths. The metric in the header is the FD (435200), and each path keeps its own metric. Traffic is shared in **inverse proportion** to the metric, and the **ratio** decides the split, not the difference: 460800 / 435200 ≈ 1.059, and 240 / 227 ≈ 1.057. The two metrics are close, so the split is almost even (about 51% / 49%). With CEF, the split is per flow, not per packet: `show ip cef 172.16.4.1 internal` shows the hash buckets assigned to each path, and `show ip cef exact-route 10.0.0.1 172.16.4.1` shows which path a given source/destination pair uses. The `*` in front of a path only matters for process switching.

In the topology table IOS counts every installed path as a successor, which is why it said `2 Successor(s)` in scenario 1.

## Scenario 3: EIGRP MD5 authentication

Task 5 authenticates the R1–R2 adjacency with MD5:

```
! R1 and R2
key chain EIGRP-KEY
 key 1
  key-string ENCOR
!
interface Ethernet0/1
 ip authentication mode eigrp 100 md5
 ip authentication key-chain eigrp 100 EIGRP-KEY
```

The key chain name is local and never sent. The key number and the key-string are what the two sides have to agree on, and the key-string is case sensitive. While only R1 was configured, R1 dropped R2's unauthenticated packets, and the adjacency went down: R1 stopped resetting the hold timer for R2, or reset the adjacency right away because the interface's authentication changed. With the same key chain on R2 it came back.

![R1: key chain EIGRP-KEY with key 1 text ENCOR, valid now; Et0/1 with Hello-interval 5, Hold-time 15 and Authentication mode is md5, key-chain is EIGRP-KEY; EIGRP neighbors 10.1.12.2 and 10.1.13.3 with SRTT 1, RTO 100, Q Cnt 0](images/r1_eigrp_md5_key_chain.png)

- `show key chain` shows the key and its lifetimes. `cryptographic-algorithm: Unknown Crypto` is normal here: the algorithm is chosen by `ip authentication mode eigrp 100 md5` on the interface, not by the key chain.
- `show ip eigrp interfaces detail Ethernet0/1` is where MD5 is visibly active: `Authentication mode is md5, key-chain is "EIGRP-KEY"`.
- The neighbor table shows both neighbors back.

The columns of `show ip eigrp neighbors`:

- **Hold**: a countdown, reset by every packet from the neighbor. It starts at 15 and normally stays between 15 and about 10. At 0 the neighbor is declared down.
- **SRTT** (smooth round trip time, ms) and **RTO** (retransmission timeout, ms) belong to **RTP**, the protocol that makes Updates, Queries and Replies reliable: every reliable packet has to be acknowledged. SRTT is the average time between a reliable packet and its Ack, RTO is how long to wait for the Ack before retransmitting, derived from SRTT. After 16 retransmissions the neighbor is reset.
- **Q Cnt**: reliable packets queued for that neighbor. It should be 0, and a value that stays above 0 points to losses or a slow neighbor.

## Scenario 4: OSPF next to EIGRP

Task 6 adds OSPF on all four routers, without removing EIGRP:

```
! R1 (R2, R3, R4 with their own router-id)
router ospf 1
 router-id 10.0.0.1
 network 10.0.0.0 0.255.255.255 area 0
!
! R4 only
router ospf 1
 network 172.16.4.0 0.0.0.255 area 0
```

R4 needs the second `network` statement: the first one only covers the `10.x` addresses. Without it, `show ip ospf database router 10.0.0.4` on R1 shows `Number of Links: 3` (Lo0 and the two transit networks) and Loopback1 is missing. With it, there are 4 links, and Lo1 appears as a stub network `172.16.4.0` with mask `255.255.255.0`. The `/24` comes from `ip ospf network point-to-point` on R4's Loopback1, already in the startup config: by default OSPF advertises a loopback as a `/32` host route, whatever its mask. That command only changes how OSPF treats the interface. It doesn't enable OSPF on it.

### Who wins the routing table

With OSPF up, R1 still routes `172.16.4.0/24` with EIGRP: both protocols know the route, and the lower administrative distance wins, EIGRP internal **90** against OSPF **110**. OSPF still has the route in its database (`show ip ospf rib`). To compare the two, R1 raises the EIGRP distance:

```
! R1
router eigrp 100
 distance eigrp 130 170
```

`distance eigrp <internal> <external>` changes the AD of EIGRP routes on this router only (internal 90 → 130, external stays 170). It isn't advertised to the neighbors, and EIGRP keeps running: adjacencies and topology table stay, its routes just aren't installed while OSPF offers a better AD. If OSPF lost a route, the EIGRP one would come back, as with a floating static route. On this IOS, changing the distance also resets the EIGRP adjacencies. While EIGRP routes aren't installed, the EIGRP topology shows them as `0 successors, FD is Infinity`.

Before the cost change below, R1 had two OSPF paths to `172.16.4.0/24` with cost **21** (10 + 10 + 1: two 10 Mbit/s interfaces with the default reference bandwidth of 100 Mbit/s, plus 1 for R4's loopback). The `delay 200` on Et0/2 has no effect on OSPF, which only looks at bandwidth: in EIGRP the two paths had different metrics, and in OSPF they were equal. The same tables also differ for `10.1.34.0/24`: EIGRP had two equal paths (delay 200 + 100 via R3, 100 + 100 + 100 via R2), while OSPF had only the direct one via R3, cost 20 against 30.

### The cost on R1's interface towards R3

```
! R1
interface Ethernet0/2
 ip ospf cost 50
```

![R1: OSPF neighbors 10.0.0.3 and 10.0.0.2 both FULL/DR; ospf interface brief with Et0/2 cost 50 BDR and Et0/1 cost 10 BDR; show ip route 172.16.4.0 via OSPF distance 110 metric 21 with a single path via 10.1.12.2](images/r1_ospf_neighbors_cost_route.png)

- **Only one path left**: through R2 the cost is 10 + 10 + 1 = **21**, through R3 it's 50 + 10 + 1 = 61. OSPF has **no equivalent of `variance`**: it installs only the lowest-cost paths, and balances only between equal costs (ECMP, up to `maximum-paths`, 4 by default). EIGRP can do unequal-cost load balancing because the feasibility condition guarantees loop-free alternatives. In a link-state protocol each router follows its own shortest path, so a packet sent on a longer path could come back. The usual workarounds are equalizing the costs, PBR, or traffic engineering (MPLS TE, Segment Routing).
- **The cost affects every destination behind Et0/2**, not only `172.16.4.0/24`: in the final state `10.0.0.3/32` is `[110/31] via 10.1.12.2`, the long way round, because the direct path costs 50 + 1 = 51. Per-interface tuning (`delay`, `bandwidth`, `ip ospf cost`) changes all the routes on that interface.
- **DR and BDR**: the `State` column of `show ip ospf neighbor` refers to the **neighbor**, while `show ip ospf interface brief` shows R1's own role. On both links the neighbor is `DR` and R1 is `BDR`.

The DR/BDR election compares priority first (all 1 here) and then router-id, but it's **not preemptive**. On a broadcast network a router that enables OSPF waits for the wait timer (the dead interval, 40 s) to learn about an existing DR, and if there's none it elects itself, even alone on the segment. Point-to-point networks have no election at all. During the lab, R1 was configured before R3, became DR on 10.1.13.0/24 and stayed DR when R3, with a higher router-id, arrived later. `clear ip ospf process` on R1, the current DR, fixed it: R3, the BDR, took over as DR immediately, and R1 came back as BDR. Clearing R3 instead would have changed nothing. The same thing happened on 10.1.24.0/24, where R2 is DR although R4 has a higher router-id. The command resets all the OSPF adjacencies of the router and asks for confirmation.

The PDF's last steps weren't done here: removing `ip ospf network point-to-point` from R4's Loopback1 to see the route arrive on R1 as `172.16.4.1/32`, and removing `distance eigrp 130 170` to bring the EIGRP route back. In `configs/` the distance is still configured, so R1 routes with OSPF. The final challenge (bandwidth instead of delay, named-mode EIGRP with HMAC-SHA-256) wasn't done either.

## Notes

These go beyond what the lab configures. Some of them aren't in the course PDF.

- **EIGRP timers.** Hello 5 s and hold 15 s by default (hold = 3 × hello). On low-speed NBMA interfaces (T1, 1544 kbit/s, or slower), such as Frame Relay multipoint, the defaults are 60 s and 180 s. The timers don't need to match between neighbors: each router puts its **own** hold time in its Hellos, and the neighbor uses that value for it. What matters is that a router's advertised hold time is longer than its own hello interval, otherwise the neighbor expires before the next Hello. `ip hello-interval eigrp` doesn't adjust the hold time: it has to be changed separately with `ip hold-time eigrp`. OSPF is different: hello and dead intervals must match, or no adjacency forms.
- **K values.** K1 = bandwidth, K2 = load, K3 = delay, K4 and K5 = reliability. Defaults are K1 = K3 = 1 and K2 = K4 = K5 = 0. The full formula is `256 × [K1·BW + K2·BW/(256 − load) + K3·DLY] × [K5/(reliability + K4)]`, where the last factor is skipped when K5 = 0. They're changed with `metric weights 0 k1 k2 k3 k4 k5` (the first 0 is the TOS), they must match between neighbors (`K-value mismatch`), and load and reliability are discouraged because they change over time. Named mode adds **K6** (jitter and energy, 0 by default) and uses **wide metrics**, with different scaling and delay in picoseconds: with classic scaling, links of 10 Gbit/s and more all get the same bandwidth term.
- **Offset list.** `offset-list <ACL> {in | out} <value> [interface]` under `router eigrp` increases the metric of the prefixes matched by the ACL (`0` instead of an ACL matches everything), in received or in advertised updates, optionally on one interface only. IOS adds the value to the delay component. Unlike `delay` or `bandwidth`, it can make a path worse for one prefix without touching the others. It can only increase a metric, and it can push a path out of the variance range or, used `out`, make it fail the neighbor's feasibility condition. It also exists for RIP (hop count). OSPF has no offset list.
- **Key ID in OSPF and EIGRP.** OSPF carries the key ID in the common OSPF header of every packet, with the MD5 digest appended to the packet. The receiver looks up its own key with **that ID**, and drops the packet if it doesn't have one, so ID and key-string must both match. EIGRP carries the key ID in an authentication TLV inside every packet, and the sender uses the lowest valid key ID of the chain. The PDF says the key number must match on both sides, as most study guides do. In class, an EIGRP adjacency was observed to stay up with different key IDs as long as the key-string matched. That wasn't verified in this lab. For exam questions about what must match, the textbook answer is key ID and key-string.
- **OSPF prefix suppression** (RFC 6860). `prefix-suppression` under `router ospf` stops advertising the prefixes of transit links, while still advertising the links themselves, so the topology and SPF don't change. On point-to-point links the stub-network entry is removed from the Router LSA. On broadcast networks the DR advertises the Network LSA with mask `255.255.255.255`, which tells the other routers not to install the subnet. Loopbacks, passive interfaces and secondary addresses aren't suppressed. The result is a smaller routing table and transit addresses that can't be reached remotely (the routers are then managed through their loopbacks). `ip ospf prefix-suppression disable` excludes one interface from the global setting, and `ip ospf prefix-suppression` enables it on a single interface without the global command. In this lab, after task D, `10.1.24.0/24` and `10.1.34.0/24` would disappear from R1's OSPF routes, while the loopbacks and `172.16.4.0/24` would stay.

## Running the lab

```bash
# deploy / destroy (from the cor-lab01-eigrp-ospf directory)
clab deploy
clab destroy --cleanup
```

The nodes `r1`–`r4` are reachable via containerlab console/exec or SSH on 172.20.20.10–40 (user `admin`). The management addresses are the same as the other labs, so only one of them can run at a time. `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every router at once (`open-sessions`).
