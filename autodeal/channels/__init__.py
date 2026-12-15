"""채널별 카피 작성과 발행 진입점."""

from . import threads, wordpress

CHANNELS = {"threads": threads, "wordpress": wordpress}
