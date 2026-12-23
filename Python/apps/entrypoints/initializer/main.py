"""One-shot initializer entrypoint.

Runs the data initialization steps when the system starts:
- cache policies via services.cache.seed
- settings via services.settings.seed
- system roles and the optional bootstrap admin via services.users.seed

Run as: python -m entrypoints.initializer.main
"""

import asyncio
import logging

from services.cache.seed import do_seed as seed_cache_policies
from services.settings.seed import do_seed as seed_settings
from services.users.seed import do_seed as seed_users

logger = logging.getLogger(__name__)


async def main() -> None:
    """Run the initialization steps."""
    await seed_cache_policies()
    await seed_settings()
    await seed_users()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
