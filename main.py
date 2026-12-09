import asyncio
import logging

from bot import VideoBot
from config import load_config


async def amain() -> None:
    cfg = load_config()
    await VideoBot(cfg).run()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("telethon").setLevel(logging.WARNING)
    asyncio.run(amain())


if __name__ == "__main__":
    main()
