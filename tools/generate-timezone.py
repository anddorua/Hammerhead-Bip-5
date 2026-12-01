"""Compile tzdb transitions for the supported lifetime of the watchface."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, TZPATH

zone = ZoneInfo("Europe/Bucharest")
start = datetime(2020, 1, 1, tzinfo=timezone.utc)
end = datetime(2051, 1, 1, tzinfo=timezone.utc)
hour = timedelta(hours=1)
version_file = next((Path(p) / "tzdata.zi" for p in TZPATH
                     if (Path(p) / "tzdata.zi").exists()), None)
version = version_file.read_text().splitlines()[0].removeprefix("# version ") if version_file else "unknown"

def offset_at(utc):
    return int(utc.astimezone(zone).utcoffset().total_seconds() // 60)

transitions = [(int(start.timestamp()), offset_at(start))]
previous = start
while previous < end:
    current = previous + hour
    offset = offset_at(current)
    if offset != transitions[-1][1]:
        low, high = int(previous.timestamp()), int(current.timestamp())
        while high - low > 1:
            mid = (low + high) // 2
            if offset_at(datetime.fromtimestamp(mid, timezone.utc)) == offset:
                high = mid
            else:
                low = mid
        transitions.append((high, offset))
    previous = current

out = Path(__file__).resolve().parents[1] / "watchface" / "bucharest-data.js"
rows = "\n".join(f"  [{utc}, {offset}]," for utc, offset in transitions)
out.write_text(f"// Generated from IANA tzdb {version}. UTC epoch seconds, UTC offset in minutes.\n"
               f"export const endUtcSeconds = {int(end.timestamp())}\n"
               f"export const transitions = [\n{rows}\n]\n")
