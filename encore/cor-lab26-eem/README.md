# EEM Lab: applets triggered by CLI, syslog, timer, track and by hand

## Credits

This lab is based on "LAB26 - Embedded Event Manager: applet, eventi e azioni" from the ENCOR Hands-On v1.0 course material by [Magnetico Associazione Culturale](https://www.magnetico.cloud/).

## Topology

A [containerlab](https://containerlab.dev/) topology with 2 Cisco IOL nodes. The network is minimal on purpose: the subject is what R1 can do by itself. Five Embedded Event Manager (EEM) applets automate small operational jobs on R1, and each one uses a different kind of event. R2 is the remote site that R1 keeps under control.

![EEM lab topology](images/eem_lab_topology.png)

| Config file | Hostname | Role | Addresses | Mgmt IP |
|---|---|---|---|---|
| `configs/r1.cfg` | R1 | automated router, runs all the applets | Lo0 10.0.0.1/32, Lo1 10.26.1.1/24, Et0/1 10.26.12.1/24 | 172.20.20.10 |
| `configs/r2.cfg` | R2 | remote router | Lo0 10.0.0.2/32, Et0/1 10.26.12.2/24 | 172.20.20.20 |

In the course PDF the link is the 802.1Q subinterface `Ethernet0/0.12`. Here it's the physical interface `Ethernet0/1`. containerlab's `ethN` maps to IOL's `Ethernet0/N`, and `Ethernet0/0` is always the management interface, in the `clab-mgmt` VRF. It isn't part of the exercise.

### What was done

Tasks A to E of the PDF. The final challenge was not configured, and is only mentioned in the [Notes](#notes). Some names, messages and severities are different from the PDF, because they were chosen while writing the applets.

## EEM in short

EEM is an automation engine inside IOS. It has three parts:

- **Event detectors** are the sensors. Each one watches a single thing: the typed commands (`cli`), the log messages (`syslog`), the time (`timer`), the tracked objects (`track`), and so on.
- The **EEM server** receives the event from a detector and starts the policy registered for it.
- A **policy** contains the reaction. It can be an **applet**, written directly in the configuration, or a **Tcl script** loaded from a file. This lab only uses applets.

An applet has an event and a list of actions:

```
event manager applet <name>
 event <detector> <parameters>
 action 1.0 <action>
 action 2.0 <action>
```

The actions run in the **alphanumeric** order of their labels, so `10.0` comes before `2.0`. Writing an action again with the same label replaces it. The applet is registered when you leave its configuration, and no other command is needed.

Two commands answer two different questions:

- `show event manager detector all`: which events **could** be used on this router? On this IOL image there are 24 detectors, and the list is there even with no applet configured. With `detector cli detailed` you also see the parameters and the variables of a single detector.
- `show event manager policy registered`: which applets are listening **now**?

### The CLI session of an applet

`action ... cli command` runs a command in a virtual terminal session, which always starts in user EXEC. That's why every applet here begins with `enable`. The output isn't shown on the screen: it goes into the variable `$_cli_result`, which the next actions can read. Every new `cli command` overwrites it.

By default an applet can run for 20 seconds (`maxrun 20.000` in the registered policy), then EEM stops it.

## Task A: copy the configuration at every save

When somebody saves the configuration, R1 also copies the running-config to a local file, and logs a critical message.

```
! R1
file prompt quiet
!
event manager applet BACKUP-CONF
 event cli pattern "^write *$|^write mem" sync no skip no
 action 1.0 cli command "enable"
 action 2.0 cli command "copy running-config unix:backup-config"
 action 3.0 syslog priority critical msg "running copiata in unix:backup-config"
```

![wr on R1, followed by the EEM critical message, the backup file in unix: and its content](images/r1_backup_conf_wr.png)

After `wr`, the applet logs `%HA_EM-2-LOG`. `HA_EM` is the facility of EEM, `2` is the severity (critical), and `LOG` is the mnemonic used for the messages of the `syslog` action. The message alone isn't proof: it's a separate action, and it would come out even if the copy had failed. The proof is the file, with the same timestamp and the real configuration inside.

### `sync` and `skip`

- **`sync no`**: the command and the applet run in parallel. With `sync yes` the command waits for the end of the applet, and the applet decides if it runs, through `_exit_status` (1 runs it, 0 doesn't).
- **`skip no`**: the typed command is executed. With `skip yes` the applet would still make its copy, but `write memory` would be skipped and the startup-config would not be updated. You would think you had saved, and you hadn't.

### The pattern: what EEM really sees

The pattern of the PDF is `^write mem`. It works with `write memory`, but not with `wr`. EEM doesn't compare the pattern with the typed text, but with the command **after the parser has expanded it**. This is what `debug event manager detector cli` shows after typing `wr`:

```
fh_fd_cli_event_match: ... str_sk=write 
check_eem_cli_policy_handler: command_string=write
check_eem_cli_policy_handler: num_matches = 1, response_code = 2
```

`wr` becomes `write`, without `memory`, so `^write mem` can't match. The first attempt to accept both was `^write( mem|$)`, and it still didn't work with `wr`. In the debug there is a **space after the command** (`str_sk=write␠`, and `str_sk=write memory␠` for the long form), so `$` right after `write` never finds the end of the line.

The final pattern is `^write *$|^write mem`:

| Piece | Meaning |
|---|---|
| `^` | the beginning of the line. Without it, any command that contains `write mem` would match |
| ` *` | zero or more spaces: `*` applies to the character before it |
| `$` | the end of the line |
| `\|` | or |

It matches `wr` and `write memory`, but not `write terminal`, which only prints the running-config. A simple `^wr` would also match `write terminal` and `write erase`.

### `file prompt quiet`

`copy` normally asks to confirm the destination file name. Nobody answers inside an applet, so it would wait until the timeout. `file prompt quiet` removes the questions, with two limits:

- it applies to the whole router, so the manual `copy` commands don't ask anything either, not even before overwriting a file. The default is `file prompt alert`, which asks only for destructive operations, while `noisy` asks for everything;
- it only covers the **file** commands. Other questions, like the one of `reload`, need the `pattern` option of `action cli command`, which waits for a text and then sends the answer.

## Task B: bring an interface back up

If somebody shuts down Loopback1, R1 enables it again and reports it.

```
! R1
event manager applet LB-RECOVERY
 event syslog pattern "Interface Loopback1, changed state to administratively down"
 action 1.0 cli command "enable"
 action 2.0 cli command "configure terminal"
 action 3.0 cli command "interface loopback 1"
 action 4.0 cli command "no shut"
 action 5.0 syslog priority notifications msg "Interface Loopback1, auto changed state to up by EEM"
```

![Log of R1: Loopback1 goes administratively down, the applet logs its message and the interface comes back up](images/r1_lb_recovery_log.png)

At 13:27:23.372 the interface goes down. The applet reacts at 13:27:23.916, about half a second later, and at 13:27:25.829 Loopback1 is up again. The message of the applet arrives **before** the ones about the interface going up, because the action runs right after `no shut`, while IOS takes a moment to report the new state. R2 learned `10.26.1.0/24` again through OSPF: the age of the route in `show ip route 10.26.1.0` goes back to this moment.

### Choosing the message

A manual shutdown and a manual `no shutdown` produce different messages:

| Command | Physical state | Line protocol |
|---|---|---|
| `shutdown` | `%LINK-5-CHANGED` ... administratively down | `%LINEPROTO-5-UPDOWN` ... down |
| `no shutdown` | `%LINK-3-UPDOWN` ... up | `%LINEPROTO-5-UPDOWN` ... up |

- The `LINEPROTO` message is the same for any kind of failure. Only `administratively down` says that somebody did it on purpose. `no shutdown` would not help with a broken cable.
- `LINK-5-CHANGED` alone isn't enough, because it would match any interface. The name `Loopback1` must be in the pattern.
- There is **no `^`** here. The line of the log starts with the timestamp and the facility, not with `Interface`.
- `sync` and `skip` don't exist for this event: there is no command to wait for or to skip.

The message written by the applet must not contain the text of its own pattern. Otherwise it would trigger itself in a loop.

## Task C: periodic check with `regexp`

Every 60 seconds R1 pings the loopback of R2, and logs a message only if the ping fails. Nobody types the ping, so a `cli` event would be useless: the applet has to start by itself, and run the command.

```
! R1
event manager applet PING-LB-R2
 event timer watchdog time 60
 action 1.0 cli command "enable"
 action 2.0 cli command "ping 10.0.0.2 repeat 2 timeout 1"
 action 3.0 regexp "Success rate is 0 percent" "$_cli_result"
 action 4.0 if $_regexp_result eq "1"
 action 5.0  syslog priority warnings msg "Ping to R2 Loopback0 10.0.0.2 failed"
 action 6.0 end
```

- **`watchdog`** starts again every time it expires. The other timers are `countdown` (only once), `cron` (a schedule) and `absolute` (an exact moment).
- **`regexp`** looks for a pattern in a text, here the output of the ping. The result goes into `$_regexp_result`: 1 if it was found, 0 if not. There is no `^`, because the variable contains the whole output, which starts with `Type escape sequence`.
- The pattern is the text of the **failure**, so 1 means that the ping failed.
- The **`if`** must be closed by `action ... end`, which isn't the `end` that leaves the configuration mode. `else` and `elseif` are numbered actions too.
- With `repeat 2 timeout 1` a failed ping lasts about 2 seconds instead of 10, well below `maxrun`.

![Successful and failed ping on R1, and the history of the EEM events with one PING-LB-R2 run every minute](images/r1_ping_watchdog_history.png)

The two pings show the text to look for: `Success rate is 0 percent` only appears when every packet is lost. In the history, `PING-LB-R2` runs every minute, always at second 31, even when R2 answers. `success` in the `Status` column is the result of the **applet**, not of the ping.

With Loopback0 of R2 shut down, R1 logs `%HA_EM-4-LOG: PING-LB-R2: Ping to R2 Loopback0 10.0.0.2 failed` at every cycle. It's visible in the screenshot of the next task.

An applet is registered as soon as you leave the configuration, even if it's incomplete. This one was left half-written to test the two pings, and its timer was already running: the history already had several events before the applet was finished.

## Task D: react to a tracked object

When the route to `10.0.0.2/32` disappears, R1 saves the routing table to a file.

```
! R1
track 1 ip route 10.0.0.2 255.255.255.255 reachability
!
event manager applet CHECK-ROUTE-TO-LB-R2
 event track 1 state down
 action 1.0 cli command "enable"
 action 2.0 cli command "show ip route | redirect unix:rib.txt"
 action 3.0 syslog priority alerts msg "Route to R2 Loopback0 10.0.0.2/32 lost, RIB saved to unix:rib.txt"
```

A tracked object follows something and has a state, `Up` or `Down`. With `ip route ... reachability` it only checks that the route **is in the routing table**. It doesn't send any packet: for a real probe you need IP SLA, as in the [VRRP lab](../cor-lab14-vrrp/). The applet starts on the change from `Up` to `Down`, so the object must be `Up` at the beginning.

![Log of R1 with the track going down, the messages of the two applets, and the saved routing table without 10.0.0.2](images/r1_route_lost_rib_snapshot.png)

Shutting down Loopback0 of R2 at 14:04 produces three different messages on R1:

1. `%TRACK-6-STATE`, from the tracked object itself: `Up -> Down`.
2. `%HA_EM-1-LOG` from `CHECK-ROUTE-TO-LB-R2`, 0.3 seconds later. Severity 1 is `alerts`.
3. `%HA_EM-4-LOG` from `PING-LB-R2`, at its next cycle, and again a minute later. The two applets are independent and see the same fault in two ways.

The first line, at 13:49, is the test of task C, when the tracked object didn't exist yet.

The saved table has 5 subnets, and `10.0.0.2/32` isn't there, because the snapshot is taken after the loss. It's still useful, as it shows the state of the router at the moment of the fault, when nobody was looking. `| redirect` replaces the file every time, while `| append` adds the new output at the end, and keeps the history.

The reaction isn't always immediate. IOS checks the tracked routes with a timer, 15 seconds by default (`show track timers`), so the loss can be noticed up to 15 seconds later.

## Task E: an applet started by hand

This applet doesn't react to anything. It's a small script, run on request, that shows the interfaces with an IP address.

```
! R1
event manager applet R1-INTERFACES
 event none
 action 1.0 cli command "enable"
 action 2.0 cli command "show ip int brief | e unassigned"
 action 3.0 puts "R1 interfaces with an IP address:"
 action 4.0 puts "$_cli_result"
```

![event manager run R1-INTERFACES prints the title and the interfaces with an IP address](images/r1_manual_summary_puts.png)

`puts` writes on the terminal of the user, and doesn't create a log message. It works here because an applet with `event none` is synchronous with the session that runs it (`sync {yes}` in the registered policy). Each `puts` ends with a new line, and `puts nonewline` avoids it.

`debug event manager action cli` shows the hidden session of the applet, with the messages shortened here:

```
CTL : cli_open called.
OUT : R1>
IN  : R1>enable
OUT : R1#
IN  : R1#show ip int brief | e unassigned
OUT : Interface              IP-Address      OK? Method Status                Protocol
...
CTL : cli_close called.
```

The session starts at `R1>` and only `enable` takes it to `R1#`. This debug is the first thing to try when an applet runs but doesn't do what you expect, for example because of a mistake in a command.

## Notes

### File systems

The local file system is `unix:` only on IOL, where the router is a Linux process and the files are in a directory of the host. On real devices it has other names, and the path is written inside the applet, so it has to be changed.

| Name | What it is | Typical content |
|---|---|---|
| `flash:` | flash memory, on classic IOS and on Catalyst switches | IOS image, files |
| `bootflash:` | flash memory, on IOS-XE routers and on Nexus | IOS-XE image, files |
| `unix:` | directory of the host, only on IOL | files of the IOL process |
| `nvram:` | non-volatile memory, often emulated in flash | startup-config |
| `system:` | RAM | running-config |

`show file systems` lists the ones of a device. At boot the image is loaded from flash, then the startup-config is read from NVRAM and copied to RAM, where it becomes the running-config.

The copy made by task A is in the same router. It protects from a configuration mistake, but not from a hardware failure: for that, the destination should be remote (`scp:`, `tftp:`).

### Threshold of a tracked route

`track <n> ip route ... metric threshold` follows the metric instead of the presence of the route. It uses two values: the object goes `Down` when the metric rises to the `down` threshold, and returns `Up` when it falls to the `up` one. In between it keeps its state, so it doesn't flap. The metric is scaled to a range from 0 to 255, so it isn't the raw OSPF cost.

### Not configured: final challenge

The PDF also proposes a backup file with date and time in its name, an applet that blocks `reload` (`sync yes` and `_exit_status 0`), and a `cron` applet that clears the interface counters every weekday at 08:00 (`cron-entry "0 8 * * 1-5"`).

## Running the lab

```bash
# from the cor-lab26-eem directory
clab deploy
clab destroy --cleanup
```

The nodes are reachable via containerlab console/exec or SSH on 172.20.20.10 and 172.20.20.20 (user `admin`). The management addresses are the same as the other labs, so only one of them can run at a time. `scripts/lab_tools.py` can export the running configs back into `configs/` (`export-configs`) and open an SSH session to every router at once (`open-sessions`).

The lab starts in the final state, with the five applets already registered on R1. Use `terminal monitor` to see the messages in an SSH session, then trigger them:

```
! R1: task A
wr

! R1: task B
interface Loopback1
 shutdown

! R2: tasks C and D (then no shutdown)
interface Loopback0
 shutdown

! R1: task E
event manager run R1-INTERFACES
```
