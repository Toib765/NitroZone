"""On-demand Windows battery data. No Acer DLL or charging commands."""

import ctypes
from dataclasses import dataclass, replace
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET


# Keep Windows instance IDs inside PowerShell. A missing cycle provider must
# never prevent a valid capacity pair from being reported.
QUERY = r"""
$ErrorActionPreference = 'Stop'
function Get-PackRows([string]$className) {
    try {
        Get-CimInstance -Namespace 'root\wmi' -ClassName $className -OperationTimeoutSec 3 |
            Where-Object { $_.Active -ne $false -and $_.InstanceName }
    } catch { return }
}
$staticRows = @(Get-PackRows 'BatteryStaticData')
$fullRows = @(Get-PackRows 'BatteryFullChargedCapacity')
$cycleRows = @(Get-PackRows 'BatteryCycleCount')
$values = @{cycles = $null; design = $null; full = $null; relative = $null}
if ($staticRows.Count -gt 1 -or $fullRows.Count -gt 1 -or $cycleRows.Count -gt 1) {
    $values.multiple = $true
} else {
    if ($staticRows.Count -eq 1 -and $fullRows.Count -eq 1 -and
        $staticRows[0].InstanceName -eq $fullRows[0].InstanceName) {
        $values.design = $staticRows[0].DesignedCapacity
        $values.full = $fullRows[0].FullChargedCapacity
        if ($null -ne $staticRows[0].Capabilities) {
            $values.relative = [int](($staticRows[0].Capabilities -band 1073741824) -ne 0)
        }
    }
    if ($cycleRows.Count -eq 1 -and
        (!$staticRows.Count -or $staticRows[0].InstanceName -eq $cycleRows[0].InstanceName) -and
        (!$fullRows.Count -or $fullRows[0].InstanceName -eq $cycleRows[0].InstanceName)) {
        $values.cycles = $cycleRows[0].CycleCount
    }
}
ConvertTo-Json -InputObject $values -Compress
"""


@dataclass(frozen=True)
class BatteryReport:
    source: str
    cycles: int | None = None
    full: int | None = None
    design: int | None = None
    mwh: bool = False
    issue: str = ""

    @property
    def health(self):
        return round(100 * self.full / self.design, 1) if self.full and self.design else None

    @property
    def capacity_text(self):
        if self.health is None:
            return "Unavailable"
        if self.mwh:
            return f"{self.full / 1000:.2f} / {self.design / 1000:.2f} Wh"
        return f"{self.full:,} / {self.design:,} (units unspecified)"

    @property
    def description(self):
        sources = {"powercfg": "Windows battery report (powercfg)", "WMI": "Windows battery data (WMI)"}
        parts = [sources.get(self.source, self.source) + "."]
        if self.issue:
            parts.append(self.issue)
        if self.health is None:
            parts.append("Windows did not return both capacities.")
        if self.cycles is None:
            parts.append("Windows did not provide a usable cycle count.")
        return " ".join(parts)


def _positive(n):
    if isinstance(n, str) and n.isascii() and n.isdigit() and len(n) <= 10:
        n = int(n)
    return n if type(n) is int and 0 < n < 0xFFFFFFFF else None


def _report(source, cycles, full, design, relative):
    return BatteryReport(
        source, _positive(cycles), _positive(full), _positive(design), relative in (0, "0", "false")
    )


def _from_wmi(payload):
    try:
        row = json.loads(payload)
    except (TypeError, ValueError, RecursionError):
        row = None
    if not isinstance(row, dict):
        return BatteryReport("WMI", issue="Invalid WMI reply.")
    if row.get("multiple"):
        return BatteryReport("WMI", issue="Multiple battery records.")
    return _report("WMI", row.get("cycles"), row.get("full"), row.get("design"), row.get("relative"))


def parse_report(payload):
    """Preserve the original WMI parser interface."""
    report = _from_wmi(payload)
    return report.cycles, report.health


def parse_powercfg(path):
    """Use only the installed battery. Never use historical samples or remaining charge."""
    try:
        # Accept both a default namespace and a report without one.
        with Path(path).open("rb") as stream:
            root = ET.parse(stream).getroot()
        if root.tag.split("}")[-1] != "BatteryReport":
            raise ValueError
        packs = root.findall("./{*}Batteries/{*}Battery")
        if len(packs) != 1:
            issue = "Multiple battery records." if packs else "No installed battery in the report."
            return BatteryReport("powercfg", issue=issue)

        def field(name):
            nodes = packs[0].findall("{*}" + name)
            return (nodes[0].text or "").strip().lower() if len(nodes) == 1 else ""

        return _report(
            "powercfg",
            field("CycleCount"),
            field("FullChargeCapacity"),
            field("DesignCapacity"),
            field("RelativeCapacity"),
        )
    except (ET.ParseError, ValueError, LookupError, OSError):
        return BatteryReport("powercfg", issue="Windows produced no readable XML report.")


def _system_dir():
    directory = ctypes.create_unicode_buffer(32768)
    size = ctypes.WinDLL("kernel32.dll", winmode=0x800).GetSystemDirectoryW(directory, len(directory))
    if not 0 < size < len(directory):
        raise OSError("System directory unavailable")
    return Path(directory.value)


def _run(exe, *args):
    return subprocess.run(
        [str(exe), *args],
        cwd=str(exe.parent),
        timeout=10,
        check=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    ).stdout


def _read_wmi(base):
    try:
        exe = base / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        return _from_wmi(_run(exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", QUERY))
    except subprocess.TimeoutExpired:
        return BatteryReport("WMI", issue="WMI timed out.")
    except (OSError, subprocess.CalledProcessError):
        return BatteryReport("WMI", issue="WMI query failed.")


def _read_powercfg(base):
    try:
        # The complete report may contain identifiers and usage history.
        # Parse only the numeric fields above, then remove this private folder.
        with TemporaryDirectory(prefix="nitrozone-battery-") as folder:
            path = Path(folder) / "battery.xml"
            _run(base / "powercfg.exe", "/batteryreport", "/output", str(path), "/xml")
            return parse_powercfg(path)
    except subprocess.TimeoutExpired:
        return BatteryReport("powercfg", issue="Battery report timed out.")
    except subprocess.CalledProcessError as exc:
        return BatteryReport("powercfg", issue=f"Battery report failed (exit {exc.returncode}).")
    except OSError:
        return BatteryReport("powercfg", issue="Could not run or clean up the battery report.")


def read_battery():
    """Call outside the Qt thread. Keep the two capacity measurements together."""
    try:
        base = _system_dir()
    except (OSError, AttributeError):
        return BatteryReport("Windows", issue="Windows system directory unavailable.")
    first = _read_wmi(base)
    if first.health is not None:
        return first
    second = _read_powercfg(base)
    if second.health is None:
        return BatteryReport(
            "WMI and powercfg",
            cycles=first.cycles or second.cycles,
            issue=" ".join(filter(None, (first.issue, second.issue))),
        )
    if second.cycles is None and first.cycles is not None:
        return replace(second, cycles=first.cycles, source="Capacity from powercfg, cycles from WMI")
    return second
