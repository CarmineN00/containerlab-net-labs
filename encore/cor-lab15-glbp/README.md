# GLBP Lab: redundant gateway with load balancing

## Credits

This lab is based on "LAB15 - GLBP: gateway ridondato con bilanciamento del carico" from the ENCOR Hands-On v1.0 course material
by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 5 Cisco IOL nodes. Two gateways (R1 and R2) connect the hosts of VLAN 10 to R3, which simulates the Internet with `8.8.8.8`. With HSRP and VRRP only one router per group forwards the hosts' traffic. GLBP uses both at the same time, while the hosts still have a single gateway address.

![GLBP lab topology](images/glbp_lab_topology.png)

- **LAN**: VLAN 10, where GLBP group 10 runs. H10 and H11 have a static default route to the virtual IP `10.15.10.254`.
- **Uplinks**: OSPF area 0 between R1, R2 and R3.

| Config file | Hostname | Role | Addresses | Mgmt IP |
|---|---|---|---|---|
| `configs/r1.cfg` | R1 | gateway 1, AVG | Lo0 10.0.0.1/32, Et0/1 10.15.10.1/24 | 172.20.20.10 |
| `configs/r2.cfg` | R2 | gateway 2 | Lo0 10.0.0.2/32, Et0/1 10.15.10.2/24 | 172.20.20.20 |
| `configs/r3.cfg` | R3 | core / Internet | Lo0 10.0.0.3/32, Lo1 8.8.8.8/32 | 172.20.20.30 |
| `configs/h10.cfg` | H10 | host | Et0/1 10.15.10.10/24 | 172.20.20.40 |
| `configs/h11.cfg` | H11 | host | Et0/1 10.15.10.11/24 | 172.20.20.50 |

| Link | Subnet | PDF subinterface |
|---|---|---|
| R1, R2, H10, H11 Et0/1 (VLAN 10) | 10.15.10.0/24 | `Ethernet0/0.10` |
| R1 Et0/2 (.1) ↔ R3 Et0/1 (.3) | 10.15.13.0/24 | `Ethernet0/0.13` |
| R2 Et0/2 (.2) ↔ R3 Et0/2 (.3) | 10.15.23.0/24 | `Ethernet0/0.23` |

In the course PDF every link is an 802.1Q subinterface of `Ethernet0/0`. Here each link is a separate physical interface, and VLAN 10 is a Linux bridge on the host. containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. It isn't part of the exercise.

### What was done

Tasks A to E of the PDF. The final challenge (third gateway, comparison with HSRP and VRRP, MD5 authentication) was not done. The final config differs from the PDF in two points:

- **Load balancing is `weighted`**, with R2 at weighting 50. The PDF goes back to `round-robin` and 100.
- **R1's uplink (Et0/2) is saved in `shutdown`**, on purpose: the effect of tracking and weighting is there without having to cause the failure. For the normal state, with both gateways forwarding, run `no shutdown` on it.

## GLBP in short

### One IP, several MACs

A host never sends packets *to* its gateway's IP. It uses that IP only in the ARP request, and then writes the **MAC** it got in the frame. A ping from H10 to `8.8.8.8` has `8.8.8.8` as destination IP and the gateway's MAC as destination MAC, and `10.15.10.254` doesn't appear anywhere.

So the MAC alone decides which router receives the traffic. HSRP and VRRP have one virtual MAC per group, and every host sends to the same router. GLBP has one for each router, and gives different answers to different hosts. Each host sees a normal situation, one gateway with one MAC, and the switch has no conflict because each MAC is on one port only.

### Roles

| Role | How many | What it does |
|---|---|---|
| **AVG** (Active Virtual Gateway) | one per group | assigns the virtual MACs to the routers, and answers **all** the ARP requests for the virtual IP |
| **Standby** gateway | one per group | becomes AVG if the active one fails |
| **AVF** (Active Virtual Forwarder) | up to four per group | forwards the frames sent to its virtual MAC |

A router can have several roles: the AVG is normally an AVF too. The limit of four is on the **forwarders**, not on the routers. A fifth router can join the group, but it has no MAC of its own and only acts as a backup.

