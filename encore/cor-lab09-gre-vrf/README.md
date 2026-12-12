# GRE Tunnel with VRF Lab

## Credits

This lab is based on "LAB09 - Tunnel GRE e VRF FINANCE sul tunnel" from the ENCOR Hands-On v1.0 course material
by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 5 Cisco IOL routers. Two sites, R11 and R22, are connected to the Internet through the same provider (ISP), which only knows the public `209.165.x.x` networks. The finance networks of the two sites use private `10.x` addresses and live in a VRF called `FINANCE`. The lab extends that VRF from one site to the other with a GRE tunnel: the tunnel interface is in the VRF, while the packets that carry it travel in the global table.

![GRE with VRF lab topology](images/gre-vrf_lab_topology.png)

- **Underlay**: the global table of R11 and R22, with the interfaces towards ISP and a static default route. It only has to make the two public addresses reach each other.
- **Overlay**: VRF `FINANCE`, with the interfaces towards SW11 and SW22, `Tunnel0` (`10.11.22.0/30`) and static routes. No routing protocol is used.
- **SW11 and SW22** represent L3 access switches. They're routers here, and the SVIs of the user VLANs 111 and 222 are simulated with loopbacks. Each has a default route towards its site router.

| Config file | Hostname | Role | Addresses | Mgmt IP |
|---|---|---|---|---|
| `configs/isp.cfg` | ISP | provider, public networks only | Lo0 209.165.202.129/32 | 172.20.20.10 |
| `configs/r11.cfg` | R11 | site 1 router, tunnel endpoint | Lo0 10.255.0.11/32, Tu0 10.11.22.1/30 | 172.20.20.20 |
| `configs/r22.cfg` | R22 | site 2 router, tunnel endpoint | Lo0 10.255.0.22/32, Tu0 10.11.22.2/30 | 172.20.20.30 |
| `configs/sw11.cfg` | SW11 | site 1 users | Lo111 10.10.111.1/24 | 172.20.20.40 |
| `configs/sw22.cfg` | SW22 | site 2 users | Lo222 10.12.222.1/24 | 172.20.20.50 |

| Link | Subnet | Table on R11/R22 | PDF subinterface |
|---|---|---|---|
| ISP Et0/1 ↔ R11 Et0/2 | 209.165.200.224/30 (.225, .226) | global | `Ethernet0/0.200` |
| ISP Et0/2 ↔ R22 Et0/2 | 209.165.201.0/30 (.1, .2) | global | `Ethernet0/0.201` |
| R11 Et0/1 ↔ SW11 Et0/1 | 10.11.11.0/30 (.1, .2) | `FINANCE` | `Ethernet0/0.11` |
| R22 Et0/1 ↔ SW22 Et0/1 | 10.22.22.0/30 (.1, .2) | `FINANCE` | `Ethernet0/0.22` |

In the course PDF every link is an 802.1Q subinterface of `Ethernet0/0`. Here each link is a separate physical interface, so the tunnel source is `Ethernet0/2` on both routers. containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. It isn't part of the exercise.

### Starting point

`configs/` holds the **final** state of the lab. The initial configs are kept in [`magnetico-lab-templates/cor-lab09-gre-vrf/configs/`](../../magnetico-lab-templates/cor-lab09-gre-vrf/configs/), and they represent a job left half done:

- R11 already has VRF `FINANCE` on the interface towards SW11, but its `Tunnel0` is in the **global** table.
- R22 has no VRF and no tunnel, and reaches `10.12.222.0/24` with a global static route.

A ping from SW11 to SW22 gets `U.U.U`. The packet enters R11 from an interface in `FINANCE`, so R11 looks only at the `FINANCE` table, which has no route to `10.12.222.0/24` and no default. The default route towards ISP is in the global table, and a VRF never falls back to it. `U` means that R11 answers with an ICMP unreachable, and the dots are the answers IOS rate-limits. Even if the packet did reach ISP, it would stop there: ISP has only its connected `209.165.x.x` networks.

