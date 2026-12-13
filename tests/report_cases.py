"""Run on a disposable guest with dpkg. These cases do not change the OS."""

from fleet_model import assessment
from observer_probe import newer

for running, next_image in (
    ("6.8.0-9-generic", "6.8.0-10-generic"),
    ("6.12.9+deb13-arm64", "6.12.10+deb13-arm64"),
):
    installed = [running, next_image]
    facts = {
        "running": running,
        "installed": installed,
        "newer": newer(running, installed),
        "time": 100000,
        "oldest_release": 1,
        "pending": 0,
    }
    assert not newer(next_image, installed)
    assert not newer(running, ["9.0.0-1-different"])
    assert assessment(facts) == "newer image installed, updates: stale metadata"
    for change in (
        {"oldest_release": None},
        {"pending": None},
        {"oldest_release": 100001},
    ):
        assert (
            assessment({**facts, **change}) == "newer image installed, updates: unknown"
        )
    facts.update(installed=[], newer=False, oldest_release=99900, pending=2)
    assert (
        assessment(facts)
        == "installed evidence unavailable, updates: local metadata only"
    )
print("Kernel and metadata edge cases passed.")