The virtual MAC is `0007.b400.XXYY`, where `XX` is the group in hexadecimal and `YY` the forwarder number. Group 10 is `0a`, so the MACs are `0007.b400.0a01` and `0007.b400.0a02`. The forwarder numbers follow the order in which the routers join the group, not the priority. In this lab R1 was configured first and got number 1.

### Two values that are easy to confuse

| | Priority | Weighting |
|---|---|---|
| Default | 100 | 100 |
| Concerns | the AVG | the AVFs |
| Decides | who answers the ARP requests | whether a router can forward, and with the `weighted` method how many hosts it gets |
| Changed by tracking | no | yes |

## Scenario 1: the GLBP group

Before the configuration, the hosts couldn't reach `8.8.8.8`. Routing was already fine, because R1 and R2 knew `8.8.8.8` and R3 knew `10.15.10.0/24`. But no interface had the address `10.15.10.254`, so nobody answered the ARP request and the ping never left the host.

Task A: R1 must be AVG, and take the role back when it returns after a failure.

```
! R1
interface Ethernet0/1
 glbp 10 ip 10.15.10.254        ! creates the group
 glbp 10 priority 110           ! wins the AVG election
 glbp 10 preempt                ! takes the AVG role back

! R2
interface Ethernet0/1
 glbp 10 ip 10.15.10.254        ! default priority 100: standby
```

GLBP goes on the interface **towards the hosts**. The virtual IP belongs to their subnet, ARP requests don't leave the LAN, and the routers discover each other with hellos to `224.0.0.102` (UDP 3222), which aren't routed.

The `glbp ip` command is enough to start everything: election of the AVG, assignment of the virtual MACs and load balancing. Priority and preemption only decide **who** the AVG is.

![R1: show glbp brief with the gateway row Active and standby 10.15.10.2, forwarder 1 Active local with MAC 0007.b400.0a01, forwarder 2 Listen with MAC 0007.b400.0a02 and active router 10.15.10.2; show glbp filtered with weighting 100, thresholds 70 and 90, track 1 Up, load balancing weighted, owner IDs and weighting of the two forwarders](images/r1_glbp_two_forwarders.png)

In `show glbp brief` the row with `Fwd` = `-` is the gateway role, and the others are the forwarders:

| Row | R1 | R2 |
|---|---|---|
| `-` (gateway) | `Active` | `Standby` |
| forwarder 1, `0007.b400.0a01` | **`Active`** | `Listen` |
| forwarder 2, `0007.b400.0a02` | `Listen` | **`Active`** |

Every router lists all the forwarders, because it has to be ready to take over any of them. In normal conditions it's `Active` only for its own. `Owner ID` is the physical MAC of the router the forwarder was assigned to, and it doesn't change when another router takes over.

### Preemption

`preempt` means "if my priority is higher than the current AVG's, I take the role even if it's already taken". It needs both conditions, so the priority alone isn't enough:

- **On R1** it's needed to become AVG again after a failure. Without it, R1 would find R2 as AVG and stay in standby, even with priority 110.
- **On R2** it would have no effect. When R1 fails the role is free, and R2 takes it without preemption.

HSRP often needs `preempt` on both routers, because its tracking lowers the priority of a router that is still alive. GLBP's tracking lowers the weighting, and the priority stays the same.

The AVFs have a separate preemption, **enabled by default with a delay of 30 seconds**. Most of the times measured below depend on it.

## Scenario 2: two hosts, two gateways

Task B: with the same default gateway, the two hosts use different routers.

![H10: show ip arp 10.15.10.254 with MAC 0007.b400.0a01; traceroute to 8.8.8.8 with first hop 10.15.10.1 and second hop 10.15.13.3](images/h10_arp_traceroute_via_r1.png)

![H11: show ip arp 10.15.10.254 with MAC 0007.b400.0a02; traceroute to 8.8.8.8 with first hop 10.15.10.2 and second hop 10.15.23.3](images/h11_arp_traceroute_via_r2.png)

H10 got the MAC of forwarder 1 and goes through R1. H11 got forwarder 2 and goes through R2. The first hop is the router's real address, because the router answers the traceroute with the IP of its own interface.

