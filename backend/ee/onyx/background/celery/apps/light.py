from onyx.background.celery.apps import app_base
from onyx.background.celery.apps.light import celery_app

celery_app.autodiscover_tasks(
    app_base.filter_task_modules(
        [
            "ee.onyx.background.celery.tasks.doc_permission_syncing",
            "ee.onyx.background.celery.tasks.external_group_syncing",
            # Heavy-worker tasks (csv_generation queue): light also consumes
            # the heavy queues on fleets without a dedicated heavy dyno (see
            # heroku_backend_entrypoint.sh)
            "ee.onyx.background.celery.tasks.cleanup",
            "ee.onyx.background.celery.tasks.query_history",
        ]
    )
)
