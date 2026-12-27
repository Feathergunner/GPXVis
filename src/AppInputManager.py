#!usr/bin/python
# -*- coding: utf-8 -*-import string

from src.SubTask import SubTask

from src import ActivityPath as AP
from src.plotting import ActivityPlotter as Plotter
from src.plotting import DataPortraitBuilder as PortraitBuilder
from src.plotting import AxisSpecs

class AppInputManager(SubTask):
	def __init__(self, taskname:str, taskweight:int):
		self.axis_color_id:int|None = None
		self.filename_prefix:str = ""
		self.outputfilepath:str|None = None
		super().__init__(taskname, taskweight)

	def __str__(self):
		retstr = super().__str__()+"\n"
		retstr += "Target Filename: "+str(self.filename_prefix)+"\n"
		retstr += "line color specified by: "+str(self.axis_color_id)+"\n"
		return retstr

	def set_activities(self, activities:list):
		'''
		activities: list of DBH.Activity
		'''
		self.activities = activities

	def set_filename_prefix(self, filename:str):
		self.filename_prefix = filename

	def set_color_axis(self, color_key:int):
		self.axis_color_id = color_key

class AppInputManagerRouteMap(AppInputManager):
	def __init__(self):
		super().__init__("AppInputManagerRouteMap",3)
		self.map_detail_level:int|None = None
	def __str__(self):
		retstr = super().__str__()
		retstr += "Map zoom level: "+str(self.map_detail_level)+"\n"
		return retstr

	def set_zoom(self, map_detail_level:int) -> None:
		self.map_detail_level = map_detail_level

	def run_plotter(self) -> str:
		if self.map_detail_level is None:
			raise Exception("Error! Map detail level not set!")

		nodelists = [AP.construct_pathnodes_from_activitydto(act_dto) for act_dto in self.activities]
		activities = [Plotter.Activity(self.activities[i], nodelists[i]) for i in range(len(self.activities))]

		mso = Plotter.MapSpecificationObject(
			detaillevel = self.map_detail_level,
			key_color=AxisSpecs.AXIS_NOAXIS)
		plotter = Plotter.ActivityMapPlotter(activities, mso)
		self.add_task_child(plotter)
		self.outputfilepath = plotter.plot_routes(filename_prefix=self.filename_prefix)

		self.finish_progress()
		return self.outputfilepath

class AppInputManagerTourAnimation(AppInputManagerRouteMap):
	def __init__(self):
		AppInputManager.__init__(self, "AppInputManagerTourAnimation", 2)
		
	def __str__(self):
		retstr = super().__str__()
		return retstr

	def set_animation_settings(self, speedup:int, fps:int, zoom_in:bool) -> None:
		self.speedup = speedup
		self.fps = fps
		self.zoom_in = zoom_in

	def run_animation_builder(self) -> None:
		if self.map_detail_level is None:
			raise Exception("Error! Map detail level not set!")

		nodelists = [AP.construct_pathnodes_from_activitydto(act_dto) for act_dto in self.activities]
		activities = [Plotter.Activity(self.activities[i], nodelists[i]) for i in range(len(self.activities))]

		mso = Plotter.MapSpecificationObject(
			split_type="time_delta",
			split_size=int(self.speedup/self.fps),
			detaillevel = self.map_detail_level)#,
			#key_color=AxisSpecs.ALL_AXES[self.axis_color_id])
		plotter = Plotter.ActivityMapPlotter(activities, mso)
		self.add_task_child(plotter)
		plotter.animate_routes(filename_prefix=self.filename_prefix, fps=self.fps, zoom_in=self.zoom_in)
		self.finish_progress()

class AppInputManagerActivityData(AppInputManager):
	def __init__(self):
		super().__init__("AppInputManagerActivityData",1)
		self.axis_x_id:int|None = None
		self.axis_y_id:int|None = None

	def __str__(self):
		retstr = super().__str__()
		retstr += "Axis keys: ("+str(self.axis_x_id)+","+str(self.axis_y_id)+")\n"
		return retstr

	def set_key_x(self, key:int):
		self.axis_x_id = key

	def set_key_y(self, key:int):
		self.axis_y_id = key

	def run_plotter(self):
		if self.axis_x_id is None:
			raise Exception("Error! X-axis not set!")

		if self.axis_y_id is None:
			raise Exception("Error! Y-axis not set!")

		if self.axis_color_id is None:
			raise Exception("Error! Color axis not set!")

		# plot daragraph of activities:
		nodelists = [AP.construct_pathnodes_from_activitydto(act_dto) for act_dto in self.activities]
		activities = [Plotter.Activity(self.activities[i], nodelists[i]) for i in range(len(self.activities))]

		gso = Plotter.GraphSpecificationObject(
			key_x=AxisSpecs.ALL_AXES[self.axis_x_id],
			key_y=AxisSpecs.ALL_AXES[self.axis_y_id],
			key_color=AxisSpecs.ALL_AXES[self.axis_color_id])
		plotter = Plotter.ActivityDataPlotter(activities, gso)
		self.add_task_child(plotter)
		self.outputfilepath = plotter.plot_data(filename_prefix=self.filename_prefix)
		self.finish_progress()
		return self.outputfilepath

