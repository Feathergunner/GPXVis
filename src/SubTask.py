#!usr/bin/python
# -*- coding: utf-8 -*-import string

'''
A superclass to handle progress report of threaded tasks
'''

class SubTask():
	def __init__(self, taskname:str="", weight:int=1, verbose:bool=False):
		self.taskname = taskname
		#self.current_computation_step = ""
		#self.current_computation_description = ""
		#self.current_computation_progress = 0
		self.children = []
		self.weight = weight
		self.progress = 0
		self.error = False
		self.outputfilepath = None
		self.verbose = verbose
		self.cancelled = False

	def __str__(self) -> str:
		retstr = "task: "+self.taskname+" ("
		for c in self.children:
			retstr += str(c)+" "
		retstr += ")"
		return retstr

	def start_progress(self) -> None:
		self.outputfilepath = None
		self.error = False
		self.progress = 0
		self.children.clear()

	def run_with_progress(self, work) -> None:
		"""Allow polling to observe worker failures, and preserve the traceback."""
		try:
			work()
		except Exception:
			self.error = True
			raise

	def cancel(self) -> None:
		"""Entry point for a future worker cancellation request."""
		self.cancelled = True
		for child in self.children:
			child.cancel()

	def finish_progress(self) -> None:
		if self.verbose:
			print ("Finish task:", self.taskname)
			print ("  (current progress:",self.progress,"/",self.weight,")")
		for c in self.children:
			c.finish_progress()
		self.progress = self.weight

	def add_task_child(self, child) -> None:
		self.children.append(child)
		child.cancelled = self.cancelled

	def get_total_weight(self) -> int:
		if self.verbose:
			print ("weight:",[self.weight]+[c.get_total_weight() for c in self.children])
		return self.weight+sum(c.get_total_weight() for c in self.children)

	def get_progress_sum(self) -> float:
		if self.verbose:
			print ("progress:",[self.progress]+[c.get_progress_sum() for c in self.children])
		return self.progress+sum(c.get_progress_sum() for c in self.children)

	def get_progress_percentage(self) -> float:
		prg_sum = self.get_progress_sum()
		prg_weight = self.get_total_weight()
		# A manager can delegate its entire weight to a child that is still being set up.
		return prg_sum / prg_weight if prg_weight else 0.0

	def get_current_taskname(self) -> str|None:
		taskname = None
		for c in self.children:
			child_taskname = c.get_current_taskname()
			if child_taskname is not None:
				taskname = child_taskname
		if taskname is None and self.progress < self.weight:
			taskname = self.taskname
		return taskname

	def get_progress_dict(self) -> dict:
		total_progress = self.get_progress_percentage()
		if self.error:
			status = "stopped"
		elif self.cancelled:
			status = "cancelled"
		elif total_progress <= 0:
			status = "inactive"
		elif total_progress < 1:
			status = "active"
		elif total_progress >= 1:
			status = "finished"
		return {
			"current_task" : self.get_current_taskname(),
			"current_status" : status,
			"total_progress" : total_progress
		}
