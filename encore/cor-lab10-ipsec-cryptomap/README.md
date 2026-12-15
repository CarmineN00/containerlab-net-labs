# Site-to-site IPsec Lab: crypto map, IKEv2 and GRE over IPsec

## Credits

This lab is based on "LAB10 - IPsec site-to-site con crypto map (IKEv1 e IKEv2)" from the ENCOR Hands-On v1.0 course material
by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 3 Cisco IOL routers. A headquarters (R1) and a branch (R2) are connected to the Internet through ISP, which only knows the public networks. Their LANs, simulated by `Loopback1`, must communicate encrypted. The lab starts from the classic crypto map with IKEv1 and changes one piece at a time, up to a GRE tunnel protected by an IPsec profile with IKEv2.

![IPsec lab topology](images/ipsec-cryptomap_lab_topology.png)

- **Underlay**: the links to ISP, with a static default route on R1 and R2.
- **Overlay**: `Tunnel0` (GRE, `10.0.12.0/30`), with OSPF area 0 on the tunnel and on the LANs.
- **Internet access**: NAT overload on R1 and R2, for the LAN traffic that isn't for the other site.

| Config file | Hostname | Role | Addresses | Mgmt IP |
|---|---|---|---|---|
| `configs/isp.cfg` | ISP | provider, public networks only | Lo0 8.8.8.8/32 | 172.20.20.10 |
| `configs/r1.cfg` | R1 | headquarters | Lo0 10.0.0.1/32, Lo1 10.10.1.1/24, Tu0 10.0.12.1/30 | 172.20.20.20 |
| `configs/r2.cfg` | R2 | branch | Lo0 10.0.0.2/32, Lo1 10.10.2.1/24, Tu0 10.0.12.2/30 | 172.20.20.30 |

| Link | Subnet | PDF subinterface |
|---|---|---|
| ISP Et0/1 (.2) ↔ R1 Et0/1 (.1) | 198.51.100.0/30 | `Ethernet0/0.13` |
| ISP Et0/2 (.6) ↔ R2 Et0/1 (.5) | 198.51.100.4/30 | `Ethernet0/0.23` |

In the course PDF every link is an 802.1Q subinterface of `Ethernet0/0`. Here each link is a separate physical interface. containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. It isn't part of the exercise.

### What was done

`configs/` holds the **final** state. The initial configs, with R2 already configured for IKEv1 and R1 without IPsec, are in [`magnetico-lab-templates/cor-lab10-ipsec-cryptomap/configs/`](../../magnetico-lab-templates/cor-lab10-ipsec-cryptomap/configs/).