Tasks A and B (the VRF and the traffic between the two VLANs) were configured. The final challenge asks for the same result. The MTU part was verified with the default values, and the recommended ones are described in [scenario 3](#scenario-3-mtu-and-mss) but not configured.

## Overlay and underlay

GRE (IP protocol 47) puts the original packet inside a new IP packet. With a ping from SW11 to SW22, this is what travels between R11 and R22:

```
| outer IP header (20 B)          | GRE (4 B) | inner IP header             | data |
| 209.165.200.226 → 209.165.201.2 |           | 10.10.111.1 → 10.12.222.1   |      |
  underlay: global table                        overlay: VRF FINANCE
```

1. **R11** receives the packet on Et0/1 and looks up `10.12.222.1` in `FINANCE`: the route points to `Tunnel0`.
2. R11 encapsulates it, then does a **second lookup**, in the global table, for the tunnel destination `209.165.201.2`, and sends it to ISP.
3. **ISP** forwards it by looking at the outer header only. It never needs to know the `10.x` networks.
4. **R22** receives a GRE packet for its own address and matches it with its `Tunnel0`. The tunnel is in `FINANCE`, so the inner packet is looked up in `FINANCE` and sent to SW22.

A tunnel interface therefore has two sets of addresses, and IOS has one command for each:

| Command on the tunnel | What it moves | In this lab |
|---|---|---|
| `vrf forwarding <vrf>` | the **overlay**: the tunnel's own IP address and the packets it carries | `FINANCE` |
| `tunnel vrf <vrf>` | the **underlay**: the table where the tunnel destination is looked up | not configured, so global |

The two are independent: each moves only its own half, and they can name different VRFs. `tunnel vrf` is needed only when the interface towards the Internet is itself in a VRF, and it must name that VRF. That design is called front-door VRF, and it's common in DMVPN. Here Et0/2 is in the global table, so `tunnel vrf FINANCE` would be a mistake: R11 would look for `209.165.201.2` in `FINANCE`, where there's no route to it, and the tunnel's line protocol would go down.

GRE doesn't encrypt or authenticate anything: ISP could read the inner packets. Confidentiality needs IPsec on top, covered in [LAB10](../cor-lab10-ipsec-cryptomap/) and [LAB11](../cor-lab11-gre-ipsec-vti/).

## Scenario 1: extending VRF FINANCE

Task A: the interfaces towards SW11 and SW22 and both `Tunnel0` must be in `FINANCE`, while the interfaces towards ISP stay in the global table.

```
! R22
vrf definition FINANCE
 address-family ipv4
 exit-address-family
!
interface Ethernet0/1
 vrf forwarding FINANCE
 ip address 10.22.22.1 255.255.255.252
!
interface Tunnel0
 vrf forwarding FINANCE
 ip address 10.11.22.2 255.255.255.252
 tunnel source Ethernet0/2
 tunnel destination 209.165.200.226
!
no ip route 10.12.222.0 255.255.255.0 10.22.22.2
ip route vrf FINANCE 10.12.222.0 255.255.255.0 10.22.22.2

! R11
interface Tunnel0
 vrf forwarding FINANCE
 ip address 10.11.22.1 255.255.255.252
```

Moving something into a VRF has two side effects:

- **`vrf forwarding` removes the IP address** of the interface, which has to be entered again. This is why the VRF goes first and the address after. On R11's tunnel, `tunnel source` and `tunnel destination` stayed in place: they belong to the underlay, which `vrf forwarding` doesn't touch.
- **The global static route stops working.** On R22 the next hop `10.22.22.2` was resolved through the connected network `10.22.22.0/30`, which is now in `FINANCE`. The route disappears from the RIB but stays in the running config, so it has to be removed and created again with `ip route vrf`.

![R11: show ip vrf interfaces with Et0/1 and Tu0 in FINANCE; show interfaces Tunnel0 up/up, address 10.11.22.1/30, Keepalive not set, source 209.165.200.226 (Ethernet0/2), destination 209.165.201.2, GRE/IP, transport MTU 1476](images/r11_vrf_interfaces_tunnel0.png)

Et0/1 and Tu0 are in `FINANCE`, and Et0/2 isn't listed because it's in the global table. The tunnel has an overlay address (`10.11.22.1`), and an underlay source and destination (`209.165.x.x`). `ping vrf FINANCE 10.11.22.2` from R11 works, while the same ping without `vrf` fails: `10.11.22.0/30` is no longer in the global table, so the packet follows the default route to ISP, which drops it.

### When a tunnel is up/up

`Tunnel0` on R11 was up/up from the beginning, when R22 had no tunnel at all. R11 only checks **local** conditions:

- the source interface is up and has an IP address;
- there's a route to the destination, in the underlay table. Any route will do, and here it's the default route towards ISP;
- that route doesn't go through the tunnel itself. Otherwise the routing is recursive, and IOS shuts the tunnel down with `%TUN-5-RECURDOWN`. Here the overlay is in a different table from the underlay, so it can't happen.

GRE is stateless and negotiates nothing with the other end. To make the line protocol depend on the peer, `keepalive <seconds> <retries>` has to be configured, and the capture shows `Keepalive not set`.

This happened for real during the lab. On R22 the destination was typed as `209.165.201.226` instead of `209.165.200.226`. Both tunnels were up/up, because the default route covers the wrong address too, but the ping in the tunnel failed. The counters gave it away: R11 had 5 packets output and 0 input, and R22 had **0 input**. The GRE packets from R11 arrived with source `209.165.200.226`, which didn't match the destination of R22's tunnel, so they weren't associated with it. When a GRE tunnel is up/up but carries nothing, compare source and destination on the two ends (the source of one must be the destination of the other) and look at the packet counters.

## Scenario 2: traffic between the VLANs only through the tunnel

Task B: the traffic between VLAN 111 (`10.10.111.0/24`) and VLAN 222 (`10.12.222.0/24`) must use only `Tunnel0`. Each site router needs a route to the remote LAN, one for the outbound traffic and one for the return.

```
! R11
ip route vrf FINANCE 10.12.222.0 255.255.255.0 Tunnel0

! R22
ip route vrf FINANCE 10.10.111.0 255.255.255.0 Tunnel0
```

The PDF also gives the next hop (`Tunnel0 10.11.22.2` and `Tunnel0 10.11.22.1`). On a point-to-point tunnel the result is the same, because there's only one router at the other end. In general:

| Static route with | Behavior |
|---|---|
| exit interface only | fine on point-to-point links. On Ethernet every destination is treated as directly connected, with an ARP request for each one, and it works only if the neighbor does proxy ARP |
| next hop only | the next hop has to be resolved in the table. If it becomes reachable another way, the traffic moves there |
| **interface and next hop** | explicit next hop, bound to that interface: works on any link, and it's required in practice on multipoint tunnels (mGRE) |

![R11: show ip route vrf FINANCE with no gateway of last resort, 10.10.111.0/24 via 10.11.11.2 and 10.12.222.0/24 directly connected on Tunnel0; show ip route with the default route via 209.165.200.225, Loopback0 and 209.165.200.224/30](images/r11_route_finance_vs_global.png)

The two tables are completely separate. `FINANCE` has the `10.x` networks of the two sites and no default route. The global table has the link to ISP, the default route that keeps the tunnel up, and Loopback0. The only path to `10.12.222.0/24` is `Tunnel0`, so the "only through the tunnel" requirement is met by construction. If the tunnel goes down, a static route that points to it is withdrawn from the RIB, and the traffic is dropped rather than sent elsewhere.

![SW11: ping 10.12.222.1 source Loopback111 5/5; traceroute with source Loopback111 through 10.11.11.1, 10.11.22.2, 10.22.22.2; traceroute without source with only 10.11.11.1 and then asterisks](images/sw11_ping_traceroute.png)

- **With `source Loopback111`** there are three hops: R11 (`10.11.11.1`), R22 (`10.11.22.2`, the address of its tunnel interface) and SW22 (`10.22.22.2`). The whole provider network counts as one hop.
- **Without a source** only R11 answers. SW11 uses the address of its exit interface, `10.11.11.2`, and R22 has no route to `10.11.11.0/30` in `FINANCE`. The probes arrive, but the replies are lost. A ping without the source fails for the same reason.

### Proving that the tunnel is used

The counters of `Tunnel0` were cleared on R11 (`clear counters Tunnel0`), and SW11 sent 100 pings with source Loopback111.

![R11: show interfaces Tunnel0 with 100 packets input 12400 bytes and 100 packets output 12400 bytes; traceroute 209.165.201.2 through 209.165.200.225 and 209.165.201.2](images/r11_tunnel_counters_underlay_traceroute.png)

Exactly 100 packets out and 100 in: every echo and every reply went through the tunnel. 12400 bytes for 100 packets is 124 bytes each, the 100 bytes of the ping plus the 24 of the encapsulation.

The second command shows where ISP went. A traceroute works by letting the TTL expire, and a tunneled packet has **two TTLs**. The inner one decreases only where the `10.x` packet is routed, on R11 and R22. The outer one is created by R11 with value 255 (`Tunnel TTL 255` in `show interfaces Tunnel0`), and it's the only one ISP decreases, so it never expires there. A traceroute between the two public addresses, in the global table, shows ISP (`209.165.200.225`) as the first hop. When a tunnel has problems, this is the traceroute that tells where the transport breaks.

## Scenario 3: MTU and MSS

The encapsulation takes 24 bytes (20 of outer IP header, 4 of GRE) out of the 1500 available on the link to ISP, so the inner packet can be at most **1476** bytes. IOS computes it by itself: it's the `Tunnel transport MTU 1476 bytes` of the scenario 1 capture.

![SW11: ping 10.12.222.1 source Loopback111 size 1476 df-bit 5/5; the same ping with size 1477 gives M.M.M, 0/5](images/sw11_mtu_df_bit.png)

`size` in the IOS ping is the size of the whole IP packet. 1476 bytes pass, and 1477 with the DF bit don't. `M` means that an ICMP "fragmentation needed" (type 3, code 4) came back. It's generated by **R11**, the router that should send the packet into the tunnel and finds it too big for `Tunnel0`. Without the DF bit, R11 would fragment the packet and the ping would work.

The limits apply at different points:

| Setting | What it limits | Value here |
|---|---|---|
| `ip tcp adjust-mss` on the tunnel | the TCP data in each segment | not configured |
| `ip mtu` on the tunnel | the **inner** IP packet, before the encapsulation | 1476, automatic |
| MTU of Et0/2 | the **complete** packet, GRE and outer header included | 1500 |

The largest MSS without fragmentation is 1476 − 20 (inner IP) − 20 (TCP) = **1436**. The values Cisco recommends, and the PDF uses, are lower:

```
! R11 and R22 (recommended, not configured in this lab)
interface Tunnel0
 ip mtu 1400
 ip tcp adjust-mss 1360
```

With these, the inner packet is at most 1400 bytes and the complete one 1424, which leaves 76 bytes for IPsec. The MSS is still `ip mtu` − 40. The two commands complement each other:

- **`ip tcp adjust-mss`** rewrites the MSS option in the TCP **SYN** packets that cross the interface, so the two hosts use small enough segments from the start. It has no effect on UDP or ICMP.
- **`ip mtu`** covers everything else: the packets over the limit are fragmented before the encapsulation, so the destination host reassembles them and not the remote router. It works on outgoing packets, so it has to be set on both ends.

Setting `ip mtu` by hand replaces the automatic value, and the router doesn't check it against the overhead. With `ip mtu 1500`, a 1500-byte packet would become 1524 bytes after the encapsulation, and R11 would have to fragment the GRE packet.

**What goes wrong without it.** With GRE over IPsec the tunnel's automatic MTU generally accounts for GRE only, so a 1476-byte packet becomes 1500 with GRE and exceeds it with the encryption. Most TCP traffic has the DF bit set, and relies on the ICMP "fragmentation needed" to find the right size (Path MTU Discovery). If a firewall filters those ICMPs, the sender never learns and keeps sending packets that don't get through. The symptom is misleading: the tunnel is up, pings work, TCP connections open because their first packets are small, and then a web page loads halfway or a file copy hangs. A ping with `df-bit` and increasing sizes finds the real limit.

## Notes

- **Route leaking with `global`.** `ip route vrf FINANCE 10.12.222.0 255.255.255.0 209.165.200.225 global` looks up the next hop in the global table. It's useful to give a VRF access to the Internet, not to connect two sites of the same VRF: the packets would leave without encapsulation, with their private addresses in clear, towards a provider that drops them.
- **A default route in the VRF.** `ip route vrf FINANCE 0.0.0.0 0.0.0.0 Tunnel0 10.11.22.2` would make the two VLANs communicate, but it would also send any other destination of the VRF into the tunnel. With a default towards ISP instead (`... 209.165.200.225 global`), the more specific `/24` wins while the tunnel is up, but when it goes down the traffic leaks towards ISP. A backup static prevents it: `ip route vrf FINANCE 10.12.222.0 255.255.255.0 Null0 250` enters the table only when the route through `Tunnel0` disappears, and drops the traffic.
- **VRF-Lite** is a VRF without MPLS or MP-BGP: every router is configured by hand, and the links between routers of the same VRF must be in the VRF too, with dedicated interfaces or, as here, a tunnel. VRF-Lite on 802.1Q subinterfaces is covered in the [ENARSI VRF-Lite lab](../../enarsi/rs-lab04-vrf-lite/).
- **GRE and routing protocols.** GRE carries multicast and broadcast, so OSPF or EIGRP could replace the static routes in `FINANCE`. If the overlay were in the same table as the underlay, the public networks must never be advertised inside the tunnel, or the routing becomes recursive.
- **A multipoint version** of this tunnel, with one interface for many sites, is the base of [DMVPN](../../enarsi/rs-lab01-dmvpn/).

## Running the lab

```bash
# deploy / destroy (from the cor-lab09-gre-vrf directory)
clab deploy
clab destroy --cleanup
```

The nodes `isp`, `r11`, `r22`, `sw11` and `sw22` are reachable via containerlab console/exec or SSH on 172.20.20.10–50 (user `admin`). The management addresses are the same as the other labs, so only one of them can run at a time. `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every router at once (`open-sessions`).
