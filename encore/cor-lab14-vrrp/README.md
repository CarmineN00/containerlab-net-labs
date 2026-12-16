# VRRP Lab: standard gateway redundancy, address owner and IP SLA tracking

## Credits

This lab is based on "LAB14 - VRRP e confronto con HSRP" from the ENCOR Hands-On v1.0 course material
by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 4 Cisco IOL nodes. It's the same network as the [HSRP lab](../cor-lab13-hsrp/), with a different addressing plan: R1 and R2 are the gateways of VLAN 10, and R3 simulates the Internet with `8.8.8.8`. This time the gateway redundancy is provided by VRRP, the standard protocol, and R1 checks with a probe that it can really reach the Internet.

![VRRP lab topology](images/vrrp_lab_topology.png)

- **LAN**: VLAN 10, where VRRP group 10 runs. H10 has a static default route to the virtual IP `10.14.10.254`.
- **Uplinks**: OSPF area 0 between R1, R2 and R3. The LAN is advertised, but passive.

| Config file | Hostname | Role | Addresses | Mgmt IP |
|---|---|---|---|---|
| `configs/r1.cfg` | R1 | gateway 1, master | Lo0 10.0.0.1/32, Et0/1 10.14.10.1/24 | 172.20.20.10 |
| `configs/r2.cfg` | R2 | gateway 2, backup | Lo0 10.0.0.2/32, Et0/1 10.14.10.2/24 | 172.20.20.20 |
| `configs/r3.cfg` | R3 | core / Internet | Lo0 10.0.0.3/32, Lo1 8.8.8.8/32 | 172.20.20.30 |
| `configs/h10.cfg` | H10 | host | Et0/1 10.14.10.10/24 | 172.20.20.40 |

| Link | Subnet | PDF subinterface |
|---|---|---|
| R1, R2, H10 Et0/1 (VLAN 10) | 10.14.10.0/24 | `Ethernet0/0.10` |
| R1 Et0/2 (.1) ↔ R3 Et0/1 (.3) | 10.14.13.0/24 | `Ethernet0/0.13` |
| R2 Et0/2 (.2) ↔ R3 Et0/2 (.3) | 10.14.23.0/24 | `Ethernet0/0.23` |

In the course PDF every link is an 802.1Q subinterface of `Ethernet0/0`. Here each link is a separate physical interface, and VLAN 10 is a Linux bridge on the host. containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. It isn't part of the exercise.

### What was done

