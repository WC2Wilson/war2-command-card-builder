from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import struct
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Optional
import xml.etree.ElementTree as ET
from xml.dom import minidom


APP_TITLE = "Warcraft II Remastered - Card Runtime Backend"
PROCESS_NAME = "Warcraft II.exe"

SELECTED_OBJECT_POINTER_RVA = 0x0051CC40
SELECTED_CARD_ID_OFFSET = 0x25

RECORD_SIZE = 24

FIELD_LAYOUT = (
    ("panel_slot", "Panel Slot", 0x00, "H"),
    ("icon_id", "Icon ID", 0x02, "H"),
    ("visibility_callback", "Visibility Callback", 0x04, "I"),
    ("remaster_bridge", "Remaster Bridge / Dispatch", 0x08, "I"),
    ("action_callback", "Gameplay Action Callback", 0x0C, "I"),
    ("visibility_parameter", "Visibility Parameter", 0x10, "B"),
    ("action_parameter", "Action Parameter", 0x11, "B"),
    ("tooltip_id", "Tooltip / String ID", 0x12, "H"),
    ("targeting_mask", "Targeting / Order Mask", 0x14, "H"),
    ("auxiliary", "Auxiliary", 0x16, "H"),
)

FIELD_INFO = {
    name: {
        "label": label,
        "offset": offset,
        "fmt": fmt,
        "size": struct.calcsize("<" + fmt),
    }
    for name, label, offset, fmt in FIELD_LAYOUT
}

TH32CS_SNAPPROCESS = 0x00000002
TH32CS_SNAPMODULE = 0x00000008
TH32CS_SNAPMODULE32 = 0x00000010
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

PROCESS_VM_OPERATION = 0x0008
PROCESS_VM_READ = 0x0010
PROCESS_VM_WRITE = 0x0020
PROCESS_QUERY_INFORMATION = 0x0400

PAGE_EXECUTE_READWRITE = 0x40


FRIENDLY_NAMES = {
    "sgHDwarvesCard": "Dwarven Demolition Squad",
    "sgOGoblinsCard": "Goblin Sappers",
    "sgHGruntCard": "Footman / Ballista",
    "sgOGruntCard": "Grunt / Catapult",
    "sgHBallistaCard": "Ballista / Footman",
    "sgOBallistaCard": "Catapult / Grunt",
    "sgHAtkPeonCard": "Attack-only Peasant",
    "sgOAtkPeonCard": "Attack-only Peon",
    "sgHArcherCard": "Archer / Ranger",
    "sgOArcherCard": "Axethrower / Berserker",
    "sgHPeasantCard": "Peasant",
    "sgOPeasantCard": "Peon",
    "sgHumanBldWdnCard": "Human Basic Build Menu",
    "sgOrcBldWdnCard": "Orc Basic Build Menu",
    "sgHumanBldStnCard": "Human Advanced Build Menu",
    "sgOrcBldStnCard": "Orc Advanced Build Menu",
    "sgHWizardCard": "Mage",
    "sgOWizardCard": "Death Knight",
    "sgHKnightCard": "Knight",
    "sgOKnightCard": "Ogre",
    "sgHPaladinCard": "Paladin",
    "sgOOgreMageCard": "Ogre Mage",
    "sgOChogalCard": "Cho'gall",
    "sgHTankerCard": "Human Oil Tanker",
    "sgOTankerCard": "Orc Oil Tanker",
    "sgHSubCard": "Gnomish Submarine",
    "sgOSubCard": "Giant Turtle",
    "sgHDestroyerCard": "Destroyer / Battleship",
    "sgODestroyerCard": "Troll Destroyer / Juggernaut",
    "sgHTransportCard": "Human Transport",
    "sgOTransportCard": "Orc Transport",
    "sgHFlyerCard": "Gnomish Flying Machine",
    "sgOBalloonCard": "Goblin Zeppelin",
    "sgHShipyardCard": "Human Shipyard",
    "sgOShipyardCard": "Orc Shipyard",
    "sgHFoundryCard": "Human Foundry",
    "sgOFoundryCard": "Orc Foundry",
    "sgHMillCard": "Elven Lumber Mill",
    "sgOMillCard": "Troll Lumber Mill",
    "sgHSmithCard": "Human Blacksmith",
    "sgOSmithCard": "Orc Blacksmith",
    "sgHTownHallCard": "Town Hall / Keep / Castle",
    "sgOTownHallCard": "Great Hall / Stronghold / Fortress",
    "sgHAviaryCard": "Gryphon Aviary",
    "sgOAviaryCard": "Dragon Roost",
    "sgHInventerCard": "Gnomish Inventor",
    "sgOInventerCard": "Goblin Alchemist",
    "sgHBarracksCard": "Human Barracks",
    "sgOBarracksCard": "Orc Barracks",
    "sgHTowerCard": "Human Guard / Cannon Tower",
    "sgOTowerCard": "Orc Guard / Cannon Tower",
    "sgHWTowerCard": "Mage Tower",
    "sgOWTowerCard": "Temple of the Damned",
    "sgHChurchCard": "Church",
    "sgOChurchCard": "Altar of Storms",
    "sgCancelTargetCard": "Cancel Targeting",
    "sgCancelPlaceCard": "Cancel Placement",
    "sgCancelBuildCard": "Cancel Construction / Upgrade / Training",
    "sgHGenericCard": "Human Generic Group",
    "sgOGenericCard": "Orc Generic Group",
    "paddata": "Padding / Shared Cancel Record",
}


