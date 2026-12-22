# containerlab-net-labs

A collection of [containerlab](https://containerlab.dev/) network labs used to explore containerlab itself and to practice networking concepts as CCNP preparation. Containerlab makes it possible to spin up realistic, container-based network topologies (Cisco IOL, Nokia SR Linux, etc.) with a very light footprint compared to traditional VM-based labs (GNS3, EVE-NG), which makes it a convenient tool for quick, repeatable, hands-on practice.

## Lab status

Labs from the ENARSI and ENCOR Hands-On v1.0 courses by [Magnetico Associazione Culturale](https://www.magnetico.cloud/). ENARSI labs live in `enarsi/rs-labnn-<title>/` directories, ENCOR labs in `encore/cor-labnn-<title>/`.

✅ done (configured and documented) · 🧩 template ready (initial configs in place, exercise not done yet) · ⬜ to do (not in the repo yet)

### ENARSI (routing and switching)

| # | Lab | Directory | Status |
|---|---|---|---|
| LAB01 | DMVPN | [`rs-lab01-dmvpn`](enarsi/rs-lab01-dmvpn/) | ✅ done |
| LAB02 | DMVPN phase 2 and 3 | [`rs-lab02-dmvpn-fase-2-e-3`](enarsi/rs-lab02-dmvpn-fase-2-e-3/) | ✅ done |
| LAB03 | DMVPN tunnel protection | [`rs-lab03-dmvpn-tunnel-protection`](enarsi/rs-lab03-dmvpn-tunnel-protection/) | ✅ done |
| LAB04 | VRF-Lite | [`rs-lab04-vrf-lite`](enarsi/rs-lab04-vrf-lite/) | ✅ done |
| LAB05 | BGP path selection | [`rs-lab05-bgp-path-selection`](enarsi/rs-lab05-bgp-path-selection/) | ✅ done |
| LAB06 | CoPP | [`rs-lab06-copp`](enarsi/rs-lab06-copp/) | ✅ done |
| LAB07 | OSPF | [`rs-lab07-ospf`](enarsi/rs-lab07-ospf/) | ✅ done |
| LAB08 | PBR and route redistribution | [`rs-lab08-pbr-route-redistribution`](enarsi/rs-lab08-pbr-route-redistribution/) | ✅ done |
| LAB09 | uRPF, IP SLA, NetFlow, Archive | [`rs-lab09-rpf-ip-sla-netflow-archive`](enarsi/rs-lab09-rpf-ip-sla-netflow-archive/) | ✅ done |
| LAB10 | OSPFv3 address families | [`rs-lab10-ospfv3-af`](enarsi/rs-lab10-ospfv3-af/) | ✅ done |
| LAB11 | BGP TTL control, loopback peering and IPv6 | [`rs-lab11-bgp-ttl-peering-ipv6`](enarsi/rs-lab11-bgp-ttl-peering-ipv6/) | ✅ done |
| LAB12 | MPLS LDP and L3VPN | [`rs-lab12-mpls-ldp-l3vpn`](enarsi/rs-lab12-mpls-ldp-l3vpn/) | ✅ done |

### ENCOR

| # | Lab | Directory | Status |
|---|---|---|---|
| LAB01 | EIGRP and OSPF | [`cor-lab01-eigrp-ospf`](encore/cor-lab01-eigrp-ospf/) | ✅ done |
| LAB02 | OSPF adjacencies | [`cor-lab02-ospf-adiacenze`](encore/cor-lab02-ospf-adiacenze/) | 🧩 template ready |
| LAB03 | OSPF multi-area | [`cor-lab03-ospf-multiarea`](encore/cor-lab03-ospf-multiarea/) | ✅ done |
| LAB04 | OSPFv3 | [`cor-lab04-ospfv3`](encore/cor-lab04-ospfv3/) | ✅ done |
| LAB05 | eBGP | [`cor-lab05-ebgp`](encore/cor-lab05-ebgp/) | ✅ done |
| LAB06 | BGP best path | [`cor-lab06-bgp-bestpath`](encore/cor-lab06-bgp-bestpath/) | 🧩 template ready |
| LAB07 | PBR | [`cor-lab07-pbr`](encore/cor-lab07-pbr/) | ✅ done |
| LAB08 | VRF-Lite | [`cor-lab08-vrf-lite`](encore/cor-lab08-vrf-lite/) | 🧩 template ready |
| LAB09 | GRE with VRF | [`cor-lab09-gre-vrf`](encore/cor-lab09-gre-vrf/) | ✅ done |
| LAB10 | IPsec crypto map, IKEv2 and GRE over IPsec | [`cor-lab10-ipsec-cryptomap`](encore/cor-lab10-ipsec-cryptomap/) | ✅ done |
| LAB11 | GRE over IPsec and VTI | [`cor-lab11-gre-ipsec-vti`](encore/cor-lab11-gre-ipsec-vti/) | 🧩 template ready |
| LAB12 | LISP | [`cor-lab12-lisp`](encore/cor-lab12-lisp/) | ✅ done |
| LAB13 | HSRP | [`cor-lab13-hsrp`](encore/cor-lab13-hsrp/) | ✅ done |
| LAB14 | VRRP | [`cor-lab14-vrrp`](encore/cor-lab14-vrrp/) | ✅ done |
| LAB15 | GLBP | [`cor-lab15-glbp`](encore/cor-lab15-glbp/) | ✅ done |
| LAB16 | NAT and PAT | [`cor-lab16-nat-pat`](encore/cor-lab16-nat-pat/) | 🧩 template ready |
| LAB17 | NTP | [`cor-lab17-ntp`](encore/cor-lab17-ntp/) | 🧩 template ready |
| LAB18 | Multicast PIM-SM | [`cor-lab18-multicast-pim-sm`](encore/cor-lab18-multicast-pim-sm/) | ✅ done |
| LAB19 | Multicast SSM, Bidir-PIM and MSDP | [`cor-lab19-multicast-ssm-bidir-msdp`](encore/cor-lab19-multicast-ssm-bidir-msdp/) | 🧩 template ready |
| LAB20 | Diagnostics: Syslog and SNMP | [`cor-lab20-diagnostica-syslog-snmp`](encore/cor-lab20-diagnostica-syslog-snmp/) | ✅ done |
| LAB21 | IP SLA and object tracking | [`cor-lab21-ipsla-tracking`](encore/cor-lab21-ipsla-tracking/) | 🧩 template ready |
| LAB22 | Flexible NetFlow | [`cor-lab22-flexible-netflow`](encore/cor-lab22-flexible-netflow/) | 🧩 template ready |
| LAB23 | SSH access and AAA | [`cor-lab23-accesso-ssh-aaa`](encore/cor-lab23-accesso-ssh-aaa/) | 🧩 template ready |
| LAB24 | ACL and CoPP | [`cor-lab24-acl-copp`](encore/cor-lab24-acl-copp/) | 🧩 template ready |
| LAB25 | QoS with MQC | [`cor-lab25-qos-mqc`](encore/cor-lab25-qos-mqc/) | 🧩 template ready |
| LAB26 | EEM | [`cor-lab26-eem`](encore/cor-lab26-eem/) | ✅ done |
| LAB27 | Programmability: RESTCONF and NETCONF (Cisco DevNet Sandbox, no containerlab) | [`cor-lab27-restconf-netconf`](encore/cor-lab27-restconf-netconf/) | ✅ done |

## Common containerlab commands

```bash
# Deploy a topology
containerlab deploy -t topology_name.clab.yml

# Redeploy, reapplying startup-configs
containerlab deploy -t topology_name.clab.yml --reconfigure

# List running labs
containerlab inspect

# List running labs with topology details
containerlab inspect -t topology_name.clab.yml --details

# Open a shell/console on a node
containerlab exec -t topology_name.clab.yml --label clab-node-name=node_name --cmd "bash"

# Destroy a lab (and remove its lab directory)
containerlab destroy -t topology_name.clab.yml --cleanup

# Graph the topology (generates an HTML/mermaid graph)
containerlab graph -t topology_name.clab.yml
```

## Repo layout

Each lab directory typically contains:

- `*.clab.yml` — the containerlab topology definition.
- `configs/` — per-node startup configs.
- `scripts/` — helper scripts.
- `images/` — screenshots showing the results/outcomes of what was done in the lab (e.g. `show` command output, verifying a configuration change), referenced in the lab's README.

## Lab tools
python3 lab_tools.py export-configs --topo topo_name.clab.yml

python3 lab_tools.py open-sessions --topo topo_name.clab.yml
