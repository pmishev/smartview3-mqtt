import logging
import logging.handlers

# Kept apart from the program's own log
logger = logging.getLogger("packets")
logger.propagate = False


def setup_output(directory=".") -> None:
    handler = logging.handlers.TimedRotatingFileHandler(directory+"/log.txt", when="midnight")
    handler.setFormatter(logging.Formatter('%(asctime)s %(message)s'))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


def save_data_block(data_buffer: bytes) -> None:
    logger.info(data_buffer.hex(" "))