BUILDING_TOKENS = (
    "Shipyard", "Foundry", "Mill", "Smith", "TownHall", "Aviary",
    "Inventer", "Barracks", "Tower", "Church",
)


if os.name == "nt":
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", ctypes.c_long),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    class MODULEENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("th32ModuleID", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("GlblcntUsage", wintypes.DWORD),
            ("ProccntUsage", wintypes.DWORD),
            ("modBaseAddr", ctypes.POINTER(ctypes.c_ubyte)),
            ("modBaseSize", wintypes.DWORD),
            ("hModule", wintypes.HMODULE),
            ("szModule", wintypes.WCHAR * 256),
            ("szExePath", wintypes.WCHAR * 260),
        ]

    kernel32.CreateToolhelp32Snapshot.argtypes = [
        wintypes.DWORD,
        wintypes.DWORD,
    ]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE

    kernel32.Process32FirstW.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(PROCESSENTRY32W),
    ]
    kernel32.Process32FirstW.restype = wintypes.BOOL

    kernel32.Process32NextW.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(PROCESSENTRY32W),
    ]
    kernel32.Process32NextW.restype = wintypes.BOOL

    kernel32.Module32FirstW.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(MODULEENTRY32W),
    ]
    kernel32.Module32FirstW.restype = wintypes.BOOL

    kernel32.Module32NextW.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(MODULEENTRY32W),
    ]
    kernel32.Module32NextW.restype = wintypes.BOOL

    kernel32.OpenProcess.argtypes = [
        wintypes.DWORD,
        wintypes.BOOL,
        wintypes.DWORD,
    ]
    kernel32.OpenProcess.restype = wintypes.HANDLE

    kernel32.ReadProcessMemory.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    kernel32.ReadProcessMemory.restype = wintypes.BOOL

    kernel32.WriteProcessMemory.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_size_t),
    ]
    kernel32.WriteProcessMemory.restype = wintypes.BOOL

    kernel32.VirtualProtectEx.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.c_size_t,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    kernel32.VirtualProtectEx.restype = wintypes.BOOL

    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL


def close_handle(handle) -> None:
    if handle and handle != INVALID_HANDLE_VALUE:
        kernel32.CloseHandle(handle)


def find_pid(name: str) -> int:
    snapshot = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot == INVALID_HANDLE_VALUE:
        raise RuntimeError("Could not enumerate running processes.")

    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)

        if not kernel32.Process32FirstW(snapshot, ctypes.byref(entry)):
            raise RuntimeError("Could not read the process list.")

        while True:
            if entry.szExeFile.lower() == name.lower():
                return int(entry.th32ProcessID)

            if not kernel32.Process32NextW(snapshot, ctypes.byref(entry)):
                break
    finally:
        close_handle(snapshot)

    raise RuntimeError(f"{name} is not running.")


