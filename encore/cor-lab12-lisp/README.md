# LISP: Map-Server, Map-Resolver and xTR Lab

## Credits

This lab is based on "LAB12 - LISP: map-server, map-resolver e xTR" from the ENCOR Hands-On v1.0 course material
by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 3 Cisco IOL routers and 2 IOL routers used as hosts. Two sites, A and B, are connected by a transport network that only knows the routers' addresses: OSPF advertises the Loopback0 interfaces and the `172.16.x.0/24` links, but not the host networks, so H1 can't reach H2. The lab turns R2 and R3 into **LISP xTRs**, which register their site's host network with a **map-server** and ask a **map-resolver** where the remote networks are, and R1 into the map-server/map-resolver. Then it follows the traffic: Map-Request and Map-Reply, the map-cache, the encapsulation, and a registration that fails because of a wrong key.

![LISP lab topology](images/lisp_lab_topology.png)

- **Transport (RLOC space)**: OSPF area 0 between R1, R2 and R3, with Loopback0 and the `172.16.12.0/24` and `172.16.13.0/24` links. The routers' Loopback0 addresses are the **RLOCs**.
- **EID space**: `10.12.1.0/24` (site A, H1) and `10.12.2.0/24` (site B, H2). They aren't in OSPF and nobody has a route to them, except the directly connected xTR.
- **R1** is map-server and map-resolver, with the sites `SITO-A` and `SITO-B` and the key `ENCOR-LISP`.
- **R2 and R3** are xTRs (ITR and ETR), each registering its own `/24` with its own Loopback0 as RLOC, priority 1, weight 100.
- **H1 and H2** are IOL routers used as hosts, with a default route to their xTR. They know nothing about LISP.

| Config file | Hostname | Role | Loopback0 | Site interface | Mgmt IP |
|---|---|---|---|---|---|
| `configs/r1.cfg` | R1 | map-server / map-resolver | 10.0.0.1/32 | — | 172.20.20.10 |
| `configs/r2.cfg` | R2 | xTR site A | 10.0.0.2/32 (RLOC) | Et0/2 10.12.1.2/24 | 172.20.20.20 |
| `configs/r3.cfg` | R3 | xTR site B | 10.0.0.3/32 (RLOC) | Et0/2 10.12.2.3/24 | 172.20.20.30 |
| `configs/h1.cfg` | H1 | host site A | — | Et0/1 10.12.1.10/24 | 172.20.20.40 |
| `configs/h2.cfg` | H2 | host site B | — | Et0/1 10.12.2.10/24 | 172.20.20.50 |

| Link | Subnet | Space | PDF subinterface |
|---|---|---|---|
| R1 Et0/1 ↔ R2 Et0/1 | 172.16.12.0/24 (.1, .2) | RLOC | `Ethernet0/0.12` |
| R1 Et0/2 ↔ R3 Et0/1 | 172.16.13.0/24 (.1, .3) | RLOC | `Ethernet0/0.13` |
| R2 Et0/2 ↔ H1 Et0/1 | 10.12.1.0/24 (.2, .10) | EID site A | `Ethernet0/0.21` |
| R3 Et0/2 ↔ H2 Et0/1 | 10.12.2.0/24 (.3, .10) | EID site B | `Ethernet0/0.31` |

In the course PDF every link is an 802.1Q subinterface of `Ethernet0/0`. Here each link is a separate physical interface, as in the table. containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. It isn't part of the exercise. The PDF's VRF `LAB` and TFTP server don't exist here: task 1 (`configure replace` of the initial configs) is replaced by the startup configs.

### Starting point

`configs/` holds the **final** state of the lab. The initial configs are kept in [`magnetico-lab-templates/cor-lab12-lisp/configs/`](../../magnetico-lab-templates/cor-lab12-lisp/configs/): addresses, OSPF and the hosts' default routes, no LISP. In that state R1's `show ip route ospf` only lists `10.0.0.2/32` and `10.0.0.3/32` (the `172.16.x.0/24` links are connected), `ping 10.12.2.10` from H1 fails, and on R2 `show ip route 10.12.2.10` answers `% Subnet not in table`: H1 sends the packet to R2 with its default route, and R2 has nowhere to send it. `ping 10.0.0.3 source Loopback0` from R2 works: the RLOCs reach each other, the EIDs don't.

## What LISP is

