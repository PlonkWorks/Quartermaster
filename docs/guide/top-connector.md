# CardputerZero top connector

**Settings > Top connector** keeps the header USB, Scout GPIO and C5 Serial
choices together. The page remains visible when Scout is disconnected or the
host needs preparation. A saved Scout entry also links to this same page;
it does not create another copy of the device.

Installing the app preserves the existing connector selection, GPS source,
Monitor choice, adapter settings and node roles. Choosing a different connector
route does not change the Wi-Fi channel-priority or dwell policy.

<img src="../screens/top-connector.png" width="320" alt="Top connector shows requested Scout GPIO, the current session and observed USB switch status">

## Choices and status

| Choice | What it controls |
| --- | --- |
| USB board | Enables the top header's D+/D− USB route for a compatible USB expansion board. |
| GPIO accessories | Turns header USB off without selecting or connecting Scout. |
| Scout GPIO | Reserves the supported Companion connector route. Host preparation and matching Scout firmware are still required. |
| C5 Serial | Independently assigns the top UART to the supported native Stamp C5 profile. It can be used with a USB board or GPIO accessories. |

**Requested** is the saved route. **This session** is the route selected when
the app started. USB status is read from the hardware switch. **Power cycle
needed** means the requested change has not taken effect; restarting only the
app in the same boot does not apply it. Selecting C5 Serial does not prove a
node is connected: check the identified board's live status in **My nodes**.

Changes are blocked during recording, Recon, flashing, connection/recovery
work and active hub operations. Stop and save first. Selecting an option
does not flash firmware, rewrite boot configuration or reboot the device.

## Changing the hardware

1. Stop and save any recording. Finish any node or flashing operation.
2. Open **Settings > Top connector**, choose the intended route and read its
   confirmation. Configure C5 Serial as well if that is part of the new setup.
3. Quit Quartermaster and shut the Cardputer down. Switch power fully off and
   disconnect powered cables before removing, fitting or rewiring hardware.
4. For the supported USB-board or C5 Serial setup, remove Scout. For Scout
   GPIO, fit Scout with its own USB socket empty and without a header USB
   accessory using D+/D−.
5. Power on and reopen Quartermaster. Check the connector status, GPS and
   node identity before starting a recording.

The published Companion host profile requires header USB off. Earlier FLOW2
software allowed that route to remain on, but the earlier behavior alone does
not qualify a Scout-and-USB stack for sustained operation. Board revision,
contact isolation, power and USB signal integrity need their own validation.
Automatic reconnect cannot correct a conflicting electrical connection.

## C5 Serial and GPS

The supported native Stamp C5 firmware uses UART1 at **115200 baud, 8N1**, with
**G6 as RX** and **G7 as TX**. Its host connection is the CardputerZero top UART,
G14 TX and G15 RX. This is a specific firmware and wiring profile; a generic
ESP32-C5 image or a firmware intended for another Cardputer model is not
automatically interchangeable. Quartermaster checks the node protocol and
Stamp identity before admitting this serial connection.

G14/G15 are also used by Cap/Grove GPS. C5 Serial cannot share that pair with
another transmitter. An explicit UART GPS selection blocks C5 Serial rather
than silently replacing the saved GPS preference. A USB GPS remains separate.
Header USB uses different contacts, so C5 Serial does not inherently require
turning a correctly wired header USB board off.

Use a verified four-wire adapter or a separately qualified board-specific
connection. The Stamp's pin pitch alone does not establish compatibility.
A modified direct-fit arrangement needs the exact populated contacts,
orientation, power routing and matching firmware checked; Zero and ADV have
different host mappings. This update does not qualify an arbitrary direct
insertion or distribute a new direct-fit firmware profile.

After the Stamp is detected, add it under **Node > My nodes**. Choose:

- **Scanner** for its supported 2.4/5 GHz Wi-Fi scanning and available Bluetooth
  controls. An ESP32-C5 cannot scan 6 GHz.
- **Hub** to bridge compatible ESP-NOW nodes. A hub does not simultaneously
  receive its own local Wi-Fi scan assignment.

Firmware updates still use the board's detached USB connection. The UART is
slower than native USB, and sustained traffic can exceed its finite buffers.
The [node guide](nodes.md#wireless-nodes) covers pairing and channel sharing.

Manufacturer references: [CardputerZero](https://docs.m5stack.com/en/CardputerZero)
and [Stamp-C5](https://docs.m5stack.com/en/core/Stamp-C5).

## Validation limits

Automated ownership, reconnect and allocation tests do not prove physical
wiring, RF coverage or long-drive stability. Test a new hardware combination
with the intended GPS and radios, including a complete saved recording and
reconnect checks. Keep a working image available while evaluating a candidate.
