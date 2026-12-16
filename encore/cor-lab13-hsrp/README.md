# HSRP Lab: redundant gateway, preemption and object tracking

## Credits

This lab is based on "LAB13 - HSRP: gateway ridondato, preemption e object tracking" from the ENCOR Hands-On v1.0 course material
by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 4 Cisco IOL nodes. The hosts of VLAN 10, represented by H10, have a single default gateway. R1 and R2 share that address: R1 is the main gateway, and R2 takes over if R1 or its link to the core fails. R3 simulates the Internet with `8.8.8.8`.

![HSRP lab topology](images/hsrp_lab_topology.png)

- **LAN**: VLAN 10, where HSRP group 10 runs. H10 has a static default route to the virtual IP `10.13.10.254`.
- **Uplinks**: OSPF area 0 between R1, R2 and R3.

| Config file | Hostname | Role | Addresses | Mgmt IP |
|---|---|---|---|---|
| `configs/r1.cfg` | R1 | gateway 1, active | Lo0 10.0.0.1/32, Et0/1 10.13.10.1/24 | 172.20.20.10 |
| `configs/r2.cfg` | R2 | gateway 2, standby | Lo0 10.0.0.2/32, Et0/1 10.13.10.2/24 | 172.20.20.20 |
| `configs/r3.cfg` | R3 | core / Internet | Lo0 10.0.0.3/32, Lo1 8.8.8.8/32 | 172.20.20.30 |
| `configs/h10.cfg` | H10 | host | Et0/1 10.13.10.10/24 | 172.20.20.40 |

| Link | Subnet | PDF subinterface |
|---|---|---|
| R1, R2, H10 Et0/1 (VLAN 10) | 10.13.10.0/24 | `Ethernet0/0.10` |
| R1 Et0/2 (.1) ↔ R3 Et0/1 (.3) | 10.13.13.0/24 | `Ethernet0/0.13` |
| R2 Et0/2 (.2) ↔ R3 Et0/2 (.3) | 10.13.23.0/24 | `Ethernet0/0.23` |

In the course PDF every link is an 802.1Q subinterface of `Ethernet0/0`. Here each link is a separate physical interface, and VLAN 10 is a Linux bridge on the host. containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. It isn't part of the exercise.

Cabling and OSPF are the same as in the [GLBP lab](../cor-lab15-glbp/), with one host less.

### What was done