| Step | In the PDF | Status |
|---|---|---|
| [1. Crypto map with IKEv1](#scenario-1-crypto-map-with-ikev1) | task A | done, then replaced |
| [2. NAT without breaking the VPN](#scenario-2-nat-without-breaking-the-vpn) | no | in the final config |
| [3. GRE over IPsec with OSPF](#scenario-3-gre-over-ipsec-with-ospf) | no | in the final config |
| [4. Migration to IKEv2](#scenario-4-migration-to-ikev2) | task C | in the final config |
| [5. Tunnel protection](#scenario-5-from-the-crypto-map-to-tunnel-protection) | no (it's in LAB11) | in the final config |

Task B (wrong pre-shared key) and the final challenge were not done. The old crypto map `CMAP`, its ACL `VPN-TRAFFIC` and the `crypto isakmp` commands are still in the configs as a reference, but nothing uses them: `CMAP` isn't applied to any interface. The outputs of the intermediate steps are quoted as text, and the screenshots show the final state.

## IPsec in short

Without a VPN, a ping from `10.10.1.1` to `10.10.2.1` leaves R1 through the default route and is dropped by **ISP**, which has no route to the private networks. IPsec solves the problem by encrypting the packet and putting it behind a header with public addresses. It works in two phases:

| | Phase 1 (IKE SA) | Phase 2 (IPsec SA) |
|---|---|---|
| Purpose | authenticate the peers and protect the negotiation | encrypt the data |
| Protocol | IKE, UDP 500 (4500 with NAT traversal) | ESP, IP protocol 50 |
| Parameters | encryption, hash, authentication, DH group | transform set, networks to protect |
| SAs | one, bidirectional | **two, one for each direction**, each with its own SPI |
| Check | `show crypto isakmp sa` (IKEv1), `show crypto ikev2 sa` (IKEv2) | `show crypto ipsec sa` |

Phase 2 is negotiated inside the channel of phase 1, so it can't come up first. It can however outlive it: if the phase 1 SA expires, the IPsec SAs keep working until their own lifetime ends.

In Cisco IOS the `crypto isakmp` commands are IKEv1. ISAKMP is the framework (RFC 2408), and IKEv1 is the protocol that uses it (RFC 2409).

## Scenario 1: crypto map with IKEv1

Task A: encrypt the traffic between `10.10.1.0/24` and `10.10.2.0/24`, and leave the Internet traffic in clear. R2 was already configured, and R1 has to mirror it.

```
! R1 (as configured in this step)
crypto isakmp policy 10                                  ! phase 1: how to protect the negotiation
 encryption aes 256
 hash sha256
 authentication pre-share
 group 14
 lifetime 3600
crypto isakmp key ENCOR-2026 address 198.51.100.5        ! phase 1: authenticate the peer
!
ip access-list extended VPN-TRAFFIC                      ! phase 2: what to encrypt
 permit ip 10.10.1.0 0.0.0.255 10.10.2.0 0.0.0.255
crypto ipsec transform-set TS-AES256 esp-aes 256 esp-sha256-hmac   ! phase 2: how
 mode tunnel
!
crypto map CMAP 10 ipsec-isakmp                          ! puts the pieces together
 set peer 198.51.100.5
 set transform-set TS-AES256
 match address VPN-TRAFFIC
!
interface Ethernet0/1
 crypto map CMAP                                         ! activates it
```

| Piece | Compared with the peer |
|---|---|
| ISAKMP policy | same encryption, hash, authentication and DH group. The priority number is local, and the lifetime can differ |
| Key | same value, address of the other router |
| ACL | **mirrored**: source and destination swapped |
| Transform set | same algorithms and mode |

The ACL doesn't filter anything. `permit` means "encrypt", and whatever doesn't match leaves in clear. It's also the list of networks (proxy IDs) proposed in phase 2, which is why the two ACLs have to mirror each other. The crypto map looks at packets **leaving** Et0/1, so the remote LAN must be routed there. The default route is enough.

### Reading the state

The VPN comes up on demand, when a packet matches the ACL. Right after applying the map, `show crypto ipsec sa` already listed the two networks, but with every counter at 0 and `current outbound spi: 0x0(0)`. That's only the **rule**: there's an SA only when an SPI appears under both `inbound esp sas` and `outbound esp sas`.

After `ping 10.10.2.1 source Loopback1 repeat 10` phase 1 was `QM_IDLE` and the SPIs of the two routers were crossed, the outbound one of R1 being the inbound one of R2:

```
R1  198.51.100.5  198.51.100.1  QM_IDLE  1001 ACTIVE
    #pkts encaps: 19    #pkts decaps: 19
    inbound spi: 0x5CDF8451    outbound spi: 0x5423FB0E
R2  inbound spi: 0x5423FB0E    outbound spi: 0x5CDF8451
```

The first packet is normally lost: it triggers the negotiation, but it isn't queued while IKE builds the SAs. `source Loopback1` is essential, because without it the ping leaves with the public address and doesn't match the ACL.

| encaps | decaps | Meaning |
|---|---|---|
| increases | increases | the VPN works |
| increases | still | packets leave encrypted but nothing comes back: check the other side, routes and filters |
| still | increases | packets arrive, but the local replies don't enter the VPN: check the local ACL and route |
| still | still | the traffic doesn't reach the crypto map, or the SAs don't come up |

### Mistakes made along the way

- **Subnet mask instead of wildcard in the ACL.** With `255.255.255.0` IOS stored `permit ip 0.0.0.0 255.255.255.0 0.0.0.0 255.255.255.0`, without any warning. In a wildcard the 1 bits are ignored, so the line matches only addresses ending in `.0`. The VPN would never have started.
- **Crypto map created but not applied.** `crypto map CMAP 10 ipsec-isakmp` in global mode creates the entry, and `crypto map CMAP` (without number) on the interface activates it. The sign was `No SAs found` in `show crypto ipsec sa`: with the map applied, the rule is listed even before any traffic.
- **Two policies on a router without any.** Before the configuration, `show crypto isakmp policy` on R1 listed priorities 65513 and 65514. They're the IOS defaults (AES 128, SHA-1), and they stop being listed as soon as a policy is configured.

## Scenario 2: NAT without breaking the VPN

R1 and R2 reach `8.8.8.8` from their public address, but their LANs don't. The ping from `10.10.1.1` gets to ISP, and it's the **reply** that is lost, because ISP has no route to `10.10.1.0/24`. NAT overload fixes it by replacing the source with the public address.

IOS applies NAT **before** the crypto map. Without an exception, the traffic for the other LAN would be translated too, it wouldn't match `VPN-TRAFFIC` anymore and it would leave in clear. The exception is a `deny` at the top of the NAT ACL:

```
! R1 (R2 has the two LANs swapped)
ip access-list extended NAT-INTERNET
 deny   ip 10.10.1.0 0.0.0.255 10.10.2.0 0.0.0.255    ! do not translate (it doesn't drop)
 permit ip 10.10.1.0 0.0.0.255 any
!
interface Loopback1
 ip nat inside
interface Ethernet0/1
 ip nat outside
!
ip nat inside source list NAT-INTERNET interface Ethernet0/1 overload
```

![R1: ping 8.8.8.8 and ping 10.10.2.1 with source Loopback1, both 5/5; traceroute to 10.10.2.1 with the single hop 10.0.12.2; show ip nat translations with only the entry 10.10.1.1 to 198.51.100.1 towards 8.8.8.8](images/r1_ping_internet_and_vpn_nat.png)

Both destinations answer, and the NAT table has only the entry for `8.8.8.8`. The capture shows the final state, where the other LAN is reached through `Tunnel0` in one hop: ISP doesn't appear. `Tunnel0` isn't an `ip nat outside` interface, so that traffic isn't translated anyway, and the `deny` matters only if the traffic goes out directly from Et0/1. With the crypto map alone it was essential: during that step the `deny` counted 5 matches for 5 pings.

### Inside, outside, and the direction of the translation

`ip nat inside` and `ip nat outside` on the interfaces say **where a network is**: the LAN is inside and the Internet is outside, whatever the type of NAT. The command with `source` says **whose address** is translated:

| Command | Address translated | Inside → outside | Outside → inside |
|---|---|---|---|
| `ip nat inside source` | an internal host | source | destination |
| `ip nat outside source` | an external host | destination | source |

So the choice depends on who owns the address, not on who starts the connection:

- **LAN towards the Internet**: `ip nat inside source list ... overload`.
- **Publishing an internal server** (destination NAT from outside): still `ip nat inside source`, but `static`, because the entry must exist before the first packet arrives. For example `ip nat inside source static tcp 10.10.1.1 22 interface Ethernet0/1 2222`.
- **Showing an external host with another address to the LAN** (destination NAT from inside): `ip nat outside source static`. It's mostly used when two networks overlap.

The ACL can also be matched through a route map (`ip nat inside source route-map RM-NAT interface Ethernet0/1 overload`). It's useful with two providers, because `match interface` allows one rule per exit.

## Scenario 3: GRE over IPsec with OSPF

A crypto map doesn't create an interface, so it can't carry a routing protocol, and every new pair of networks needs a new ACL line on both routers. A GRE tunnel solves both problems, but doesn't encrypt. The two are combined by encrypting GRE.

```
! R1 (R2 has .2 and destination 198.51.100.1)
interface Tunnel0
 ip address 10.0.12.1 255.255.255.252
 ip ospf 1 area 0
 tunnel source Ethernet0/1
 tunnel destination 198.51.100.5
!
interface Loopback1
 ip ospf 1 area 0
```

### Why the traffic was no longer encrypted

With OSPF the other LAN is reached through `Tunnel0` and not through the default route. The crypto map on Et0/1 now sees the packet **after** the GRE encapsulation:

| | Before | With GRE |
|---|---|---|
| Packet at the crypto map | 10.10.1.1 → 10.10.2.1 | 198.51.100.1 → 198.51.100.5, GRE |
| `VPN-TRAFFIC` with only the LANs | matches, encrypted | doesn't match, **leaves in clear** |

The ping would work in both cases, so only the counters reveal it. The ACL needs a line for GRE between the two public addresses:

```
! R1 (mirrored on R2)
ip access-list extended VPN-TRAFFIC
 20 permit gre host 198.51.100.1 host 198.51.100.5
```

One line now protects everything that enters the tunnel, OSPF included, and a new LAN only has to be advertised in OSPF. The first line of the ACL is used only if the tunnel goes down and the traffic falls back to the default route.

On R1 this line was first typed with `198.51.100.1` as source **and** destination. The ACLs weren't mirrored, so phase 1 was `QM_IDLE` but the SPI stayed `0x0(0)`: **phase 1 up and no IPsec SA means a phase 2 problem**, to look for in the ACLs and transform sets. The tunnel's line protocol went down only on R1, where a GRE `keepalive` was configured. R2 had none and stayed up/up with a tunnel that didn't work.

### Transport mode

```
crypto ipsec transform-set TS-AES256 esp-aes 256 esp-sha256-hmac
 mode transport
```

```
tunnel:     | public IP | ESP | public IP | GRE | LAN IP | data |
transport:  | public IP | ESP |             GRE | LAN IP | data |
```

Tunnel mode adds a new IP header, and transport mode uses the one that's already there. GRE has already added the public addresses, which are the same as the IPsec peers, so tunnel mode would only repeat them. Transport mode saves **20 bytes** per packet: `plaintext mtu` in `show crypto ipsec sa` went from 1438 to 1458. Without GRE, tunnel mode is mandatory, because the only header has private addresses.

Existing SAs keep the parameters they were negotiated with. After the change both routers still showed `in use settings ={Tunnel, }`, until `clear crypto session`.

### OSPF over the tunnel

![R1: show ip route ospf with 10.10.2.1/32 [110/1001] via 10.0.12.2, Tunnel0; show ip ospf database router 10.10.2.1 with three links: stub 10.10.2.1/32, point-to-point to 10.10.1.1, stub 10.0.12.0/30](images/r1_ospf_route_router_lsa.png)

The only OSPF route is the remote LAN, with cost 1001 (1000 for the tunnel, 1 for the loopback). R2 advertises `10.0.12.0/30` too, but R1 has it as connected, which wins with distance 0 against 110. The LAN is a `/32` because OSPF advertises loopbacks as hosts. `ip ospf network point-to-point` on `Loopback1` would advertise the real `/24`.

R2's router LSA has three links for two interfaces, because a point-to-point link with a `FULL` neighbor is described twice:

- **`another Router (point-to-point)`** says **who** is on the other side: the neighbor's router ID, and the local interface address.
- **`a Stub Network`** says **which network** is on the link. "Stub" only means a leaf of the SPF tree, and has nothing to do with stub areas.

A loopback has no neighbor, so it has only the stub entry, even with `ip ospf network point-to-point`. The database has only type 1 LSAs, one for each router. There's no type 2 because GRE tunnels are point-to-point by default and have no DR, no type 3 because there's one area and no ABR, and no type 5 because nothing is redistributed.

## Scenario 4: migration to IKEv2

Task C: replace IKEv1 with IKEv2 and keep everything else. Only phase 1 changes.

```
! R1 (R2 has 198.51.100.1)
crypto ikev2 proposal PROP-ENCOR          ! algorithms
 encryption aes-cbc-256
 integrity sha256
 group 14
crypto ikev2 policy POL-ENCOR             ! which proposal to use
 proposal PROP-ENCOR
!
crypto ikev2 profile PROF-ENCOR           ! who the peer is, how to authenticate
 match identity remote address 198.51.100.5 255.255.255.255
 authentication remote pre-share key ENCOR-2026
 authentication local pre-share key ENCOR-2026
!
crypto map CMAP 10 ipsec-isakmp
 set ikev2-profile PROF-ENCOR             ! this line switches the VPN to IKEv2
```

| IKEv1 | IKEv2 |
|---|---|
| `crypto isakmp policy` | `crypto ikev2 proposal` + `crypto ikev2 policy` |
| `crypto isakmp key` | `crypto ikev2 keyring`, or the key in the profile |
| `authentication` in the policy | `crypto ikev2 profile`, separate for `local` and `remote` |
| nothing in the crypto map | `set ikev2-profile` |

The keyword `ipsec-isakmp` in the crypto map stays with IKEv2 too. It only means that the SAs are negotiated with IKE, whatever the version.

![R1: show crypto ikev2 sa with one SA 198.51.100.1/500 to 198.51.100.5/500 READY, AES-CBC 256, SHA256, DH group 14, Auth sign PSK, Auth verify PSK; show crypto isakmp sa empty](images/r1_ikev2_sa_ready.png)

`READY` is the equivalent of `QM_IDLE`. `Auth sign` and `Auth verify` are the `local` and `remote` authentication of the profile. `show crypto isakmp sa` is empty because it lists only IKEv1.

With the profile on R1 only, the VPN went down and the SPIs returned to `0x0(0)` on both sides. The two versions aren't compatible, so the change has to be made on both routers.

**Key in the profile or in a keyring.** The PDF uses a keyring, and here the key is in the profile, which is shorter with a single peer. With many peers the keyring is better: one profile can have several `match identity remote` lines (any of them is enough), and the keyring holds a different key for each peer.

```
! alternative with a keyring (PDF version, not configured)
crypto ikev2 keyring KR-ENCOR
 peer REMOTO
  address 198.51.100.5
  pre-shared-key ENCOR-2026
crypto ikev2 profile PROF-ENCOR
 authentication remote pre-share
 authentication local pre-share
 keyring local KR-ENCOR
```

To add the key to an `authentication` line that already exists, the line has to be removed first. Otherwise IOS answers `%Error! please unconfigure & reconfig the CLI`.

## Scenario 5: from the crypto map to tunnel protection

With a GRE tunnel in place, the crypto map can be replaced by an IPsec profile applied to the tunnel itself:

```
! R1 and R2
crypto ipsec profile PROF-IPSEC
 set transform-set TS-AES256
 set ikev2-profile PROF-ENCOR
!
interface Ethernet0/1
 no crypto map CMAP
!
interface Tunnel0
 no keepalive
 tunnel protection ipsec profile PROF-IPSEC
```

The IPsec profile is a crypto map without peer and ACL, because the tunnel already provides both:

| Crypto map | Tunnel protection |
|---|---|
| `match address VPN-TRAFFIC` | not needed: everything that leaves through `Tunnel0` is encrypted |
| `set peer` | `tunnel destination` |
| `set transform-set`, `set ikev2-profile` | in the IPsec profile |
| applied to Et0/1 | applied to `Tunnel0` |

GRE keepalives were removed from R1 because they aren't supported together with tunnel protection.

![R1: show crypto ipsec sa on interface Tunnel0, local ident 198.51.100.1/47 and remote ident 198.51.100.5/47, 96 encaps and 94 decaps; ping 10.10.2.1 repeat 100 with 100/100; then 197 encaps and 195 decaps, plaintext mtu 1458, Transport](images/r1_ipsec_sa_tunnel0_counters.png)

The SAs are now on `Tunnel0`, and protocol 47 is GRE. After 100 pings both counters grew by 101: the pings and their replies, plus one more packet in each direction, consistent with an OSPF hello.

![R1: show crypto map tag Tunnel0-head-0, entry 65537, PROFILE INSTANCE, peer 198.51.100.5, IKEv2 profile PROF-ENCOR, dynamic access list permit gre host 198.51.100.1 host 198.51.100.5, Always create SAs, interface Tunnel0](images/r1_tunnel0_automatic_crypto_map.png)

Internally IOS still uses a crypto map, `Tunnel0-head-0`, but builds it by itself. The ACL is the same `permit gre` that was written by hand in scenario 3, so the typing mistake made there is no longer possible. `Always create SAs` is another difference: the VPN comes up without waiting for traffic. The map isn't in the running config.

The tunnel also knows the encryption overhead now: `show interfaces Tunnel0` reports a transport MTU of **1434** bytes (1458 minus 24 for GRE and its IP header). With the crypto map it was 1476, which counts GRE only. The problems this causes are described in [LAB09](../cor-lab09-gre-vrf/README.md#scenario-3-mtu-and-mss).

### Which one to use

The IKE version and the way IPsec is applied are independent choices. All four combinations of IKEv1/IKEv2 and crypto map/tunnel protection are valid.

| Need | Solution |
|---|---|
| two sites, IP traffic only | VTI (`tunnel mode ipsec ipv4`), without the GRE overhead |
| non-IP protocols, or GRE already in use | GRE with tunnel protection |
| a peer that supports only ACL-based VPNs | crypto map |

For new configurations, tunnel protection or a VTI is the better choice: no ACLs to keep mirrored, and no way for the tunnel's traffic to leave in clear because of a wrong one. VTIs carry OSPF and multicast too. They're the subject of [LAB11](../cor-lab11-gre-ipsec-vti/). The same IPsec profile is used on multipoint tunnels in the [DMVPN tunnel protection lab](../../enarsi/rs-lab03-dmvpn-tunnel-protection/).

## Notes

- **If the tunnel goes down.** Without the crypto map on Et0/1, the traffic for the other LAN follows the default route and leaves in clear towards ISP, which drops it. `ip route 10.10.2.0 255.255.255.0 Null0 250` on R1 would drop it locally, and it's used only when the OSPF route is missing. It isn't configured here.
- **What ISP sees.** For the traffic between the sites, only IKE and ESP packets between the two public addresses. The Internet traffic of the LANs isn't encrypted, and leaves with the public address of the site (split tunneling).
- **Wrong pre-shared key (task B, not tested).** The policies match, so the negotiation starts, but the peers can't authenticate. According to the PDF, IKEv1 stops in `MM_KEY_EXCH` and phase 2 never starts.
- **Changing a crypto ACL.** IOS accepts it with the map applied, but it's good practice to remove the map from the interface first, and to run `clear crypto session` on both routers afterwards.
- **`MM_NO_STATE ... (deleted)`** in `show crypto isakmp sa` right after a clear is the old SA being removed. It disappears by itself.
- **AH** (protocol 51) authenticates without encrypting and doesn't work through NAT, so it's rarely used. The `ah sas` sections of `show crypto ipsec sa` are empty because the transform set uses only ESP.

## Running the lab

```bash
# deploy / destroy (from the cor-lab10-ipsec-cryptomap directory)
clab deploy
clab destroy --cleanup
```

The nodes `isp`, `r1` and `r2` are reachable via containerlab console/exec or SSH on 172.20.20.10–30 (user `admin`). The management addresses are the same as the other labs, so only one of them can run at a time. `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every router at once (`open-sessions`).