def find_module(pid: int, name: str) -> tuple[int, int, str]:
    snapshot = kernel32.CreateToolhelp32Snapshot(
        TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32,
        pid,
    )
    if snapshot == INVALID_HANDLE_VALUE:
        raise RuntimeError("Could not enumerate process modules.")

    try:
        entry = MODULEENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)

        if not kernel32.Module32FirstW(snapshot, ctypes.byref(entry)):
            raise RuntimeError("Could not read the module list.")

        while True:
            if entry.szModule.lower() == name.lower():
                base = ctypes.cast(
                    entry.modBaseAddr,
                    ctypes.c_void_p,
                ).value or 0
                return int(base), int(entry.modBaseSize), entry.szExePath

            if not kernel32.Module32NextW(snapshot, ctypes.byref(entry)):
                break
    finally:
        close_handle(snapshot)

    raise RuntimeError(f"Module {name} was not found.")


class ProcessMemory:
    def __init__(self):
        self.handle = None
        self.pid = 0
        self.base = 0
        self.size = 0
        self.path = ""

    def attach(self) -> None:
        self.close()

        self.pid = find_pid(PROCESS_NAME)
        self.base, self.size, self.path = find_module(
            self.pid,
            PROCESS_NAME,
        )

        access = (
            PROCESS_QUERY_INFORMATION
            | PROCESS_VM_OPERATION
            | PROCESS_VM_READ
            | PROCESS_VM_WRITE
        )
        self.handle = kernel32.OpenProcess(access, False, self.pid)

        if not self.handle:
            raise RuntimeError(
                "OpenProcess failed. Run this editor as Administrator."
            )

    def close(self) -> None:
        if self.handle:
            close_handle(self.handle)
        self.handle = None

    def read(self, address: int, size: int) -> bytes:
        if not self.handle or size <= 0:
            return b""

        buffer = ctypes.create_string_buffer(size)
        got = ctypes.c_size_t()

        ok = kernel32.ReadProcessMemory(
            self.handle,
            ctypes.c_void_p(address),
            buffer,
            size,
            ctypes.byref(got),
        )
        if not ok or got.value != size:
            return b""

        return buffer.raw

    def read_u8(self, address: int) -> Optional[int]:
        raw = self.read(address, 1)
        return raw[0] if len(raw) == 1 else None

    def read_u32(self, address: int) -> Optional[int]:
        raw = self.read(address, 4)
        return struct.unpack("<I", raw)[0] if len(raw) == 4 else None

    def write_protected(self, address: int, data: bytes) -> bool:
        if not self.handle or not data:
            return False

        old = wintypes.DWORD()
        changed = kernel32.VirtualProtectEx(
            self.handle,
            ctypes.c_void_p(address),
            len(data),
            PAGE_EXECUTE_READWRITE,
            ctypes.byref(old),
        )

        buffer = ctypes.create_string_buffer(data)
        wrote = ctypes.c_size_t()

        ok = kernel32.WriteProcessMemory(
            self.handle,
            ctypes.c_void_p(address),
            buffer,
            len(data),
            ctypes.byref(wrote),
        )

        if changed:
            ignored = wintypes.DWORD()
            kernel32.VirtualProtectEx(
                self.handle,
                ctypes.c_void_p(address),
                len(data),
                old.value,
                ctypes.byref(ignored),
            )

        return bool(ok and wrote.value == len(data))


