import json
import os
import threading
from datetime import datetime

JOBS_FILE = "jobs.json"
DLQ_FILE = "dlq.json"

jobs_lock = threading.RLock()
dlq_lock = threading.RLock()


def load_jobs():
    with jobs_lock:
        if not os.path.exists(JOBS_FILE):
            save_jobs([])
        try:
            with open(JOBS_FILE, "r") as f:
                return json.load(f)
        except json.JSONDecodeError:
            save_jobs([])
            return []


def save_jobs(jobs):
    with jobs_lock:
        with open(JOBS_FILE, "w") as f:
            json.dump(jobs, f, indent=2)


def load_dlq():
    with dlq_lock:
        if not os.path.exists(DLQ_FILE):
            save_dlq([])
        try:
            with open(DLQ_FILE, "r") as f:
                return json.load(f)
        except json.JSONDecodeError:
            save_dlq([])
            return []


def save_dlq(dlq):
    with dlq_lock:
        with open(DLQ_FILE, "w") as f:
            json.dump(dlq, f, indent=2)


def add_job(job):
    jobs = load_jobs()
    now = datetime.utcnow().isoformat()
    job["created_at"] = now
    job["updated_at"] = now
    job["state"] = job.get("state", "pending")
    job["attempts"] = job.get("attempts", 0)
    job["max_retries"] = job.get("max_retries", 3)
    jobs.append(job)
    save_jobs(jobs)


def update_job(job_id, **updates):
    jobs = load_jobs()
    updated_job = None
    for job in jobs:
        if job["id"] == job_id:
            job.update(updates)
            job["updated_at"] = datetime.utcnow().isoformat()
            updated_job = job
            break
    if updated_job:
        save_jobs(jobs)
    return updated_job


def get_and_mark_pending_job_atomically():
    with jobs_lock:
        jobs = load_jobs() # Calls load_jobs(), which uses RLock safely
        
        job_to_process = None
        for job in jobs:
            if job["state"] == "pending":
                job["state"] = "processing"
                job["updated_at"] = datetime.utcnow().isoformat()
                job_to_process = job
                break
        
        if job_to_process:
            save_jobs(jobs) # Calls save_jobs(), which uses RLock safely
            
        return job_to_process