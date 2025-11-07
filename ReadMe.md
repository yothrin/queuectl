

**##  Setup Instructions — How to Run Locally**



Follow these steps to set up and run `queuectl` in your local environment.



\### 1\\. Prerequisites



You must have Python 3.8+ and `pip` installed.



\### 2\\. Setup



Navigate to your project root (`queuectl/`) in the terminal.



```bash

\# 1. Create a virtual environment

python -m venv venv



\# 2. Activate the virtual environment

\# On Windows:

.\\venv\\Scripts\\activate
pip install -e .


\# On macOS/Linux:

source venv/bin/activate



\# 3. Install requirements
pip install -r requirements.txt



\# 4. Install dependencies (assuming you need pytest for testing)

pip install pytest

```




\### 3\\. Execution



The tool is designed to be run as a module from the package root:



```bash

\# Run the main CLI interface

(venv) $ python -m queuectl.main --help

```



-----



**##  Usage Examples — CLI Commands**



Here are the primary commands for managing jobs and workers.



| Command | Description |

| :--- | :--- |

| `status` | Shows the count of jobs by state (pending, processing, completed, dead). |

| `enqueue` | Adds a new job (shell command) to the queue. |

| `worker start` | Starts one or more background worker threads to process jobs. |

| `list --state` | Lists all jobs, optionally filtered by state. |

| `dlq list` | Shows jobs currently in the Dead Letter Queue. |

| `dlq retry` | Moves a job from the DLQ back to the queue for reprocessing. |

| `config set` | Updates configuration values (`max\_retries`, `backoff\_base`). |



**### Example Workflow**



1\.  \*\*Enqueue a Job (Successful):\*\*



&nbsp;   ```bash

&nbsp;   $ python -m queuectl.main enqueue '{"id": "job-101", "command": "echo Success >> result.txt"}'

&nbsp;   - Enqueued job 'job-101'

&nbsp;   ```



2\.  \*\*Enqueue a Failing Job:\*\*



&nbsp;   ```bash

&nbsp;   $ python -m queuectl.main enqueue '{"id": "job-102", "command": "exit 1", "max\_retries": 1}'

&nbsp;   - Enqueued job 'job-102'

&nbsp;   ```



3\.  \*\*Check Status:\*\*



&nbsp;   ```bash

&nbsp;   $ python -m queuectl.main status

&nbsp;   {

&nbsp;     "pending": 2,

&nbsp;     "processing": 0,

&nbsp;     "completed": 0,

&nbsp;     "failed": 0,

&nbsp;     "dead": 0

&nbsp;   }

&nbsp;   ```



4\.  \*\*Start Workers (Run in Background):\*\*



&nbsp;   ```bash

&nbsp;   $ python -m queuectl.main worker start --count 2

&nbsp;   Started 2 worker(s)

&nbsp;   \[- Completed] Job job-101

&nbsp;   \[Retry] Job job-102 failed. Retrying in 2s

&nbsp;   \[DLQ] Job job-102 moved to Dead Letter Queue

&nbsp;   - All jobs processed. Exiting workers...

&nbsp;   - All workers stopped.

&nbsp;   ```



5\.  \*\*Check Final Status:\*\*



&nbsp;   ```bash

&nbsp;   $ python -m queuectl.main status

&nbsp;   {

&nbsp;     "pending": 0,

&nbsp;     "processing": 0,

&nbsp;     "completed": 1,

&nbsp;     "failed": 0,

&nbsp;     "dead": 1

&nbsp;   }

&nbsp;   ```



-----



**## 🧱 Architecture Overview**





\### Job Lifecycle



1\.  \*\*Enqueue:\*\* A job is added to the `jobs.json` file with state \*\*`"pending"`\*\*.

2\.  \*\*Processing:\*\* A worker thread atomically selects a `"pending"` job and updates its state to \*\*`"processing"`\*\* in `jobs.json`.

3\.  \*\*Success:\*\* The job's shell command returns a zero exit code. The state is updated to \*\*`"completed"`\*\*.

4\.  \*\*Failure \& Retry:\*\* The command fails. The job attempts count is incremented. The worker calculates the \*\*exponential backoff\*\* delay ($\\text{delay} = \\text{backoff\\\_base}^\\text{attempts}$) and sleeps, then updates the job state back to \*\*`"pending"`\*\*.

5\.  \*\*Dead Letter Queue (DLQ):\*\* If retries exceed `max\_retries`, the job is removed from `jobs.json` and moved to `dlq.json` with state \*\*`"dead"`\*\*.



\### Data Persistence (`storage.py`)



&nbsp; \* \*\*Files:\*\* All job data is persisted to disk in \*\*`jobs.json`\*\* (main queue) and \*\*`dlq.json`\*\* (dead letter queue).

&nbsp; \* \*\*Thread Safety:\*\* All read-modify-write operations on job files are protected by \*\*`threading.RLock`\*\* (Reentrant Locks) to ensure data integrity and prevent race conditions when multiple worker threads access the files simultaneously.



\### Worker Logic (`worker.py`)



&nbsp; \* Workers run as \*\*Python threads\*\* (`worker.start\_workers`).

&nbsp; \* Job selection is \*\*atomic\*\* (via `get\_and\_mark\_pending\_job\_atomically` in `storage.py`), ensuring that multiple workers cannot pick the same job concurrently.

&nbsp; \* Workers exit gracefully (`worker\_loop` breaks) once they confirm no jobs are left in the queue (`"pending"` or `"processing"`).



-----



**## Assumptions \& Trade-offs**



| Decision | Implication / Trade-off |

| :--- | :--- |

| \*\*File-based Storage (JSON)\*\* | \*\*Simplicity \& Persistence.\*\* Excellent for lightweight projects but limits scalability. File I/O becomes a bottleneck under high load. |

| \*\*Python `threading`\*\* | \*\*Efficiency.\*\* Ideal for IO-bound tasks (like waiting on shell commands) on a single machine, but does not achieve true parallelism for CPU-bound tasks due to Python's GIL. |

| \*\*Atomic Job Picking (using `RLock`)\*\* | \*\*Consistency.\*\* Guarantees that jobs are processed exactly once, but introduces overhead and complexity due to necessary locking. |

| \*\*Shell Execution (`subprocess.run`)\*\* | \*\*Flexibility.\*\* Allows any shell command to be a job, but requires using `shell=True` which carries security risks if job commands come from untrusted sources. |



-----



**##  Testing Instructions — How to Verify Functionality**



The core functionality and concurrency logic are verified using `pytest` and extensive mocking.



\### 1\\. Run Tests



Ensure your virtual environment is active and you are in the project root.



```bash

\# Run the test suite

(venv) $ pip install pytest-mock

&nbsp;	pytest tests/test\_queuectl.py

```



\### 2\\. Verification



A successful run confirms the following five requirements have been met:



1\.  \*\*Basic Job Completion:\*\* A simple job runs successfully and its state is marked `"completed"`.

2\.  \*\*Retry and DLQ:\*\* A failing job is retried with \*\*exponential backoff\*\* and correctly moved to the DLQ after exhausting `max\_retries`.

3\.  \*\*Concurrency:\*\* Multiple worker threads process jobs \*\*without overlap\*\* (atomic selection is verified).

4\.  \*\*Graceful Failure:\*\* Invalid CLI commands (like bad JSON) are handled without crashing the application.

5\.  \*\*Persistence:\*\* Job data survives simulated restarts (the data on disk is correctly loaded).



**##** **Demonstration of functionalities and testing**

https://drive.google.com/drive/folders/1HUnFa33W5JaCXeoqkbuz-ioFP7r\_iliv?usp=sharing



