import argparse
import json
from .storage import add_job, load_jobs, load_dlq, save_dlq, update_job, save_jobs
from .worker import start_workers
from .config import load_config, set_config

ALL_STATES = ["pending", "processing", "completed", "failed", "dead"]

def enqueue(job_str: str):
    try:
        job = json.loads(job_str)
    except json.JSONDecodeError:
        print("- Invalid JSON format for job.")
        return

    cfg = load_config()
    job.setdefault("state", "pending")
    job.setdefault("attempts", 0)
    job.setdefault("max_retries", cfg.get("max_retries", 3))
    add_job(job)
    print(f" - Enqueued job '{job['id']}'")


def list_jobs(state: str = None):
    jobs = load_jobs()
    if state:
        jobs = [j for j in jobs if j["state"] == state]
    print(json.dumps(jobs, indent=2))


def show_status():
    jobs = load_jobs()
    dlq = load_dlq()
    states_count = {state: 0 for state in ALL_STATES}

    for j in jobs:
        states_count[j["state"]] = states_count.get(j["state"], 0) + 1
    for j in dlq:
        states_count["dead"] += 1

    print(json.dumps(states_count, indent=2))


def dlq_list():
    dlq = load_dlq()
    if dlq:
        print(json.dumps(dlq, indent=2))
    else:
        print(" - Dead Letter Queue is empty.")


def dlq_retry(job_id: str):
    dlq = load_dlq()
    for job in dlq:
        if job["id"] == job_id:
            job["attempts"] = 0
            job["state"] = "pending"
            job.setdefault("max_retries", load_config().get("max_retries", 3))

            jobs = load_jobs()
            jobs.append(job)

            save_dlq([j for j in dlq if j["id"] != job_id])
            save_jobs(jobs)

            print(f" - Retried job '{job_id}' from DLQ")
            return
    print(f" - Job '{job_id}' not found in DLQ")



def config_set(key: str, value: str):
    try:
        set_config(key, int(value))
        print(f" - Config updated: {key} = {value}")
    except ValueError:
        print(" - Value must be an integer.")


def main():
    parser = argparse.ArgumentParser(prog="queuectl", description="CLI Job Queue System")
    sub = parser.add_subparsers(dest="cmd")

    sub.add_parser("status")

    enqueue_cmd = sub.add_parser("enqueue")
    enqueue_cmd.add_argument("job_json")

    list_cmd = sub.add_parser("list")
    list_cmd.add_argument("--state", required=False)

    worker_cmd = sub.add_parser("worker")
    worker_cmd.add_argument("action", choices=["start"])
    worker_cmd.add_argument("--count", type=int, default=1)

    dlq_cmd = sub.add_parser("dlq")
    dlq_cmd.add_argument("action", choices=["list", "retry"])
    dlq_cmd.add_argument("--job", required=False)

    config_cmd = sub.add_parser("config")
    config_cmd.add_argument("action", choices=["set"])
    config_cmd.add_argument("key")
    config_cmd.add_argument("value")

    args = parser.parse_args()

    if args.cmd == "enqueue":
        enqueue(args.job_json)
    elif args.cmd == "list":
        list_jobs(args.state)
    elif args.cmd == "status":
        show_status()
    elif args.cmd == "worker" and args.action == "start":
        start_workers(args.count)
    elif args.cmd == "dlq":
        if args.action == "list":
            dlq_list()
        elif args.action == "retry":
            if not args.job:
                print(" - Please specify --job <job_id>")
            else:
                dlq_retry(args.job)
    elif args.cmd == "config" and args.action == "set":
        config_set(args.key, args.value)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()