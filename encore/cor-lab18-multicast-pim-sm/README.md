# Multicast Lab: IGMP, PIM Sparse Mode, SSM and BSR

## Credits

This lab is based on "LAB18 - Multicast: IGMP, PIM sparse mode, RP statico e RPF" from the ENCOR Hands-On v1.0 course material
by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 6 Cisco IOL nodes: three routers in a triangle, a source and two receivers on the same LAN. SRC sends one stream to a multicast group, and the network replicates it only where someone asked for it. The lab builds this with PIM sparse mode and a static Rendezvous Point (RP). Two extensions follow, which aren't in the PDF: receivers that choose the source (SSM), and an RP learned dynamically (BSR).

![Multicast lab topology](images/multicast_lab_topology.png)

- **Unicast**: OSPF area 0 on R1, R2 and R3. SRC, RCV1 and RCV2 are routers used as hosts, with a default route.
- **Multicast**: PIM sparse mode on all the links of R1, R2 and R3. The hosts don't run PIM.
- **Groups**: `239.1.1.1` is used as an SSM group, without the RP. `239.1.1.2` is a normal sparse mode group, with the RP on R2.

| Config file | Hostname | Role | Addresses | Mgmt IP |
|---|---|---|---|---|
| `configs/r1.cfg` | R1 | first hop router (FHR), next to the source | Lo0 10.0.0.1/32 | 172.20.20.10 |
| `configs/r2.cfg` | R2 | RP and BSR | Lo0 10.0.0.2/32 | 172.20.20.20 |
| `configs/r3.cfg` | R3 | last hop router (LHR), next to the receivers | Lo0 10.0.0.3/32 | 172.20.20.30 |
| `configs/src.cfg` | SRC | source | Et0/1 10.18.1.10/24 | 172.20.20.40 |
| `configs/rcv1.cfg` | RCV1 | receiver | Et0/1 10.18.3.10/24 | 172.20.20.50 |
| `configs/rcv2.cfg` | RCV2 | receiver | Et0/1 10.18.3.20/24 | 172.20.20.60 |

| Link | Subnet | PDF subinterface |
|---|---|---|
| SRC Et0/1 ↔ R1 Et0/1 | 10.18.1.0/24 (.10, .1) | `Ethernet0/0.10` |
| R1 Et0/2 ↔ R2 Et0/1 | 10.18.12.0/24 (.1, .2) | `Ethernet0/0.12` |
| R1 Et0/3 ↔ R3 Et0/1 | 10.18.13.0/24 (.1, .3) | `Ethernet0/0.13` |
| R2 Et0/2 ↔ R3 Et0/2 | 10.18.23.0/24 (.2, .3) | `Ethernet0/0.23` |
| R3 Et0/3, RCV1 Et0/1, RCV2 Et0/1 | 10.18.3.0/24 (.1, .10, .20) | `Ethernet0/0.30` |

In the course PDF every link is an 802.1Q subinterface of `Ethernet0/0`. Here each link is a separate physical interface, and the receivers' LAN is a Linux bridge. containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. It isn't part of the exercise.

### Starting point and differences from the PDF

`configs/` holds the **final** state of the lab. The initial configs, with addresses and OSPF only, are kept in [`magnetico-lab-templates/cor-lab18-multicast-pim-sm/configs/`](../../magnetico-lab-templates/cor-lab18-multicast-pim-sm/configs/).

