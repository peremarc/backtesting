from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from functools import lru_cache

from app.core.config import get_settings
from app.db.session import new_session
from app.domains.backtests.service import BacktestService


class BacktestRuntime:
    def __init__(self, *, max_workers: int) -> None:
        self.max_workers = max(1, int(max_workers))
        self.executor: ThreadPoolExecutor | None = None
        self.futures: dict[str, Future] = {}

    def boot(self) -> None:
        if self.executor is None:
            self.executor = ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="backtests")

    def shutdown(self) -> None:
        if self.executor is not None:
            self.executor.shutdown(wait=False, cancel_futures=True)
            self.executor = None
            self.futures.clear()

    def submit(self, run_id: str) -> None:
        self.boot()
        if run_id in self.futures:
            return
        future = self.executor.submit(self._run, run_id)
        self.futures[run_id] = future
        future.add_done_callback(lambda _: self.futures.pop(run_id, None))

    @staticmethod
    def _run(run_id: str) -> None:
        session = new_session()
        try:
            BacktestService().execute_run(session, run_id=run_id)
        finally:
            session.close()


@lru_cache
def get_backtest_runtime() -> BacktestRuntime:
    return BacktestRuntime(max_workers=get_settings().worker_max_threads)
