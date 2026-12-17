from app.services.email_service import deliver
from app.workers.celery_app import celery_app


@celery_app.task(name="email.send", autoretry_for=(OSError,), retry_backoff=True, retry_backoff_max=300,
                 max_retries=5)
def send_email_task(to: str, subject: str, body: str) -> None:
    deliver(to, subject, body)
