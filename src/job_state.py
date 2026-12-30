#!usr/bin/python
# -*- coding: utf-8 -*-import string

"""Track the single background job shared by all routes in this process."""

from threading import Lock, Thread

current_job = None
_worker = None
_start_lock = Lock()


def start_job(job, work, *, daemon=None) -> bool:
	"""Start a job if the previous worker has exited."""
	global current_job, _worker
	with _start_lock:
		if _worker is not None and _worker.is_alive():
			return False

		job.start_progress()
		worker = Thread(target=job.run_with_progress, args=(work,), daemon=daemon)
		worker.start()
		# Keep the last job available for progress and result reads until a new
		# worker starts successfully.
		current_job = job
		_worker = worker
		return True
