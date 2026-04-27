import logging

import database
import feishu


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    database.init_db()
    feishu.start_bot()


if __name__ == "__main__":
    main()