Tasks A, B and C of the PDF. Task D (fast timers and MD5 authentication) and the final challenge were not configured, and are only explained in the [Notes](#notes). The preemption delay on R1 is 20 seconds, while the PDF uses 30.

## HSRP in short

A host has one default gateway. If that router fails the host is isolated, even when another working router is on the same LAN. HSRP gives the routers a shared **virtual IP** and a shared **virtual MAC**, and the host only knows those.

| Role | What it does |
|---|---|
| **active** | answers the ARP requests for the virtual IP, and forwards the hosts' traffic |
| **standby** | listens to the active router's hellos, ready to replace it |
| `Listen` | any other router in the group |

The highest priority wins the election (default 100), and with equal priorities the highest IP address. Hellos are sent every 3 seconds, with a hold time of 10.

The group has only **one** virtual MAC, which follows the active role. When the role moves, the host's ARP entry stays valid: same IP, same MAC, a different router behind it. If the gateway answered with its physical MAC, after a failure the host would keep sending frames to a dead router until the ARP entry expired, 4 hours by default on IOS.

### Gratuitous ARP

A router that becomes active sends a **gratuitous ARP**: an announcement that nobody asked for, in broadcast, with its own address both as sender and as target. Here it says that `10.13.10.254` is at the virtual MAC.

In a normal failover the host doesn't need it, because its entry is already correct. The **switches** do. They learn from the source MAC of the frame, and move the virtual MAC to the port of the new active router. In this lab the switch is the Linux bridge, which learns in the same way.

## Scenario 1: the version mismatch

R2 starts with a partial configuration left by a colleague:

```
! R2, initial
interface Ethernet0/1
 standby 10 ip 10.13.10.254
 standby 10 priority 100
```

It was enough to make the ping to `8.8.8.8` work. R2 was alone in the group, so it was active even with the default priority. But there was no redundancy: without R2, H10 would have been isolated with R1 running on the same LAN.

The version isn't specified, so R2 uses the default, **version 1**. R1 was then configured with version 2, as the task asks:

| | Version 1 | Version 2 |
|---|---|---|
| Groups | 0-255 | 0-4095 |
| Hellos sent to (UDP 1985) | `224.0.0.2` | `224.0.0.102` |
| Virtual MAC | `0000.0c07.acXX` | `0000.0c9f.fXXX` |
| MAC of group 10 (`0a`) | `0000.0c07.ac0a` | `0000.0c9f.f00a` |
| IPv6 | no | yes |

The two versions don't interoperate. Neither router hears the other, so each one believes it's alone and **both become active**:

![R1: show standby brief with state Active, active local, standby unknown; version 2 and virtual MAC 0000.0c9f.f00a; DUPADDR logs for 10.13.10.254 sourced by 0000.0c07.ac0a](images/r1_split_brain_v2.png)

![R2: show standby brief with state Active, active local, standby unknown; virtual MAC 0000.0c07.ac0a, v1 default; DUPADDR logs for 10.13.10.254 sourced by 0000.0c9f.f00a](images/r2_split_brain_v1.png)

R1's priority of 110 and its `preempt` have no effect, because priorities are only compared between routers that hear each other.

What makes this fault hard to notice is that **the ping keeps working**, since both routers can reach R3. These are the only signs:

- `Standby` is `unknown` on both routers.
- Each router logs `%IP-4-DUPADDR`, with the **other** version's MAC as the source.
- H10's ARP entry keeps changing, and the path with it. Two traceroutes in a row gave `10.13.10.1` and then `10.13.10.2` as first hop.

The change isn't random. Both routers announce the same IP with different MACs, and ARP accepts the last information it receives, without checking who is right. This is how the entry changed over one minute:

```
15:41:08   10.13.10.254   0000.0c07.ac0a
15:41:14   10.13.10.254   0000.0c9f.f00a
15:41:24   10.13.10.254   0000.0c07.ac0a
15:41:40   10.13.10.254   0000.0c9f.f00a
15:41:46   10.13.10.254   0000.0c07.ac0a
15:42:02   10.13.10.254   0000.0c9f.f00a
```

The same property of ARP is what ARP spoofing exploits.

## Scenario 2: R1 as the main gateway

The fix is to use the same version on R2. `standby version` applies to the whole interface, so it has no group number, and the group's configuration isn't lost.

```
! R1
interface Ethernet0/1
 standby version 2
 standby 10 ip 10.13.10.254
 standby 10 priority 110             ! higher than R2's 100
 standby 10 preempt delay minimum 20

! R2
interface Ethernet0/1
 standby version 2
 standby 10 ip 10.13.10.254          ! priority 100 is the default, not shown
 standby 10 preempt
```

![R1: show standby brief with priority 110, state Active, standby 10.13.10.2; show standby with version 2, virtual MAC 0000.0c9f.f00a in use, hello 3 sec and hold 10 sec, preemption with 20 seconds of delay, track object 1 Up](images/r1_active_group10_v2.png)

Now there's one active router, and each one sees the other. As soon as R2 heard R1's hellos, it gave up the active role, because its priority is lower. Preemption wasn't needed here: R1 was already active.

![H10: show ip arp 10.13.10.254 with MAC 0000.0c9f.f00a; traceroute to 8.8.8.8 with first hop 10.13.10.1 and second hop 10.13.13.3](images/h10_arp_traceroute_via_r1.png)

The MAC is the one of version 2, and H10 always goes through R1. The first hop is the router's real address, not the virtual one. Changing the version also changes the virtual MAC, so in production it's an operation for a maintenance window.

HSRP only decides the **outbound** path. R3 has two equal cost OSPF routes to the LAN, one through each gateway, so the replies can come back through R2.

## Scenario 3: preemption

If R1's LAN interface fails, its hellos stop and R2 becomes active. R2 detects it when the hold time expires, so after 10 seconds at most. When R1 returns, the result depends on `preempt`:

| | R1 fails | R1 returns |
|---|---|---|
| with `preempt` on R1 | R2 active | R1 takes the role back |
| without it | R2 active | **R2 stays active** |

By default a router with a higher priority doesn't take the role from a working active router. `preempt` is needed only for this, and not to replace a router that has disappeared.

### Why the delay

Suppose that R1 crashes and restarts. If HSRP is ready before OSPF, R1 becomes active again without a route to `8.8.8.8`, and drops the packets that R2 was forwarding correctly. With `preempt delay minimum` R1 waits, and R2 keeps working in the meantime.

The delay is only a timer. HSRP doesn't check that OSPF has converged, so the value must be longer than the convergence time of the network.

## Scenario 4: uplink failure, with object tracking

HSRP only watches the LAN. If R1 loses the link to R3, its hellos on Et0/1 continue and it stays active, but it can't reach `8.8.8.8` anymore. The solution is to tie the priority to the state of the uplink:

```
! R1
track 1 interface Ethernet0/2 line-protocol
!
interface Ethernet0/1
 standby 10 track 1 decrement 20     ! 110 - 20 = 90

! R2
interface Ethernet0/1
 standby 10 preempt                  ! needed: R1 is still alive
```

Two conditions are easy to forget:

- **The decrement must be larger than the difference between the priorities**, here 10. With a decrement of 5, R1 would drop to 105 and stay active.
- **R2 needs `preempt`.** Unlike in scenario 3, R1 is still there and still sends hellos as the active router. Without preemption R2 sees a lower priority, but can't take the role.

![R1 with the uplink down: show standby brief with priority 90, state Standby, active 10.13.10.2; priority 90 configured 110, track object 1 Down decrement 20; show track 1 with line protocol Down; show ip route 8.8.8.8 with Network not in table](images/r1_uplink_down_priority_90.png)

The last command shows why tracking is necessary here. The PDF says that without it the traffic would take a detour through R2, thanks to OSPF. In this topology it can't: the LAN is `passive-interface`, so R1 and R2 aren't OSPF neighbors, and R3 was R1's only one. R1 has no route left, and H10 would be isolated.

![H10 with R1's uplink down: show ip arp 10.13.10.254 still with MAC 0000.0c9f.f00a; traceroute to 8.8.8.8 with first hop 10.13.10.2 and second hop 10.13.23.3](images/h10_same_mac_via_r2.png)

H10 has the same MAC as before, but goes through R2.

Times measured with a continuous ping from H10 (timeout 1 second):

| Event | What happened | Lost pings |
|---|---|---|
| Uplink down | R2 active after **1.7 s** | 3 |
| Uplink up again | OSPF `FULL` after 7.8 s, R1 active after **22 s** | 0 |

The failover is much faster than the hold time, because R2 doesn't wait for R1 to disappear: the first hello with priority 90 is enough. On the way back the delay did its job. OSPF was ready long before R1 became active, and no packet was lost.

## Notes

### HSRP and GLBP

[GLBP](../cor-lab15-glbp/) came later, and adds load balancing inside the group.

| | HSRP | GLBP |
|---|---|---|
| Virtual MACs per group | 1 | up to 4 |
| Who forwards | only the active router | all the AVFs |
| Who answers ARP | the active router | the AVG |
| Tracking lowers | the priority | the weighting |
| Preemption by default | off | off for the AVG, on for the AVFs |

HSRP and VRRP are still more common. The path of each VLAN is predictable, the active router can be aligned with the spanning tree root, and more platforms support them.

### Load sharing between VLANs (not configured)

With HSRP the load is divided per VLAN, using the same two routers and one more group: R1 active for VLAN 10 with group 10, and R2 active for VLAN 20 with group 20. Both work in normal conditions, and each one is the backup of the other.

### Fast timers (not configured)

```
! R1 and R2
interface Ethernet0/1
 standby 10 timers msec 200 msec 750
```

With these values R2 notices that R1 has disappeared in less than a second, instead of 10. The price is more load on the CPU, and the risk of useless failovers if some hellos are late.

### MD5 authentication (not configured)

```
! R1 and R2
interface Ethernet0/1
 standby 10 authentication md5 key-string ENCOR-HSRP
```

It prevents an unauthorized device from joining the group and becoming the gateway. If the key is on one router only, the hellos are discarded and both become active, the same split brain as in scenario 1. Timers and authentication are both visible in `show standby`.

### Other points

- **States.** `Initial`, `Learn`, `Listen`, `Speak`, `Standby`, `Active`. When R1 lost the role it went from `Active` to `Speak`, and to `Standby` about 10 seconds later.
- **Tracking with IP SLA (not configured).** `line-protocol` only sees a failure of the local interface. An IP SLA probe to `8.8.8.8` would also detect a problem further away. LAB21 covers it.
- **HSRP and SSO.** On platforms with two supervisors, the backup supervisor takes control without losing the active role, and there's no new election.
- **IPv6 (not configured)** needs version 2, with `standby 10 ipv6 autoconfig`.
- **HSRP is Cisco proprietary**, like GLBP. VRRP is the standard.

## Running the lab

VLAN 10 needs a bridge on the host, to create before the deploy:

```bash
# from the cor-lab13-hsrp directory
../../scripts/create_bridge.sh br-cor13-v10

# deploy / destroy
clab deploy
clab destroy --cleanup
```

The nodes are reachable via containerlab console/exec or SSH on 172.20.20.10–40 (user `admin`). The management addresses are the same as the other labs, so only one of them can run at a time. `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every router at once (`open-sessions`).

The lab starts in the final state. To see the split brain of scenario 1, set `standby version 1` on R2's Et0/1, and then go back to `standby version 2`.