#class AppInputManagerBarPlot(AppInputManager):
#	def __init__(self):
#		super().__init__("AppInputManagerBarPlot",1)
#
#	def run_plotter(self):
#		nodelists = [[] for act in self.activities]#[AP.construct_pathnodes_from_activitydto(act_dto) for act_dto in self.activities]
#		activities = [Plotter.Activity(self.activities[i], nodelists[i]) for i in range(len(self.activities))]
#		# create dummy bso:
#		bso = PortraitBuilder.BarplotSpecificationObject(None,None,None)
#		plotter = PortraitBuilder.ActivityAggregatedPlotter(activities, bso)
#		self.add_task_child(plotter)
#		self.outputfilepath = plotter.plot_data(filename_prefix="barplot_"+self.filename_prefix)
#		self.finish_progress()
#		return self.outputfilepath

#class AppInputManagerDistancePlot(AppInputManager):
#	"""Manage either distance trend or distance distribution plotting."""
#	def __init__(self):
#		super().__init__("AppInputManagerDistancePlot", 1)
#		self.date_min = None
#		self.date_max = None
#
#	def set_plot_type(self, plot_type:str):
#		if plot_type not in ("trend", "distribution"):
#			raise ValueError("Unknown distance plot type")
#		self.plot_type = plot_type
#
#	def set_date_range(self, date_min=None, date_max=None):
#		self.date_min = date_min
#		self.date_max = date_max
#
#	def run_plotter(self):
#		activities = [Plotter.Activity(activity, []) for activity in self.activities]
#		plotter = Plotter.ActivityTrendPlotter(activities, self.date_min, self.date_max)
#		prefix = "activity_trend_" + self.filename_prefix
#		self.add_task_child(plotter)
#		self.outputfilepath = plotter.plot_data(filename_prefix=prefix)
#		self.finish_progress()
#		return self.outputfilepath

class AppInputManagerRecordData(AppInputManagerActivityData):
	def __init__(self):
		AppInputManager.__init__(self, "AppInputManagerRecordData", 1)
		self.axis_x_id:int|None = None
		self.axis_y_id:int|None = None
		self.recordslists:list|None = None

	def set_records(self, recordslists:list):
		self.recordslists = recordslists

	def run_plotter(self):
		if self.axis_x_id is None:
			raise Exception("Error! X-axis not set!")

		if self.axis_y_id is None:
			raise Exception("Error! Y-axis not set!")

		if self.axis_color_id is None:
			raise Exception("Error! Color axis not set!")

		if self.recordslists is None:
			self.recordslists = [[] for _ in self.activities]

		# plot datagraph of records:
		nodelists = [AP.construct_pathnodes_from_activitydto(act_dto) for act_dto in self.activities]
		activities = [Plotter.Activity(self.activities[i], nodelists[i], self.recordslists[i]) for i in range(len(self.activities))]
		
		gso = Plotter.GraphSpecificationObject(
			key_x=AxisSpecs.ALL_AXES[self.axis_x_id],
			key_y=AxisSpecs.ALL_AXES[self.axis_y_id],
			key_color=AxisSpecs.ALL_AXES[self.axis_color_id],
			records_only=True)
		plotter = Plotter.ActivityDataPlotter(activities, gso)
		self.add_task_child(plotter)
		self.outputfilepath = plotter.plot_data(filename_prefix=self.filename_prefix)
		self.finish_progress()
		return self.outputfilepath

class AppInputManagerPortrait(AppInputManager):
	"""Build a data portrait image in sharepic-style for a selection of activities."""
	def __init__(self):
		super().__init__("DataPortrait", 1)
		self.records = []
		self.athlete_name = "Athlete"
		self.activity_type_name = "Activity"
		self.date_min = None
		self.date_max = None
		self.activities_reference = []
		self.records_referencs = []

	def set_portrait_data(self, records:list, athlete_name:str="Athlete", activity_type_name:str="Activity", date_min=None, date_max=None):
		self.records = records
		self.athlete_name = athlete_name or "Athlete"
		self.activity_type_name = activity_type_name or "Activity"
		self.date_min = date_min
		self.date_max = date_max

	def set_references(self, activities_reference:list, records_referencs:list):
		self.activities_reference = activities_reference
		self.records_referencs = records_referencs

	def run_portrait_builder(self):
		if not self.activities:
			raise ValueError("No activities found for the selected filters and date range.")
		plotter = PortraitBuilder.ActivityDataPortraitPlotter(
			activities=[Plotter.Activity(activity, []) for activity in self.activities],
			activities_reference=([Plotter.Activity(activity, []) for activity in self.activities_reference]),
			records=self.records,
			records_reference=self.records_referencs,
			athlete_name=self.athlete_name,
			activity_type_name=self.activity_type_name,
			date_min=self.date_min,
			date_max=self.date_max)
		self.add_task_child(plotter)
		self.outputfilepath = plotter.plot_data(filename_prefix=self.filename_prefix)
		self.finish_progress()
		return self.outputfilepath