The choice belongs to the AVG, not to the host. And it's **per host, not per packet**: as long as the MAC is in its ARP cache, a host always uses the same router. GLBP balances the number of hosts, not their traffic.

GLBP also decides only the outbound path. The return path is chosen by R3, which has two equal cost OSPF routes to the LAN, so a reply can come back through the other router:

```
O        10.15.10.0/24 [110/20] via 10.15.23.2, Ethernet0/2
                       [110/20] via 10.15.13.1, Ethernet0/1
```

The LAN interfaces are `passive-interface` in OSPF, and the network is advertised anyway. Passive only stops the hellos, in both directions, so no adjacency can form on that interface.

### Who answers the ARP requests

`debug arp` confirmed that only the AVG answers for `10.15.10.254`. R2 receives the requests too, but never replies to them. It only answers for its real address, `10.15.10.2`.

This explains a behavior seen on H10. After `clear arp-cache` the MAC doesn't always change, because the command doesn't simply delete the entry: it refreshes it, with a request sent to the MAC already in the cache.

- With `0a01` in the cache the request reaches R1, the AVG, which answers with the next MAC in its sequence.
- With `0a02` it reaches R2, which stays silent. The entry remains, until a new broadcast request reaches the AVG.

## Scenario 3: load balancing methods

Task C. The method is configured with `glbp 10 load-balancing <method>`. Only the AVG applies it, but it should be the same on both routers, since R2 uses its own if it becomes AVG.

| Method | The forwarder depends on | When to use it |
|---|---|---|
| `round-robin` (default) | the order of the ARP requests: 1, 2, 1, 2... | equivalent routers |
| `host-dependent` | the MAC address of the host | stateful NAT or firewall on the gateways |
| `weighted` | the weighting of each AVF | routers or uplinks with different capacity |

With `host-dependent`, repeating `clear arp-cache` and the ping always gave the same MAC. The AVG doesn't remember the host: it calculates the forwarder from the host's MAC every time, and the same input gives the same result as long as the number of forwarders doesn't change. Two hosts can get the same forwarder. The method guarantees that each host is consistent, not that a few hosts are split evenly.

With `weighted`, 100 on R1 and 50 on R2 mean that R1 gets 2 answers out of 3:

```
! R1 and R2
interface Ethernet0/1
 glbp 10 load-balancing weighted

! R2
interface Ethernet0/1
 glbp 10 weighting 50
```

The counters `Client selection count` of `show glbp` on R1 confirm it. While H10 was repeating the ARP requests, they grew by 6 for forwarder 1 and by 3 for forwarder 2.

## Scenario 4: uplink failure, with weighting and tracking

Task D. GLBP only watches the LAN. If R1 loses the link to R3, its hellos on Et0/1 continue and R1 stays AVF, but it has no route to `8.8.8.8` anymore: R3 was its only OSPF neighbor. Without tracking, the hosts with MAC `0a01` were isolated while the others kept working through R2.

The solution is to tie the weighting to the state of the uplink:

```
! R1
track 1 interface Ethernet0/2 line-protocol
!
interface Ethernet0/1
 glbp 10 weighting 100 lower 70 upper 90      ! below 70 it stops being AVF, at 90 it can return
 glbp 10 weighting track 1 decrement 40       ! 100 - 40 = 60
```

The weighting minus the decrement must be **below `lower`**. With a decrement of 20, R1 would drop to 80 and keep forwarding. The thresholds work with any load balancing method, and are local to each router. R2 isn't protected, because the PDF only asks for R1. With weighting 50 it would need its own values, for example `lower 30 upper 40` and a decrement of 30.

![R1 with the uplink down: show glbp brief with the gateway row still Active, forwarders 1 and 2 both Listen with active router 10.15.10.2; weighting 60, low (configured 100), track object 1 Down, decrement 40](images/r1_uplink_down_weighting_60.png)

The weighting is 60, marked as `low`, and R2 is now active for both forwarders. **R1 is still the AVG**, and it isn't a problem: to answer ARP requests it only has to be alive on the LAN. Whatever MAC it gives out, the packets reach R2.

