# Diagnostics Lab: extended ping and traceroute, debug, syslog and SNMP

## Credits

This lab is based on "LAB20 - Diagnostica: ping e traceroute estesi, debug condizionale, syslog e SNMP" from the ENCOR Hands-On v1.0 course material
by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 4 Cisco IOL nodes. The users of a branch, behind R1, can't ping the management station NMS in the data center, and some applications hang with large packets. The network has two faults, to find with the IOS diagnostic tools. Once they are fixed, the routers are monitored with syslog and SNMP.

![Diagnostics lab topology](images/diagnostics_lab_topology.png)

- **Routing**: OSPF area 0 on R1, R2 and R3. It works from the start, and isn't part of the problem.
- **Users**: `10.20.1.0/24`, simulated by Loopback1 of R1.
- **NMS**: a router used as a host, with a static default route to R3. It has no monitoring software, so syslog and SNMP are verified on the routers that send.

| Config file | Hostname | Role | Addresses | Mgmt IP |
|---|---|---|---|---|
| `configs/r1.cfg` | R1 | branch | Lo0 10.0.0.1/32, Lo1 10.20.1.1/24 | 172.20.20.10 |
| `configs/r2.cfg` | R2 | core | Lo0 10.0.0.2/32 | 172.20.20.20 |
| `configs/r3.cfg` | R3 | data center | Lo0 10.0.0.3/32 | 172.20.20.30 |
| `configs/nms.cfg` | NMS | management station | Et0/1 10.20.3.100/24 | 172.20.20.40 |

| Link | Subnet | PDF subinterface |
|---|---|---|
| R1 Et0/1 (.1) ↔ R2 Et0/1 (.2) | 10.20.12.0/24 | `Ethernet0/0.12` |
| R2 Et0/2 (.2) ↔ R3 Et0/1 (.3) | 10.20.23.0/24 | `Ethernet0/0.23` |
| R3 Et0/2 (.1) ↔ NMS Et0/1 (.100) | 10.20.3.0/24 | `Ethernet0/0.30` |

In the course PDF every link is an 802.1Q subinterface of `Ethernet0/0`. Here each link is a separate physical interface. containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. It isn't part of the exercise.

### What was done

Tasks A to F of the PDF, with these differences:

- `snmp-server enable traps config` **doesn't exist on this IOL image**, so only the linkDown and linkUp traps are configured.
- `snmp-server location` and `contact` are not configured. They are optional labels.
- The SNMPv3 passwords are different from the PDF.
- The ACL used for the debug matches all ICMP, and not only the users' traffic.

