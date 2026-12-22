"""Task C: list the interfaces, then create, modify and delete a loopback with RESTCONF."""
import getpass

import requests
import urllib3

HOST = "devnetsandboxiosxec8k.cisco.com"
LOOPBACK = "Loopback100"
URL = f"https://{HOST}/restconf/data/ietf-interfaces:interfaces"
URL_LO = f"{URL}/interface={LOOPBACK}"
HEADERS = {
    "Accept": "application/yang-data+json",        # format of the response
    "Content-Type": "application/yang-data+json",  # format of the body, for POST and PATCH
}

# The certificate of the lab router is self-signed: don't do this in production
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def main():
    session = requests.Session()
    session.auth = (input("User: "), getpass.getpass("Password: "))  # HTTP Basic
    session.headers.update(HEADERS)
    session.verify = False

    def call(method, url, body=None):
        response = session.request(method, url, json=body, timeout=30)
        print(f"{method:6} {response.status_code} {response.reason}")
        return response

    # List the interfaces
    response = call("GET", URL)
    response.raise_for_status()
    for intf in response.json()["ietf-interfaces:interfaces"]["interface"]:
        # An interface without IPv4 gives an empty list, not an error
        ipv4 = intf.get("ietf-ip:ipv4", {}).get("address", [])
        ip = ipv4[0]["ip"] if ipv4 else "none"
        print(f"  {intf['name']:22} {str(intf['enabled']):6} {ip}")

    # Create: POST goes to the parent, because the resource doesn't exist yet
    loopback = {
        "ietf-interfaces:interface": {
            "name": LOOPBACK,
            "description": "created with RESTCONF",
            "type": "iana-if-type:softwareLoopback",
            "enabled": True,
            "ietf-ip:ipv4": {
                "address": [{"ip": "10.27.100.1", "netmask": "255.255.255.255"}]
            },
        }
    }
    response = call("POST", URL, loopback)
    if response.status_code != 201:
        # On a shared router the loopback may belong to somebody else: leave it alone
        print(f"{LOOPBACK} not created, stopping here.\n{response.text}")
        return

    # The same POST again: the resource now exists
    call("POST", URL, loopback)

    # Modify and delete: these go to the resource itself
    call("PATCH", URL_LO, {
        "ietf-interfaces:interface": {"name": LOOPBACK, "description": "modified"}
    })
    call("DELETE", URL_LO)
    call("GET", URL_LO)


if __name__ == "__main__":
    main()
