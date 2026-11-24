
from pathlib import Path

files = {
    "work_orders/services.py": [(1, 210)],
    "work_management/services.py": [(220, 360), (1050, 1110)],
    "preventive_maintenance/services.py": [(490, 560)],
    "maintenance/services.py": [(470, 515)],
    "work_management/views.py": [(230, 280)],
}

for filename, ranges in files.items():
    path = Path(filename)

    print("\n" + "=" * 80)
    print(f"FILE: {filename}")
    print("=" * 80)

    if not path.exists():
        print("FILE NOT FOUND")
        continue

    lines = path.read_text(encoding="utf-8").splitlines()

    for start, end in ranges:
        print(f"\n--- Lines {start} to {end} ---")

        for number in range(start, min(end, len(lines)) + 1):
            print(f"{number}: {lines[number - 1]}")
