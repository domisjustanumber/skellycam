# script-purpose: local-study (the results of T-UNX-142 and T-UNX-170 on the laptop of ADR-4WZX; it opens no camera)
"""The numbers of ADR-P1J7: which USB 2 cameras ran together behind one port of the computer, and which the bus refused. It reads
the results of the hub test T-UNX-142 or of the night T-UNX-170. Python 3.13.18, standard library only.

    uv run python decisions/scripts/read_usb_reservations.py <results>.jsonl
"""
import json
import sys
from collections import Counter
from pathlib import Path


def main(results: Path) -> None:
    ports: dict[str, str] = {}
    needs: dict[str, float] = {}
    ran, refused, tries, orders = Counter(), Counter(), Counter(), Counter()
    entries = [json.loads(line) for line in results.read_text().splitlines() if line.strip()]
    for entry in entries:
        for label, camera in entry.get("cameras", {}).items() if entry["kind"] == "request" else ():
            if camera["usb_alt_mbit_s"]:
                needs[label] = camera["usb_alt_mbit_s"]
    for entry in entries:
        if entry["kind"] == "cameras":
            ports = {label: camera["port"].split(".")[0] for label, camera in entry["cameras"].items() if not camera["usb3"]}
        elif entry["kind"] == "request":
            for port in sorted(set(ports.values())):
                asked = {label: camera for label, camera in entry["cameras"].items() if ports.get(label) == port}
                running = [label for label in entry["counters_before"] if ports.get(label) == port]
                running += [label for label, camera in asked.items() if camera["usb_alt_mbit_s"]]
                lost = [label for label, camera in asked.items() if camera["code"] == "usb-bandwidth"]
                if asked and len(running) > 1:
                    ran[tuple(sorted(running))] += 1
                if lost:
                    refused[tuple(sorted(running)), tuple(lost), "all at once" if len(asked) > 1 else "one more camera"] += 1
            if entry["name"] == "join 3":
                orders[entry["part"], len(running)] += 1
        elif entry["kind"] == "close":
            tries.update(camera["tries"] for camera in entry["cameras"].values() if camera["usb_alt_before"])
    print("The reservation of each camera in Mbit/s:", dict(sorted(needs.items())))
    for labels, count in sorted(ran.items()):
        print(f"ran together, {count} requests: {labels}, {sum(needs[one] for one in labels):.1f} Mbit/s")
    for (labels, lost, how), count in sorted(refused.items()):
        print(f"refused, {count} requests ({how}): {lost} beside {labels}, {sum(needs[one] for one in labels + lost):.1f} Mbit/s")
    print("cameras that ran after the third join, for each order:", dict(orders))
    print("tries at the close of a camera that streamed: closes", dict(tries))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