Tasks A, B and C of the PDF. Task D (timers and MD5 authentication) and the final challenge were not configured, and are only explained in the [Notes](#notes).

## VRRP in short

The idea is the same as HSRP: the routers of a group share a virtual IP and a virtual MAC, and the host only knows those. The reason for a shared gateway is explained in the [HSRP lab](../cor-lab13-hsrp/#hsrp-in-short). These are the differences:

- The router that forwards is the **master**, the others are **backup**.
- There's only one type of message, the **advertisement**, sent every second to `224.0.0.18` directly over IP, protocol 112. **Only the master sends it**, while in HSRP the standby router speaks too. A backup listens, and takes the role when it doesn't hear the master anymore.
- The virtual MAC is `0000.5e00.01XX`, where `XX` is the group number in hexadecimal.
- **Preemption is on by default.**
- The virtual IP can be the real address of one of the routers.

### Master down interval

This is how long a backup waits before it replaces a silent master:

```
skew time            = (256 - priority) / 256
master down interval = 3 x advertisement interval + skew time
```

R2 has priority 100, so its skew time is 156/256 = 0.609 s, and its master down interval is **3.609 s**. The skew time is shorter with a higher priority. If there are several backups, the best one is the first to react.

## Scenario 1: basic VRRP

Before the configuration the ping from H10 to `8.8.8.8` failed. The routing was fine, and both R1 and R2 had the OSPF route, but no router owned `10.14.10.254`. H10 couldn't resolve its gateway with ARP, so the packets didn't even leave the host.

```
! R1
interface Ethernet0/1
 vrrp 10 description GW-VLAN10
 vrrp 10 ip 10.14.10.254
 vrrp 10 priority 110                ! higher than R2's 100

! R2
interface Ethernet0/1
 vrrp 10 ip 10.14.10.254             ! priority 100 is the default
```

![R1: show vrrp brief with priority 110, preemption Y, state Master; show vrrp with virtual MAC 0000.5e00.010a, advertisement interval 1 sec, track object 1 Up decrement 20, master down interval 3.570 sec](images/r1_master_group10.png)

![R2: show vrrp brief with priority 100, preemption Y, state Backup, master 10.14.10.1; show vrrp with the same virtual MAC and master down interval 3.609 sec](images/r2_backup_group10.png)

- Both routers show the same virtual MAC, `0000.5e00.010a`. The last part is `0a`, group 10 in hexadecimal.
- The `Time` column is the master down interval in milliseconds: 3609 on R2, as calculated above, and 3570 on R1, which has a higher priority.
- The `Pre` column is `Y` on both, although `preempt` was never configured.

### Failure and return of R1

With Et0/1 of R1 shut down, R2 becomes master. After `no shutdown`, **R1 takes the role back by itself**. In the HSRP lab the same test needed `preempt` on R1, otherwise R2 would have stayed active.

H10 doesn't notice the change: the virtual MAC is the same, and only the router behind it is different.

## Scenario 2: the IP address owner

In VRRP the virtual IP can be the same as the real address of an interface. That router becomes the **IP address owner**. For this test the VIP was changed to R2's address on both routers, and R2 was also given a low priority:

```
! R1 and R2, temporary
interface Ethernet0/1
 no vrrp 10 ip 10.14.10.254
 vrrp 10 ip 10.14.10.2

! R2, temporary
interface Ethernet0/1
 vrrp 10 priority 50
```

IOS accepts the last command, but with a warning:

```
%% Priority change will have no effect whilst interface is VRRP address owner
```

![R2: running config with vrrp 10 ip 10.14.10.2 and priority 50; show vrrp brief with priority 255, Own Y, state Master; show vrrp with Priority is 255 (cfgd 50)](images/r2_ip_address_owner_255.png)

R2 is the master with priority **255**, even if R1 has 110. This value is reserved for the owner, and the highest one that can be configured is 254, so no other router can win. `Priority is 255 (cfgd 50)` shows both values: the one in use, and the one that was configured.

It makes sense that the owner always wins. `10.14.10.2` is really configured on R2, so if R1 were the master, two routers would answer for the same address.

The owner's address is also answered with the virtual MAC: H10 had `0000.5e00.010a` for `10.14.10.2`.

### The sleeping priority

The configured priority stays in the running config, and becomes active as soon as the VIP is changed back. R2 would restart from 50, and the tracking of the next scenario would stop working: R1 would drop to 90 and still be above R2. So `vrrp 10 priority` must be removed too when the VIP is restored.

## Scenario 3: tracking the Internet with IP SLA

Like HSRP, VRRP only watches the LAN. If R1 can't reach the Internet anymore, it keeps sending advertisements and stays master. The HSRP lab solved this by tracking the state of the uplink. Here R1 tracks the **result of a ping to `8.8.8.8`**:

```
! R1
ip sla 1
 icmp-echo 8.8.8.8 source-interface Ethernet0/2
 frequency 5                              ! seconds, default 60
ip sla schedule 1 life forever start-time now
!
track 1 ip sla 1 reachability
!
interface Ethernet0/1
 vrrp 10 track 1 decrement 20             ! 110 - 20 = 90
```

It's a chain of three parts. The **probe** sends the ping, the **track object** translates the result into Up or Down, and **VRRP** changes the priority. Some details matter:

- A probe that isn't scheduled doesn't start.
- `source-interface` sets the source address, and doesn't force the exit interface. The path is still chosen by the routing table.
- The decrement must be larger than the difference between the priorities, here 10.
- R2 needs no extra command, because preemption is already on.

The failure was simulated on the other side of the link, with `shutdown` on Et0/1 of **R3**:

![R1 with R3's interface down: Ethernet0/2 still up/up; show track 1 with Reachability is Down and return code Timeout; show vrrp with state Backup, priority 90 (cfgd 110), master 10.14.10.2](images/r1_upstream_down_priority_90.png)

The first command is the most important. R1's uplink is still **`up/up`**, although nobody answers on the other side. Tracking the interface, as in the HSRP lab, wouldn't have seen anything: R1 would have stayed master, dropping H10's traffic.

![H10 with R3's interface down: show ip arp 10.14.10.254 with MAC 0000.5e00.010a; traceroute to 8.8.8.8 with first hop 10.14.10.2 and second hop 10.14.23.3](images/h10_same_mac_via_r2.png)

H10 has the same MAC as before, but its traffic goes through R2.

### How long it takes

Measured with a continuous ping from H10 (timeout 1 second) and the routers' logs:

| Event | Time from the failure |
|---|---|
| R3 Et0/1 down | 0 s |
| `track 1` Down on R1 | 7.8 s |
| R2 master | **11.2 s** |

12 pings were lost. Three delays add up:

| Phase | Duration |
|---|---|
| wait for the next probe (`frequency 5`) | 0 to 5 s |
| timeout of the probe, 5000 ms by default | 5 s |
| R2's master down interval | about 3.6 s |
| **Total** | **8.6 to 13.6 s** |

The last phase is a difference from HSRP. There, the standby router took over at the first hello with a lower priority. In VRRP the backup **ignores** the advertisements with a priority lower than its own, and waits for the master down interval to expire, as if the master had disappeared.

Most of the delay comes from the probe. Lower values of `frequency` and `timeout` make it faster, with more traffic and a higher risk of false alarms.

### The return

| Event | Time from the link up |
|---|---|
| OSPF `FULL` | 5.9 s |
| `track 1` Up on R1 | 13.6 s |
| R1 master | **17.1 s** |

No pings were lost. The probe works only when R1 has the route to `8.8.8.8` again, so R1 takes the role back when it can really forward. With interface tracking, the HSRP lab needed a `preempt delay` long enough to cover the OSPF convergence. Here the probe verifies it.

### Interface or IP SLA?

A track object is independent from the protocol that uses it, so the same choice applies to HSRP, VRRP and GLBP.

| | Interface tracking | IP SLA tracking |
|---|---|---|
| Question | is my port up? | can I reach the destination? |
| Local link down | detected | detected |
| Failure on R3 or further away | not detected if the port stays up | detected |
| Reaction | almost immediate | some seconds |
| Extra traffic | none | the probes |
| Weak point | only sees the local port | depends on the target |

A port that stays up with a broken path is common in real networks, for example with a switch or a media converter between the router and the provider.

IP SLA covers more failures, but it isn't always the better choice. If `8.8.8.8` stops answering for its own reasons, R1 gives up the role for nothing. Probing several targets, combined with `track 10 list boolean or`, solves this.

The two methods can also be used **together**, the interface for a fast reaction and the probe for the rest. The decrements are added: with two tracks of 20 both Down, R1 would go to 70.

## Notes

### HSRP, VRRP and GLBP

| | [HSRP](../cor-lab13-hsrp/) | VRRP | [GLBP](../cor-lab15-glbp/) |
|---|---|---|---|
| Standard | Cisco | IETF | Cisco |
| Roles | active / standby | master / backup | AVG / AVF |
| Multicast | `224.0.0.2` (v1), `224.0.0.102` (v2) | `224.0.0.18` | `224.0.0.102` |
| Transport | UDP 1985 | IP protocol 112 | UDP 3222 |
| Default timers | hello 3 s, hold 10 s | advertisement 1 s, down about 3.6 s | hello 3 s, hold 10 s |
| MAC of group 10 | `0000.0c07.ac0a` (v1), `0000.0c9f.f00a` (v2) | `0000.5e00.010a` | `0007.b400.0a01`, `0a02`... |
| Preemption by default | off | **on** | off for the AVG, on for the AVFs |
| VIP equal to a real address | no | **yes**, priority 255 | no |
| Load balancing | several groups | several groups | inside the group |
| Tracking lowers | the priority | the priority | the weighting |

The tracking commands are `standby 10 track 1 decrement 20`, `vrrp 10 track 1 decrement 20` and `glbp 10 weighting track 1 decrement 40`.

### Priority 0

Priorities go from 1 to 254. 255 is the owner, and **0** is used by a master that leaves the role in an orderly way. The backup then waits only for the skew time, about 0.6 s, and not for the whole master down interval.

### Timers (not configured)

```
! R1 and R2
interface Ethernet0/1
 vrrp 10 timers advertise msec 500
```

R2's master down interval would become 3 x 0.5 + 0.609 = 2.109 s. It would help little in scenario 3, where most of the delay comes from the probe.

In VRRPv2 the interval must be the same on all the routers. If it isn't, the backup discards the advertisements, and there can be two masters. With `vrrp 10 timers learn` a backup uses the interval of the master.

### MD5 authentication (not configured)

```
! R1 and R2
interface Ethernet0/1
 vrrp 10 authentication md5 key-string ENCOR-VRRP
```

It prevents an unauthorized device with a higher priority from becoming the gateway. If the key is on one router only, the advertisements are discarded and both become master, the same split brain as in the [HSRP lab](../cor-lab13-hsrp/#scenario-1-the-version-mismatch).

### Load sharing with two groups (not configured)

A second group on the same VLAN, for example group 20 with VIP `10.14.10.253` and R2 as master, lets both routers work. Half of the hosts use `.254` and the other half `.253`, and each router is the backup of the other. The hosts must be divided by hand, while GLBP does it with a single VIP.

### HSRP and VRRP on the same LAN (not configured)

They can run together on the same interface, because they use different VIPs, virtual MACs, multicast groups and protocols. It's useful during a migration.

### VRRPv3 (not configured)

```
fhrp version vrrp v3
!
interface Ethernet0/1
 vrrp 10 address-family ipv4
  address 10.14.10.254 primary
  priority 110
  track 1 decrement 20
```

Version 2 is only for IPv4. Version 3 also supports IPv6, and intervals in hundredths of a second. The backup learns the interval from the master, and there's no authentication.

## Running the lab

VLAN 10 needs a bridge on the host, to create before the deploy:

```bash
# from the cor-lab14-vrrp directory
../../scripts/create_bridge.sh br-cor14-v10

# deploy / destroy
clab deploy
clab destroy --cleanup
```

The nodes are reachable via containerlab console/exec or SSH on 172.20.20.10–40 (user `admin`). The management addresses are the same as the other labs, so only one of them can run at a time. `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every router at once (`open-sessions`).

The lab starts in the final state. To repeat scenario 3, shut down Et0/1 on R3, and check `show track 1` and `show vrrp brief` on R1 after about 15 seconds.