- **PIM is active on the R1–R3 link from the beginning.** The PDF leaves it out on purpose, to cause an RPF failure and fix it in task D. That failure was discussed but not reproduced, see [RPF failure](#what-an-rpf-failure-looks-like).
- **Task D was skipped**, since its second solution (PIM on R1–R3) was already in place.
- In **task E** IGMPv3 was configured, but the receivers weren't taken out of the group to watch the interface leave the tree.
- The **final challenge** wasn't configured.

## Multicast in brief

In unicast a router looks at the **destination** and decides where to send the packet. A multicast destination is a group, not a place, so the router looks at the **root of the tree**. It checks that the packet comes from the right direction, then replicates it towards whoever asked for it.

Two protocols share the work:

| Protocol | Between | What it says |
|---|---|---|
| **IGMP** | hosts and the router of their LAN | "I want group G" |
| **PIM** | routers | "send me group G" (Join), "stop" (Prune) |

PIM has no routing table of its own. It uses the unicast one, whatever protocol filled it (OSPF here), hence "Protocol Independent".

### Dense mode and sparse mode

| | Dense mode | Sparse mode |
|---|---|---|
| Idea | flood everywhere, then prune | send only where requested |
| Key message | Prune (and Graft to come back) | **Join** |
| Trees | (S,G) only | (\*,G) first, then (S,G) |
| RP | no | yes |

In dense mode a prune expires after about 3 minutes and the flood starts again, unless state refresh is used. Every router also keeps state for every source, even without receivers. For this reason it's practically not used, and the lab is all in sparse mode.

Without the flood there's a new problem: R3 doesn't know who the source is, and R1 doesn't know where the receivers are. The **RP** is the meeting point that both already know.

## Scenario 1: PIM sparse mode with a static RP

Tasks A and B. Multicast routing is off by default, and the RP address must be the same on every router.

```
! R1, R2 and R3 (initial version, replaced by BSR in scenario 4)
ip multicast-routing
ip pim rp-address 10.0.0.2
!
! on every link interface
interface Ethernet0/1
 ip pim sparse-mode
```

PIM is needed on the interfaces towards the hosts too. Without it on `Ethernet0/1`, R1 can't act as first hop router for SRC.

With the static RP, `show ip pim rp mapping` gave:

```
Group(s): 224.0.0.0/4, Static
    RP: 10.0.0.2 (?)
```

The `?` is only the missing DNS name of the RP. `Static` means that the address was typed in, so the line is there even if the RP is unreachable. It doesn't prove that the RP works.

### The receiver joins

```
! RCV1
interface Ethernet0/1
 ip igmp join-group 239.1.1.2
```

RCV1 sends an IGMP report to R3. R3 sends a PIM Join (\*,G) towards the RP, and the **shared tree** is ready before any source transmits. The PDF uses `239.1.1.1` for this, which later became an SSM group here, so the sparse mode outputs below were taken on `239.1.1.2`, with the final configuration:

RCV1 → IGMP → **R3** → Join (\*,G) → **R2 (RP)**

The Join stops at the RP, so R1 has no entry for the group at this point. It's the expected result: R1 isn't on the way from R3 to R2, and it learns about the group only when SRC sends.

### Designated Router

On a LAN with several PIM routers, the **DR** sends Joins and Registers on behalf of the hosts. The highest priority wins, then the highest IP. All priorities are 1 here, so R2 is the DR on 10.18.12.0/24, and R3 on 10.18.13.0/24 and 10.18.23.0/24.

## Scenario 2: the source transmits

Task C. SRC sends to `239.1.1.2` with `ping 239.1.1.2 repeat 130 timeout 1`, and RCV1 (`10.18.3.10`) replies to every request.

### Registration at the RP

![R1: PIM debug for 239.1.1.2 with the register tunnel added, a Join from 10.18.12.2, a Join from 10.18.13.3, a Prune from 10.18.12.2, the Register-Stop from 10.0.0.2 and the register tunnel removed](images/r1_register_and_register_stop.png)

These are the lines of `debug ip pim` on R1, taken from the log:

1. **Register.** R1 doesn't know any receiver. It adds the register tunnel (`Tunnel0`) as an outgoing interface, and sends the first packets to the RP encapsulated in unicast.
2. **Join from R2** (`10.18.12.2`). The RP now knows the source, and asks for the native traffic with a Join (S,G).
3. **Join from R3** (`10.18.13.3`), 6 ms later. R3 received the first packet from the shared tree, read the source address in it, and joins the source directly.
4. **Prune from R2.** Nobody needs the traffic through the RP any more.
5. **Register-Stop** from `10.0.0.2`. R1 removes the tunnel.

Step 3 is the **SPT switchover**. By default the last hop router does it at the first packet. `ip pim spt-threshold infinity` on R3 would keep the traffic on the shared tree.

### Two trees, two RPF checks

![R3: (*, 239.1.1.2) with incoming interface Ethernet0/2 and RPF neighbor 10.18.23.2, (10.18.1.10, 239.1.1.2) with incoming interface Ethernet0/1 and RPF neighbor 10.18.13.1; show ip rpf for 10.0.0.2 and 10.18.1.10 with the same interfaces](images/r3_shared_and_source_tree.png)

To avoid loops, a router accepts a multicast packet only if it comes from the interface it would use to reach the root of the tree in unicast. This is **RPF** (Reverse Path Forwarding), and it always applies, even when the source isn't known yet. What changes is the root:

| Entry | Tree | RPF towards | On R3 |
|---|---|---|---|
| (\*, 239.1.1.2) | shared tree | the **RP**, 10.0.0.2 | Et0/2, from R2 |
| (10.18.1.10, 239.1.1.2) | source tree (SPT) | the **source** | Et0/1, from R1 |

The same interface is used in the other direction to send the Joins, towards the RPF neighbor.

The source tree doesn't replace the shared one, and the two entries **coexist**. (\*,G) depends on the receivers: it stays as long as RCV1 is in the group, ready for other sources. (S,G) depends on the traffic, and expires about 3 minutes after the last packet. The Prune sent to the RP concerns that source only, so a second source would still arrive through the shared tree.

The flags to know in `show ip mroute`:

| Flag | Meaning |
|---|---|
| `S` | sparse mode |
| `C` | connected: a receiver is on a directly connected network |
| `J` | join SPT: move to the source tree |
| `T` | traffic is being received on the source tree |
| `F` | registration of the source, on the first hop router |
| `P` | pruned: no outgoing interface |
| `L` | the router itself is in the group |
| `s`, `I` | SSM group, and entry created by a report with a source |

### The RP is out of the path

![R2: (*, 239.1.1.2) with incoming interface Null and outgoing Ethernet0/2; (10.18.1.10, 239.1.1.2) with flags PT and outgoing interface list Null](images/r2_source_tree_pruned.png)

On R2 (\*,G) has `Incoming interface: Null` because R2 is the root of that tree. (S,G) has the flag `P` and no outgoing interface: R3 takes the stream directly from R1, so the RP was needed only to let them find each other.

`mtrace 10.18.1.10 10.18.3.10 239.1.1.2` on R3 confirms the path, read backwards from the receiver to the source:

```
 0  10.18.3.10
-1  10.18.3.1 ==> 10.18.13.3 PIM  [10.18.1.0/24]
-2  10.18.13.1 ==> 10.18.1.1 PIM_MT  [10.18.1.0/24]
-3  10.18.1.10
```

### What an RPF failure looks like

This is the problem of tasks C and D in the PDF. It wasn't reproduced here. Without PIM on R1–R3:

- The shared tree works, and the first packets reach RCV1 through R2.
- At the switchover R3 looks for the source. OSPF points to the R1–R3 link, where there's no PIM neighbor, so the Join (S,G) has nobody to go to.
- The traffic keeps coming from R2, which is now the wrong interface, and R3 drops it. RCV1 stops receiving after the first packets.

There are two solutions:

| Solution | Effect |
|---|---|
| `ip mroute 10.18.1.0 255.255.255.0 10.18.23.2` on R3 | changes only the RPF check, the stream passes through R2. Unicast routing stays the same |
| PIM on the R1–R3 link | the stream takes the shortest path. It's the one used in this lab |

As a rule, PIM goes on **every** link that unicast routing may choose towards the source or the RP. `show ip rpf <address>` and `show ip mroute count`, with its RPF failed counter, are the commands to check it.

## Scenario 3: IGMPv3 and SSM

Task E, extended. The three IGMP versions:

| Version | What it adds |
|---|---|
| IGMPv1 | query and report. No leave message: the router finds out by timeout |
| IGMPv2 (IOS default) | Leave Group, group-specific query, querier election (lowest IP) |
| IGMPv3 | the report can carry a **list of sources**, and goes to `224.0.0.22` |

In IGMPv3 the list has two modes. **INCLUDE** means "only these sources", **EXCLUDE** "all but these".

### IGMPv3 alone doesn't remove (\*,G)

With version 3 on the LAN and the usual `ip igmp join-group 239.1.1.1`, R3 still created (\*, 239.1.1.1). A join without a source is an EXCLUDE with an empty list, that is, any source. R3 doesn't know who to join, so it can only go to the RP, as with IGMPv2. Two more pieces are needed.

**1. The receiver names the source:**

```
! RCV1 and RCV2
interface Ethernet0/1
 ip igmp join-group 239.1.1.1 source 10.18.1.10
 ip igmp version 3
!
! R3
interface Ethernet0/3
 ip igmp version 3
```

**2. The routers treat the group as SSM** (Source-Specific Multicast), where shared tree and RP don't exist:

```
! R1, R2 and R3
ip access-list standard 1
 10 permit 239.1.1.1
ip pim ssm range 1
```

![R3: show ip igmp membership with /*,239.1.1.1 flags 3MA, channel 10.18.1.10,239.1.1.1, and *,239.1.1.2 flags 3A; show ip mroute 239.1.1.1 with the (S,G) entry only, flags sTI, incoming Ethernet0/1](images/r3_ssm_membership_mroute.png)

`show ip igmp membership` shows what the receivers ask for, not the PIM tree:

- **`/*,239.1.1.1`**: the `/` marks a filter entry, in INCLUDE mode. `3MA` means IGMPv3, SSM channel (`M`), aggregate (`A`). The timer is `stop` because in INCLUDE mode the timers are those of the sources.
- **`10.18.1.10,239.1.1.1`**: the channel really requested, with its own timer.
- **`*,239.1.1.2`**: also IGMPv3, but without a source. It has no `M`, and still uses the RP.

In the multicast routing table there's only `(10.18.1.10, 239.1.1.1)`, with no (\*,G). R3 knows the source from the report, so it joins it directly through R1 and doesn't wait for the first packet. `s` is the SSM group, `I` the report with a source.

R2 has no entry for this group at all, and that's correct: nobody sends it a Join. The SSM range still has to be the same on **all** the routers. While it was only on R3, R1 kept working with the RP for that group, with a (\*, 239.1.1.1) entry and `Registering` on the (S,G).

With both receivers in the group, `ping 239.1.1.1` from SRC gets two replies for each request, from `10.18.3.10` and `10.18.3.20`. SRC sends a single packet, and the replication is done by the network.

In a real network SSM uses its own range, `232.0.0.0/8`, with `ip pim ssm default` and no ACL. It's the subject of [LAB19](../cor-lab19-multicast-ssm-bidir-msdp/).

### The IGMP version that disappears

The first attempt with `source` didn't work, and R3 stayed on (\*,G) with the group in EXCLUDE mode. The receivers had gone back to IGMPv2, whose report has no field for the source. Nobody had typed `no ip igmp version`. It was the replacement of the join:

```
ip igmp version 3                                   ! version 3 is in the config
no ip igmp join-group 239.1.1.1                     ! the version disappears with the last join
ip igmp join-group 239.1.1.1 source 10.18.1.10      ! IGMP starts again, with version 2
```

It happened on both receivers. The likely reason is that, on an interface without PIM, the join is the only thing that keeps IGMP active. R3 wasn't affected, because PIM is there. After changing the only join of a host, `ip igmp version 3` has to be typed again.

No error is shown, since a version 3 router accepts version 2 hosts too. The places to look at are `show ip igmp interface` on the host, and on R3 the first flag of `show ip igmp membership`: it was `2A` instead of `3MA`.

## Scenario 4: a dynamic RP with BSR

This isn't in the PDF. With a static RP, every change has to be repeated on all the routers. **BSR** (Bootstrap Router) is the standard way to distribute the RP automatically.

```
! R1, R2 and R3
no ip pim rp-address 10.0.0.2
!
! R2
interface Loopback0
 ip pim sparse-mode
!
ip pim bsr-candidate Loopback0 0
ip pim rp-candidate Loopback0
```

Nothing else is needed on R1 and R3. PIM on Loopback0 wasn't there in the first version, and the static RP worked anyway. Here it's required, because R2 announces itself with that interface.

![R3: BSR address 10.0.0.2 with priority 0 and hash mask length 0; RP 10.0.0.2 via bootstrap, priority 0, holdtime 150; show ip pim rp-hash 239.1.1.2 with hash value 426292056](images/r3_rp_learned_via_bsr.png)

R3 has no RP in its configuration: `Static` is replaced by `via bootstrap`, with a timer that must be refreshed.

### The BSR isn't the RP

R2 is the only candidate for both roles, so it gets both, and the two outputs show the same address. They're still different jobs:

| | RP | BSR |
|---|---|---|
| Job | root of the shared tree, receives Joins and Registers | tells everybody which RPs exist |
| Command | `ip pim rp-candidate` | `ip pim bsr-candidate` |
| Who wins | **lowest** priority, then highest hash, then highest IP | **highest** priority, then highest IP |

The candidate RPs announce themselves to the BSR in unicast. The BSR floods the whole list through PIM messages, and **each router chooses the RP on its own**. The BSR election is preemptive.

### Always one RP per group

All the routers start from the same list and follow the same rules, so they reach the same result. It has to be like this: if R3 sent its Join to one RP and R1 its Register to another, source and receivers would never meet. `show ip pim rp-hash <group>` must give the same RP on every router.

A network can still have several RPs, for different groups:

- **Split by hand**, with `ip pim rp-candidate Loopback0 group-list <acl>`.
- **Split by the hash**, with equal priorities and a hash mask longer than 0, for example 30. With mask 0, as here, all the groups go to the same RP and the others are backups.
- **Anycast RP**: several routers share the same RP address and exchange the active sources, for example with MSDP. PIM sees a single RP.

### Redundancy

With a single candidate, BSR only saves some typing: if R2 fails, RP and BSR are both gone. A second candidate gives the real advantage. This was only discussed:

```
! R1 (not configured in this lab, it also needs PIM on Loopback0)
ip pim bsr-candidate Loopback0
ip pim rp-candidate Loopback0 priority 10
```

R2 would stay the BSR (same priority, higher IP) and the RP (priority 0 against 10), with R1 ready for both. If the candidates were R1 and R3 with default values, the BSR would be R3, which has the highest IP. For the RP, setting the priorities is clearer than relying on the hash.

### BSR or Auto-RP

| | Auto-RP | BSR |
|---|---|---|
| Standard | Cisco proprietary | open, part of PIMv2 |
| Who distributes the list | Mapping Agent | Bootstrap Router |
| Transport | groups `224.0.1.39` and `224.0.1.40` | PIM messages, hop by hop |
| In sparse mode | also needs `ip pim autorp listener` | nothing more |

Auto-RP has a circular problem: it uses multicast groups to distribute the RP, and in sparse mode those groups would need an RP. `ip pim autorp listener` solves it by flooding only those two groups in dense mode.

## Notes

- **`224.0.1.40` in the tables.** Cisco routers join this Auto-RP group by themselves when PIM is enabled, hence the `L` flag. It has nothing to do with the receivers. On R1 its outgoing list became `Null` during the lab. The probable reason is the DR change on R1–R3: R1 was the DR while it was alone, then R3 came up with a higher IP, and only the DR forwards for the IGMP members of a LAN.
- **Multicast ranges:**

  | Range | Use |
  |---|---|
  | `224.0.0.0/24` | link-local, never forwarded: `.1` all hosts, `.2` all routers, `.5` and `.6` OSPF, `.10` EIGRP, `.13` PIM, `.22` IGMPv3 |
  | `224.0.1.0/24` | internetwork control, for example Auto-RP |
  | `232.0.0.0/8` | SSM |
  | `233.0.0.0/8` | GLOP, derived from the AS number |
  | `239.0.0.0/8` | administratively scoped, the private addresses of multicast |

- **Multicast MAC address.** It's `01:00:5E` followed by the last 23 bits of the IP address. 5 bits are lost, so 32 groups share the same MAC. `239.129.1.1`, the one of the final challenge, becomes `01:00:5E:01:01:01`, the same as `239.1.1.1` and `224.1.1.1`.
- **IGMP snooping.** A switch that listens to the IGMP reports forwards a group only on the ports with receivers, instead of the whole VLAN.
- **Receivers one by one.** `show ip igmp membership` shows only the last reporter of a group. `ip igmp explicit-tracking` on R3's `Ethernet0/3` would list every host (not configured here).

## Running the lab

The receivers' LAN needs a bridge on the host, to create before the deploy:

```bash
# from the cor-lab18-multicast-pim-sm directory
../../scripts/create_bridge.sh br-cor18-v30

# deploy / destroy
clab deploy
clab destroy --cleanup
```

The nodes are reachable via containerlab console/exec or SSH on 172.20.20.10–60 (user `admin`). The management addresses are the same as the other labs, so only one of them can run at a time. `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every router at once (`open-sessions`).

The (S,G) entry of `239.1.1.2` exists only while SRC is sending, and for about 3 minutes after. Start the ping first, then look at the tables.