The final challenge was not done, and is summarized in the [Notes](#notes).

## Scenario 1: the ping that depends on the source

A plain ping uses the address of the exit interface as its source, here `10.20.12.1`. The users are in `10.20.1.0/24`, so only a ping with `source Loopback1` goes through the same routes and filters as their traffic.

![R1 with the faults active: ping 10.20.3.100 succeeds 5/5; the same ping with source Loopback1 gives U.U.U; traceroute from Loopback1 reaches 10.20.3.100 in three hops](images/r1_acl_u_traceroute_ok.png)

The three commands narrow down the problem:

- The plain ping works, so NMS is alive and the path is fine.
- With the users' source the result is **`U`**: a router discarded the packet and sent back an ICMP unreachable. It's different from `.`, which means that no answer arrived.
- It isn't a missing return route. In that case the replies of NMS would get lost, and R1 would only see `.`.
- The traceroute from the same source **arrives**. The IOS traceroute sends **UDP** probes, while the ping is ICMP, so something is filtering by protocol.

The cause is an ACL on R2:

```
! R2, initial state
interface Ethernet0/1
 ip access-group FILTRO in
!
ip access-list extended FILTRO
 10 deny   icmp 10.20.1.0 0.0.0.255 host 10.20.3.100
 20 permit ip any any
```

A successful traceroute doesn't prove that the application traffic passes, and a failed ping doesn't prove that the network is down.

### Why `U.U.U` and not `UUUUU`

For the network there's no difference: the ACL discards all five packets in both cases. What changes is how many times R2 **reports** it. IOS sends at most one unreachable every 500 ms, so there are five discards but only three messages:

| Ping | Leaves at | R2 | R1 shows |
|---|---|---|---|
| 1 | 0 s | discards and reports | `U` immediately |
| 2 | a few ms later | discards, but it has just sent a message: silent | `.` after 2 s |
| 3 | about 2 s | discards, the 500 ms have passed: reports | `U` immediately |
| 4 | a few ms later | discards, silent | `.` after 2 s |
| 5 | about 4 s | discards and reports | `U` immediately |

R1 sends a ping only when the previous one is closed. After a `U` the next one leaves immediately, too early for another message. After a `.` two seconds have passed, and R2 can report again. So the `.` aren't a second problem, like packets lost on the way.

The limit belongs to the router that **generates** the messages, and protects its own CPU. R1 only shows what it receives. In the next scenario the result is `M.M.M` for the same reason, but there it's R3 that limits its own messages. The `*` in the last hop of the traceroute is similar: NMS answers the probes with a port unreachable.

### `ip unreachables` and the CPU

With `no ip unreachables` the router still discards the packets, but silently. These are the CEF counters of R2 for the ACL (`show ip cef switching statistics feature`), each time after the same ping of 5 packets:

| R2 configuration | Ping on R1 | Drop | Punt2Host |
|---|---|---|---|
| default | `U.U.U` | +2 | **+3** |
| `no ip unreachables` on Et0/1 | `.....` | +5 | 0 |
| `no ip unreachables` on Et0/2 | `U.U.U` | +2 | **+3** |

Discarding a packet is easy, and CEF does it alone. Answering means building a new packet, and that's a job for the CPU. So the packet is **punted**, handed over from the data plane to the CPU. In general:

| Packet | Handled by |
|---|---|
| crosses the router | CEF |
| addressed to the router | CPU |
| generated by the router | CPU |

This is why the rate limit exists. The `.` don't mean that the CPU is too slow, since five packets are nothing. The limit is a choice, and the counters show it: with the default, the three punts are the three `U`, and the two packets without a message are **dropped by CEF without reaching the CPU**. Even with thousands of packets per second against the ACL, the CPU would only have to build about two messages per second.

The complete path of a `U` is:

```
R1 (CPU)   generates the ping
R2 (CEF)   checks the ACL: deny
R2 (CPU)   generates the unreachable, if the limit allows it
R1 (CPU)   receives it, and prints U
```

On R1 the unreachable goes to the CPU because R1 itself sent the ping. With a real PC behind R1, the message would be addressed to the PC, and R1 would only forward it with CEF.

The last line of the counters table shows which interface matters: the one where the discarded packet **comes in**. It was the same with the ACL applied outbound on Et0/2, and with the MTU problem on R3. This was verified on IOL 17.18.02, and can be different on other versions and platforms, so it's better to check it with a ping.

`no ip unreachables` is used for hardening, on the interfaces that face the outside. It hides the filters and saves CPU, but it also stops the "fragmentation needed" messages of the next scenario.

## Scenario 2: the packets that are too big

This test doesn't use Loopback1 as the source, so the ACL doesn't interfere. `df-bit` forbids the routers to fragment, and `debug ip icmp` shows who answers:

![R1 with the faults active: debug ip icmp, ping size 1500 df-bit with result M, and messages frag. needed and DF set unreachable rcv from 10.20.23.3 mtu:1400](images/r1_mtu_m_debug_icmp.png)

**`M`** means that the packet had to be fragmented but has the DF bit. The debug gives the rest: the message comes from `10.20.23.3`, which is **R3**, and the limit is `mtu:1400`.

`10.20.23.3` is the address of the interface where the packet came in. The problem is on the other side, because the MTU is checked when the packet goes **out**:

```
! R3, initial state
interface Ethernet0/2
 ip mtu 1400
```

The sweep of the extended ping finds the limit without the debug. It sends one packet for each size, from 1380 to 1420 in steps of 4:

![R1 with the faults active: interactive ping with DF bit, sweep from 1380 to 1420 with interval 4, result six exclamation marks then M.M.M, success rate 6/11](images/r1_sweep_1380_1420.png)

There are six `!`, for 1380, 1384, 1388, 1392, 1396 and **1400**. From 1404 on, the packets don't pass. The size of the IOS ping includes the IP and ICMP headers, so it can be compared directly with the IP MTU.

`U` and `M` are both ICMP type 3, unreachable. Only the code changes: 13 for the ACL, 4 for the MTU.

### Path MTU Discovery

A host uses the same mechanism. It sends packets with DF, receives the "fragmentation needed" message with the MTU, and reduces the size. If someone blocks these messages, the host never learns the limit: small packets pass, and large ones disappear. This is the PMTUD black hole, and explains applications that connect and then hang.

### A packet that doesn't leave

With 1501 bytes and DF the result is `.....`, and not `M`. The packet is larger than the MTU of R1's own interface, so R1 discards it before sending it, and no other router can answer. The proof is the counter `couldn't fragment` in `show ip traffic`, which grows by 5. Without DF, R1 fragments the packet and the ping works.

So `.` can have several meanings: a lost packet, a silent filter, or a packet that was never sent.

## Scenario 3: the fix

```
! R2
ip access-list extended FILTRO
 no 10                               ! only the deny, the ACL stays in place

! R3
interface Ethernet0/2
 no ip mtu
```

Both faults can be tested with one ping: users' source, 1500 bytes and DF. After fixing only the ACL, the result changed from `U` to `M`. The first fault was hiding the second one.

![R1 after the fix: ping 10.20.3.100 source Loopback1 size 1500 df-bit succeeds 5/5; traceroute with probe 1 and timeout 1 shows 10.20.12.2, 10.20.23.3 and 10.20.3.100](images/r1_fixed_1500_df.png)

`probe 1 timeout 1` makes the traceroute faster, with one probe for each hop instead of three.

Removing a single line is different from deleting the ACL. On IOS an ACL that is applied but **empty or missing** permits everything, and the implicit deny only exists when there's at least one line. Adding the first line to an empty ACL already in use can cut off an SSH session.

## Scenario 4: debug with an ACL

A debug without filters can saturate the CPU. The safe way is to select the traffic with an ACL, and to write to the buffer and not to the console:

```
! R2
logging buffered 64000 debugging
no logging console                   ! during the test only
access-list 100 permit icmp any any
```

The ACL isn't applied to any interface. It doesn't block anything, it only chooses what to show. In the screenshot the output goes to the SSH session, with `terminal monitor`:

![R2: debug ip packet 100 detail during a ping from 10.20.1.1 to 10.0.0.2, with ICMP type=8 packets coming in on Ethernet0/1 and the ICMP type=0 reply from 10.0.0.2 sent to 10.20.1.1](images/r2_debug_ip_packet_acl.png)

This is **one single ping**, from Loopback1 of R1 to Loopback0 of R2. The same packet appears once for each step. `type=8` is the echo request, `type=0` is the reply. `packet routing failed` isn't an error here: `10.0.0.2` is a `receive entry`, an address of the router itself, so there's nothing to forward.

The ACL of the PDF, `permit icmp 10.20.1.0 0.0.0.255 host 10.0.0.2`, would show only the requests of the users. The replies go in the opposite direction and don't match it.

`debug ip packet` only shows the packets handled by the CPU. That's why the ping goes to R2 itself. A ping to NMS crosses R2 in CEF, and wouldn't be shown.

At the end, `undebug all`, then `show debugging` to check that nothing is left.

## Scenario 5: syslog

```
! R1, R2 and R3
logging buffered 64000 informational      ! local, in RAM
logging host 10.20.3.100                  ! who receives
logging trap warnings                     ! what is sent: levels 0 to 4
logging source-interface Loopback0

! R1, second part of the test
logging trap notifications                ! levels 0 to 5
```

Each router uses its own Loopback0 as the source, so NMS always sees the same address for the same router, whatever the exit interface is.

To generate some messages without touching the network, R1 has an extra interface, Loopback9, that nobody uses:

![R1 with logging trap notifications: 75 message lines logged before, shutdown and no shutdown of Loopback9, 81 after; LINEPROTO-5-UPDOWN down, LINK-5-CHANGED administratively down, LINEPROTO-5-UPDOWN up, LINK-3-UPDOWN up](images/r1_syslog_loopback9.png)

| Message | When | Level | Sent with `warnings` | Sent with `notifications` |
|---|---|---|---|---|
| `%LINK-5-CHANGED` | `shutdown` | 5 | no | yes |
| `%LINK-3-UPDOWN` | the link changes state | 3 | **yes** | yes |
| `%LINEPROTO-5-UPDOWN` | the line protocol changes state | 5 | no | yes |

- A lower number is more severe, and a threshold includes all the more severe levels.
- An interface shut down by hand is only a notification, because someone wanted it. `LINK-3-UPDOWN` is the generic message for a state change, so it has level 3 even when the link comes **up**.
- On R1 the counter grows by 6: the four messages of Loopback9, plus `%SYS-4-LOG_CLEARED` and `%SYS-5-CONFIG_I`.
- With `warnings`, NMS would know that Loopback9 came up, but not that it was ever shut down. R3 still has this threshold, and its counter grows by only 1 in the same test, as the last screenshot shows.

The counter to read is the one below `Logging to 10.20.3.100`. The one in the `Trap logging` line was already growing before any server was configured.

## Scenario 6: SNMP

SNMP works in two directions. With **polling**, NMS (the manager) asks and R3 (the agent) answers, on UDP 161. With **traps**, R3 sends a notification on its own, on UDP 162.

| | Polling | Trap |
|---|---|---|
| Who starts | NMS | R3 |
| Good for | graphs, checking that a device is alive | immediate alarms |
| Weak point | can miss an event between two polls | UDP without confirmation, can be lost |

They are used together. An **inform** is a trap with confirmation: if the answer doesn't come, the router sends it again.

### From SNMPv2c...

```
! R3, first version
access-list 10 permit host 10.20.3.100
snmp-server community ENCOR-RO RO 10
snmp-server enable traps snmp linkdown linkup
snmp-server host 10.20.3.100 version 2c ENCOR-RO
```

The community is a shared password, and travels in clear text with the data. The ACL only limits who can ask, based on the source address. `enable traps` chooses the events and `host` the destination, and both are needed.

### ...to SNMPv3

```
! R3, final version
snmp-server view ENCOR-VIEW iso included
snmp-server group ENCOR-GRP v3 priv read ENCOR-VIEW access 10
snmp-server user nms ENCOR-GRP v3 auth sha ENCOR-AUTH priv aes 128 ENCOR-PRIV access 10
!
no snmp-server host 10.20.3.100 version 2c ENCOR-RO
no snmp-server community ENCOR-RO
snmp-server host 10.20.3.100 version 3 priv nms
```

| Command | Question |
|---|---|
| `user` | **who** are you? The credentials of the one who asks, not of the router |
| `group` | **what** can you do, and with which security level? |
| `view` | on **which data**? `iso` is the root of the OID tree, so everything |

`auth` proves the identity of the user and that the message wasn't changed. `priv` encrypts the content. The two versions can run together, which is useful during a migration, but as long as the community is there the data can still be read in clear text.

![R3: running config with group, view, traps and host but no user; show snmp user with nms, SHA, AES128, access-list 10; show snmp group v3 priv with readview ENCOR-VIEW; show snmp host with user nms and security model v3 priv](images/r3_snmpv3_user_group_host.png)

**The user isn't in the running config.** IOS hides it to protect the keys, and it's only visible with `show snmp user`. The consequence for this lab is in [Running the lab](#running-the-lab).

### The traps

![R3: 3 Trap PDUs and 12 syslog lines before; shutdown and no shutdown of Loopback9; 5 Trap PDUs and 13 syslog lines after](images/r3_traps_linkdown_linkup.png)

The trap counter grows by **2**, one linkDown and one linkUp. In the same test the syslog sends only **1** message, because R3 has `logging trap warnings` and only `%LINK-3-UPDOWN` passes. Despite the name, `logging trap` is the syslog threshold and has nothing to do with SNMP traps.

Loopback9 was created on R3 only for this test, and then removed.

## Notes

### Ping and traceroute codes

| Ping | Meaning | Traceroute | Meaning |
|---|---|---|---|
| `!` | reply received | `*` | no answer to the probe |
| `.` | timeout | `!A` | administratively prohibited |
| `U` | destination unreachable | `!H` | host unreachable |
| `M` | fragmentation needed, DF set | `!N` | network unreachable |
| `&` | TTL expired | | |

### Where the log messages go

| Destination | Command | Default level |
|---|---|---|
| Console | `logging console` | debugging (7) |
| SSH and Telnet sessions | `logging monitor`, plus `terminal monitor` in the session | debugging (7) |
| Buffer, read with `show logging` | `logging buffered` | debugging (7) |
| Server | `logging host` and `logging trap` | **informational (6)** |

The destinations are independent, and each has its own level. The buffer is in RAM and is lost at reload, while the server keeps the history. Default values don't appear in the running config: `logging buffered 64000` means level debugging.

### Facility

The word has two meanings. In `%LINEPROTO-5-UPDOWN` the facility is `LINEPROTO`, the part of IOS that generated the message. `logging facility` is instead a label in the packets sent to the server, which uses it to sort them, for example routers and switches in different files. There's one for the whole router, `local7` by default, and it doesn't depend on the severity.

The packet carries both in a single number, `PRI = facility x 8 + severity`. The factor is 8 because there are 8 severities. With `local7`, which is 23, a level 5 message has PRI 23 x 8 + 5 = 189.

### Embedded Packet Capture (not in the PDF)

It saves the packets in a buffer on the router, and unlike `debug ip packet` it also sees the transit traffic switched by CEF. This IOL image uses the classic syntax, in privileged mode:

```
! R2
monitor capture buffer CAPTURE-BUFFER size 512 max-size 1518 circular
monitor capture point ip cef CAPTURE-POINT Ethernet0/1 both
monitor capture point associate CAPTURE-POINT CAPTURE-BUFFER
monitor capture point start CAPTURE-POINT
monitor capture point stop CAPTURE-POINT
show monitor capture buffer CAPTURE-BUFFER dump
```

The default `max-size` is 68 bytes, so longer packets are cut. A capture point with `in` only sees one direction: for a ping from R1, the requests without the replies. A filter is optional, with `monitor capture buffer CAPTURE-BUFFER filter access-list <acl>`. The buffer can be exported as a pcap file.

On IOS-XE the syntax is different, with a single named capture: `monitor capture CAP interface GigabitEthernet1 both`, `monitor capture CAP match ipv4 protocol icmp any any`, `monitor capture CAP start`.

### SNMPv2c and SNMPv3

| | SNMPv2c | SNMPv3 authPriv |
|---|---|---|
| Identity | a community shared by everyone | a user with its own passwords |
| Password on the network | clear text | never sent |
| Data | clear text | encrypted |
| Changed or replayed messages | not detected | discarded |
| ACL, read only, views | yes | yes |

The security level of SNMPv3 can also be lower: `noauth` only checks the username, and `auth` adds the authentication, but the data stays readable. Only `priv` encrypts.

`group` and `user` are mandatory. Without a view, IOS uses `v1default`. The same user, passwords and algorithms must be configured on the management software, for example:

```bash
snmpget -v3 -l authPriv -u nms -a SHA -A ENCOR-AUTH -x AES -X ENCOR-PRIV 10.20.3.1 1.3.6.1.2.1.1.5.0
```

The keys are calculated from the password and the **engine ID** of the router, so the same password gives a different key on each device. If the engine ID changes, the users must be created again. A user is removed with `no snmp-server user nms ENCOR-GRP v3`.

### Configuration changes

`snmp-server enable traps config` sends a trap for configuration events, where the platform supports it. Here the syslog message `%SYS-5-CONFIG_I` can replace it, and it also says who made the change. It has level 5, so it needs `logging trap notifications`.

### Final challenge (not configured)

- **Syslog of R3 to a collector on the host**, through the management VRF, with `logging host <address> vrf <vrf>`.
- **A reduced SNMPv3 view**, only for the `system` branch, with a second user in authNoPriv:

```
! R3
snmp-server view SYSTEM-ONLY 1.3.6.1.2.1.1 included
snmp-server group HELPDESK-GRP v3 auth read SYSTEM-ONLY access 10
snmp-server user helpdesk HELPDESK-GRP v3 auth sha <password>
```

- **A conditional debug** on R2, useful for the debugs that don't accept an ACL: `debug condition interface Ethernet0/1`, then `debug ip ospf hello`, to see only the hellos exchanged with R1. At the end the condition must be removed too, with `undebug condition interface Ethernet0/1`.

## Running the lab

```bash
# from the cor-lab20-diagnostica-syslog-snmp directory
clab deploy
clab destroy --cleanup
```

The nodes are reachable via containerlab console/exec or SSH on 172.20.20.10–40 (user `admin`). The management addresses are the same as the other labs, so only one of them can run at a time. `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every router at once (`open-sessions`).

The lab starts in the final state, with one exception. The SNMPv3 user isn't in the exported config, so after a new deploy it must be created again on R3:

```
snmp-server user nms ENCOR-GRP v3 auth sha ENCOR-AUTH priv aes 128 ENCOR-PRIV access 10
```

To repeat scenarios 1 and 2, put the faults back:

```
! R2
ip access-list extended FILTRO
 10 deny icmp 10.20.1.0 0.0.0.255 host 10.20.3.100

! R3
interface Ethernet0/2
 ip mtu 1400
```