In classic IP routing an address carries two pieces of information at once: **who** the host is and **where** it is. If a host moves to another site it has to change address, and every network of every site has to be advertised in the transport, which keeps growing. LISP (Locator/ID Separation Protocol, RFC 9300-9301) splits the two roles into two address spaces:

- the **EID** (Endpoint Identifier) is the host's address, its identity. It doesn't change when the host moves.
- the **RLOC** (Routing Locator) is the address of the border router of the site where the host is, its location.

The transport only routes RLOCs. The binding "this EID is behind that RLOC" is kept in a **mapping system** and looked up only when needed. It's a *pull* model, like DNS: you ask when you need an answer and keep it in a cache.

LISP isn't a routing protocol in the OSPF or BGP sense. It doesn't exchange topology and doesn't compute paths. It's an **overlay** made of two parts: a mapping system in the control plane (Map-Register, Map-Request, Map-Reply), and an encapsulation in the data plane (UDP 4341). The underlay routing (OSPF here) is still needed, to reach the RLOCs. The closest thing seen in other labs is DMVPN: the NHRP registration and resolution with the hub play the same part as Map-Register and Map-Request with the map-server, the NBMA address is the RLOC, and the network behind the spoke is the EID.

The roles:

- **ETR** (Egress Tunnel Router): receives LISP traffic, decapsulates it and delivers it to the site's EIDs. It registers the site's EIDs with the map-server.
- **ITR** (Ingress Tunnel Router): receives traffic from the local hosts, looks up the mapping of the destination EID and encapsulates towards the RLOC.
- **xTR**: both roles, the normal case. R2 and R3 here.
- **Map-Server (MS)**: receives and stores the ETRs' registrations.
- **Map-Resolver (MR)**: receives the ITRs' Map-Requests and passes them on to the map-server.
- **PITR / PETR** (Proxy ITR/ETR): connect LISP sites to non-LISP networks, such as the Internet. There are none in this lab.

## Scenario 1: map-server and map-resolver on R1

Task A makes R1 accept the registrations of the two sites, authenticated with a shared key, and answer mapping requests:

```
! R1
router lisp
 site SITO-A
  authentication-key ENCOR-LISP
  eid-prefix 10.12.1.0/24
 site SITO-B
  authentication-key ENCOR-LISP
  eid-prefix 10.12.2.0/24
 ipv4 map-server
 ipv4 map-resolver
```

A `site` says which EID prefixes a site may register and with which key. The map-server refuses a registration for a prefix that isn't listed, or with the wrong key (scenario 4). Right after this config `show lisp instance-id 0 ipv4 server` lists both sites with `Up no` and `Last Register never`: the map-server is ready, but no ETR has registered yet.

## Scenario 2: the xTRs

Task B and the first part of task C configure R2 and R3 as xTRs. The PDF uses the classic IOS syntax, with `database-mapping` directly under `router lisp`. On IOS-XE 17.18 that command doesn't exist at that level (`ipv4 database-mapping ?` only offers `limit` and `proxy`): the EID mapping lives inside an **instance-id** with the "service" syntax.

```
! R2 (R3 alike, with database-mapping 10.12.2.0/24 10.0.0.3 priority 1 weight 100)
router lisp
 service ipv4
  itr map-resolver 10.0.0.1
  itr
  etr map-server 10.0.0.1 key ENCOR-LISP
  etr
  exit-service-ipv4
 instance-id 0
  service ipv4
   eid-table default
   database-mapping 10.12.1.0/24 10.0.0.2 priority 1 weight 100
   exit-service-ipv4
  exit-instance-id
```

- The global **`service ipv4`** holds what applies to every instance: the ITR and ETR roles, which map-resolver to ask (`itr map-resolver`), and which map-server to register with and with which key (`etr map-server ... key`). The key accepts `0` (clear text, the default), `6` or `7` before the value, and must match the `authentication-key` of the site on R1.
- **`instance-id 0`** is an EID space. LISP can keep several EID spaces apart, one per VRF for example, each with its own instance ID. SD-Access uses the same mechanism for segmentation. **`eid-table default`** binds the instance to the global routing table, where H1's network is. Only after that does `database-mapping` accept an EID prefix.
- **`database-mapping <EID prefix> <RLOC> priority <p> weight <w>`** is the site's mapping: the EID prefix to register and the RLOC behind which it is.

