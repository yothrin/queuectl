#!/bin/bash

# Enqueue jobs
python -m queuectl.queuectl enqueue '{"id":"job1","command":"echo Hello"}'
python -m queuectl.queuectl enqueue '{"id":"job2","command":"sleep 2"}'

# Show job status
python -m queuectl.queuectl status

# Start 2 workers in the background
# Use & to run in background and allow demo to continue
python -m queuectl.queuectl worker start --count 2 &

# Give workers some time to process jobs
sleep 3

# Show updated status
python -m queuectl.queuectl status

# List DLQ jobs
python -m queuectl.queuectl dlq list
