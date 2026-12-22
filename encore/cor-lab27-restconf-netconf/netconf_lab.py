"""Task D: read an interface, then create and delete a loopback with NETCONF."""
import getpass

from ncclient import manager
from ncclient.operations import RPCError

HOST = "devnetsandboxiosxec8k.cisco.com"
IF_NS = "urn:ietf:params:xml:ns:yang:ietf-interfaces"

# A tag with a value is a condition: only GigabitEthernet1
FILTER = f"""
<filter>
  <interfaces xmlns="{IF_NS}">
    <interface><name>GigabitEthernet1</name></interface>
  </interfaces>
</filter>"""

# operation="create" fails if the loopback already exists. The default is "merge",
# which would silently change an interface created by somebody else.
CREATE = f"""
<config xmlns:nc="urn:ietf:params:xml:ns:netconf:base:1.0">
  <interfaces xmlns="{IF_NS}">
    <interface nc:operation="create">
      <name>Loopback101</name>
      <description>created with NETCONF</description>
      <type xmlns:ianaift="urn:ietf:params:xml:ns:yang:iana-if-type">ianaift:softwareLoopback</type>
      <enabled>true</enabled>
    </interface>
  </interfaces>
</config>"""

DELETE = f"""
<config xmlns:nc="urn:ietf:params:xml:ns:netconf:base:1.0">
  <interfaces xmlns="{IF_NS}">
    <interface nc:operation="delete"><name>Loopback101</name></interface>
  </interfaces>
</config>"""


def main():
    with manager.connect(
        host=HOST,
        port=830,
        username=input("User: "),
        password=getpass.getpass("Password: "),
        hostkey_verify=False,  # lab only: the SSH host key isn't checked
        device_params={"name": "iosxe"},
        timeout=30,
    ) as m:
        print("Capabilities:", len(list(m.server_capabilities)))

        print("\n--- get-config: configuration only ---")
        print(m.get_config(source="running", filter=FILTER).xml)

        print("\n--- get: configuration and state (oper-status) ---")
        print(m.get(filter=FILTER).xml)

        try:
            print("\ncreate Loopback101:", m.edit_config(target="running", config=CREATE).ok)
        except RPCError as err:
            print("\nLoopback101 not created, stopping here:", err)
            return
        print("delete Loopback101:", m.edit_config(target="running", config=DELETE).ok)


if __name__ == "__main__":
    main()
