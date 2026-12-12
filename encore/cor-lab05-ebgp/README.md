# eBGP Lab: Sessions, Address Families and Advertisements

## Credits

This lab is based on "LAB05 - eBGP: sessioni, address family e annunci" from the ENCOR Hands-On v1.0 course material
by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 3 Cisco IOL routers, each in its own autonomous system and connected in a triangle. All the sessions are eBGP. The lab builds BGP on R2 with the address family syntax, fixes a session that doesn't come up, aggregates two networks, and moves the sessions from the link addresses to the loopbacks. The last part announces the aggregate to everyone and the specific networks to a single neighbor.

![eBGP lab topology](images/ebgp_lab_topology.png)

- **Underlay**: the three `198.51.100.x/30` links, plus a static route on each router towards the Loopback0 of the other two. There's no IGP.
- **BGP**: one session per link, between the two Loopback0. R1 and R3 use the classic syntax, R2 the address family one.
- **Advertised networks**: the loopbacks of each router. R2's two `/24` are summarized in `172.16.20.0/22`.

| Config file | Hostname | AS | Addresses | Mgmt IP |
|---|---|---|---|---|
| `configs/r1.cfg` | R1 | 65001 | Lo0 1.1.1.1/32, Lo1 10.1.0.1/16 | 172.20.20.10 |
| `configs/r2.cfg` | R2 | 65002 | Lo0 2.2.2.2/32, Lo1 172.16.21.1/24, Lo2 172.16.22.1/24 | 172.20.20.20 |
| `configs/r3.cfg` | R3 | 65003 | Lo0 3.3.3.3/32, Lo1 10.3.0.1/24 | 172.20.20.30 |

| Link | Subnet | PDF subinterface |
|---|---|---|
| R1 Et0/1 ↔ R2 Et0/1 | 198.51.100.0/30 (.1, .2) | `Ethernet0/0.12` |
| R1 Et0/2 ↔ R3 Et0/1 | 198.51.100.4/30 (.5, .6) | `Ethernet0/0.13` |
| R2 Et0/2 ↔ R3 Et0/2 | 198.51.100.8/30 (.9, .10) | `Ethernet0/0.23` |

In the course PDF every link is an 802.1Q subinterface of `Ethernet0/0`. Here each link is a separate physical interface. containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. It isn't part of the exercise.

### Starting point

`configs/` holds the **final** state of the lab. The initial configs are kept in [`magnetico-lab-templates/cor-lab05-ebgp/configs/`](../../magnetico-lab-templates/cor-lab05-ebgp/configs/):