The PDF's `ipv4 itr`, `ipv4 etr`, `ipv4 itr map-resolver` and `ipv4 etr map-server` still exist at the top level of `router lisp`. IOS accepts them, and as soon as an `instance-id` exists it rewrites them into the global `service ipv4` block shown above. While R3 had no instance-id yet, its running config still showed `ipv4 itr` / `ipv4 etr`.

The RLOC is the **loopback** because the PDF writes it in the `database-mapping`: the router doesn't derive the RLOC from an interface, it advertises what's configured. A loopback is the natural choice for the same reasons as BGP sessions or router IDs: it's always up, it doesn't depend on a physical link, and the transport can reach it over any path. With `172.16.12.2` as RLOC the lab would work too, but losing that link would make the whole site A unreachable even with another uplink up. The only requirement is that the RLOC is routed in the transport, which is why OSPF advertises the Loopback0 interfaces.

![R1: show ip route ospf with only O 10.0.0.2 and 10.0.0.3; show lisp instance-id 0 ipv4 server with SITO-A yes# 10.0.0.2:19580 10.12.1.0/24 and SITO-B yes# 10.0.0.3:24688 10.12.2.0/24; show lisp session with 10.0.0.2 and 10.0.0.3 Up](images/r1_lisp_site_registrations.png)

On R1, after the two xTRs:

- **R1 still has no route to `10.12.x.x`**: only the RLOCs `10.0.0.2` and `10.0.0.3`. It never will, and it doesn't need one.
- **Both sites are registered**: `Up yes`, with the EID prefix of each site and `Who Last Registered` `10.0.0.2` and `10.0.0.3`. The `#` means the registration is **sourced by reliable transport**: on IOS-XE the xTRs register over a **TCP** session to port 4342 (`show lisp session` lists the two sessions), not with periodic UDP Map-Register messages as in the PDF's theory. The session is opened from the xTR's local RLOC, so here the sender is the loopback as well.
- `show lisp site` from the PDF still works, but it prints a deprecation banner. Its replacement is `show lisp instance-id 0 ipv4 server`, and `show lisp instance-id 0 ipv4 server 10.12.1.0/24` (or `show lisp site detail`) gives the detail of a site.

In the detail of a site, two lines carry two different addresses. **Locator** `10.0.0.2 ... 1/100` is the content of the registration, the RLOC taken from the `database-mapping`, the one the ITRs will use as destination of the outer header. **ETR** `10.0.0.2:33273` is who sent the registration. Here they coincide because IOS uses its RLOC as source, but an ETR could register from one address and advertise others as locators, or more than one.

![R2: show lisp instance-id 0 ipv4 database with 10.12.1.0/24 locator 10.0.0.2 1/100 cfg-addr site-self, reachable; show ip interface LISP0 with Interface is unnumbered. Using address of Ethernet0/2 (10.12.1.2); ping 10.12.2.10 0 percent; ping 10.12.2.10 source Loopback0 with source 10.0.0.2 0 percent](images/r2_lisp_database_lisp0.png)

`show lisp instance-id 0 ipv4 database` on R2 (the PDF's `show ip lisp database`, also deprecated) is the ETR's own side: `10.12.1.0/24` with locator `10.0.0.2`, `1/100`, source `cfg-addr` (configured address) and state `site-self, reachable`. `show ip lisp` (or `show lisp service ipv4`) summarizes the roles: ITR and ETR `enabled`, MS and MR `disabled`, `ITR Map-Resolver(s): 10.0.0.1` and `ETR Map-Server(s): 10.0.0.1`.

### The LISP0 interface

As soon as R2 became an xTR, IOS created a virtual interface, **LISP0**. Nobody configured it: in the exported config there's only an empty `interface LISP0` line, and R1, which is only map-server/map-resolver, doesn't have it. LISP0 is the encapsulation point: the routes towards remote EIDs point to LISP0, and the packets that leave through it are encapsulated towards the RLOC, the same pattern as a GRE tunnel interface.

LISP0 has no address of its own. It's unnumbered, and here it borrows the address of **Ethernet0/2**, the interface on the EID side: `10.12.1.2` on R2 and `10.12.2.3` on R3, not the loopback (RLOC) or the transport interface. Cisco doesn't document how the borrowed interface is chosen: in a Cisco multicast-over-LISP example LISP0 borrows a Loopback0 that is neither EID nor RLOC, so "the EID-side interface" is what this lab shows, not a rule.

The address of LISP0 doesn't matter for the hosts' traffic, which keeps its EID addresses in the inner header and gets RLOCs in the outer one. It matters only for packets that the **xTR itself** originates towards a remote EID, and the last two pings of the capture show why. An ITR only encapsulates packets whose **source is a local EID**: `ping 10.12.2.10 source Loopback0` leaves with source `10.0.0.2`, which isn't an EID, so it isn't encapsulated, and R2 has no native route to `10.12.2.0/24`. The plain `ping 10.12.2.10` fails as well: the source IOS picks isn't encapsulated either. `ping 10.12.2.10 source Ethernet0/2` (next capture) works. A router that needs to talk to a remote EID uses an EID as source, as the PIM register source in multicast over LISP has to be in the EID range.

## Scenario 3: the first communication

### The map-cache and the first packet

![R2: clear lisp instance-id 0 ipv4 map-cache; map-cache with only 0.0.0.0/0 Negative cache entry, action send-map-request; ping 10.12.2.10 source Ethernet0/2 .!!!! 80 percent; map-cache with 10.12.2.0/24 expires 23:59:54 via transient-publication, locator 10.0.0.3 up 1/100](images/r2_map_cache_first_packet.png)

The map-cache is the ITR's cache of mappings (`show lisp instance-id 0 ipv4 map-cache`, the PDF's `show ip lisp map-cache`). After a `clear` it holds a single entry:

- **`0.0.0.0/0 ... via static-send-map-request`, `Negative cache entry, action: send-map-request`**: the catch-all. It has no locator, so it doesn't encapsulate towards anyone: it says "I don't know this destination yet, ask the map-resolver". IOS creates it by itself as soon as the router is an ITR, with a lifetime of about a minute, and keeps recreating it, so its uptime is always low.

The ping from an EID source triggers the resolution. The first packet falls into the `0.0.0.0/0` entry, R2 sends a Map-Request and **drops the packet** while waiting: the first `.` of `.!!!!`. After the answer the cache has the specific entry:

- **`10.12.2.0/24`**: the mapping covers the whole prefix registered by R3, not only the host that was asked.
- **`expires: 23:59:54`**: the TTL, 24 hours from the registration. When it expires the entry is removed and the next packet triggers a new Map-Request.
- **Locator `10.0.0.3`, state `up`, `1/100`**: the RLOC to encapsulate to, with the priority and weight configured in R3's `database-mapping`.
- **`via transient-publication`**: on IOS-XE 17.x the map-server also uses **publish-subscribe**. The entry's detail shows `map-source: 10.0.0.1`: the mapping was delivered by R1, not by a Map-Reply from R3. It's an addition to the pull model of the PDF, and it explains why an entry is sometimes already there before any traffic.

The same happens with `ping 10.12.2.10` from H1. With a cold cache, after the redeploy of the lab, it showed `..!!!`.

Like in a routing table, the longest match wins: a packet for `10.12.2.10` uses the `/24` and is encapsulated to `10.0.0.3`, a packet for an unknown EID falls into the `/0` and triggers a Map-Request.

### lig and the Map-Request / Map-Reply flow

![R2: lig 10.12.2.10 with Mapping information for EID 10.12.2.10 from 10.0.0.3 with RTT 1 msecs, 10.12.2.0/24 via map-reply, locator 10.0.0.3 up 1/100; show ip cef 10.12.2.10 detail with flags default route handler, check lisp eligibility, LISP remote EID fwd action encap, nexthop 10.0.0.3 LISP0](images/r2_lig_cef.png)

`lig` (LISP Internet Groper) sends a test Map-Request for an EID and shows the answer, like `nslookup` for DNS. It also installs the answer in the map-cache. `lig self` checks whether the router's own EID prefix is registered.

- **`from 10.0.0.3`**: the answer doesn't come from R1, where R2 sent the request, but **directly from R3**, the ETR that registered the EID.
- **`via map-reply`**: this time the entry came from a real Map-Reply, and the TTL restarted from 24 hours.

The full flow, which is the PDF's theory:

1. **Map-Register**: at startup every ETR registers its EID prefixes, its RLOC, priority and weight with the map-server, authenticated with the key.
2. **Map-Request**: the ITR (R2) has no mapping for the destination, so it sends a Map-Request to the map-resolver (R1).
3. The map-resolver passes the request to the map-server (an internal step here, since R1 has both roles), which forwards it to the ETR that registered that EID (R3).
4. **Map-Reply**: R3 answers **directly to R2**: "`10.12.2.0/24` is at RLOC `10.0.0.3`". R2 caches it with its TTL.
5. **Data plane**: the next packets are encapsulated by R2 in UDP port **4341** with outer header `10.0.0.2 → 10.0.0.3`, while the control messages use UDP (or TCP, for the registrations) port **4342**. The encapsulation adds **36 bytes** (outer IP 20, UDP 8, LISP header 8), to be taken into account for the MTU, as with GRE.

```
ITR (R2) --Map-Request--> MR (R1) --> MS (R1) --Map-Request--> ETR (R3)
ITR (R2) <------------------------Map-Reply--------------------- ETR (R3)
```

The map-resolver holds no mappings and never answers by itself: it's the entry point that passes requests to the map-server. The map-server knows **who** registered an EID, but by default the answer comes from the ETR, because the ETR is the **authority** for its EIDs: it knows the current state of its RLOCs and their priorities, while the map-server only has the last registration. It's the same idea as DNS, where the resolver asks the authoritative server. There are two exceptions:

- **proxy-reply**: an ETR can ask the map-server to answer on its behalf, with `etr map-server 10.0.0.1 key ... proxy-reply`. It saves a step and some load on the ETRs, and it's needed when the ETR can't receive Map-Requests directly (behind NAT, for example). In this lab it's off: the site's detail on R1 shows `no proxy-reply`. In SD-Access the control plane node answers directly.
- **EID not registered**: the map-resolver/map-server answers with a **negative Map-Reply** (scenario 4).

The ITR doesn't ask every time: only when the map-cache has no entry for the destination, the first time or after the TTL expired.

### What triggers LISP on the ITR

`show ip cef 10.12.2.10 detail` shows how R2 hooks LISP into forwarding:

1. R2 has **no native route** to `10.12.2.10` (`show ip route 10.12.2.10` → `% Subnet not in table`). With a native route the packet would be routed normally and LISP wouldn't be involved.
2. Without a route, LISP has installed a handler in CEF: flags `default route handler, check lisp eligibility`. The packet is eligible if its **source is a local EID**, inside R2's `database-mapping`.
3. The lookup in the map-cache finds `10.12.2.0/24`: `LISP remote EID ... fwd action encap`, `nexthop 10.0.0.3 LISP0`. The packet leaves through LISP0, encapsulated towards `10.0.0.3`, and the outer packet follows the OSPF route to R3. With no entry, it would fall into `0.0.0.0/0` and trigger a Map-Request.

R2 has no gateway of last resort, and that's part of why the mechanism triggers: a native default route (towards the Internet, for example) would also cover `10.12.2.10`. In real sites this is handled with PETRs. On the ETR side the trigger is simpler: R3 receives a UDP 4341 packet addressed to its own RLOC, decapsulates it, checks that the inner destination is one of its EIDs and delivers it to H2 with a normal lookup.

### Traceroute and why R1 doesn't need EID routes

![H1: ping 10.12.2.10 !!!!! 100 percent; traceroute 10.12.2.10 with hops 10.12.1.2, 172.16.12.1, 172.16.13.3, 10.12.2.10](images/h1_ping_traceroute.png)

The traceroute from H1 shows four hops: `10.12.1.2` (R2, on the EID side), `172.16.12.1` (**R1**), `172.16.13.3` (R3, on the transport side) and `10.12.2.10` (H2). The PDF expects R1 to be invisible, because R1 only forwards UDP packets between `10.0.0.2` and `10.0.0.3` without seeing the inner header. Its answer adds "or only the destination host, depending on how the xTR handles the TTL", and that's the point: by default IOS-XE **copies the inner TTL into the outer header**. When the traceroute sends TTL 2, R2 encapsulates with outer TTL 1, the outer packet expires on R1, R1 sends a *TTL exceeded* to `10.0.0.2`, and R2 relays it to H1. R1 answers from its interface towards R2 even though it knows nothing about EIDs. `disable-ttl-propagate` under `router lisp` changes this behaviour: the outer header gets its own TTL and the transport hops disappear from the traceroute.

**R1 has no route to `10.12.2.0/24`** (scenario 2), yet the traffic gets through: in the transport the packets are addressed from RLOC to RLOC, and the EID addresses only exist in the inner header, which only the xTRs look at. The PDF's capture on R2's link (filter `lisp` or `udp.port == 4341`) would show the outer header `10.0.0.2 → 10.0.0.3`, UDP 4341, and the inner one `10.12.1.10 → 10.12.2.10`, ICMP. It wasn't done here: containerlab has no GNS3-style link capture.

## Scenario 4: a registration that fails

Task D gives R3 the wrong key, `ENCOR` instead of `ENCOR-LISP`:

```
! R3
router lisp
 service ipv4
  no etr map-server 10.0.0.1
  etr map-server 10.0.0.1 key ENCOR
```

![R1: show lisp instance-id 0 ipv4 server with SITO-B never, no; SITO-B detail with State unknown, Authentication failures 10, No registrations; show logging with MS Site EID IPv4 [0]10.12.2.0/24 site 'SITO-B': Registration failed authentication](images/r1_wrong_key_auth_failures.png)

The PDF expects the registration to expire after about 3 minutes. On IOS-XE it disappeared **at once**: removing the `etr map-server` line closed R3's TCP session to R1, and the map-server withdrew the registration together with the session. `show lisp session` on R1 was down to one established session, R2's. From then on R3 keeps trying to register with the wrong key, and every attempt is refused: `SITO-B` is `never` / `no`, the site's detail shows `Authentication failures` increasing and `No registrations`.

The PDF's debug, `debug lisp control-plane map-server-registration`, doesn't exist on 17.18. `debug lisp control-plane map-server` shows the same thing (the capture shows the messages it left in the log buffer): R1 receives R3's Map-Register for `10.12.2.0/24` with locator `10.0.0.3 pri/wei=1/100`, then `Registration failed authentication`. Disable it with `undebug all`.

![R2: clear lisp instance-id 0 ipv4 map-cache; ping 10.12.2.10 source Ethernet0/2 0 percent; map-cache with 10.12.2.0/24 expires 00:00:47 via map-reply, forward-native, Negative cache entry, action: forward-native](images/r2_negative_map_cache.png)

With the map-cache cleared, R2 asks again for `10.12.2.10`. No ETR has registered `10.12.2.0/24`, so nobody can be asked, and the map-resolver/map-server answers with a **negative Map-Reply**. R2 caches a **negative entry**: `10.12.2.0/24 ... via map-reply, forward-native`, `Negative cache entry, action: forward-native`. The action means "this isn't a LISP destination, forward natively", and with no native route the packets are dropped. The negative entry has a short TTL, about a minute (`expires: 00:00:47` twelve seconds after it was created), so R2 asks again soon and finds the mapping as soon as the registration comes back.

With the right key restored on R3 (`no etr map-server 10.0.0.1`, then `etr map-server 10.0.0.1 key ENCOR-LISP`), `SITO-B` was registered again within seconds and the ping went back to `.!!!!`.

## Scenario 5: final challenge

The challenge wasn't done in class, and here it was only worked out on paper.

### A second RLOC for site B

The challenge adds a Loopback1 to R3, advertised in OSPF, as a second RLOC with priority 2: a second `database-mapping 10.12.2.0/24 <Lo1> priority 2 weight 100`. R3's Map-Register would carry **two locators** for the same EID, R1 would show two locator lines under `SITO-B`, and R2's map-cache would show both. The rules:

- **The lowest priority wins**, as with administrative distance or OSPF cost. R2 would use `10.0.0.3` (priority 1), and Loopback1 (priority 2) would be a **backup**, used only if the preferred locator went down.
- **With equal priorities**, the traffic is split according to the **weight**, per flow, so that the packets of a connection don't arrive out of order. With weights 70 and 30 the split is 70%/30%.
- **Priority 255** means the locator must never be used for unicast traffic.

During the lab, setting priority 0 and weight 0 on the only locator made the ping from H1 to H2 fail. Priority 0 is valid (the most preferred), so the weight is the likely cause: a locator with weight 0 gets 0% of the traffic, so the mapping exists, but no locator is usable for forwarding. It wasn't isolated further (priority 0 with weight 100, priority 1 with weight 0).

### H2 moves to site A

If H2 moved from site B to site A keeping `10.12.2.10`:

1. **R2 has to detect it.** H2's address isn't in site A's network. With LISP mobility (`dynamic-eid` under the instance), R2 is told that hosts of `10.12.2.0/24` may appear on Et0/2, and it detects H2 from its traffic or ARP.
2. **R2 registers only the host, `10.12.2.10/32` → `10.0.0.2`**, not the `/24`: the rest of site B is still behind R3. The map-server has to accept a more specific prefix of another site's range (`accept-more-specifics`), while with the current `eid-prefix 10.12.1.0/24` for `SITO-A` it would refuse it.
3. **The map-server notifies R3** with a Map-Notify, and R3 records the host in its *away table* (`clear lisp ... away` exists for it).
4. **Stale caches**: an ITR that still has `10.12.2.0/24` → `10.0.0.3` keeps sending H2's traffic to R3. R3 knows the host is away and answers with an **SMR** (Solicit-Map-Request, the `solicit-map-request` command): "your mapping is old, ask again". The ITR gets `10.12.2.10/32` → `10.0.0.2`.
5. **Longest match**: the ITR now has the `/24` towards R3 and the `/32` towards R2. H2's traffic follows the `/32`, the rest of site B the `/24`. OSPF doesn't change at all.

One more problem: H2's default gateway is `10.12.2.3`, R3's address. At site A R2 has to answer ARP for that gateway. SD-Access solves it with the **anycast gateway**: every edge node has the same gateway IP and MAC for each subnet, so a host can move without noticing.

### LISP in SD-Access

LISP is the **control plane of SD-Access**, part of the ENCOR blueprint at the "explain" level:

| This lab | LISP role | SD-Access |
|---|---|---|
| R1 | Map-Server / Map-Resolver | **Control plane node** |
| R2, R3 | xTR (ITR + ETR) | **Fabric edge node** |
| — | PITR / PETR | **Border node** |
| OSPF between R1, R2, R3 | routing of the RLOCs | **Underlay** (usually IS-IS) |
| H1, H2 | EID | endpoints |

- The **control plane node** is the "who is where" database of the fabric, and it usually answers directly (the proxy-reply behaviour).
- The **fabric edge** is the access switch where hosts connect. It detects them, registers each one as a **`/32`** (plus its MAC), and encapsulates and decapsulates. It's the mobility of the previous section, made automatic, with the anycast gateway on every edge.
- The **border node** connects the fabric to external networks (data center, Internet, WAN): it's the PITR/PETR, absent here because the two sites only talk to each other.
- The **data plane is VXLAN** (VXLAN-GPO), not LISP encapsulation: the VXLAN header also carries the **VNI** (the virtual network) and the **SGT** (the security group used by the policies). The instance ID of LISP corresponds to a virtual network (VN/VRF).
- The publish-subscribe seen in the map-cache (`via transient-publication`) is how recent SD-Access releases push mappings to edges and borders.
- Nobody writes `router lisp` by hand in SD-Access: Catalyst Center (formerly DNA Center) generates the configuration, and ISE handles identities and policies.

## Notes

- **Command names on IOS-XE 17.18.** Many of the PDF's `show ip lisp ...` commands still work but print a deprecation banner: `show lisp site` → `show lisp instance-id 0 ipv4 server`, `show ip lisp database` → `show lisp instance-id 0 ipv4 database`, `show ip lisp map-cache` → `show lisp instance-id 0 ipv4 map-cache`, `show ip lisp` → `show lisp service ipv4`. `clear ip lisp map-cache` and `clear lisp instance-id 0 ipv4 map-cache` both exist.
- **How the map-cache gets populated.** By traffic from a local EID towards an unknown EID (Map-Request, first packet dropped), by `lig`, and on IOS-XE 17.x by publication from the map-server. Entries go away when the TTL expires, with a `clear`, or when an update (SMR, Map-Notify) replaces them.

## Running the lab

```bash
# deploy / destroy (from the cor-lab12-lisp directory)
clab deploy
clab destroy --cleanup
```

The nodes `r1`–`r3`, `h1` and `h2` are reachable via containerlab console/exec or SSH on 172.20.20.10–50 (user `admin`). The management addresses are the same as the other labs, so only one of them can run at a time. `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every router at once (`open-sessions`).
