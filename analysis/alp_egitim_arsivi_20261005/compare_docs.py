from pathlib import Path
import re

root = Path(__file__).parent / "extracted"
files = sorted(root.glob("*.txt"))

def normalized_lines(path: Path) -> set[str]:
    result = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = re.sub(r"^P\d+ \[[^]]+\] ", "", line).strip()
        line = re.sub(r"\s+", " ", line).casefold()
        if len(line) >= 10 and not line.startswith("#"):
            result.add(line)
    return result

sets = {path.name: normalized_lines(path) for path in files}
for left in files:
    for right in files:
        if left >= right:
            continue
        common = sets[left.name] & sets[right.name]
        print(f"{left.name} <> {right.name}: common={len(common)} left={len(sets[left.name])} right={len(sets[right.name])}")

flow = next(path for path in files if path.name.startswith("2-"))
detail = next(path for path in files if path.name.startswith("1-"))
unique = sorted(sets[flow.name] - sets[detail.name])
print("\nFLOW-ONLY LINES")
for line in unique:
    print(line)
