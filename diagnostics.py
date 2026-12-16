"""Print the shortcut bar state for a useful bug report."""

from . import config


def state():
    records = config.load_shortcuts()
    return {
        "shortcuts": len(records),
        "python": sum(record["kind"] == config.KIND_PYTHON for record in records),
        "mel": sum(record["kind"] == config.KIND_MEL for record in records),
        "learned_controls": {record["label"]: record["workspace_control"]
                             for record in records if record["workspace_control"]},
        "shortcuts_file": config.SHORTCUTS_FILE,
    }


def report():
    data = state()
    lines = [
        "Maya Quickbar",
        f"  buttons saved              {data['shortcuts']}",
        f"  Python buttons             {data['python']}",
        f"  MEL buttons                {data['mel']}",
        f"  presets file               {data['shortcuts_file']}",
    ]
    if data["learned_controls"]:
        lines.append("  panels learned so far:")
        lines.extend(f"    {label:<28} {control}"
                     for label, control in sorted(data["learned_controls"].items()))
    print("\n".join(lines))
    return data
