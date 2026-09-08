from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import struct
import threading
import queue
import time
import traceback
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Any, Optional
import uuid

import war2_backend as backend


APP_TITLE = "Warcraft II Remastered - Command Card Builder v3.4"
PROCESS_NAME = "Warcraft II.exe"
RECORD_SIZE = 24
DESCRIPTOR_SIZE = 8

MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
MEM_RELEASE = 0x8000
PAGE_READWRITE = 0x04

PRODUCER_MISMATCH_BRANCH_RVA = 0x000AC873
PRODUCER_MISMATCH_ORIGINAL = b"\x75\x29"
PRODUCER_MISMATCH_PATCH = b"\x90\x90"

PROJECT_FORMAT = "War2CommandCardBuilderProject"
BUTTON_CLIPBOARD_FORMAT = "War2CommandCardButtons"
CARD_CLIPBOARD_FORMAT = "War2CommandCard"

MAX_UNDO = 80


if os.name == "nt":
    kernel32 = backend.kernel32

    kernel32.VirtualAllocEx.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.c_size_t,
        wintypes.DWORD,
        wintypes.DWORD,
    ]
    kernel32.VirtualAllocEx.restype = ctypes.c_void_p

    kernel32.VirtualFreeEx.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.c_size_t,
        wintypes.DWORD,
    ]
    kernel32.VirtualFreeEx.restype = wintypes.BOOL


def parse_int(text: str) -> int:
    value = text.strip()
    if not value:
        raise ValueError("A value is required.")
    return int(value, 0)


def set_record_field(raw: bytes, name: str, value: int) -> bytes:
    info = backend.FIELD_INFO[name]
    fmt = info["fmt"]
    maximum = {
        "B": 0xFF,
        "H": 0xFFFF,
        "I": 0xFFFFFFFF,
    }[fmt]

    if not 0 <= value <= maximum:
        raise ValueError(
            f"{info['label']} must be between 0 and 0x{maximum:X}."
        )

    result = bytearray(raw)
    struct.pack_into("<" + fmt, result, info["offset"], value)
    return bytes(result)


def get_record_field(raw: bytes, name: str) -> int:
    info = backend.FIELD_INFO[name]
    return struct.unpack_from(
        "<" + info["fmt"],
        raw,
        info["offset"],
    )[0]


def functional_copy(source: bytes, target: bytes) -> bytes:
    """Copy the complete payload while keeping the target panel slot."""
    result = bytearray(source)
    result[0:2] = target[0:2]
    return bytes(result)


def behavior_copy(source: bytes, target: bytes) -> bytes:
    result = bytearray(target)
    result[0x04:0x12] = source[0x04:0x12]
    result[0x14:0x18] = source[0x14:0x18]
    return bytes(result)


def appearance_copy(source: bytes, target: bytes) -> bytes:
    result = bytearray(target)
    result[0x02:0x04] = source[0x02:0x04]
    result[0x12:0x14] = source[0x12:0x14]
    return bytes(result)


@dataclass
class LibraryButton:
    key: str
    array_name: str
    row_index: int
    rva: int
    raw: bytes
    friendly_card: str
    faction: str
    category: str
    source_type: str
    source_row: list[str]

    @property
    def slot(self) -> int:
        return get_record_field(self.raw, "panel_slot")

    @property
    def icon_id(self) -> int:
        return get_record_field(self.raw, "icon_id")

    @property
    def action_pointer(self) -> int:
        return get_record_field(self.raw, "action_callback")

    @property
    def action_name(self) -> str:
        return (
            str(self.source_row[3])
            if len(self.source_row) > 3
            else "Unknown"
        )

    @property
    def parameter_name(self) -> str:
        return (
            str(self.source_row[5])
            if len(self.source_row) > 5
            else "Unknown"
        )

    @property
    def icon_name(self) -> str:
        return (
            str(self.source_row[1])
            if len(self.source_row) > 1
            else f"Icon 0x{self.icon_id:04X}"
        )

    @property
    def display_name(self) -> str:
        return (
            f"{self.icon_name} | {self.action_name} | "
            f"{self.parameter_name}"
        )


@dataclass
class EditableButton:
    uid: str
    raw: bytes
    label: str
    source_key: str = ""
    notes: str = ""

    @classmethod
    def create(
        cls,
        raw: bytes,
        label: str,
        source_key: str = "",
        notes: str = "",
    ) -> "EditableButton":
        return cls(
            uid=uuid.uuid4().hex,
            raw=bytes(raw),
            label=label,
            source_key=source_key,
            notes=notes,
        )

    def clone(self) -> "EditableButton":
        return EditableButton.create(
            self.raw,
            self.label,
            self.source_key,
            self.notes,
        )

    def serialize(self) -> dict[str, Any]:
        return {
            "uid": self.uid,
            "raw": self.raw.hex(),
            "label": self.label,
            "source_key": self.source_key,
            "notes": self.notes,
        }

    @classmethod
    def deserialize(cls, data: dict[str, Any]) -> "EditableButton":
        raw = bytes.fromhex(str(data["raw"]))
        if len(raw) != RECORD_SIZE:
            raise ValueError("A button record must contain exactly 24 bytes.")

        return cls(
            uid=str(data.get("uid") or uuid.uuid4().hex),
            raw=raw,
            label=str(data.get("label") or "Imported button"),
            source_key=str(data.get("source_key") or ""),
            notes=str(data.get("notes") or ""),
        )


@dataclass
class Workspace:
    card_id: int
    array_name: str
    friendly_name: str
    factory_descriptor: bytes
    attach_descriptor: bytes
    records: list[EditableButton] = field(default_factory=list)
    dirty: bool = False
    allocation: int = 0
    undo_stack: list[list[dict[str, Any]]] = field(default_factory=list)
    redo_stack: list[list[dict[str, Any]]] = field(default_factory=list)

    def snapshot(self) -> list[dict[str, Any]]:
        return [record.serialize() for record in self.records]

    def restore_snapshot(self, snapshot: list[dict[str, Any]]) -> None:
        self.records = [
            EditableButton.deserialize(item)
            for item in snapshot
        ]


