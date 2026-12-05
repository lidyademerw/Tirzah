"""Run one retention pass. A scheduler or a person can call this.

From the backend folder:

    python -m scripts.run_retention
"""

import app.database as database
from services.retention import purge_with_new_session


def main() -> None:
    database.Base.metadata.create_all(database.get_engine())
    counts = purge_with_new_session()
    # Counts only. The rows themselves are not printed.
    print(
        "deleted "
        f"events={counts['detection_events']} "
        f"referrals={counts['referrals']} "
        f"sessions={counts['sessions']}"
    )


if __name__ == "__main__":
    main()