class CardDatabase:
    def __init__(self, mapping_path: Path, reference_path: Path):
        self.mapping_path = mapping_path
        self.reference_path = reference_path
        self.mapping = {}
        self.reference = {}
        self.effective: dict[str, dict[int, int]] = {}
        self.row_sources: dict[tuple[str, int], str] = {}
        self.reverse: dict[int, list[tuple[str, int]]] = {}
        self.load()

    def load(self) -> None:
        self.mapping = json.loads(
            self.mapping_path.read_text(encoding="utf-8")
        )
        self.reference = json.loads(
            self.reference_path.read_text(encoding="utf-8")
        )
        self.rebuild()

    def load_mapping(self, path: Path) -> None:
        self.mapping_path = path
        self.load()

    def is_legacy_row(self, row: list[str]) -> bool:
        text = " ".join(str(value).upper() for value in row)
        return any(
            token in text
            for token in (
                "AUTO_BUILD",
                "AUTO_UPGRADE",
                "BLDG_AUTO_BUILD",
                "BLDG_AUTO_UPGRADE",
                "CANCEL_AUTO_UPGRADE",
            )
        )

    def rebuild(self) -> None:
        self.effective = {}
        self.row_sources = {}
        self.reverse = {}

        mappings = self.mapping.get("button_mappings", {})
        bases = self.mapping.get("confirmed_card_bases", {})
        skipped = self.mapping.get("skipped_buttons", {})

        for array_name, source_rows in self.reference.get("arrays", {}).items():
            explicit = {
                int(key): int(value)
                for key, value in mappings.get(array_name, {}).items()
            }
            skipped_rows = {
                int(key)
                for key in skipped.get(array_name, {})
            }

            usable_rows = [
                index
                for index, row in enumerate(source_rows)
                if index not in skipped_rows
                and not self.is_legacy_row(row)
            ]

            rows: dict[int, int] = {}

            # Older unit mappings confirmed the array base but only stored row 0.
            # Those original unit/menu arrays remain contiguous in Remaster.
            if (
                set(explicit) == {0}
                and array_name in bases
                and len(usable_rows) > 1
            ):
                base = int(bases[array_name])
                for index in usable_rows:
                    rows[index] = base + index * RECORD_SIZE
                    self.row_sources[(array_name, index)] = "Derived from confirmed base"
            else:
                for index in usable_rows:
                    if index in explicit:
                        rows[index] = explicit[index]
                        self.row_sources[(array_name, index)] = "Explicitly confirmed"

            if rows:
                self.effective[array_name] = rows
                for row_index, rva in rows.items():
                    self.reverse.setdefault(rva, []).append(
                        (array_name, row_index)
                    )

    def source_rows(self, array_name: str) -> list[list[str]]:
        return self.reference.get("arrays", {}).get(array_name, [])

    def card_ids(self, array_name: str) -> list[int]:
        return [
            index
            for index, name in enumerate(
                self.reference.get("cards", [])
            )
            if name == array_name
        ]

    def friendly(self, array_name: str) -> str:
        return FRIENDLY_NAMES.get(array_name, array_name)

    def faction(self, array_name: str) -> str:
        if array_name.startswith(("sgH", "sgHuman")):
            return "Human"
        if array_name.startswith(("sgO", "sgOrc")):
            return "Orc"
        return "Shared"

    def category(self, array_name: str) -> str:
        if array_name.startswith("sgCancel") or array_name == "paddata":
            return "Cancel / Special"
        if "BldWdn" in array_name or "BldStn" in array_name:
            return "Build Menus"
        if any(token in array_name for token in BUILDING_TOKENS):
            return "Buildings"
        if "Generic" in array_name:
            return "Generic / Group"
        return "Units"

    def all_unique_rvas(self) -> list[int]:
        return sorted(self.reverse)

    def aliases(self, rva: int) -> list[str]:
        result = []
        for name, row_index in self.reverse.get(rva, []):
            result.append(
                f"{self.friendly(name)} B{row_index + 1}"
            )
        return result


def classify_source_action(source_row: list[str]) -> str:
    """Classify a reference button for the Builder library."""
    action = str(source_row[3]) if len(source_row) > 3 else ""
    visibility = str(source_row[2]) if len(source_row) > 2 else ""
    text = f"{action} {visibility}".lower()
    if action == "bldg_build_man":
        return "Unit Training"
    if "upgrade" in text or "research" in text:
        return "Upgrade / Research"
    if action == "status_set_card":
        return "Menu Navigation"
    if action.startswith("order_"):
        return "Orders / Spells"
    if "build" in action or "place" in action:
        return "Building / Placement"
    return "Other"