- R1 and R3 already run BGP, with the neighbors on the link addresses.
- R2 has no BGP at all, so the sessions towards it are `Idle`. Its neighbors try to connect to TCP port 179, where nothing is listening.
- R3 has a deliberate mistake in the AS number of R2, the subject of [scenario 2](#scenario-2-a-session-that-doesnt-come-up).

Only R1–R3 is Established, and R1 receives 2 prefixes from it (`3.3.3.3/32` and `10.3.0.0/24`). Right after the boot, though, the session was up with **0** prefixes and no path was marked as best. After about two minutes the routes were there. When BGP starts, it waits to collect the routes of its neighbors before it chooses the best paths and advertises its own, so this isn't a fault.

Tasks A to D of the PDF were completed, and so was the second point of the final challenge (aggregate and specifics). The IPv6 address family between R1 and R2 wasn't configured.

## Reading the BGP session and table

`show ip bgp summary` is the first command to use. The last column, `State/PfxRcd`, shows two different things: a **word** is the state of a session that isn't up, and a **number** means Established, with that many prefixes received.

| State | Meaning |
|---|---|
| `Idle` | not trying, because there's no route to the neighbor, a check fails, or there was an error |
| `Connect`, `Active` | trying to open the TCP connection. If it stays there, the neighbor doesn't answer or isn't reachable |
| `OpenSent`, `OpenConfirm` | exchange of the Open messages, where version, AS, hold time and router ID are checked |
| `Established` | exchange of routes. Keepalive every 60 s, hold time 180 s |

In `show ip bgp`:

| Code | Meaning |
|---|---|
| `*` | valid path, with a reachable next hop |
| `>` | best path: the one offered to the routing table and advertised to the neighbors |
| `r` | RIB-failure: the routing table uses another source for that prefix |
| `s` | suppressed by an aggregate, so not advertised |
| next hop `0.0.0.0` | originated by this router |
| `i`, `?` at the end | origin: `i` from `network`, `?` from redistribution |

## Scenario 1: BGP on R2 with address families

Task A: configure R2 with the address family syntax and advertise its three loopbacks. At this stage the neighbors are still the link addresses.

```
! R2 (task A)
router bgp 65002
 bgp router-id 2.2.2.2
 no bgp default ipv4-unicast
 neighbor 198.51.100.1 remote-as 65001
 neighbor 198.51.100.10 remote-as 65003
 !
 address-family ipv4
  network 2.2.2.2 mask 255.255.255.255
  network 172.16.21.0 mask 255.255.255.0
  network 172.16.22.0 mask 255.255.255.0
  neighbor 198.51.100.1 activate
  neighbor 198.51.100.10 activate
```

### Why a neighbor has to be activated

Who to talk to and what to exchange are two separate decisions:

| Where | What | Commands |
|---|---|---|
| `router bgp` (global) | the **session** | `remote-as`, `update-source`, `ebgp-multihop` |
| `address-family` | the **routes** exchanged on it | `activate`, `network`, `aggregate-address`, filters and route-maps |

BGP was born for IPv4 only. With the multiprotocol extensions (MP-BGP) the same session can carry IPv4, IPv6, VPNv4 and others, and the router can't guess which ones are wanted with each neighbor. `activate` puts that address family among the capabilities of the Open message, and the family is used only if **both** sides announce it.

R1 and R3 work without `activate` because IOS, for compatibility with old configurations, activates every neighbor in **IPv4 unicast** automatically. This applies to IPv4 unicast only. `no bgp default ipv4-unicast` turns it off, so it's this command that makes `activate` necessary for IPv4, not the address family syntax. It's worth using: without it a neighbor declared with an IPv6 address is activated in IPv4, where it isn't needed, and not in IPv6, where it is.

The PDF says that without `activate` the TCP session comes up and just carries no prefixes. This wasn't checked here, but the [ENARSI BGP TTL and IPv6 lab](../../enarsi/rs-lab11-bgp-ttl-peering-ipv6/#scenario-4-an-ipv6-neighbor-that-isnt-activated) found something different on IOS: a neighbor that isn't active in any address family doesn't open a session at all and refuses incoming ones.

### `network` needs an exact match

In OSPF and EIGRP `network` selects the interfaces that fall in a range. In BGP it names **one prefix**, which is advertised only if the routing table has a route with the same network **and the same mask**.

The first attempt on R2 had `network 172.16.0.0`, without a mask. IOS uses the classful one, so the command asks for `172.16.0.0/16`. R2 only has `172.16.21.0/24` and `172.16.22.0/24`, and nothing was advertised. There's no error message: the prefix is simply missing from `show ip bgp`.

| `network` in BGP | Route in the RIB | Advertised |
|---|---|---|
| `172.16.21.0/24` | `172.16.21.0/24` | yes |
| `172.16.0.0/16` | only `172.16.21.0/24` and `172.16.22.0/24` | no |
| `172.16.20.0/22` | static `172.16.20.0/22` to `Null0` | yes |

The source of the route doesn't matter: connected, static or learned from an IGP are all fine. If the route leaves the RIB, BGP withdraws the prefix.

### How a prefix enters BGP

`network` is only one of the ways, and not all of them need a route in the RIB:

| Source | What it needs |
|---|---|
| `network` | the exact route in the RIB |
| `redistribute` (connected, static, OSPF...) | the routes of that source in the RIB. Their origin is `?` |
| `aggregate-address` | a more specific network in the **BGP** table ([scenario 3](#scenario-3-aggregation)) |
| a BGP neighbor | a reachable next hop |

The last row matters in [scenario 5](#the-specifics-come-back-through-r3): an eBGP router also advertises what it has learned, without any `network` for it.

Being in the BGP table isn't enough to be advertised. The path must be the best one (`>`), not suppressed (`s`), and not blocked by an outbound filter towards that neighbor.

### Best path

With all the sessions up, R1 has two paths for `172.16.21.0/24`: directly from R2, with AS path `65002`, and through R3, with AS path `65003 65002`. Weight and local preference are the same, so the **shortest AS path** wins. Only the best path enters the routing table, and the other is ready if the first one goes away. The whole selection process is in the [ENARSI BGP path selection lab](../../enarsi/rs-lab05-bgp-path-selection/).

## Scenario 2: a session that doesn't come up

Task B: R2–R3 must be Established without touching R2. R3 was configured to expect the wrong AS:

```
! R3
router bgp 65003
 no neighbor 198.51.100.9 remote-as 65020
 neighbor 198.51.100.9 remote-as 65002
```

TCP isn't the problem here. The AS number is checked in the Open messages: R3 expects 65020 and R2 declares 65002, so the session is closed with a `bad remote AS` Notification and goes back to `Idle`. BGP discovers nothing on its own, and the AS configured with `remote-as` must be the real one of the neighbor.

## Scenario 3: aggregation

Task C: R2 must advertise `172.16.21.0/24` and `172.16.22.0/24` as a single `172.16.20.0/22`.

```
! R2
router bgp 65002
 address-family ipv4
  network 172.16.21.0 mask 255.255.255.0
  network 172.16.22.0 mask 255.255.255.0
  aggregate-address 172.16.20.0 255.255.252.0 summary-only
```

`network 172.16.20.0 mask 255.255.252.0` alone advertises nothing, since there's no `/22` in R2's routing table. `aggregate-address` looks elsewhere:

| Command | Where it looks | What it has to find |
|---|---|---|
| `network` | **routing** table | the same network with the same mask |
| `aggregate-address` | **BGP** table | at least one more specific network |

The aggregate doesn't replace the two `network` commands, it depends on them. When they were removed from R2, the `/22` disappeared too (`% Network not in table` on R1), even though the loopbacks were still in the routing table.

![R2: show ip bgp with 172.16.20.0/22 best and next hop 0.0.0.0, 172.16.21.0/24 and 172.16.22.0/24 suppressed; show ip route 172.16.20.0 255.255.252.0 via Null0, distance 200](images/r2_aggregate_suppressed_null0.png)

- **`s>`** marks the two `/24`: they're in R2's BGP table, but they aren't advertised. Without `summary-only`, the neighbors would receive them together with the `/22`.
- **The `/22` points to `Null0`**, with distance 200, the one of local BGP routes. A packet for `172.16.23.5` belongs to the aggregate but to no real network, and R2 drops it instead of sending it back out through a possible default route, which could create a loop. The real networks keep working because their `/24` is more specific.

An aggregate also hides problems. At some point R2 had `network 172.16.20.0 mask 255.255.255.0` instead of `172.16.22.0`. On R1 everything looked fine: the `/22` was there, and the ping to `172.16.22.1` worked. The only sign was on R2, with one `s>` line instead of two. The `/22` depended on `172.16.21.0/24` alone, so if Loopback1 had gone down R2 would have withdrawn it, and Loopback2 would have become unreachable too.

The other side of this is stability: the `/22` is withdrawn only when **all** the specifics are gone, so the other AS don't see the changes of the single `/24`.

![R1: show ip bgp 172.16.20.0/22 with two paths, aggregated by 65002 2.2.2.2 and atomic-aggregate, best via 2.2.2.2; traceroute to 172.16.22.1 with one hop, 198.51.100.2](images/r1_aggregate_path_traceroute.png)

R1 sees two extra attributes. `aggregated by 65002 2.2.2.2` tells who created the aggregate (AS and router ID), and `atomic-aggregate` warns that the prefix is a summary, so path information about the specific networks may have been lost.

## Scenario 4: eBGP between loopbacks

Task D. A loopback never goes down with a link, so a session between loopbacks can survive a link failure, as long as there's another path. The PDF moves only R1–R3. Here **all three** sessions were moved.

```
! R1 (R2 and R3 are the same, with their own neighbors)
ip route 2.2.2.2 255.255.255.255 Ethernet0/1
ip route 3.3.3.3 255.255.255.255 Ethernet0/2
!
router bgp 65001
 neighbor 2.2.2.2 remote-as 65002
 neighbor 2.2.2.2 ebgp-multihop 2
 neighbor 2.2.2.2 update-source Loopback0
 neighbor 3.3.3.3 remote-as 65003
 neighbor 3.3.3.3 ebgp-multihop 2
 neighbor 3.3.3.3 update-source Loopback0
```

With only `remote-as`, all the sessions were `Idle`, with `never` in `Up/Down` and 0 messages sent and received. Three things were missing, on both ends of each session:

1. **A route to the neighbor's loopback.** The old sessions used to bring it, and it disappeared with them. The route can't come only from the session that needs it: without the route there's no session, and without the session there's no route. Here it's a static route.
2. **`update-source Loopback0`**. By default the TCP connection starts from the address of the exit interface, `198.51.100.5`, while R3 expects `1.1.1.1`.
3. **`ebgp-multihop 2`**. By default an eBGP neighbor must be on a directly connected network, and a loopback isn't, so the session stays `Idle` even if the ping works. `disable-connected-check` is the alternative, compared in the [ENARSI BGP TTL lab](../../enarsi/rs-lab11-bgp-ttl-peering-ipv6/#three-ways-to-turn-off-the-check).

On R2 the two commands go in the global section, because they concern the session, and `activate` stays in the address family.

![R1: show ip bgp summary with 2.2.2.2 and 3.3.3.3 Established and 4 prefixes each; neighbor 3.3.3.3 may be up to 2 hops away, outgoing TTL 2, local host 1.1.1.1](images/r1_sessions_between_loopbacks.png)

`Local host: 1.1.1.1` is the effect of `update-source`, `Outgoing TTL 2` and `may be up to 2 hops away` that of `ebgp-multihop 2`.

### RIB-failure on the loopbacks

![R1: show ip bgp with r> on 2.2.2.2/32 and 3.3.3.3/32; show ip bgp rib-failure with Higher admin distance; show ip route bgp with only 10.3.0.0/24 via 3.3.3.3 and 172.16.20.0/22 via 2.2.2.2](images/r1_bgp_table_rib_failure.png)

`2.2.2.2/32` and `3.3.3.3/32` are marked `r>`, with reason `Higher admin distance`. The static route has distance 1 and eBGP 20, so the routing table uses the static. It's the expected result, not a fault. The other routes now have the neighbor's loopback as next hop, and the router resolves it through the static route.

Since the static routes are enough for the sessions, the `network` of the Loopback0 could be removed from BGP. They were kept on purpose: if R1's interface towards R3 goes down, the static route disappears, and R1 can use the BGP route for `3.3.3.3` learned **from R2** (AS path `65002 65003`). R3 has to lose its static route towards `1.1.1.1` as well. TTL 2 is enough for the single router in the middle. This failover wasn't tested in the lab.

### Static routes with the interface only

The static routes name only the exit interface. On Ethernet this makes `3.3.3.3` look directly connected: R1 sends an ARP request for it, and it works because the neighbor answers with **proxy ARP**, on by default in IOS. With `no ip proxy-arp`, often set for security, the route would stop working. `ip route 3.3.3.3 255.255.255.255 Ethernet0/2 198.51.100.6` doesn't have this dependency.

## Scenario 5: the specifics to one neighbor only

Final challenge, second point: R3 must receive the `/22` **and** the two `/24`, R1 only the `/22`.

The PDF suggests a `suppress-map`, or a static route to `Null0` with `network`. Neither is enough alone, because an aggregate and its options apply to **all** the neighbors:

| Command | Which specifics it hides | From whom |
|---|---|---|
| `aggregate-address` alone | none | – |
| `aggregate-address ... suppress-map X` | those permitted by the route-map | all the neighbors |
| `aggregate-address ... summary-only` | all of them | all the neighbors |
| `neighbor ... unsuppress-map X` | none, it **re-advertises** those permitted by the route-map | only that neighbor |

The solution keeps `summary-only` and opens an exception for R3:

```
! R2
ip prefix-list PL-UNSUPPRESS seq 5 permit 172.16.21.0/24
ip prefix-list PL-UNSUPPRESS seq 10 permit 172.16.22.0/24
!
route-map UNSUPPRESS-R3 permit 10
 match ip address prefix-list PL-UNSUPPRESS
!
router bgp 65002
 address-family ipv4
  neighbor 3.3.3.3 unsuppress-map UNSUPPRESS-R3
```

![R2: advertised-routes to 1.1.1.1 with 172.16.20.0/22 only; advertised-routes to 3.3.3.3 with 172.16.20.0/22 and the suppressed 172.16.21.0/24 and 172.16.22.0/24](images/r2_advertised_to_r1_and_r3.png)

The two `/24` go to R3 only. They keep the `s` even there, because they're still suppressed in the table and the exception applies only to that neighbor. `unsuppress-map` makes sense only on the router that aggregates, since it acts on routes that are already suppressed.

The first list also shows `1.1.1.1/32` and `10.1.0.0/16`, R1's own networks, sent back to R1. They're 6 prefixes, but R1 counts 4: it discards the two that have its own AS in the path. This is how BGP avoids loops between AS.

### The specifics come back through R3

R2 was doing the right thing, and yet R1 had both `/24`:

```
     Network          Next Hop            Metric LocPrf Weight Path
 *    172.16.20.0/22   3.3.3.3                                0 65003 65002 i
 *>                    2.2.2.2                  0             0 65002 i
 *>   172.16.21.0/24   3.3.3.3                                0 65003 65002 i
 *>   172.16.22.0/24   3.3.3.3                                0 65003 65002 i
```

The AS path gives the answer: they come from R3, which advertises to R1 what it learned from R2, as any eBGP router does. The effect is a longer path. A traceroute from R1 to `172.16.21.1` went through R3 (`198.51.100.6`) and then R2 (`198.51.100.9`), although R1 and R2 are directly connected. The **longest match** always wins, and the AS path is compared only between paths for the same prefix. In real networks this is used on purpose, to attract the inbound traffic on the preferred link.

R3 doesn't aggregate, so there's nothing to suppress there. It needs a filter on the updates towards R1:

```
! R3
ip prefix-list PL-R1-FILTER seq 5 permit 172.16.21.0/24
ip prefix-list PL-R1-FILTER seq 10 permit 172.16.22.0/24
!
route-map RT-R1-FILTER deny 10
 match ip address prefix-list PL-R1-FILTER
route-map RT-R1-FILTER permit 20
!
router bgp 65003
 neighbor 1.1.1.1 route-map RT-R1-FILTER out
```

`permit 20`, without a `match`, lets everything else through. Without it, the implicit deny at the end of the route-map would block every route towards R1.

![R3: advertised-routes to 1.1.1.1 with 4 prefixes and no /24 of 172.16; show ip bgp with 172.16.21.0/24 and 172.16.22.0/24 still best via 2.2.2.2](images/r3_filter_towards_r1.png)

R3 keeps the two `/24` in its own table, because the filter works only on what it sends to R1. R1 is left with the `/22` via R2, and its traceroute to `172.16.22.1` is back to one hop, as in the scenario 3 capture.

### The alternative: `no-export`

In a real network R3 belongs to another company, and R2 couldn't configure it. R2 can mark the two `/24` with the well-known community `no-export`, which asks the neighbor not to advertise them to other AS:

```
! R2 (alternative, not configured in this lab)
route-map TO-R3 permit 10
 match ip address prefix-list PL-UNSUPPRESS
 set community no-export
route-map TO-R3 permit 20
!
router bgp 65002
 address-family ipv4
  neighbor 3.3.3.3 send-community
  neighbor 3.3.3.3 route-map TO-R3 out
```

`send-community` is needed because IOS doesn't send communities by default.

## Notes

- **`permit` and `deny` in a prefix-list** depend on where it's used. Applied directly (`neighbor ... prefix-list X out`), `permit` lets the network through and `deny` blocks it. Inside a route-map, `permit` means "this network matches" and `deny` "it doesn't, go on to the next sequence", and the route-map decides the action. The meaning of the route-map's own `permit` depends on the command:

  | Route-map used in | `permit` | `deny` |
  |---|---|---|
  | `neighbor ... route-map X out` | advertise | don't advertise |
  | `suppress-map` | suppress | don't suppress |
  | `unsuppress-map` | remove the suppression | leave it suppressed |

  Both lists end with an implicit deny. A good habit is to write only `permit` lines in a prefix-list used by a route-map, to avoid double negatives.
- **Prefix-list or route-map as a filter.** To block or allow networks, `neighbor ... prefix-list X out` is enough and shorter. A route-map is needed to change attributes too (communities, MED, AS path prepending) or to match something else than the prefix.
- **Aggregate with a static route.** This is the other way suggested by the PDF for scenario 5. It wasn't configured:

  ```
  ! R2 (alternative, replaces aggregate-address and unsuppress-map)
  ip route 172.16.20.0 255.255.252.0 Null0
  !
  ip prefix-list NO-SPECIFICS seq 5 deny 172.16.21.0/24
  ip prefix-list NO-SPECIFICS seq 10 deny 172.16.22.0/24
  ip prefix-list NO-SPECIFICS seq 15 permit 0.0.0.0/0 le 32
  !
  router bgp 65002
   address-family ipv4
    network 172.16.20.0 mask 255.255.252.0
    network 172.16.21.0 mask 255.255.255.0
    network 172.16.22.0 mask 255.255.255.0
    neighbor 1.1.1.1 prefix-list NO-SPECIFICS out
  ```

  The static route gives `network` its exact match. Nothing is suppressed, so the `/22` and the two `/24` go to every neighbor, and the filter removes the `/24` towards R1. R3 would still pass them on to R1, so its own filter (or `no-export`) is needed here too. The two designs compare like this:

  | | `summary-only` + `unsuppress-map` | `Null0` + `network` |
  |---|---|---|
  | A neighbor receives by default | the `/22` only | the `/22` and the `/24` |
  | Exception to configure | for those who **must** receive the `/24` | for those who **must not** |
  | All the `/24` go down | the `/22` is withdrawn | the `/22` is still advertised |
  | `atomic-aggregate` | yes | no, it's a normal route |

  The third row is the most important. With the static route R2 keeps attracting traffic for networks it no longer has, and drops it. On the other hand the advertisement never flaps, which is why providers often announce their own address block to the Internet this way.
- **Applying a policy change.** After changing a route-map or a prefix-list, the routes have to be sent again. `clear ip bgp 1.1.1.1 soft out` does it without dropping the session, and `soft in` asks the neighbor to send its own again (route refresh). Without `soft` it's a hard reset: the TCP session goes down and its routes disappear until it's Established again. `soft` doesn't protect from a wrong policy, which is applied as it is, so check with `advertised-routes` afterwards. On a router with many routes, do it on one neighbor rather than on `*`. A new `network` or `aggregate-address` needs no `clear`.
- **Neighbors of all the address families.** `show ip bgp summary` lists only those activated in IPv4 unicast, `show bgp all summary` those of every family.

## Running the lab

```bash
# deploy / destroy (from the cor-lab05-ebgp directory)
clab deploy
clab destroy --cleanup
```

The nodes `r1`, `r2` and `r3` are reachable via containerlab console/exec or SSH on 172.20.20.10–30 (user `admin`). The management addresses are the same as the other labs, so only one of them can run at a time. `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every router at once (`open-sessions`).
