from abc import ABC, abstractmethod
import logging
import time

from schemas import OrderCreate

log = logging.getLogger(__name__)

class BaseCollector(ABC):
    source: str
    enabled_flag = None
    enabled_by_default = True

    @abstractmethod
    async def fetch_orders(self) -> list[OrderCreate]:
        pass

    async def _run_strategies(self, strategies):
        last_error = None
        for name, fn in strategies:
            started = time.monotonic()
            try:
                result = await fn()
                if result:
                    log.info("%s.%s: %s orders in %.1fs", self.source, name, len(result),
                             time.monotonic() - started)
                    return result
                log.info("%s.%s: no order cards", self.source, name)
            except Exception as error:
                last_error = error
                log.warning("%s.%s: %s", self.source, name, str(error).splitlines()[0][:400])
        raise RuntimeError(f"No order cards from {self.source}") from last_error