class RuntimeCards:
    def __init__(
        self,
        process: backend.ProcessMemory,
        database: backend.CardDatabase,
    ):
        self.process = process
        self.database = database
        self.card_names = list(
            self.database.reference.get("cards", [])
        )
        self.card_count = len(self.card_names)
        self.gcards_rva = 0
        self.attach_descriptors: dict[int, bytes] = {}
        self.factory_descriptors: dict[int, bytes] = {}
        self.allocations: dict[int, int] = {}

    def locate_descriptor_table(
        self,
        progress=None,
        cancel_event=None,
    ) -> int:
        """Locate gCards with a bounded anchor scan.

        V3 scanned every occurrence of one pointer and fully scored every
        candidate on the Tk main thread. On some builds that makes Windows
        report the application as frozen. V3.1 validates a short consecutive
        anchor sequence first, caps candidates, and runs outside the UI thread.
        """
        if progress:
            progress("Reading Warcraft II module (about 6.5 MB)...")

        module = self.process.read(
            self.process.base,
            self.process.size,
        )
        if not module:
            raise RuntimeError("Could not read the Warcraft II module.")

        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("Attach cancelled.")

        bases = self.database.mapping.get(
            "confirmed_card_bases",
            {},
        )
        arrays = self.database.reference.get("arrays", {})

        known: list[tuple[int, int, int]] = []
        for card_id, array_name in enumerate(self.card_names):
            if not array_name:
                continue

            base_rva = bases.get(array_name)
            if base_rva is None:
                continue

            known.append(
                (
                    card_id,
                    self.process.base + int(base_rva),
                    len(arrays.get(array_name, [])),
                )
            )

        if not known:
            raise RuntimeError(
                "The mapping contains no confirmed card bases."
            )

        # Use the first consecutive run as a strong discriminator.
        anchor_run: list[tuple[int, int, int]] = []
        expected_next = None
        for item in known:
            card_id = item[0]
            if expected_next is None or card_id == expected_next:
                anchor_run.append(item)
                expected_next = card_id + 1
                if len(anchor_run) >= 12:
                    break
            elif len(anchor_run) < 6:
                anchor_run = [item]
                expected_next = card_id + 1
            else:
                break

        if len(anchor_run) < 4:
            anchor_run = known[: min(8, len(known))]

        first_id, first_pointer, _first_count = anchor_run[0]
        needle = struct.pack("<I", first_pointer)
        search_at = 0
        checked_candidates = 0
        best: tuple[int, int, int] | None = None
        maximum_candidates = 4096

        if progress:
            progress(
                "Locating live gCards table with "
                f"{len(anchor_run)} pointer anchors..."
            )

        while checked_candidates < maximum_candidates:
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError("Attach cancelled.")

            found = module.find(needle, search_at)
            if found < 0:
                break

            search_at = found + 1
            table_offset = found - 4 - first_id * DESCRIPTOR_SIZE

            if table_offset < 0:
                continue
            if table_offset % 4:
                continue
            if (
                table_offset
                + self.card_count * DESCRIPTOR_SIZE
                > len(module)
            ):
                continue

            checked_candidates += 1

            # Cheap consecutive pointer test first.
            anchor_matches = 0
            for card_id, expected_pointer, _expected_count in anchor_run:
                entry = table_offset + card_id * DESCRIPTOR_SIZE
                pointer = struct.unpack_from(
                    "<I",
                    module,
                    entry + 4,
                )[0]
                if pointer == expected_pointer:
                    anchor_matches += 1
                else:
                    break

            if anchor_matches < len(anchor_run):
                continue

            pointer_matches = 0
            count_matches = 0

            for card_id, expected_pointer, expected_count in known:
                entry = table_offset + card_id * DESCRIPTOR_SIZE
                count = struct.unpack_from("<H", module, entry)[0]
                pointer = struct.unpack_from("<I", module, entry + 4)[0]

                if pointer == expected_pointer:
                    pointer_matches += 1
                if count == expected_count:
                    count_matches += 1

            score = pointer_matches * 10 + count_matches
            candidate = (score, pointer_matches, table_offset)

            if best is None or candidate > best:
                best = candidate

            # A near-complete pointer match is decisive; do not scan farther.
            if pointer_matches >= max(20, len(known) - 3):
                break

        if best is None:
            raise RuntimeError(
                "Could not locate the live gCards descriptor table. "
                f"Checked {checked_candidates} candidate(s)."
            )

        _score, pointer_matches, table_offset = best
        minimum_matches = min(12, max(5, len(known) // 5))

        if pointer_matches < minimum_matches:
            raise RuntimeError(
                "A possible card table was found, but it did not "
                f"validate strongly enough ({pointer_matches} pointer matches)."
            )

        self.gcards_rva = table_offset

        if progress:
            progress(
                f"Found gCards at module+0x{table_offset:08X} "
                f"({pointer_matches} confirmed pointers)."
            )

        return table_offset

    def descriptor_address(self, card_id: int) -> int:
        return (
            self.process.base
            + self.gcards_rva
            + card_id * DESCRIPTOR_SIZE
        )

    def read_descriptor(self, card_id: int) -> bytes:
        raw = self.process.read(
            self.descriptor_address(card_id),
            DESCRIPTOR_SIZE,
        )
        if len(raw) != DESCRIPTOR_SIZE:
            raise RuntimeError(
                f"Could not read descriptor for card 0x{card_id:02X}."
            )
        return raw

    @staticmethod
    def unpack_descriptor(raw: bytes) -> tuple[int, int]:
        count = struct.unpack_from("<H", raw, 0)[0]
        pointer = struct.unpack_from("<I", raw, 4)[0]
        return count, pointer

    @staticmethod
    def pack_descriptor(
        count: int,
        pointer: int,
        padding: bytes = b"\x00\x00",
    ) -> bytes:
        if not 0 <= count <= 0xFFFF:
            raise ValueError("Card button count exceeds 65535.")
        return struct.pack("<H", count) + padding[:2] + struct.pack(
            "<I",
            pointer,
        )

    def capture_descriptors(self, progress=None) -> None:
        bases = self.database.mapping.get(
            "confirmed_card_bases",
            {},
        )
        arrays = self.database.reference.get("arrays", {})

        self.attach_descriptors.clear()
        self.factory_descriptors.clear()

        table_size = self.card_count * DESCRIPTOR_SIZE
        table = self.process.read(
            self.process.base + self.gcards_rva,
            table_size,
        )
        if len(table) != table_size:
            raise RuntimeError(
                "Could not read the complete live gCards descriptor table."
            )

        for card_id, array_name in enumerate(self.card_names):
            offset = card_id * DESCRIPTOR_SIZE
            attach = table[offset:offset + DESCRIPTOR_SIZE]
            self.attach_descriptors[card_id] = attach

            if array_name and array_name in bases:
                pointer = self.process.base + int(bases[array_name])
                count = len(arrays.get(array_name, []))
                factory = self.pack_descriptor(
                    count,
                    pointer,
                    attach[2:4],
                )
            else:
                factory = attach

            self.factory_descriptors[card_id] = factory

        if progress:
            progress(
                f"Captured {self.card_count} card descriptors in one read."
            )

    def load_records(
        self,
        descriptor: bytes,
    ) -> list[bytes]:
        count, pointer = self.unpack_descriptor(descriptor)

        if count == 0:
            return []
        if pointer == 0:
            raise RuntimeError(
                "The descriptor has a nonzero count but a null pointer."
            )
        if count > 4096:
            raise RuntimeError(
                f"Refusing to read an unreasonable card count: {count}."
            )

        raw = self.process.read(
            pointer,
            count * RECORD_SIZE,
        )
        if len(raw) != count * RECORD_SIZE:
            raise RuntimeError(
                f"Could not read {count} command-card records at "
                f"0x{pointer:08X}."
            )

        return [
            raw[index:index + RECORD_SIZE]
            for index in range(0, len(raw), RECORD_SIZE)
        ]

    def allocate(self, size: int) -> int:
        if size <= 0:
            return 0

        address = kernel32.VirtualAllocEx(
            self.process.handle,
            None,
            size,
            MEM_COMMIT | MEM_RESERVE,
            PAGE_READWRITE,
        )
        value = int(address or 0)

        if not value:
            raise RuntimeError("VirtualAllocEx failed.")
        if value > 0xFFFFFFFF:
            kernel32.VirtualFreeEx(
                self.process.handle,
                ctypes.c_void_p(value),
                0,
                MEM_RELEASE,
            )
            raise RuntimeError(
                "The target allocation was outside the x86 address space."
            )

        return value

    def free(self, address: int) -> bool:
        if not address:
            return True

        return bool(
            kernel32.VirtualFreeEx(
                self.process.handle,
                ctypes.c_void_p(address),
                0,
                MEM_RELEASE,
            )
        )

    def apply(
        self,
        card_id: int,
        records: list[EditableButton],
    ) -> tuple[int, int]:
        count = len(records)
        data = b"".join(record.raw for record in records)

        allocation = 0
        if count:
            allocation = self.allocate(len(data))

            if not self.process.write_protected(allocation, data):
                self.free(allocation)
                raise RuntimeError(
                    "Could not write the new command-card array."
                )

            if self.process.read(allocation, len(data)) != data:
                self.free(allocation)
                raise RuntimeError(
                    "The new command-card array failed verification."
                )

        current_descriptor = self.read_descriptor(card_id)
        descriptor = self.pack_descriptor(
            count,
            allocation,
            current_descriptor[2:4],
        )

        if not self.process.write_protected(
            self.descriptor_address(card_id),
            descriptor,
        ):
            self.free(allocation)
            raise RuntimeError(
                "Could not update the card descriptor."
            )

        if self.read_descriptor(card_id) != descriptor:
            self.free(allocation)
            raise RuntimeError(
                "The card descriptor failed verification."
            )

        previous = self.allocations.get(card_id, 0)
        self.allocations[card_id] = allocation

        if previous and previous != allocation:
            self.free(previous)

        return count, allocation

    def restore_factory(self, card_id: int) -> None:
        descriptor = self.factory_descriptors[card_id]

        if not self.process.write_protected(
            self.descriptor_address(card_id),
            descriptor,
        ):
            raise RuntimeError(
                f"Could not restore card 0x{card_id:02X}."
            )

        if self.read_descriptor(card_id) != descriptor:
            raise RuntimeError(
                f"Card 0x{card_id:02X} failed restore verification."
            )

        allocation = self.allocations.pop(card_id, 0)
        if allocation:
            self.free(allocation)

    def restore_attach_state(self, card_id: int) -> None:
        descriptor = self.attach_descriptors[card_id]

        if not self.process.write_protected(
            self.descriptor_address(card_id),
            descriptor,
        ):
            raise RuntimeError(
                f"Could not restore attach state for card 0x{card_id:02X}."
            )

        allocation = self.allocations.pop(card_id, 0)
        if allocation:
            self.free(allocation)


class CommandCardBuilder(tk.Tk):
    def __init__(self):
        super().__init__()

        if os.name != "nt":
            raise RuntimeError(
                "This program runs only on Windows."
            )

        self.title(APP_TITLE)
        self.geometry("1580x930")
        self.minsize(1260, 760)
        self.configure(bg="#17191C")

        self.base_dir = Path(__file__).resolve().parent
        self.mapping_path = (
            self.base_dir
            / "War2_Remaster_Command_Cards_Final.json"
        )
        self.reference_path = (
            self.base_dir
            / "War2_Card_Reference.json"
        )

        if not self.mapping_path.exists():
            raise FileNotFoundError(self.mapping_path)
        if not self.reference_path.exists():
            raise FileNotFoundError(self.reference_path)

        self.process = backend.ProcessMemory()
        self.database = backend.CardDatabase(
            self.mapping_path,
            self.reference_path,
        )
        self.runtime = RuntimeCards(
            self.process,
            self.database,
        )

        self.library: dict[str, LibraryButton] = {}
        self.library_signature: dict[bytes, LibraryButton] = {}
        self.training_action_pointers: set[int] = set()

        self.workspaces: dict[int, Workspace] = {}
        self.current_card_id: Optional[int] = None
        self.current_workspace: Optional[Workspace] = None

        self.button_clipboard: list[dict[str, Any]] = []
        self.card_clipboard: list[dict[str, Any]] = []

        self.drag_payload: Optional[dict[str, Any]] = None
        self.drag_started = False
        self.drag_origin = (0, 0)
        self.drag_ghost: Optional[tk.Toplevel] = None

        self.attach_queue: queue.Queue = queue.Queue()
        self.attach_thread: Optional[threading.Thread] = None
        self.attach_cancel_event = threading.Event()
        self.attach_started_at = 0.0
        self.attach_log_path = self.base_dir / "War2_Builder_Attach.log"

        self.card_tree_refreshing = False
        self.card_loading = False

        self.slot_lists: dict[int, tk.Listbox] = {}
        self.slot_frames: dict[int, ttk.Labelframe] = {}
        self.slot_uid_maps: dict[int, list[str]] = {}

        self.status_var = tk.StringVar(
            value="Start Warcraft II, enter a match, then click Attach."
        )
        self.process_var = tk.StringVar(value="Not attached")
        self.compatibility_var = tk.StringVar(
            value="Unit compatibility: unknown"
        )
        self.current_card_var = tk.StringVar(
            value="No card selected"
        )
        self.card_count_var = tk.StringVar(value="")
        self.card_search_var = tk.StringVar(value="")
        self.library_search_var = tk.StringVar(value="")
        self.library_type_var = tk.StringVar(value="All")
        self.library_faction_var = tk.StringVar(value="All")
        self.auto_compat_var = tk.BooleanVar(value=True)
        self.auto_apply_var = tk.BooleanVar(value=False)

        self.occupied_slot_mode_var = tk.StringVar(
            value="Replace occupied slot"
        )
        self.allow_unsafe_duplicates_var = tk.BooleanVar(value=False)
        self.safe_duplicate_signatures: set[
            tuple[tuple[int, int], ...]
        ] = set()

        self.inspector_label_var = tk.StringVar()
        self.inspector_notes_var = tk.StringVar()
        self.field_vars: dict[str, tk.StringVar] = {
            name: tk.StringVar()
            for name, *_ in backend.FIELD_LAYOUT
        }

        self._configure_styles()
        self._build_ui()
        self._populate_card_tree()
        self._bind_shortcuts()

        self.protocol("WM_DELETE_WINDOW", self.close)

    def _configure_styles(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass

        style.configure(
            ".",
            background="#22252A",
            foreground="#F1F1F1",
            fieldbackground="#15171A",
            bordercolor="#3B4048",
            lightcolor="#3B4048",
            darkcolor="#111317",
        )
        style.configure(
            "TFrame",
            background="#22252A",
        )
        style.configure(
            "TLabel",
            background="#22252A",
            foreground="#F1F1F1",
        )
        style.configure(
            "TLabelframe",
            background="#22252A",
            foreground="#F1F1F1",
        )
        style.configure(
            "TLabelframe.Label",
            background="#22252A",
            foreground="#F1F1F1",
            font=("Segoe UI", 10, "bold"),
        )
        style.configure(
            "TButton",
            padding=(8, 5),
        )
        style.configure(
            "Accent.TButton",
            font=("Segoe UI", 10, "bold"),
            padding=(10, 7),
        )
        style.configure(
            "Treeview",
            background="#17191C",
            fieldbackground="#17191C",
            foreground="#E8E8E8",
            rowheight=24,
        )
        style.configure(
            "Treeview.Heading",
            background="#30343B",
            foreground="#FFFFFF",
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Treeview",
            background=[("selected", "#365C86")],
            foreground=[("selected", "#FFFFFF")],
        )
        style.configure(
            "TNotebook",
            background="#22252A",
        )
        style.configure(
            "TNotebook.Tab",
            padding=(12, 7),
        )

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        header = ttk.Frame(self, padding=(10, 8))
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(4, weight=1)

        ttk.Label(
            header,
            text="Warcraft II Command Card Builder v3.4",
            font=("Segoe UI", 17, "bold"),
        ).grid(row=0, column=0, sticky="w")

        self.attach_button = ttk.Button(
            header,
            text="Attach",
            style="Accent.TButton",
            command=self.attach,
        )
        self.attach_button.grid(
            row=0,
            column=1,
            padx=(16, 4),
        )

        self.attach_progress = ttk.Progressbar(
            header,
            mode="indeterminate",
            length=150,
        )
        self.attach_progress.grid(
            row=1,
            column=4,
            sticky="e",
            pady=(5, 0),
        )

        ttk.Button(
            header,
            text="Enable Unit Compatibility",
            command=self.enable_compatibility,
        ).grid(row=0, column=2, padx=4)

        ttk.Button(
            header,
            text="Restore Strict Check",
            command=self.disable_compatibility,
        ).grid(row=0, column=3, padx=4)

        ttk.Label(
            header,
            textvariable=self.process_var,
            font=("Consolas", 9),
        ).grid(row=0, column=4, sticky="e", padx=(12, 0))

        ttk.Label(
            header,
            textvariable=self.compatibility_var,
            font=("Segoe UI", 9, "bold"),
        ).grid(
            row=1,
            column=0,
            columnspan=3,
            sticky="w",
            pady=(5, 0),
        )

        ttk.Checkbutton(
            header,
            text="Enable compatibility when applying training cards",
            variable=self.auto_compat_var,
        ).grid(
            row=1,
            column=3,
            columnspan=2,
            sticky="e",
            pady=(5, 0),
        )

        body = ttk.Panedwindow(
            self,
            orient=tk.HORIZONTAL,
        )
        body.grid(
            row=1,
            column=0,
            sticky="nsew",
            padx=10,
            pady=(0, 8),
        )

        left = ttk.Frame(body, width=285)
        center = ttk.Frame(body, width=820)
        right = ttk.Frame(body, width=420)

        body.add(left, weight=1)
        body.add(center, weight=4)
        body.add(right, weight=2)

        self._build_card_browser(left)
        self._build_editor(center)
        self._build_library_and_inspector(right)

        footer = ttk.Frame(self, padding=(10, 5))
        footer.grid(row=2, column=0, sticky="ew")
        footer.columnconfigure(0, weight=1)

        ttk.Label(
            footer,
            textvariable=self.status_var,
        ).grid(row=0, column=0, sticky="w")

    def _build_card_browser(self, parent: ttk.Frame) -> None:
        parent.rowconfigure(1, weight=1)
        parent.columnconfigure(0, weight=1)

        search_box = ttk.Frame(parent, padding=(0, 0, 6, 6))
        search_box.grid(row=0, column=0, sticky="ew")
        search_box.columnconfigure(0, weight=1)

        ttk.Entry(
            search_box,
            textvariable=self.card_search_var,
        ).grid(row=0, column=0, sticky="ew")
        self.card_search_var.trace_add(
            "write",
            lambda *_: self._populate_card_tree(),
        )

        tree_frame = ttk.Frame(parent)
        tree_frame.grid(row=1, column=0, sticky="nsew")
        tree_frame.rowconfigure(0, weight=1)
        tree_frame.columnconfigure(0, weight=1)

        self.card_tree = ttk.Treeview(
            tree_frame,
            columns=("id", "faction", "count"),
            show="tree headings",
            selectmode="browse",
        )
        self.card_tree.heading("#0", text="Card")
        self.card_tree.heading("id", text="ID")
        self.card_tree.heading("faction", text="Side")
        self.card_tree.heading("count", text="#")
        self.card_tree.column("#0", width=180)
        self.card_tree.column("id", width=48, anchor="center")
        self.card_tree.column("faction", width=58, anchor="center")
        self.card_tree.column("count", width=38, anchor="center")

        scroll = ttk.Scrollbar(
            tree_frame,
            orient=tk.VERTICAL,
            command=self.card_tree.yview,
        )
        self.card_tree.configure(yscrollcommand=scroll.set)
        self.card_tree.grid(row=0, column=0, sticky="nsew")
        scroll.grid(row=0, column=1, sticky="ns")

        self.card_tree.bind(
            "<<TreeviewSelect>>",
            self._card_selected,
        )

        buttons = ttk.Frame(parent, padding=(0, 6, 6, 0))
        buttons.grid(row=2, column=0, sticky="ew")
        for column in (0, 1):
            buttons.columnconfigure(column, weight=1)

        ttk.Button(
            buttons,
            text="Copy Entire Card",
            command=self.copy_entire_card,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 3))

        ttk.Button(
            buttons,
            text="Paste Entire Card",
            command=self.paste_entire_card,
        ).grid(row=0, column=1, sticky="ew", padx=(3, 0))

        ttk.Button(
            buttons,
            text="Export Card JSON",
            command=self.export_current_card,
        ).grid(row=1, column=0, sticky="ew", padx=(0, 3), pady=(5, 0))

        ttk.Button(
            buttons,
            text="Import Card JSON",
            command=self.import_current_card,
        ).grid(row=1, column=1, sticky="ew", padx=(3, 0), pady=(5, 0))

    def _build_editor(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(2, weight=3)
        parent.rowconfigure(4, weight=2)

        title_frame = ttk.Frame(parent)
        title_frame.grid(row=0, column=0, sticky="ew", pady=(0, 5))
        title_frame.columnconfigure(0, weight=1)

        ttk.Label(
            title_frame,
            textvariable=self.current_card_var,
            font=("Segoe UI", 15, "bold"),
        ).grid(row=0, column=0, sticky="w")

        ttk.Label(
            title_frame,
            textvariable=self.card_count_var,
            font=("Consolas", 10),
        ).grid(row=0, column=1, sticky="e")

        toolbar = ttk.Frame(parent)
        toolbar.grid(row=1, column=0, sticky="ew", pady=(0, 6))

        toolbar_buttons = [
            ("Undo", self.undo),
            ("Redo", self.redo),
            ("Cut", self.cut_selected),
            ("Copy", self.copy_selected),
            ("Paste Add (Empty Slot)", self.paste_add),
            ("Paste Replace", self.paste_replace),
            ("Duplicate", self.duplicate_selected),
            ("Delete", self.delete_selected),
            ("Up", lambda: self.move_selected(-1)),
            ("Down", lambda: self.move_selected(1)),
            ("Normalize", self.normalize_current_card),
        ]

        for column, (text, command) in enumerate(toolbar_buttons):
            ttk.Button(
                toolbar,
                text=text,
                command=command,
            ).grid(row=0, column=column, padx=(0, 4))

        ttk.Checkbutton(
            toolbar,
            text="Auto Apply",
            variable=self.auto_apply_var,
        ).grid(row=0, column=len(toolbar_buttons), padx=(8, 0))

        ttk.Label(
            toolbar,
            text="Occupied slot:",
        ).grid(row=1, column=0, sticky="w", pady=(5, 0))

        occupied_combo = ttk.Combobox(
            toolbar,
            textvariable=self.occupied_slot_mode_var,
            state="readonly",
            values=(
                "Replace occupied slot",
                "Ask every time",
                "Add conditional duplicate",
            ),
            width=26,
        )
        occupied_combo.grid(
            row=1,
            column=1,
            columnspan=3,
            sticky="w",
            pady=(5, 0),
            padx=(4, 8),
        )

        ttk.Checkbutton(
            toolbar,
            text="Allow unsafe duplicate slots (advanced)",
            variable=self.allow_unsafe_duplicates_var,
        ).grid(
            row=1,
            column=4,
            columnspan=4,
            sticky="w",
            pady=(5, 0),
        )

        ttk.Label(
            toolbar,
            text="Cards are automatically sorted by panel slot before apply.",
            foreground="#F0C674",
        ).grid(
            row=1,
            column=8,
            columnspan=4,
            sticky="e",
            pady=(5, 0),
        )

        card_area = ttk.Frame(parent)
        card_area.grid(row=2, column=0, sticky="nsew")
        for column in (0, 1, 2):
            card_area.columnconfigure(column, weight=1)
        for row in (0, 1, 2):
            card_area.rowconfigure(row, weight=1)

        for slot in range(9):
            row, column = divmod(slot, 3)
            frame = ttk.Labelframe(
                card_area,
                text=f"Panel Slot {slot}",
                padding=4,
            )
            frame.grid(
                row=row,
                column=column,
                sticky="nsew",
                padx=3,
                pady=3,
            )
            frame.rowconfigure(0, weight=1)
            frame.columnconfigure(0, weight=1)

            listbox = tk.Listbox(
                frame,
                bg="#15171A",
                fg="#F0F0F0",
                selectbackground="#365C86",
                selectforeground="#FFFFFF",
                borderwidth=0,
                highlightthickness=1,
                highlightbackground="#3B4048",
                activestyle="none",
                exportselection=False,
                font=("Consolas", 9),
            )
            listbox.grid(row=0, column=0, sticky="nsew")
            listbox._drop_slot = slot  # type: ignore[attr-defined]
            listbox.bind(
                "<<ListboxSelect>>",
                lambda event, slot=slot: self._slot_selected(
                    event,
                    slot,
                ),
            )
            listbox.bind(
                "<ButtonPress-1>",
                lambda event, slot=slot: self._begin_slot_drag(
                    event,
                    slot,
                ),
            )
            listbox.bind(
                "<B1-Motion>",
                self._drag_motion,
            )
            self.slot_frames[slot] = frame
            self.slot_lists[slot] = listbox
            self.slot_uid_maps[slot] = []

        ttk.Separator(
            parent,
            orient=tk.HORIZONTAL,
        ).grid(row=3, column=0, sticky="ew", pady=6)

        record_frame = ttk.Labelframe(
            parent,
            text="All Records — order matters when several records share a panel slot",
            padding=5,
        )
        record_frame.grid(row=4, column=0, sticky="nsew")
        record_frame.rowconfigure(0, weight=1)
        record_frame.columnconfigure(0, weight=1)

        self.records_tree = ttk.Treeview(
            record_frame,
            columns=(
                "order",
                "slot",
                "icon",
                "action",
                "parameter",
                "label",
            ),
            show="headings",
            selectmode="extended",
        )
        self.records_tree._record_drop = True  # type: ignore[attr-defined]

        headings = [
            ("order", "#", 42),
            ("slot", "Slot", 52),
            ("icon", "Icon", 75),
            ("action", "Action", 150),
            ("parameter", "Parameter", 105),
            ("label", "Button", 300),
        ]

        for key, title, width in headings:
            self.records_tree.heading(key, text=title)
            self.records_tree.column(
                key,
                width=width,
                anchor="w" if key in {"action", "parameter", "label"} else "center",
            )

        yscroll = ttk.Scrollbar(
            record_frame,
            orient=tk.VERTICAL,
            command=self.records_tree.yview,
        )
        self.records_tree.configure(yscrollcommand=yscroll.set)
        self.records_tree.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")

        self.records_tree.bind(
            "<<TreeviewSelect>>",
            self._record_selected,
        )
        self.records_tree.bind(
            "<ButtonPress-1>",
            self._begin_record_drag,
        )
        self.records_tree.bind(
            "<B1-Motion>",
            self._drag_motion,
        )
        self.records_tree.bind(
            "<Double-1>",
            lambda _event: self.focus_inspector(),
        )

        apply_bar = ttk.Frame(parent)
        apply_bar.grid(row=5, column=0, sticky="ew", pady=(6, 0))
        apply_bar.columnconfigure(0, weight=1)

        ttk.Button(
            apply_bar,
            text="APPLY CURRENT CARD TO GAME",
            style="Accent.TButton",
            command=self.apply_current_card,
        ).grid(row=0, column=0, sticky="ew")

        ttk.Button(
            apply_bar,
            text="Restore Factory Card",
            command=self.restore_current_factory,
        ).grid(row=0, column=1, padx=(6, 0))

        ttk.Button(
            apply_bar,
            text="Apply All Dirty Cards",
            command=self.apply_all_dirty,
        ).grid(row=0, column=2, padx=(6, 0))

        ttk.Button(
            apply_bar,
            text="Restore All Factory Cards",
            command=self.restore_all_factory,
        ).grid(row=0, column=3, padx=(6, 0))

        project_bar = ttk.Frame(parent)
        project_bar.grid(row=6, column=0, sticky="ew", pady=(5, 0))

        ttk.Button(
            project_bar,
            text="Save Project",
            command=self.save_project,
        ).pack(side=tk.LEFT)

        ttk.Button(
            project_bar,
            text="Load Project",
            command=self.load_project,
        ).pack(side=tk.LEFT, padx=(5, 0))

        ttk.Label(
            project_bar,
            text=(
                "Drop onto an occupied slot replaces it by default. "
                "Use conditional duplicates only when visibility rules are mutually exclusive."
            ),
        ).pack(side=tk.RIGHT)

    def _build_library_and_inspector(
        self,
        parent: ttk.Frame,
    ) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(0, weight=3)
        parent.rowconfigure(1, weight=2)

        library_frame = ttk.Labelframe(
            parent,
            text="Button Library — drag any confirmed button onto the card",
            padding=6,
        )
        library_frame.grid(row=0, column=0, sticky="nsew")
        library_frame.columnconfigure(0, weight=1)
        library_frame.rowconfigure(2, weight=1)

        search = ttk.Frame(library_frame)
        search.grid(row=0, column=0, sticky="ew")
        search.columnconfigure(0, weight=1)

        ttk.Entry(
            search,
            textvariable=self.library_search_var,
        ).grid(row=0, column=0, columnspan=2, sticky="ew")
        self.library_search_var.trace_add(
            "write",
            lambda *_: self._populate_library_tree(),
        )

        type_combo = ttk.Combobox(
            search,
            textvariable=self.library_type_var,
            state="readonly",
            values=(
                "All",
                "Unit Training",
                "Building / Placement",
                "Upgrade / Research",
                "Orders / Spells",
                "Menu Navigation",
                "Other",
            ),
            width=20,
        )
        type_combo.grid(row=1, column=0, sticky="ew", pady=(5, 0), padx=(0, 3))
        type_combo.bind(
            "<<ComboboxSelected>>",
            lambda _event: self._populate_library_tree(),
        )

        faction_combo = ttk.Combobox(
            search,
            textvariable=self.library_faction_var,
            state="readonly",
            values=("All", "Human", "Orc", "Shared"),
            width=12,
        )
        faction_combo.grid(row=1, column=1, sticky="ew", pady=(5, 0), padx=(3, 0))
        faction_combo.bind(
            "<<ComboboxSelected>>",
            lambda _event: self._populate_library_tree(),
        )

        self.library_tree = ttk.Treeview(
            library_frame,
            columns=(
                "faction",
                "type",
                "card",
                "slot",
                "action",
                "parameter",
            ),
            show="headings",
            selectmode="browse",
        )
        self.library_tree._library_source = True  # type: ignore[attr-defined]

        library_columns = [
            ("faction", "Side", 52),
            ("type", "Type", 110),
            ("card", "Button / Card", 210),
            ("slot", "Slot", 42),
            ("action", "Action", 125),
            ("parameter", "Param", 92),
        ]

        for key, title, width in library_columns:
            self.library_tree.heading(key, text=title)
            self.library_tree.column(
                key,
                width=width,
                anchor="w" if key in {"card", "action", "parameter"} else "center",
            )

        library_scroll = ttk.Scrollbar(
            library_frame,
            orient=tk.VERTICAL,
            command=self.library_tree.yview,
        )
        self.library_tree.configure(
            yscrollcommand=library_scroll.set,
        )
        self.library_tree.grid(
            row=2,
            column=0,
            sticky="nsew",
            pady=(6, 0),
        )
        library_scroll.grid(
            row=2,
            column=1,
            sticky="ns",
            pady=(6, 0),
        )

        self.library_tree.bind(
            "<Double-1>",
            lambda _event: self.add_library_selection(),
        )
        self.library_tree.bind(
            "<ButtonPress-1>",
            self._begin_library_drag,
        )
        self.library_tree.bind(
            "<B1-Motion>",
            self._drag_motion,
        )

        ttk.Button(
            library_frame,
            text="Add Selected Library Button",
            command=self.add_library_selection,
        ).grid(
            row=3,
            column=0,
            columnspan=2,
            sticky="ew",
            pady=(6, 0),
        )

        inspector = ttk.Labelframe(
            parent,
            text="Selected Button Inspector",
            padding=6,
        )
        inspector.grid(row=1, column=0, sticky="nsew", pady=(7, 0))
        inspector.columnconfigure(1, weight=1)

        ttk.Label(
            inspector,
            text="Label",
        ).grid(row=0, column=0, sticky="w")
        ttk.Entry(
            inspector,
            textvariable=self.inspector_label_var,
        ).grid(row=0, column=1, columnspan=3, sticky="ew", padx=(5, 0))

        row = 1
        for name, label, _offset, _fmt in backend.FIELD_LAYOUT:
            column_group = 0 if row <= 5 else 2
            display_row = row if row <= 5 else row - 5

            ttk.Label(
                inspector,
                text=label,
            ).grid(
                row=display_row,
                column=column_group,
                sticky="w",
                pady=2,
            )
            ttk.Entry(
                inspector,
                textvariable=self.field_vars[name],
                width=15,
            ).grid(
                row=display_row,
                column=column_group + 1,
                sticky="ew",
                padx=(5, 10),
                pady=2,
            )
            row += 1

        notes_row = 7
        ttk.Label(
            inspector,
            text="Notes",
        ).grid(row=notes_row, column=0, sticky="w")
        ttk.Entry(
            inspector,
            textvariable=self.inspector_notes_var,
        ).grid(
            row=notes_row,
            column=1,
            columnspan=3,
            sticky="ew",
            padx=(5, 0),
        )

        ttk.Button(
            inspector,
            text="Apply Inspector Fields",
            command=self.apply_inspector,
        ).grid(
            row=8,
            column=0,
            columnspan=4,
            sticky="ew",
            pady=(7, 0),
        )

        ttk.Button(
            inspector,
            text="Add Empty Record",
            command=self.add_empty_record,
        ).grid(
            row=9,
            column=0,
            columnspan=2,
            sticky="ew",
            pady=(5, 0),
            padx=(0, 3),
        )

        ttk.Button(
            inspector,
            text="Replace from Library",
            command=self.replace_from_library,
        ).grid(
            row=9,
            column=2,
            columnspan=2,
            sticky="ew",
            pady=(5, 0),
            padx=(3, 0),
        )

    def _bind_shortcuts(self) -> None:
        self.bind_all("<Control-c>", lambda _event: self.copy_selected())
        self.bind_all("<Control-x>", lambda _event: self.cut_selected())
        self.bind_all("<Control-v>", lambda _event: self.paste_add())
        self.bind_all("<Control-Shift-V>", lambda _event: self.paste_replace())
        self.bind_all("<Delete>", lambda _event: self.delete_selected())
        self.bind_all("<Control-z>", lambda _event: self.undo())
        self.bind_all("<Control-y>", lambda _event: self.redo())
        self.bind_all("<Control-s>", lambda _event: self.save_project())
        self.bind_all("<ButtonRelease-1>", self._finish_drag, add="+")

    def attach(self) -> None:
        if self.attach_thread and self.attach_thread.is_alive():
            self.attach_cancel_event.set()
            self.status_var.set("Cancelling attach after the current memory read...")
            self.attach_button.configure(text="Cancelling...")
            return

        self.attach_cancel_event.clear()
        self.attach_started_at = time.monotonic()
        self.attach_button.configure(text="Cancel Attach", state="normal")
        self.attach_progress.start(10)
        self.status_var.set("Opening Warcraft II.exe...")
        self.process_var.set("Attaching...")

        # Clear stale queue messages.
        try:
            while True:
                self.attach_queue.get_nowait()
        except queue.Empty:
            pass

        self.attach_thread = threading.Thread(
            target=self._attach_worker,
            name="War2BuilderAttach",
            daemon=True,
        )
        self.attach_thread.start()
        self.after(40, self._poll_attach_queue)

    def _attach_worker(self) -> None:
        log_lines: list[str] = []

        def progress(message: str) -> None:
            elapsed = time.monotonic() - self.attach_started_at
            line = f"[{elapsed:7.2f}s] {message}"
            log_lines.append(line)
            self.attach_queue.put(("progress", message))

        try:
            progress("Finding Warcraft II.exe and opening the process...")
            self.process.attach()

            progress(
                f"Opened PID {self.process.pid}, base "
                f"0x{self.process.base:08X}, size 0x{self.process.size:X}."
            )

            gcards_rva = self.runtime.locate_descriptor_table(
                progress=progress,
                cancel_event=self.attach_cancel_event,
            )

            if self.attach_cancel_event.is_set():
                raise RuntimeError("Attach cancelled.")

            self.runtime.capture_descriptors(progress=progress)

            progress("Reading confirmed command-card library...")
            self._build_library()
            progress(
                f"Loaded {len(self.library)} confirmed button records."
            )

            self.attach_queue.put(
                (
                    "success",
                    {
                        "gcards_rva": gcards_rva,
                        "log_lines": log_lines,
                    },
                )
            )
        except Exception as exc:
            log_lines.append("")
            log_lines.append(traceback.format_exc())
            self.attach_queue.put(
                (
                    "error",
                    {
                        "message": str(exc),
                        "log_lines": log_lines,
                    },
                )
            )

    def _poll_attach_queue(self) -> None:
        finished = False

        try:
            while True:
                kind, payload = self.attach_queue.get_nowait()

                if kind == "progress":
                    elapsed = time.monotonic() - self.attach_started_at
                    self.status_var.set(
                        f"{payload}  ({elapsed:.1f}s)"
                    )
                elif kind == "success":
                    finished = True
                    self._finish_attach_success(payload)
                elif kind == "error":
                    finished = True
                    self._finish_attach_error(payload)
        except queue.Empty:
            pass

        if not finished and self.attach_thread and self.attach_thread.is_alive():
            self.after(40, self._poll_attach_queue)

    def _finish_attach_success(self, payload: dict[str, Any]) -> None:
        self.attach_progress.stop()
        self.attach_button.configure(
            text="Reattach",
            state="normal",
        )

        gcards_rva = int(payload["gcards_rva"])
        self.process_var.set(
            f"PID {self.process.pid} | Base 0x{self.process.base:08X} | "
            f"gCards +0x{gcards_rva:08X}"
        )

        self.workspaces.clear()
        self.current_workspace = None
        self.current_card_id = None

        self.refresh_compatibility()
        self._populate_card_tree()
        self._populate_library_tree()

        elapsed = time.monotonic() - self.attach_started_at
        self.status_var.set(
            f"Attached in {elapsed:.2f}s. Select a card and edit it."
        )

        try:
            self.attach_log_path.write_text(
                "\n".join(payload.get("log_lines", [])),
                encoding="utf-8",
            )
        except Exception:
            pass

    def _finish_attach_error(self, payload: dict[str, Any]) -> None:
        self.attach_progress.stop()
        self.attach_button.configure(
            text="Attach",
            state="normal",
        )
        self.process_var.set("Not attached")

        message = str(payload.get("message", "Attach failed."))
        self.status_var.set(message)

        try:
            self.attach_log_path.write_text(
                "\n".join(payload.get("log_lines", [])),
                encoding="utf-8",
            )
        except Exception:
            pass

        if message != "Attach cancelled.":
            messagebox.showerror(
                APP_TITLE,
                message
                + "\n\nDiagnostic log:\n"
                + str(self.attach_log_path),
            )

    def _build_library(self) -> None:
        self.library.clear()
        self.library_signature.clear()
        self.training_action_pointers.clear()

        mapped_rvas = [
            int(rva)
            for rows in self.database.effective.values()
            for rva in rows.values()
        ]

        if not mapped_rvas:
            return

        lowest = min(mapped_rvas)
        highest = max(mapped_rvas) + RECORD_SIZE
        span = highest - lowest

        # The confirmed records occupy only a small contiguous data range.
        bulk = self.process.read(
            self.process.base + lowest,
            span,
        )
        use_bulk = len(bulk) == span

        for array_name, mapped_rows in self.database.effective.items():
            source_rows = self.database.source_rows(array_name)

            for row_index, rva in mapped_rows.items():
                if use_bulk:
                    offset = int(rva) - lowest
                    raw = bulk[offset:offset + RECORD_SIZE]
                else:
                    raw = self.process.read(
                        self.process.base + int(rva),
                        RECORD_SIZE,
                    )

                if len(raw) != RECORD_SIZE:
                    continue
                if row_index >= len(source_rows):
                    continue

                source_row = source_rows[row_index]
                key = f"{array_name}::{row_index}"
                item = LibraryButton(
                    key=key,
                    array_name=array_name,
                    row_index=row_index,
                    rva=int(rva),
                    raw=raw,
                    friendly_card=self.database.friendly(array_name),
                    faction=self.database.faction(array_name),
                    category=self.database.category(array_name),
                    source_type=backend.classify_source_action(source_row),
                    source_row=source_row,
                )
                self.library[key] = item
                self.library_signature.setdefault(raw[2:], item)

                if item.action_name == "bldg_build_man":
                    self.training_action_pointers.add(
                        item.action_pointer
                    )

        self._build_safe_duplicate_signatures()

    @staticmethod
    def _visibility_signature(raw: bytes) -> tuple[int, int]:
        return (
            get_record_field(raw, "visibility_callback"),
            get_record_field(raw, "visibility_parameter"),
        )

    def _build_safe_duplicate_signatures(self) -> None:
        """Learn duplicate-slot combinations used by confirmed factory cards."""
        groups: dict[tuple[str, int], list[bytes]] = {}

        for item in self.library.values():
            groups.setdefault(
                (item.array_name, item.slot),
                [],
            ).append(item.raw)

        self.safe_duplicate_signatures.clear()

        for records in groups.values():
            if len(records) < 2:
                continue

            signature = tuple(
                sorted(
                    self._visibility_signature(raw)
                    for raw in records
                )
            )
            self.safe_duplicate_signatures.add(signature)

    def _populate_card_tree(self) -> None:
        if not hasattr(self, "card_tree"):
            return
        if self.card_tree_refreshing:
            return

        self.card_tree_refreshing = True

        try:
            previous = self.card_tree.selection()
            previous_id = previous[0] if previous else ""

            if (
                not previous_id
                and self.current_card_id is not None
            ):
                previous_id = str(self.current_card_id)

            self.card_tree.delete(
                *self.card_tree.get_children()
            )
            search = self.card_search_var.get().strip().lower()

            cards = self.database.reference.get("cards", [])

            live_descriptor_table = b""
            if self.process.handle and self.runtime.gcards_rva:
                live_descriptor_table = self.process.read(
                    self.process.base + self.runtime.gcards_rva,
                    self.runtime.card_count * DESCRIPTOR_SIZE,
                )

            for card_id, array_name in enumerate(cards):
                if not array_name:
                    continue

                friendly = self.database.friendly(array_name)
                faction = self.database.faction(array_name)

                if search:
                    haystack = (
                        f"{card_id:02X} {card_id} {array_name} "
                        f"{friendly} {faction}"
                    ).lower()
                    if search not in haystack:
                        continue

                count = len(
                    self.database.reference.get(
                        "arrays",
                        {},
                    ).get(array_name, [])
                )

                if len(live_descriptor_table) == (
                    self.runtime.card_count * DESCRIPTOR_SIZE
                ):
                    offset = card_id * DESCRIPTOR_SIZE
                    descriptor = live_descriptor_table[
                        offset:offset + DESCRIPTOR_SIZE
                    ]
                    count, _pointer = self.runtime.unpack_descriptor(
                        descriptor
                    )

                text = friendly
                if (
                    card_id in self.workspaces
                    and self.workspaces[card_id].dirty
                ):
                    text += " *"

                iid = str(card_id)
                self.card_tree.insert(
                    "",
                    "end",
                    iid=iid,
                    text=text,
                    values=(
                        f"{card_id:02X}",
                        faction,
                        count,
                    ),
                )

            if (
                previous_id
                and self.card_tree.exists(previous_id)
            ):
                self.card_tree.selection_set(previous_id)
                self.card_tree.focus(previous_id)
                self.card_tree.see(previous_id)
        finally:
            self.card_tree_refreshing = False

    def _populate_library_tree(self) -> None:
        if not hasattr(self, "library_tree"):
            return

        self.library_tree.delete(
            *self.library_tree.get_children()
        )

        search = self.library_search_var.get().strip().lower()
        selected_type = self.library_type_var.get()
        selected_faction = self.library_faction_var.get()

        items = list(self.library.values())
        items.sort(
            key=lambda item: (
                item.source_type,
                item.faction,
                item.friendly_card,
                item.row_index,
            )
        )

        for item in items:
            if (
                selected_type != "All"
                and item.source_type != selected_type
            ):
                continue
            if (
                selected_faction != "All"
                and item.faction != selected_faction
            ):
                continue

            haystack = " ".join(
                [
                    item.key,
                    item.friendly_card,
                    item.faction,
                    item.source_type,
                    item.display_name,
                    f"{item.rva:08X}",
                ]
            ).lower()

            if search and search not in haystack:
                continue

            self.library_tree.insert(
                "",
                "end",
                iid=item.key,
                values=(
                    item.faction,
                    item.source_type,
                    f"{item.icon_name} — {item.friendly_card}",
                    item.slot,
                    item.action_name,
                    item.parameter_name,
                ),
            )

    def _card_selected(self, _event=None) -> None:
        if self.card_tree_refreshing or self.card_loading:
            return

        selection = self.card_tree.selection()
        if not selection:
            return

        card_id = int(selection[0])

        if (
            self.current_card_id == card_id
            and self.current_workspace is not None
        ):
            return

        try:
            self.load_card(card_id)
        except Exception as exc:
            messagebox.showerror(APP_TITLE, str(exc))

    def load_card(self, card_id: int) -> None:
        if not self.process.handle:
            raise RuntimeError("Attach to Warcraft II.exe first.")
        if self.card_loading:
            return

        self.card_loading = True
        self.status_var.set(
            f"Loading card 0x{card_id:02X}..."
        )
        self.update_idletasks()

        try:
            if card_id not in self.workspaces:
                array_name = self.runtime.card_names[card_id]
                descriptor = self.runtime.read_descriptor(card_id)
                count, pointer = self.runtime.unpack_descriptor(
                    descriptor
                )

                if count > 4096:
                    raise RuntimeError(
                        f"Card 0x{card_id:02X} has an invalid live "
                        f"record count: {count}."
                    )

                raw_records = self.runtime.load_records(descriptor)

                records = [
                    self._editable_from_raw(raw, index)
                    for index, raw in enumerate(raw_records)
                ]

                workspace = Workspace(
                    card_id=card_id,
                    array_name=array_name,
                    friendly_name=self.database.friendly(array_name),
                    factory_descriptor=self.runtime.factory_descriptors[card_id],
                    attach_descriptor=self.runtime.attach_descriptors[card_id],
                    records=records,
                )
                self.workspaces[card_id] = workspace

            self.current_card_id = card_id
            self.current_workspace = self.workspaces[card_id]
            self._refresh_editor()

            descriptor = self.runtime.read_descriptor(card_id)
            count, pointer = self.runtime.unpack_descriptor(descriptor)
            self.status_var.set(
                f"Loaded card 0x{card_id:02X}: "
                f"{count} record(s) at 0x{pointer:08X}."
            )
        finally:
            self.card_loading = False

    def _editable_from_raw(
        self,
        raw: bytes,
        index: int,
    ) -> EditableButton:
        match = self.library_signature.get(raw[2:])

        if match:
            label = match.display_name
            source_key = match.key
        else:
            label = (
                f"Live record {index + 1} | "
                f"Icon 0x{get_record_field(raw, 'icon_id'):04X} | "
                f"Action 0x{get_record_field(raw, 'action_callback'):08X}"
            )
            source_key = ""

        return EditableButton.create(
            raw,
            label,
            source_key,
        )

    def _refresh_editor(
        self,
        preserve_selection: Optional[list[str]] = None,
    ) -> None:
        workspace = self.current_workspace

        for slot, listbox in self.slot_lists.items():
            listbox.delete(0, tk.END)
            self.slot_uid_maps[slot] = []
            if slot in self.slot_frames:
                self.slot_frames[slot].configure(
                    text=f"Panel Slot {slot}"
                )

        self.records_tree.delete(
            *self.records_tree.get_children()
        )

        if not workspace:
            self.current_card_var.set("No card selected")
            self.card_count_var.set("")
            self._clear_inspector()
            return

        dirty_text = " *UNAPPLIED*" if workspace.dirty else ""
        self.current_card_var.set(
            f"Card 0x{workspace.card_id:02X} — "
            f"{workspace.friendly_name} [{workspace.array_name}]"
            f"{dirty_text}"
        )

        descriptor = self.runtime.read_descriptor(workspace.card_id)
        live_count, live_pointer = self.runtime.unpack_descriptor(
            descriptor
        )
        self.card_count_var.set(
            f"Workspace {len(workspace.records)} records | "
            f"Live {live_count} @ 0x{live_pointer:08X}"
        )

        for index, record in enumerate(workspace.records):
            slot = get_record_field(record.raw, "panel_slot")
            icon = get_record_field(record.raw, "icon_id")
            action = get_record_field(
                record.raw,
                "action_callback",
            )
            parameter = get_record_field(
                record.raw,
                "action_parameter",
            )

            action_name, parameter_name = self._metadata_names(
                record
            )

            self.records_tree.insert(
                "",
                "end",
                iid=record.uid,
                values=(
                    index + 1,
                    slot,
                    f"0x{icon:04X}",
                    action_name or f"0x{action:08X}",
                    parameter_name or f"0x{parameter:02X}",
                    record.label,
                ),
            )

            if slot in self.slot_lists:
                display = (
                    f"{index + 1:02d}  "
                    f"I:{icon:04X}  "
                    f"{action_name or action:>12}  "
                    f"{parameter_name or parameter}"
                )
                self.slot_lists[slot].insert(tk.END, display)
                self.slot_uid_maps[slot].append(record.uid)

        slot_groups: dict[int, list[EditableButton]] = {}
        for record in workspace.records:
            slot_groups.setdefault(
                get_record_field(record.raw, "panel_slot"),
                [],
            ).append(record)

        unsafe_slots = {
            int(issue.split()[1])
            for issue in self._duplicate_slot_issues(workspace)
        }

        for slot, frame in self.slot_frames.items():
            count = len(slot_groups.get(slot, []))
            if slot in unsafe_slots:
                frame.configure(
                    text=f"Panel Slot {slot} — {count} records ⚠"
                )
            elif count > 1:
                frame.configure(
                    text=f"Panel Slot {slot} — {count} conditional"
                )
            elif count == 1:
                frame.configure(
                    text=f"Panel Slot {slot} — occupied"
                )
            else:
                frame.configure(text=f"Panel Slot {slot}")

        if preserve_selection:
            valid = [
                uid
                for uid in preserve_selection
                if self.records_tree.exists(uid)
            ]
            if valid:
                self.records_tree.selection_set(valid)
                self.records_tree.focus(valid[0])
                self.records_tree.see(valid[0])
                self._record_selected()
                return

        children = self.records_tree.get_children()
        if children:
            self.records_tree.selection_set(children[0])
            self.records_tree.focus(children[0])
            self._record_selected()
        else:
            self._clear_inspector()

        self._update_current_card_tree_row()

    def _update_current_card_tree_row(self) -> None:
        workspace = self.current_workspace
        if not workspace or not hasattr(self, "card_tree"):
            return

        iid = str(workspace.card_id)
        if not self.card_tree.exists(iid):
            return

        faction = self.database.faction(workspace.array_name)
        text = workspace.friendly_name
        if workspace.dirty:
            text += " *"

        try:
            descriptor = self.runtime.read_descriptor(
                workspace.card_id
            )
            live_count, _pointer = self.runtime.unpack_descriptor(
                descriptor
            )
        except Exception:
            live_count = len(workspace.records)

        self.card_tree.item(
            iid,
            text=text,
            values=(
                f"{workspace.card_id:02X}",
                faction,
                live_count,
            ),
        )

    def _metadata_names(
        self,
        record: EditableButton,
    ) -> tuple[str, str]:
        item = self.library.get(record.source_key)
        if not item:
            item = self.library_signature.get(record.raw[2:])
        if not item:
            return "", ""
        return item.action_name, item.parameter_name

    def _selected_uids(self) -> list[str]:
        return list(self.records_tree.selection())

    def _selected_records(self) -> list[EditableButton]:
        workspace = self.current_workspace
        if not workspace:
            return []

        wanted = set(self._selected_uids())
        return [
            record
            for record in workspace.records
            if record.uid in wanted
        ]

    def _record_by_uid(
        self,
        uid: str,
    ) -> Optional[EditableButton]:
        workspace = self.current_workspace
        if not workspace:
            return None

        for record in workspace.records:
            if record.uid == uid:
                return record
        return None

    def _record_selected(self, _event=None) -> None:
        selection = self.records_tree.selection()
        if not selection:
            self._clear_inspector()
            return

        record = self._record_by_uid(selection[0])
        if not record:
            self._clear_inspector()
            return

        self.inspector_label_var.set(record.label)
        self.inspector_notes_var.set(record.notes)

        for name, _label, _offset, _fmt in backend.FIELD_LAYOUT:
            value = get_record_field(record.raw, name)
            self.field_vars[name].set(f"0x{value:X}")

    def _slot_selected(
        self,
        _event,
        slot: int,
    ) -> None:
        listbox = self.slot_lists[slot]
        selection = listbox.curselection()
        if not selection:
            return

        index = selection[0]
        uids = self.slot_uid_maps[slot]
        if index >= len(uids):
            return

        uid = uids[index]
        if self.records_tree.exists(uid):
            self.records_tree.selection_set(uid)
            self.records_tree.focus(uid)
            self.records_tree.see(uid)
            self._record_selected()

    def _clear_inspector(self) -> None:
        self.inspector_label_var.set("")
        self.inspector_notes_var.set("")
        for variable in self.field_vars.values():
            variable.set("")

    def focus_inspector(self) -> None:
        selection = self.records_tree.selection()
        if selection:
            self.inspector_label_var.set(
                self.inspector_label_var.get()
            )

    def _push_undo(self) -> None:
        workspace = self.current_workspace
        if not workspace:
            return

        workspace.undo_stack.append(workspace.snapshot())
        if len(workspace.undo_stack) > MAX_UNDO:
            workspace.undo_stack.pop(0)
        workspace.redo_stack.clear()

    def _mark_dirty(self) -> None:
        if not self.current_workspace:
            return

        self.current_workspace.dirty = True
        self._refresh_editor(
            preserve_selection=self._selected_uids(),
        )

        if self.auto_apply_var.get():
            self.apply_current_card()

    def undo(self) -> None:
        workspace = self.current_workspace
        if not workspace or not workspace.undo_stack:
            return

        workspace.redo_stack.append(workspace.snapshot())
        snapshot = workspace.undo_stack.pop()
        workspace.restore_snapshot(snapshot)
        workspace.dirty = True
        self._refresh_editor()

    def redo(self) -> None:
        workspace = self.current_workspace
        if not workspace or not workspace.redo_stack:
            return

        workspace.undo_stack.append(workspace.snapshot())
        snapshot = workspace.redo_stack.pop()
        workspace.restore_snapshot(snapshot)
        workspace.dirty = True
        self._refresh_editor()

    def _records_in_slot(
        self,
        workspace: Workspace,
        slot: int,
        *,
        exclude_uid: str = "",
    ) -> list[EditableButton]:
        return [
            record
            for record in workspace.records
            if (
                get_record_field(record.raw, "panel_slot") == slot
                and record.uid != exclude_uid
            )
        ]

    def _normalize_workspace_order(
        self,
        workspace: Workspace,
    ) -> bool:
        """Stable-sort by slot; preserves ordering inside a conditional group."""
        before = [record.uid for record in workspace.records]
        workspace.records.sort(
            key=lambda record: get_record_field(
                record.raw,
                "panel_slot",
            )
        )
        return before != [record.uid for record in workspace.records]

    def _duplicate_slot_issues(
        self,
        workspace: Workspace,
    ) -> list[str]:
        groups: dict[int, list[EditableButton]] = {}

        for record in workspace.records:
            slot = get_record_field(record.raw, "panel_slot")
            groups.setdefault(slot, []).append(record)

        issues: list[str] = []

        for slot, records in sorted(groups.items()):
            if len(records) < 2:
                continue

            signature = tuple(
                sorted(
                    self._visibility_signature(record.raw)
                    for record in records
                )
            )

            if signature in self.safe_duplicate_signatures:
                continue

            names = ", ".join(record.label for record in records)
            visibility_text = ", ".join(
                (
                    f"0x{callback:08X}/0x{parameter:02X}"
                )
                for callback, parameter in signature
            )
            issues.append(
                f"Slot {slot} has {len(records)} records that are not a "
                f"confirmed conditional group:\n"
                f"  {names}\n"
                f"  visibility callback/parameter: {visibility_text}"
            )

        return issues

    def _validate_workspace_layout(
        self,
        workspace: Workspace,
        *,
        interactive: bool,
    ) -> None:
        for record in workspace.records:
            if len(record.raw) != RECORD_SIZE:
                raise RuntimeError(
                    "Every button must be exactly 24 bytes."
                )

            slot = get_record_field(
                record.raw,
                "panel_slot",
            )
            if slot > 8:
                raise RuntimeError(
                    f"Button '{record.label}' uses panel slot {slot}. "
                    "Valid visible slots are 0 through 8."
                )

        # Confirmed factory arrays are ordered by panel slot. Preserve order
        # inside each duplicate/conditional group.
        self._normalize_workspace_order(workspace)

        issues = self._duplicate_slot_issues(workspace)
        if not issues:
            return

        details = "\n\n".join(issues)

        if not self.allow_unsafe_duplicates_var.get():
            raise RuntimeError(
                "CRASH GUARD BLOCKED THIS CARD.\n\n"
                "The game can crash when two ordinary visible buttons occupy "
                "the same slot. Replace/delete the existing slot button, or "
                "explicitly enable 'Allow unsafe duplicate slots' only for "
                "a verified conditional group.\n\n"
                + details
            )

        if interactive:
            proceed = messagebox.askyesno(
                APP_TITLE,
                "UNSAFE DUPLICATE SLOT GROUPS DETECTED\n\n"
                + details
                + "\n\nApply anyway? This can crash Warcraft II.",
                icon="warning",
            )
            if not proceed:
                raise RuntimeError("Apply cancelled by crash guard.")

    def _resolve_occupied_slot(
        self,
        workspace: Workspace,
        slot: int,
        label: str,
        *,
        exclude_uid: str = "",
    ) -> str:
        existing = self._records_in_slot(
            workspace,
            slot,
            exclude_uid=exclude_uid,
        )
        if not existing:
            return "add"

        mode = self.occupied_slot_mode_var.get()

        if mode == "Replace occupied slot":
            return "replace"
        if mode == "Add conditional duplicate":
            return "add"

        existing_text = "\n".join(
            f"• {record.label}"
            for record in existing
        )
        answer = messagebox.askyesnocancel(
            APP_TITLE,
            f"Panel slot {slot} is already occupied by:\n\n"
            f"{existing_text}\n\n"
            f"New button:\n• {label}\n\n"
            "YES = replace the existing slot safely\n"
            "NO = add as an advanced conditional duplicate\n"
            "CANCEL = do nothing",
            icon="warning",
        )

        if answer is None:
            return "cancel"
        return "replace" if answer else "add"

    def _insert_record_in_slot(
        self,
        workspace: Workspace,
        record: EditableButton,
        slot: int,
        *,
        action: str,
    ) -> None:
        record.raw = set_record_field(
            record.raw,
            "panel_slot",
            slot,
        )

        existing = self._records_in_slot(workspace, slot)

        if action == "replace" and existing:
            first_index = min(
                workspace.records.index(item)
                for item in existing
            )
            existing_uids = {item.uid for item in existing}
            workspace.records = [
                item
                for item in workspace.records
                if item.uid not in existing_uids
            ]
            workspace.records.insert(first_index, record)
        else:
            workspace.records.append(record)

        self._normalize_workspace_order(workspace)

    def normalize_current_card(self) -> None:
        workspace = self.current_workspace
        if not workspace:
            return

        self._push_undo()
        changed = self._normalize_workspace_order(workspace)
        if changed:
            workspace.dirty = True
        self._refresh_editor()
        self.status_var.set(
            "Card records normalized by panel slot."
            if changed
            else "Card was already ordered by panel slot."
        )

    def copy_selected(self) -> None:
        records = self._selected_records()
        if not records:
            return

        payload = {
            "format": BUTTON_CLIPBOARD_FORMAT,
            "version": 1,
            "records": [record.serialize() for record in records],
        }
        text = json.dumps(payload)

        self.button_clipboard = payload["records"]
        self.clipboard_clear()
        self.clipboard_append(text)

        self.status_var.set(
            f"Copied {len(records)} button record(s)."
        )

    def cut_selected(self) -> None:
        if not self._selected_records():
            return
        self.copy_selected()
        self.delete_selected()

    def _clipboard_payload(self) -> Optional[dict[str, Any]]:
        try:
            text = self.clipboard_get()
            payload = json.loads(text)
            if isinstance(payload, dict):
                return payload
        except Exception:
            pass

        if self.button_clipboard:
            return {
                "format": BUTTON_CLIPBOARD_FORMAT,
                "version": 1,
                "records": self.button_clipboard,
            }
        if self.card_clipboard:
            return {
                "format": CARD_CLIPBOARD_FORMAT,
                "version": 1,
                "records": self.card_clipboard,
            }
        return None

    def paste_add(self) -> None:
        """Add copied buttons without deleting anything already on the card.

        V3.3 incorrectly reused the occupied-slot replacement policy here.
        Paste Add must never remove an existing button. When the copied slot is
        occupied, V3.4 moves the pasted button to the next empty visible slot.
        """
        workspace = self.current_workspace
        if not workspace:
            return

        payload = self._clipboard_payload()
        if not payload:
            return

        records_data = payload.get("records", [])
        if not isinstance(records_data, list):
            return

        incoming = [
            EditableButton.deserialize(item)
            for item in records_data
        ]
        for record in incoming:
            record.uid = uuid.uuid4().hex

        occupied = {
            get_record_field(record.raw, "panel_slot")
            for record in workspace.records
            if 0 <= get_record_field(record.raw, "panel_slot") <= 8
        }

        placements: list[tuple[EditableButton, int, int]] = []

        for record in incoming:
            requested_slot = get_record_field(
                record.raw,
                "panel_slot",
            )

            if 0 <= requested_slot <= 8 and requested_slot not in occupied:
                actual_slot = requested_slot
            else:
                actual_slot = next(
                    (
                        slot
                        for slot in range(9)
                        if slot not in occupied
                    ),
                    -1,
                )

            if actual_slot < 0:
                messagebox.showwarning(
                    APP_TITLE,
                    "Paste Add did not change the card.\n\n"
                    "All nine visible panel slots are already occupied. "
                    "Paste Add never deletes an existing button in v3.4.\n\n"
                    "Move or delete a button first, or use Paste Replace "
                    "when replacement is intentional.",
                )
                return

            placements.append(
                (record, requested_slot, actual_slot)
            )
            occupied.add(actual_slot)

        self._push_undo()
        new_uids: list[str] = []
        moved_messages: list[str] = []

        for record, requested_slot, actual_slot in placements:
            if requested_slot != actual_slot:
                record.raw = set_record_field(
                    record.raw,
                    "panel_slot",
                    actual_slot,
                )
                moved_messages.append(
                    f"{record.label}: slot {requested_slot} → slot {actual_slot}"
                )

            workspace.records.append(record)
            new_uids.append(record.uid)

        self._normalize_workspace_order(workspace)
        workspace.dirty = True
        self._refresh_editor(preserve_selection=new_uids)

        if moved_messages:
            self.status_var.set(
                "Pasted without replacing existing buttons. "
                + "; ".join(moved_messages)
            )
        else:
            self.status_var.set(
                f"Added {len(incoming)} copied button(s) without replacement."
            )

        if self.auto_apply_var.get():
            self.apply_current_card()

    def paste_replace(self) -> None:
        workspace = self.current_workspace
        targets = self._selected_records()
        payload = self._clipboard_payload()

        if not workspace or not targets or not payload:
            return

        source_data = payload.get("records", [])
        if not source_data:
            return

        sources = [
            EditableButton.deserialize(item)
            for item in source_data
        ]

        self._push_undo()

        if len(sources) == 1:
            source_records = sources * len(targets)
        elif len(sources) == len(targets):
            source_records = sources
        else:
            messagebox.showwarning(
                APP_TITLE,
                "Paste Replace requires one source button or the same "
                "number of source and target buttons.",
            )
            workspace.undo_stack.pop()
            return

        target_uids = []
        for target, source in zip(targets, source_records):
            target.raw = functional_copy(source.raw, target.raw)
            target.label = source.label
            target.source_key = source.source_key
            target.notes = source.notes
            target_uids.append(target.uid)

        workspace.dirty = True
        self._refresh_editor(preserve_selection=target_uids)

        if self.auto_apply_var.get():
            self.apply_current_card()

    def copy_entire_card(self) -> None:
        workspace = self.current_workspace
        if not workspace:
            return

        payload = {
            "format": CARD_CLIPBOARD_FORMAT,
            "version": 1,
            "source_card_id": workspace.card_id,
            "source_card": workspace.friendly_name,
            "records": workspace.snapshot(),
        }

        self.card_clipboard = payload["records"]
        text = json.dumps(payload)
        self.clipboard_clear()
        self.clipboard_append(text)
        self.status_var.set(
            f"Copied all {len(workspace.records)} buttons from "
            f"card 0x{workspace.card_id:02X}."
        )

    def paste_entire_card(self) -> None:
        workspace = self.current_workspace
        payload = self._clipboard_payload()

        if not workspace or not payload:
            return

        records_data = payload.get("records")
        if not isinstance(records_data, list):
            return

        if not messagebox.askyesno(
            APP_TITLE,
            f"Replace every button in card 0x{workspace.card_id:02X} "
            f"with {len(records_data)} pasted button(s)?",
        ):
            return

        self._push_undo()
        workspace.records = [
            EditableButton.deserialize(item)
            for item in records_data
        ]

        for record in workspace.records:
            record.uid = uuid.uuid4().hex

        self._normalize_workspace_order(workspace)
        workspace.dirty = True
        self._refresh_editor()

        if self.auto_apply_var.get():
            self.apply_current_card()

    def duplicate_selected(self) -> None:
        workspace = self.current_workspace
        selected = self._selected_records()
        if not workspace or not selected:
            return

        self._push_undo()
        new_uids = []

        for source in selected:
            index = workspace.records.index(source)
            clone = source.clone()
            workspace.records.insert(index + 1, clone)
            new_uids.append(clone.uid)

        workspace.dirty = True
        self._refresh_editor(preserve_selection=new_uids)

        if self.auto_apply_var.get():
            self.apply_current_card()

    def delete_selected(self) -> None:
        workspace = self.current_workspace
        selected = self._selected_records()
        if not workspace or not selected:
            return

        self._push_undo()
        selected_uids = {record.uid for record in selected}
        workspace.records = [
            record
            for record in workspace.records
            if record.uid not in selected_uids
        ]
        workspace.dirty = True
        self._refresh_editor()

        if self.auto_apply_var.get():
            self.apply_current_card()

    def move_selected(self, direction: int) -> None:
        workspace = self.current_workspace
        selected = self._selected_records()
        if not workspace or not selected:
            return

        self._push_undo()
        selected_uids = {record.uid for record in selected}

        if direction < 0:
            for index in range(1, len(workspace.records)):
                if (
                    workspace.records[index].uid in selected_uids
                    and workspace.records[index - 1].uid not in selected_uids
                ):
                    workspace.records[index - 1], workspace.records[index] = (
                        workspace.records[index],
                        workspace.records[index - 1],
                    )
        else:
            for index in range(len(workspace.records) - 2, -1, -1):
                if (
                    workspace.records[index].uid in selected_uids
                    and workspace.records[index + 1].uid not in selected_uids
                ):
                    workspace.records[index], workspace.records[index + 1] = (
                        workspace.records[index + 1],
                        workspace.records[index],
                    )

        workspace.dirty = True
        self._refresh_editor(
            preserve_selection=list(selected_uids),
        )

    def add_empty_record(self) -> None:
        workspace = self.current_workspace
        if not workspace:
            return

        occupied = {
            get_record_field(record.raw, "panel_slot")
            for record in workspace.records
        }
        slot = next(
            (candidate for candidate in range(9) if candidate not in occupied),
            8,
        )

        action = self._resolve_occupied_slot(
            workspace,
            slot,
            "New empty record",
        )
        if action == "cancel":
            return

        self._push_undo()

        raw = bytearray(RECORD_SIZE)
        struct.pack_into("<H", raw, 0, slot)
        record = EditableButton.create(
            bytes(raw),
            "New empty record",
        )
        self._insert_record_in_slot(
            workspace,
            record,
            slot,
            action=action,
        )
        workspace.dirty = True
        self._refresh_editor(
            preserve_selection=[record.uid],
        )

    def add_library_selection(
        self,
        slot_override: Optional[int] = None,
    ) -> None:
        workspace = self.current_workspace
        selection = self.library_tree.selection()

        if not workspace:
            messagebox.showwarning(
                APP_TITLE,
                "Select a target card first.",
            )
            return
        if not selection:
            return

        item = self.library.get(selection[0])
        if not item:
            return

        slot = (
            slot_override
            if slot_override is not None
            else item.slot
        )

        action = self._resolve_occupied_slot(
            workspace,
            slot,
            item.display_name,
        )
        if action == "cancel":
            return

        raw = set_record_field(
            item.raw,
            "panel_slot",
            slot,
        )

        self._push_undo()
        record = EditableButton.create(
            raw,
            item.display_name,
            item.key,
        )
        self._insert_record_in_slot(
            workspace,
            record,
            slot,
            action=action,
        )
        workspace.dirty = True
        self._refresh_editor(
            preserve_selection=[record.uid],
        )

        if action == "replace":
            self.status_var.set(
                f"Replaced the existing button group in slot {slot} "
                f"with {item.display_name}."
            )
        else:
            self.status_var.set(
                f"Added {item.display_name} to slot {slot}. "
                "Crash Guard will validate duplicate slots before apply."
            )

        if self.auto_apply_var.get():
            self.apply_current_card()

    def replace_from_library(self) -> None:
        targets = self._selected_records()
        selection = self.library_tree.selection()

        if not targets or not selection:
            return

        item = self.library.get(selection[0])
        if not item:
            return

        self._push_undo()
        target_uids = []

        for target in targets:
            target.raw = functional_copy(item.raw, target.raw)
            target.label = item.display_name
            target.source_key = item.key
            target_uids.append(target.uid)

        self.current_workspace.dirty = True
        self._refresh_editor(
            preserve_selection=target_uids,
        )

        if self.auto_apply_var.get():
            self.apply_current_card()

    def apply_inspector(self) -> None:
        workspace = self.current_workspace
        selection = self.records_tree.selection()

        if not workspace or not selection:
            return

        record = self._record_by_uid(selection[0])
        if not record:
            return

        try:
            updated = record.raw
            for name, _label, _offset, _fmt in backend.FIELD_LAYOUT:
                value = parse_int(self.field_vars[name].get())
                updated = set_record_field(updated, name, value)
        except Exception as exc:
            messagebox.showerror(APP_TITLE, str(exc))
            return

        self._push_undo()
        record.raw = updated
        record.label = (
            self.inspector_label_var.get().strip()
            or record.label
        )
        record.notes = self.inspector_notes_var.get().strip()
        workspace.dirty = True
        self._refresh_editor(
            preserve_selection=[record.uid],
        )

        if self.auto_apply_var.get():
            self.apply_current_card()

    def apply_current_card(self) -> None:
        workspace = self.current_workspace
        if not workspace:
            return

        try:
            self._validate_workspace_layout(
                workspace,
                interactive=True,
            )

            count, allocation = self.runtime.apply(
                workspace.card_id,
                workspace.records,
            )
            workspace.allocation = allocation
            workspace.dirty = False

            compatibility_enabled = False
            if (
                self.auto_compat_var.get()
                and self._workspace_has_training(workspace)
            ):
                compatibility_enabled = self.enable_compatibility(
                    quiet=True,
                )

            self._refresh_editor()
            self.refresh_compatibility()

            message = (
                f"Applied card 0x{workspace.card_id:02X} with "
                f"{count} button record(s)"
            )
            if allocation:
                message += f" at 0x{allocation:08X}"
            if compatibility_enabled:
                message += " and enabled unit compatibility"
            message += (
                ". Select another game object, then reselect the edited "
                "unit/building to redraw its command card."
            )

            self.status_var.set(message)
        except Exception as exc:
            messagebox.showerror(APP_TITLE, str(exc))

    def apply_all_dirty(self) -> None:
        dirty = [
            workspace
            for workspace in self.workspaces.values()
            if workspace.dirty
        ]
        if not dirty:
            return

        failures = []
        applied = 0
        current = self.current_workspace

        for workspace in dirty:
            try:
                self._validate_workspace_layout(
                    workspace,
                    interactive=False,
                )
                self.runtime.apply(
                    workspace.card_id,
                    workspace.records,
                )
                workspace.dirty = False
                applied += 1
            except Exception as exc:
                failures.append(
                    f"0x{workspace.card_id:02X}: {exc}"
                )

        if (
            self.auto_compat_var.get()
            and any(
                self._workspace_has_training(workspace)
                for workspace in dirty
            )
        ):
            self.enable_compatibility(quiet=True)

        self.current_workspace = current
        self._refresh_editor()

        message = f"Applied {applied}/{len(dirty)} dirty card(s)."
        if failures:
            message += "\n\n" + "\n".join(failures)
            messagebox.showwarning(APP_TITLE, message)
        self.status_var.set(message)

    def _workspace_has_training(
        self,
        workspace: Workspace,
    ) -> bool:
        for record in workspace.records:
            action = get_record_field(
                record.raw,
                "action_callback",
            )
            if action in self.training_action_pointers:
                return True
        return False

    def restore_current_factory(self) -> None:
        workspace = self.current_workspace
        if not workspace:
            return

        if not messagebox.askyesno(
            APP_TITLE,
            f"Restore card 0x{workspace.card_id:02X} to its confirmed "
            "factory descriptor and discard staged edits?",
        ):
            return

        try:
            self.runtime.restore_factory(workspace.card_id)
            self.workspaces.pop(workspace.card_id, None)
            card_id = workspace.card_id
            self.current_workspace = None
            self.current_card_id = None
            self.load_card(card_id)
            self._populate_card_tree()
            self.status_var.set(
                f"Restored card 0x{card_id:02X} to the factory card."
            )
        except Exception as exc:
            messagebox.showerror(APP_TITLE, str(exc))

    def restore_all_factory(self) -> None:
        if not self.process.handle:
            return

        if not messagebox.askyesno(
            APP_TITLE,
            "Restore every confirmed card descriptor and the strict "
            "unit producer check?",
        ):
            return

        failures = []
        restored = 0

        for card_id in range(self.runtime.card_count):
            try:
                self.runtime.restore_factory(card_id)
                restored += 1
            except Exception as exc:
                failures.append(f"0x{card_id:02X}: {exc}")

        self.disable_compatibility(quiet=True)
        self.workspaces.clear()
        self.current_workspace = None
        self.current_card_id = None
        self._refresh_editor()
        self._populate_card_tree()

        message = f"Restored {restored} card descriptor(s)."
        if failures:
            message += "\n\n" + "\n".join(failures)
            messagebox.showwarning(APP_TITLE, message)
        self.status_var.set(message)

    def refresh_compatibility(self) -> None:
        if not self.process.handle:
            self.compatibility_var.set(
                "Unit compatibility: not attached"
            )
            return

        raw = self.process.read(
            self.process.base
            + PRODUCER_MISMATCH_BRANCH_RVA,
            2,
        )

        if raw == PRODUCER_MISMATCH_PATCH:
            self.compatibility_var.set(
                "Unit compatibility: ENABLED "
                "(producer mismatch branch is NOP NOP)"
            )
        elif raw == PRODUCER_MISMATCH_ORIGINAL:
            self.compatibility_var.set(
                "Unit compatibility: strict original check"
            )
        else:
            self.compatibility_var.set(
                f"Unit compatibility: unexpected bytes {raw.hex(' ').upper()}"
            )

    def enable_compatibility(
        self,
        quiet: bool = False,
    ) -> bool:
        try:
            if not self.process.handle:
                if quiet:
                    return False
                raise RuntimeError("Attach first.")

            address = (
                self.process.base
                + PRODUCER_MISMATCH_BRANCH_RVA
            )
            current = self.process.read(address, 2)

            if current == PRODUCER_MISMATCH_PATCH:
                self.refresh_compatibility()
                return True

            if current != PRODUCER_MISMATCH_ORIGINAL:
                raise RuntimeError(
                    "The confirmed producer mismatch branch contains "
                    f"unexpected bytes: {current.hex(' ').upper()}."
                )

            if not self.process.write_protected(
                address,
                PRODUCER_MISMATCH_PATCH,
            ):
                raise RuntimeError(
                    "Could not enable unit compatibility."
                )

            if self.process.read(address, 2) != PRODUCER_MISMATCH_PATCH:
                raise RuntimeError(
                    "Unit compatibility patch failed verification."
                )

            self.refresh_compatibility()
            if not quiet:
                self.status_var.set(
                    "Unit cross-training compatibility enabled."
                )
            return True
        except Exception as exc:
            if not quiet:
                messagebox.showerror(APP_TITLE, str(exc))
            return False

    def disable_compatibility(
        self,
        quiet: bool = False,
    ) -> bool:
        try:
            if not self.process.handle:
                if quiet:
                    return False
                raise RuntimeError("Attach first.")

            address = (
                self.process.base
                + PRODUCER_MISMATCH_BRANCH_RVA
            )

            if not self.process.write_protected(
                address,
                PRODUCER_MISMATCH_ORIGINAL,
            ):
                raise RuntimeError(
                    "Could not restore the strict producer check."
                )

            if self.process.read(address, 2) != PRODUCER_MISMATCH_ORIGINAL:
                raise RuntimeError(
                    "Strict producer check failed verification."
                )

            self.refresh_compatibility()
            if not quiet:
                self.status_var.set(
                    "Strict unit producer validation restored."
                )
            return True
        except Exception as exc:
            if not quiet:
                messagebox.showerror(APP_TITLE, str(exc))
            return False

    def save_project(self) -> None:
        if not self.workspaces:
            return

        filename = filedialog.asksaveasfilename(
            title="Save Command Card Project",
            defaultextension=".json",
            filetypes=[("JSON project", "*.json")],
        )
        if not filename:
            return

        data = {
            "format": PROJECT_FORMAT,
            "version": 1,
            "cards": {
                str(card_id): {
                    "array_name": workspace.array_name,
                    "friendly_name": workspace.friendly_name,
                    "records": workspace.snapshot(),
                }
                for card_id, workspace in self.workspaces.items()
            },
            "unit_compatibility": (
                self.process.read(
                    self.process.base
                    + PRODUCER_MISMATCH_BRANCH_RVA,
                    2,
                )
                == PRODUCER_MISMATCH_PATCH
                if self.process.handle
                else False
            ),
        }

        Path(filename).write_text(
            json.dumps(data, indent=2),
            encoding="utf-8",
        )
        self.status_var.set(f"Saved project: {filename}")

    def load_project(self) -> None:
        if not self.process.handle:
            messagebox.showwarning(
                APP_TITLE,
                "Attach before loading a project.",
            )
            return

        filename = filedialog.askopenfilename(
            title="Load Command Card Project",
            filetypes=[("JSON project", "*.json")],
        )
        if not filename:
            return

        try:
            data = json.loads(
                Path(filename).read_text(encoding="utf-8")
            )
            if data.get("format") != PROJECT_FORMAT:
                raise ValueError(
                    "This is not a Command Card Builder v3 project."
                )

            cards = data.get("cards", {})
            for card_id_text, card_data in cards.items():
                card_id = int(card_id_text)
                if not 0 <= card_id < self.runtime.card_count:
                    continue

                descriptor = self.runtime.read_descriptor(card_id)
                array_name = self.runtime.card_names[card_id]
                workspace = Workspace(
                    card_id=card_id,
                    array_name=array_name,
                    friendly_name=self.database.friendly(array_name),
                    factory_descriptor=self.runtime.factory_descriptors[card_id],
                    attach_descriptor=self.runtime.attach_descriptors[card_id],
                    records=[
                        EditableButton.deserialize(item)
                        for item in card_data.get("records", [])
                    ],
                    dirty=True,
                )
                self.workspaces[card_id] = workspace

            if data.get("unit_compatibility"):
                self.enable_compatibility(quiet=True)

            if cards:
                first_id = int(next(iter(cards)))
                self.load_card(first_id)
                if self.card_tree.exists(str(first_id)):
                    self.card_tree.selection_set(str(first_id))
                    self.card_tree.focus(str(first_id))

            self.status_var.set(
                f"Loaded project: {filename}. Apply staged cards when ready."
            )
        except Exception as exc:
            messagebox.showerror(APP_TITLE, str(exc))

    def export_current_card(self) -> None:
        workspace = self.current_workspace
        if not workspace:
            return

        filename = filedialog.asksaveasfilename(
            title="Export Current Card",
            defaultextension=".json",
            filetypes=[("Card JSON", "*.json")],
        )
        if not filename:
            return

        data = {
            "format": CARD_CLIPBOARD_FORMAT,
            "version": 1,
            "card_id": workspace.card_id,
            "array_name": workspace.array_name,
            "friendly_name": workspace.friendly_name,
            "records": workspace.snapshot(),
        }
        Path(filename).write_text(
            json.dumps(data, indent=2),
            encoding="utf-8",
        )

    def import_current_card(self) -> None:
        workspace = self.current_workspace
        if not workspace:
            return

        filename = filedialog.askopenfilename(
            title="Import Card JSON",
            filetypes=[("Card JSON", "*.json")],
        )
        if not filename:
            return

        try:
            data = json.loads(
                Path(filename).read_text(encoding="utf-8")
            )
            records = data.get("records")
            if not isinstance(records, list):
                raise ValueError("The file contains no card records.")

            self._push_undo()
            workspace.records = [
                EditableButton.deserialize(item)
                for item in records
            ]
            for record in workspace.records:
                record.uid = uuid.uuid4().hex
            self._normalize_workspace_order(workspace)
            workspace.dirty = True
            self._refresh_editor()
        except Exception as exc:
            messagebox.showerror(APP_TITLE, str(exc))

    def _begin_library_drag(self, event) -> None:
        row = self.library_tree.identify_row(event.y)
        if not row:
            self.drag_payload = None
            return

        self.library_tree.selection_set(row)
        self.drag_payload = {
            "kind": "library",
            "key": row,
        }
        self.drag_started = False
        self.drag_origin = (event.x_root, event.y_root)

    def _begin_record_drag(self, event) -> None:
        row = self.records_tree.identify_row(event.y)
        if not row:
            self.drag_payload = None
            return

        if row not in self.records_tree.selection():
            self.records_tree.selection_set(row)

        self.drag_payload = {
            "kind": "record",
            "uid": row,
        }
        self.drag_started = False
        self.drag_origin = (event.x_root, event.y_root)

    def _begin_slot_drag(
        self,
        event,
        slot: int,
    ) -> None:
        listbox = self.slot_lists[slot]
        index = listbox.nearest(event.y)

        if index < 0 or index >= len(self.slot_uid_maps[slot]):
            self.drag_payload = None
            return

        uid = self.slot_uid_maps[slot][index]
        self.drag_payload = {
            "kind": "record",
            "uid": uid,
        }
        self.drag_started = False
        self.drag_origin = (event.x_root, event.y_root)

    def _drag_motion(self, event) -> None:
        if not self.drag_payload:
            return

        dx = abs(event.x_root - self.drag_origin[0])
        dy = abs(event.y_root - self.drag_origin[1])

        if not self.drag_started and dx + dy < 6:
            return

        self.drag_started = True

        if not self.drag_ghost:
            self.drag_ghost = tk.Toplevel(self)
            self.drag_ghost.overrideredirect(True)
            try:
                self.drag_ghost.attributes("-topmost", True)
                self.drag_ghost.attributes("-alpha", 0.88)
            except tk.TclError:
                pass

            label = ttk.Label(
                self.drag_ghost,
                text=self._drag_label(),
                padding=(8, 5),
                relief="solid",
            )
            label.pack()

        self.drag_ghost.geometry(
            f"+{event.x_root + 14}+{event.y_root + 14}"
        )

    def _drag_label(self) -> str:
        if not self.drag_payload:
            return ""

        if self.drag_payload["kind"] == "library":
            item = self.library.get(self.drag_payload["key"])
            return item.display_name if item else "Library button"

        record = self._record_by_uid(self.drag_payload["uid"])
        return record.label if record else "Card button"

    def _finish_drag(self, event) -> None:
        if self.drag_ghost:
            self.drag_ghost.destroy()
            self.drag_ghost = None

        payload = self.drag_payload
        was_drag = self.drag_started
        self.drag_payload = None
        self.drag_started = False

        if not payload or not was_drag:
            return

        target = self.winfo_containing(
            event.x_root,
            event.y_root,
        )
        slot = self._target_slot(target)

        if slot is not None:
            if payload["kind"] == "library":
                key = payload["key"]
                if self.library_tree.exists(key):
                    self.library_tree.selection_set(key)
                self.add_library_selection(slot_override=slot)
            else:
                self._move_record_to_slot(
                    payload["uid"],
                    slot,
                )
            return

        if self._is_descendant(
            target,
            self.records_tree,
        ):
            y = event.y_root - self.records_tree.winfo_rooty()
            target_uid = self.records_tree.identify_row(y)

            if payload["kind"] == "library":
                key = payload["key"]
                if self.library_tree.exists(key):
                    self.library_tree.selection_set(key)
                self.add_library_selection()
            elif target_uid:
                self._reorder_record(
                    payload["uid"],
                    target_uid,
                )

    def _target_slot(
        self,
        widget,
    ) -> Optional[int]:
        current = widget

        while current is not None:
            if hasattr(current, "_drop_slot"):
                return int(current._drop_slot)
            current = getattr(current, "master", None)

        return None

    @staticmethod
    def _is_descendant(widget, ancestor) -> bool:
        current = widget
        while current is not None:
            if current == ancestor:
                return True
            current = getattr(current, "master", None)
        return False

    def _move_record_to_slot(
        self,
        uid: str,
        slot: int,
    ) -> None:
        workspace = self.current_workspace
        record = self._record_by_uid(uid)

        if not workspace or not record:
            return

        current_slot = get_record_field(
            record.raw,
            "panel_slot",
        )
        if current_slot == slot:
            return

        action = self._resolve_occupied_slot(
            workspace,
            slot,
            record.label,
            exclude_uid=uid,
        )
        if action == "cancel":
            return

        self._push_undo()

        if action == "replace":
            occupants = self._records_in_slot(
                workspace,
                slot,
                exclude_uid=uid,
            )
            occupant_uids = {item.uid for item in occupants}
            workspace.records = [
                item
                for item in workspace.records
                if item.uid not in occupant_uids
            ]

        record.raw = set_record_field(
            record.raw,
            "panel_slot",
            slot,
        )
        self._normalize_workspace_order(workspace)
        workspace.dirty = True
        self._refresh_editor(
            preserve_selection=[uid],
        )

        if self.auto_apply_var.get():
            self.apply_current_card()

    def _reorder_record(
        self,
        source_uid: str,
        target_uid: str,
    ) -> None:
        workspace = self.current_workspace
        if not workspace or source_uid == target_uid:
            return

        source = self._record_by_uid(source_uid)
        target = self._record_by_uid(target_uid)
        if not source or not target:
            return

        self._push_undo()
        source_index = workspace.records.index(source)
        target_index = workspace.records.index(target)

        workspace.records.pop(source_index)
        if source_index < target_index:
            target_index -= 1
        workspace.records.insert(target_index, source)

        workspace.dirty = True
        self._refresh_editor(
            preserve_selection=[source_uid],
        )

    def close(self) -> None:
        self.attach_cancel_event.set()

        # Do not free active allocations here. The game descriptors point to
        # them and must remain valid until the user restores them or exits the game.
        self.process.close()
        self.destroy()


def main() -> None:
    if os.name != "nt":
        raise SystemExit(
            "Warcraft II Command Card Builder v3.4 runs only on Windows."
        )

    app = CommandCardBuilder()
    app.mainloop()


if __name__ == "__main__":
    main()
