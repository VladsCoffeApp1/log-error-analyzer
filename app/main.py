"""
SPDX-License-Identifier: LicenseRef-NonCommercial-Only
Cloud Function entry point for log-error-analyzer.
"""

import traceback

from loguru import logger as log

from config import settings
from pipeline import run_daily_log_analysis


def main(request):
    """HTTP entry point for the daily log error analyzer.

    Triggered by Cloud Scheduler once per day.

    :param request: Flask request object
    :returns: Tuple of (body, status_code, headers)
    """
    try:
        log.info("=" * 70)
        log.info("LOG ERROR ANALYZER STARTED")
        log.info("=" * 70)

        req_json = request.get_json(silent=True) or {}
        dry_run = req_json.get("dry_run", False)

        if dry_run:
            log.info("DRY RUN MODE - No GitHub issues will be created")

        # Run the analysis pipeline
        result = run_daily_log_analysis(settings)

        # Build response message
        message = (
            f"Log analysis complete: "
            f"{result['logs_fetched']} logs, "
            f"{result['groups_found']} groups, "
            f"{result['issues_created']} issues created, "
            f"{result['issues_updated']} issues updated"
        )

        log.info("=" * 70)
        log.info(message)
        log.info("=" * 70)

        return {"status": "success", "message": message, "result": result}, 200, {"Content-Type": "application/json"}

    except Exception as e:
        error_msg = f"Error in log-error-analyzer: {e}"
        log.error(error_msg)
        log.error(traceback.format_exc())
        return {"status": "error", "message": error_msg}, 500, {"Content-Type": "application/json"}


if __name__ == "__main__":
    # Local testing
    class MockRequest:
        def get_json(self, silent=True):
            return {}

    result = main(MockRequest())
    print(result)
