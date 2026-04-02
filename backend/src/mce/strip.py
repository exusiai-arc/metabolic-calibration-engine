"""Privacy preprocessor — strips Apple Health XML to only needed record types."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from lxml import etree

from mce.parser import RecordType

_KEPT_TYPES = {rt.value for rt in RecordType}


@dataclass
class StripSummary:
    original_records: int = 0
    kept_records: int = 0
    stripped_records: int = 0
    date_filtered_records: int = 0
    types_stripped: dict[str, int] = field(default_factory=dict)
    original_size_bytes: int = 0
    output_size_bytes: int = 0


def strip_health_export(
    input_path: str | Path,
    output_path: str | Path,
    keep_metadata: bool = False,
    start_date: str | None = None,
    end_date: str | None = None,
) -> StripSummary:
    """Strip an Apple Health XML export to only the 10 needed record types.

    Optionally filters records by date range (YYYY-MM-DD).
    Uses streaming lxml.etree.iterparse for constant memory.
    """
    input_path = Path(input_path)
    output_path = Path(output_path)
    summary = StripSummary()
    summary.original_size_bytes = input_path.stat().st_size

    # Build output tree
    root = etree.Element("HealthData")

    # First pass: extract Me element and ExportDate
    for _event, elem in etree.iterparse(str(input_path), events=("end",)):
        tag = elem.tag
        if tag == "ExportDate":
            root.append(_copy_element(elem))
            elem.clear()
        elif tag == "Me":
            me_copy = _copy_element(elem)
            if not keep_metadata:
                _strip_device_info(me_copy)
            root.append(me_copy)
            elem.clear()
        elif tag in ("ClinicalRecord", "Workout", "ActivitySummary", "Correlation"):
            elem.clear()
        elif tag == "Record":
            break
        else:
            elem.clear()

    # Second pass: filter records by type and optionally by date
    for _event, elem in etree.iterparse(str(input_path), events=("end",), tag="Record"):
        summary.original_records += 1
        rec_type = elem.get("type", "")

        if rec_type not in _KEPT_TYPES:
            summary.stripped_records += 1
            summary.types_stripped[rec_type] = summary.types_stripped.get(rec_type, 0) + 1
            elem.clear()
            continue

        # Date range filtering — extract YYYY-MM-DD prefix from startDate
        if start_date is not None or end_date is not None:
            start_attr = elem.get("startDate", "")
            day_str = start_attr[:10] if len(start_attr) >= 10 else ""
            if day_str:
                if start_date and day_str < start_date:
                    summary.date_filtered_records += 1
                    elem.clear()
                    continue
                if end_date and day_str > end_date:
                    summary.date_filtered_records += 1
                    elem.clear()
                    continue

        summary.kept_records += 1
        rec_copy = _copy_element(elem)
        if not keep_metadata:
            _strip_device_info(rec_copy)
        root.append(rec_copy)
        elem.clear()

    # Write output
    tree = etree.ElementTree(root)
    tree.write(
        str(output_path),
        xml_declaration=True,
        encoding="UTF-8",
        pretty_print=True,
    )
    summary.output_size_bytes = output_path.stat().st_size

    return summary


def _copy_element(elem: etree._Element) -> etree._Element:
    """Shallow-copy an element with its attributes but no children."""
    new = etree.Element(elem.tag, attrib=dict(elem.attrib))
    new.text = elem.text
    new.tail = elem.tail
    return new


def _strip_device_info(elem: etree._Element) -> None:
    """Remove device serial numbers from sourceName and device attributes."""
    for attr in ("sourceName", "device"):
        val = elem.get(attr)
        if val and ("serial" in val.lower() or "<<" in val):
            elem.set(attr, "[redacted]")