![H10 with R1's uplink down: show ip arp 10.15.10.254 still with MAC 0007.b400.0a01; traceroute to 8.8.8.8 with first hop 10.15.10.2 and second hop 10.15.23.3](images/h10_same_mac_via_r2.png)

H10 still has `0a01` in its ARP cache, but its first hop is now `10.15.10.2`. The MAC didn't change, only the router that serves it did. The host doesn't need a new ARP request.

### The takeover isn't immediate

The weighting drops as soon as the link goes down, but R2 waits for the 30 seconds of the AVF preemption delay before taking the forwarder. R1 stayed active for **31 seconds**, and in the meantime every ping from H10 failed with `U` (unreachable). H11 didn't lose any packet.

When the link returned, the weighting went back to 100, above `upper`, and R1 took its forwarder back after 33 seconds.

## Scenario 5: AVG failure

Task E: `shutdown` of Et0/1 on R1. This time R1 disappears from the LAN and loses **both** roles.

![R2 with R1's LAN interface down: show glbp brief with the gateway row and both forwarders Active, standby router unknown](images/r2_avg_failure_all_active.png)

R2 is AVG and active for both MACs, and there's no standby anymore. On R1 every row is `Init`: GLBP is configured but can't run, because the interface is down.

| | Uplink failure (scenario 4) | LAN failure (scenario 5) |
|---|---|---|
| Detected by | object tracking | missing hellos, no tracking needed |
| AVG | stays R1 | moves to R2 |
| Forwarder 1 | moves to R2 | moves to R2 |
| Takeover | 31 s (AVF preemption delay) | 10-11 s (hold time) |
| State on R1 | gateway `Active`, forwarders `Listen` | all `Init` |

H10 lost 10 pings out of 30, sent one per second, and then continued with the same MAC in its cache. H11 lost none. The complete failure is recovered faster than the partial one, because R2 doesn't have to take the role from a router that is still alive.

When the interface came back, R1 went through these steps:

| Time | R1 gateway | R1 forwarder 1 |
|---|---|---|
| 0 s | `Listen` | `Listen` |
| 3 s | `Speak` | `Listen` |
| 5 s | **`Active`** | `Listen` |
| 34 s | `Active` | **`Active`** |

The two roles return separately: the AVG immediately, thanks to `glbp 10 preempt`, and the forwarder after its 30 seconds. Without `glbp 10 preempt` R1 would still take its forwarder back, and only the AVG would stay on R2.

## Notes

- **Timers.** Hello 3 s and hold time 10 s. When an AVF disappears, the AVG keeps giving out its MAC for the **redirect** time (600 s), and the orphan MAC is removed after the **timeout** (14400 s). By then the hosts have renewed their ARP entry.
- **States.** The gateway goes through `Disabled`, `Init`, `Listen`, `Speak`, `Standby` and `Active`. The forwarders only have `Disabled`, `Init`, `Listen` and `Active`.
- **Priority alone, without preemption**, counts only when the role is free. At startup the first router to come up can become AVG and keep the role. With equal priorities, the highest IP address wins.
- **Delaying the AVG preemption.** `glbp 10 preempt delay minimum 60` leaves OSPF the time to converge before R1 takes the role back.
- **A third gateway (not tested)** would get forwarder 3, `0007.b400.0a03`, and round-robin would go 1, 2, 3.
- **GLBP is Cisco proprietary**, like HSRP. VRRP is the standard.

## Running the lab

VLAN 10 needs a bridge on the host, to create before the deploy:

```bash
# from the cor-lab15-glbp directory
../../scripts/create_bridge.sh br-cor15-v10

# deploy / destroy
clab deploy
clab destroy --cleanup
```

The nodes are reachable via containerlab console/exec or SSH on 172.20.20.10–50 (user `admin`). The management addresses are the same as the other labs, so only one of them can run at a time. `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every router at once (`open-sessions`).

The lab starts with R1's uplink down. To see both gateways forwarding, bring it up on R1 and wait about 30 seconds:

```
interface Ethernet0/2
 no shutdown
```
