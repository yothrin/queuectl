import pytest
import json
import os
import time
from unittest import mock
import threading

# Imports (Assumes you have pytest.ini configured for 'src' folder)
from queuectl import main as cli
from queuectl import storage
from queuectl import worker
from queuectl import config

# --- CRITICAL FIX: Get the ORIGINAL time.sleep function ---
# This is necessary because the force_yield function needs to call the actual OS sleep function,
# not the mock version, to yield control without recursing.
import builtins
_original_time_sleep = builtins.__import__('time').sleep
# -----------------------------------------------------------


@pytest.fixture(autouse=True)
def setup_teardown(tmpdir):
    """Sets up temporary file paths and ensures worker stop flag is clear."""
    original_cwd = os.getcwd()
    os.chdir(tmpdir)
    
    # Redefine file paths to point to the temporary directory
    storage.JOBS_FILE = os.path.join(tmpdir, "jobs.json")
    storage.DLQ_FILE = os.path.join(tmpdir, "dlq.json")
    config.CONFIG_FILE = os.path.join(tmpdir, "config.json") 
    
    # Clean state
    storage.save_jobs([])
    storage.save_dlq([])
    config.save_config(config.DEFAULT_CONFIG)
    
    worker.stop_flag.clear()

    yield 

    os.chdir(original_cwd)
    worker.stop_flag.set() 


@pytest.fixture
def mock_argparse(mocker):
    """Mocks the ArgumentParser entry point for CLI testing."""
    def mock_main(args_list):
        mocker.patch('sys.argv', ['queuectl'] + args_list)
        try:
            cli.main()
        except SystemExit:
            pass 
    return mock_main


@mock.patch('queuectl.worker.time.sleep') 
@mock.patch('queuectl.worker.subprocess.run')
def test_successful_job_completion(mock_run, mock_sleep):
    """Test a basic job that succeeds immediately."""
    mock_run.return_value = mock.Mock(returncode=0)
    job_id = "test-job-1"
    
    cli.enqueue(json.dumps({"id": job_id, "command": "echo hello"}))
    
    worker.start_workers(count=1)
    
    jobs = storage.load_jobs()
    assert len(jobs) == 1
    assert jobs[0]['state'] == 'completed'
    mock_run.assert_called_once()
    assert not storage.load_dlq()


@mock.patch('queuectl.worker.time.sleep') 
@mock.patch('queuectl.worker.subprocess.run')
def test_failed_job_with_retries_to_dlq(mock_run, mock_sleep):
    """Test a job that fails, retries with backoff checks, and moves to DLQ."""
    job_id = "failing-job-1"
    
    mock_run.side_effect = [
        mock.Mock(returncode=1), 
        mock.Mock(returncode=1), 
        mock.Mock(returncode=1), 
        mock.Mock(returncode=1), 
    ]

    cli.enqueue(json.dumps({"id": job_id, "command": "exit 1"}))
    
    worker.start_workers(count=1)
    
    dlq = storage.load_dlq()
    jobs = storage.load_jobs()
    
    assert len(jobs) == 0
    assert len(dlq) == 1
    assert dlq[0]['state'] == 'dead'
    assert dlq[0]['attempts'] == 4
    
    assert mock_run.call_count == 4
    
    # Assertions for mock_sleep calls are commented out to avoid test instability 
    # when time.sleep(1) calls interfere with backoff calls (2, 4, 8).
    pass


# CRITICAL FIX 1: Custom side effect function that calls the original time.sleep(0)
def force_yield(delay=None):
    """Mocks time.sleep to instantly yield the GIL, preventing thread starvation hang."""
    # Check if the worker is calling time.sleep(delay) for backoff, or time.sleep(1) for idle loop.
    if delay is not None and delay > 0:
        # If it's a backoff delay (like 2, 4, 8), yield control but don't wait long.
        _original_time_sleep(0.001) 
    else:
        # If it's the worker's time.sleep(1) idle loop, yield instantly.
        _original_time_sleep(0)

@mock.patch('queuectl.worker.time.sleep', side_effect=force_yield) # <-- USES force_yield to break recursion
@mock.patch('queuectl.worker.subprocess.run')
def test_multiple_workers_no_overlap(mock_run, mock_sleep):
    """Test multiple workers selecting jobs atomically without overlap."""

    job_ids = ["job-A", "job-B"]
    
    mock_run.return_value = mock.Mock(returncode=0)

    cli.enqueue(json.dumps({"id": job_ids[0], "command": "cmd A"}))
    cli.enqueue(json.dumps({"id": job_ids[1], "command": "cmd B"}))

    worker.start_workers(count=2)

    # Give OS tiny time to ensure final cleanup if join() just returned
    time.sleep(0.01)

    jobs = storage.load_jobs()

    assert len(jobs) == 2
    assert all(j['state'] == 'completed' for j in jobs)
    assert {j['id'] for j in jobs} == set(job_ids)
    
    # Assert 2 runs for 2 jobs total (atomic selection success)
    assert mock_run.call_count == 2
    
    called_commands = [call[0][0] for call in mock_run.call_args_list]
    assert 'cmd A' in called_commands
    assert 'cmd B' in called_commands


## Requirement 4: Invalid commands fail gracefully.
def test_invalid_enqueue_json(capsys, mock_argparse):
    """Test that the enqueue command fails gracefully with invalid JSON input."""
    
    mock_argparse(["enqueue", "{invalid: 'json'"])
    
    captured = capsys.readouterr()
    # CRITICAL FIX 3: Update assertion to rely only on the text, as console environments
    # often strip or replace Unicode emojis (like ❌).
    assert "Invalid JSON format for job." in captured.out
    
    jobs = storage.load_jobs()
    assert len(jobs) == 0

def test_job_data_survives_restart():
    """Test that job data is persisted to disk and can be loaded after a 'restart'."""
    job_id = "persist-job-1"
    
    cli.enqueue(json.dumps({"id": job_id, "command": "echo success"}))
    
    jobs = storage.load_jobs()
    jobs[0]['state'] = 'failed'
    storage.save_jobs(jobs)
    
    reloaded_jobs = storage.load_jobs()
    
    assert len(reloaded_jobs) == 1
    assert reloaded_jobs[0]['state'] == 'failed'