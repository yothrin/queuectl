import subprocess
import time
import threading

from .storage import load_jobs, save_jobs, update_job, load_dlq, save_dlq, get_and_mark_pending_job_atomically
from .config import load_config


stop_flag = threading.Event()

dlq_lock = threading.Lock()


def process_job(job):
    cfg = load_config()
    try:
        result = subprocess.run(job["command"], shell=True)
        if result.returncode == 0:
            update_job(job["id"], state="completed")
            print(f"[- Completed] Job {job['id']}")
        else:
            raise subprocess.CalledProcessError(result.returncode, job["command"])
    except Exception:
        handle_failure(job, cfg)


def handle_failure(job, cfg):

    job["attempts"] = job.get("attempts", 0) + 1
    if job["attempts"] > job.get("max_retries", cfg["max_retries"]):
        move_to_dlq(job)
    else:
        delay = cfg["backoff_base"] ** job["attempts"]
        print(f"[Retry] Job {job['id']} failed. Retrying in {delay}s")
        time.sleep(delay)
        update_job(job["id"], attempts=job["attempts"], state="pending")


def move_to_dlq(job):
    with dlq_lock:
        dlq = load_dlq()
        if not any(j["id"] == job["id"] for j in dlq):
            job["state"] = "dead"
            dlq.append(job)
            save_dlq(dlq)

        jobs = [j for j in load_jobs() if j["id"] != job["id"]]
        save_jobs(jobs)
        print(f"[DLQ] Job {job['id']} moved to Dead Letter Queue")


def worker_loop():
    while not stop_flag.is_set():
        job = get_and_mark_pending_job_atomically()

        if not job:
            jobs = load_jobs()
            pending_jobs = [j for j in jobs if j["state"] in ("pending", "processing")]
            if not pending_jobs:
                break
            time.sleep(1)
            continue

        process_job(job)


def start_workers(count=1):
    threads = []
    for _ in range(count):
        t = threading.Thread(target=worker_loop)
        t.start()
        threads.append(t)
    print(f"Started {count} worker(s)")
    try:
        for t in threads:
            t.join()
    except KeyboardInterrupt:
        stop_workers()

    print("- All jobs processed. Exiting workers...")
    stop_workers()


def stop_workers():

    stop_flag.set()
    print("- All workers stopped.")