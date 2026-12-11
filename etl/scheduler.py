from datetime import datetime
from apscheduler.schedulers.blocking import BlockingScheduler
from app.config import SCHEDULE_INTERVAL_MINUTES
from app.utils.logger import get_logger
from etl.pipeline import AlreadyRunningError, run_now

logger = get_logger("scheduler")


def scheduled_run() -> None:
    try:
        run_id, status = run_now("INCREMENTAL")
        logger.info("Scheduled run %s finished: %s", run_id, status)
    except AlreadyRunningError:
        logger.warning("Skipped: a previous run is still in progress")
    except Exception as error:
        logger.error("Scheduled run could not start: %s", type(error).__name__)


def main() -> None:
    scheduler = BlockingScheduler()
    scheduler.add_job(scheduled_run, "interval", minutes=SCHEDULE_INTERVAL_MINUTES, max_instances=1, coalesce=True, next_run_time=datetime.now())
    logger.info("Scheduler started: running every %s minutes", SCHEDULE_INTERVAL_MINUTES)
    scheduler.start()


if __name__ == "__main__":
    main()