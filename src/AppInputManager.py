#!usr/bin/python
# -*- coding: utf-8 -*-import string

import os

from src.SubTask import SubTask
from org import GPX_DIR

from src import ActivityPath as AP
from src.plotting import ActivityPlotter as Plotter
from src.plotting import AxisSpecs

class AppInputManager(SubTask):
	def __init__(self, taskname:str, taskweight:int):
		self.map_zoom_lvl = None
		self.color_axis_id = None
		self.filename_prefix = None
		self.outputfilepath = None
		super().__init__(taskname, taskweight)

	def __str__(self):
		retstr = super().__str__()+"\n"
		retstr += "Target Filename: "+str(self.filename_prefix)+"\n"
		retstr += "line color specified by: "+str(self.color_key)+"\n"
		return retstr

	def set_zoom(self, map_zoom_lvl:int):
		self.map_zoom_lvl = map_zoom_lvl

	def set_activities(self, activities:list):
		'''
		activities: list of DBH.Activity
		'''
		self.activities = activities

	def set_filename_prefix(self, filename:str):
		self.filename_prefix = filename

	def set_color_axis(self, color_key:int):
		self.color_axis_id = color_key

class AppInputManagerRouteMap(AppInputManager):
	def __init__(self):
		super().__init__("AppInputManagerRouteMap",3)
		self.ref_lat = None
		self.ref_lon = None

	def __str__(self):
		retstr = super().__str__()
		retstr += "Map zoom level: "+str(self.map_zoom_lvl)+"\n"
		return retstr

	def run_plotter(self):
		nodelists = [AP.construct_pathnodes_from_activitydto(act_dto) for act_dto in self.activities]
		activities = [Plotter.Activity(self.activities[i], nodelists[i]) for i in range(len(self.activities))]

		mso = Plotter.MapSpecificationObject(
			detaillevel = self.map_zoom_lvl)#,
			#key_color=AxisSpecs.ALL_AXES[self.color_axis_id])
		plotter = Plotter.ActivityMapPlotter(activities, mso)
		self.add_task_child(plotter)
		self.outputfilepath = plotter.plot_routes(filename_prefix=self.filename_prefix)

		self.finish_progress()
		return self.outputfilepath

class AppInputManagerTourAnimation(AppInputManager):
	def __init__(self):
		super().__init__("AppInputManagerTourAnimation",2)
		
	def __str__(self):
		retstr = super().__str__()
		return retstr

	def set_animation_settings(self, speedup:int, fps:int, zoom_in:bool):
		self.speedup = speedup
		self.fps = fps
		self.zoom_in = zoom_in

	def run_animation_builder(self):
		nodelists = [AP.construct_pathnodes_from_activitydto(act_dto) for act_dto in self.activities]
		activities = [Plotter.Activity(self.activities[i], nodelists[i]) for i in range(len(self.activities))]

		mso = Plotter.MapSpecificationObject(
			split_type="time_delta",
			split_size=self.speedup/self.fps,
			detaillevel = self.map_zoom_lvl)#,
			#key_color=AxisSpecs.ALL_AXES[self.color_axis_id])
		plotter = Plotter.ActivityMapPlotter(activities, mso)
		self.add_task_child(plotter)
		plotter.animate_routes(filename_prefix=self.filename_prefix, fps=self.fps, zoom_in=self.zoom_in)
		self.finish_progress()

class AppInputManagerActivityData(AppInputManager):
	def __init__(self):
		super().__init__("AppInputManagerActivityData",1)
		self.axis_x_id = None
		self.axis_y_id = None

	def __str__(self):
		retstr = super().__str__()
		retstr += "Axis keys: ("+str(self.axis_x_id)+","+str(self.axis_y_id)+")\n"
		return retstr

	def set_key_x(self, key:int):
		self.axis_x_id = key

	def set_key_y(self, key:int):
		self.axis_y_id = key

	def run_plotter(self):
		# plot daragraph of activities:
		nodelists = [AP.construct_pathnodes_from_activitydto(act_dto) for act_dto in self.activities]
		activities = [Plotter.Activity(self.activities[i], nodelists[i]) for i in range(len(self.activities))]

		gso = Plotter.GraphSpecificationObject(
			key_x=AxisSpecs.ALL_AXES[self.axis_x_id],
			key_y=AxisSpecs.ALL_AXES[self.axis_y_id],
			key_color=AxisSpecs.ALL_AXES[self.color_axis_id])
		plotter = Plotter.ActivityDataPlotter(activities, gso)
		self.add_task_child(plotter)
		self.outputfilepath = plotter.plot_data(filename_prefix=self.filename_prefix)
		self.finish_progress()
		return self.outputfilepath

class AppInputManagerRecordData(AppInputManagerActivityData):
	def __init__(self):
		AppInputManager.__init__(self, "AppInputManagerRecordData", 1)
		self.axis_x_id = None
		self.axis_y_id = None
		self.recordslists = None

	def set_records(self, recordslists:list):
		self.recordslists = recordslists

	def run_plotter(self):
		# plot datagraph of records:
		nodelists = [AP.construct_pathnodes_from_activitydto(act_dto) for act_dto in self.activities]
		activities = [Plotter.Activity(self.activities[i], nodelists[i], self.recordslists[i]) for i in range(len(self.activities))]
		
		gso = Plotter.GraphSpecificationObject(
			key_x=AxisSpecs.ALL_AXES[self.axis_x_id],
			key_y=AxisSpecs.ALL_AXES[self.axis_y_id],
			key_color=AxisSpecs.ALL_AXES[self.color_axis_id],
			records_only=True)
		plotter = Plotter.ActivityDataPlotter(activities, gso)
		self.add_task_child(plotter)
		self.outputfilepath = plotter.plot_data(filename_prefix=self.filename_prefix)
		self.finish_progress()
		return self.outputfilepath