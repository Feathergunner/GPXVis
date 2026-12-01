#!usr/bin/python
# -*- coding: utf-8 -*-import string

import os

from src import RouteGraph as RG
from src import RouteGraphPlotter as RGP
from src import TourGraphPlotter as TGP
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

	def set_reference_area(self, ref_lat:float, ref_lon:float):
		self.ref_lat = ref_lat
		self.ref_lon = ref_lon

	def run_plotter(self):
		nodelists = [AP.construct_pathnodes_from_activitydto(act_dto) for act_dto in self.activities]
		activities = [Plotter.Activity(self.activities[i], nodelists[i]) for i in range(len(self.activities))]

		mso = Plotter.MapSpecificationObject(
			latitude_min = self.ref_lat,
			longitude_min = self.self.lon_ref,
			detaillevel = self.map_zoom_lvl,
			key_color=AxisSpecs.ALL_AXES[self.color_axis_id])
		plotter = Plotter.ActivityDataPlotter(activities, pso)
		self.add_task_child(plotter)
		self.outputfilepath = plotter.plot_data(filename_prefix=self.filename_prefix)


		# sort activities by athlete:
		activities_by_athlete = {}
		for activity in self.activities:
			athlete_id = activity.athlete_id
			if athlete_id not in activities_by_athlete:
				activities_by_athlete[athlete_id] = []
			activities_by_athlete[athlete_id].append(activity)

		# construct a seperate routegraph for each athlete:
		routegraphconstructors = []
		for athlete_id in activities_by_athlete:
			rgc = RG.RouteGraphConstructor(
				activities = activities_by_athlete[athlete_id],
				lat_ref = self.ref_lat,
				lon_ref = self.ref_lon,
				name = activities_by_athlete[athlete_id][0].type_name+"_by_"+activities_by_athlete[athlete_id][0].athlete_name
				)
			self.add_task_child(rgc)
			routegraphconstructors.append(rgc)
		routegraphs = []
		for rgc in routegraphconstructors:
			rg = rgc.get_routegraph()
			if not rg.is_empty():
				routegraphs.append(rg)
		if len(routegraphs) == 0:
			## todo: raise exception
			self.outputfilepath = None
			print ("Error! No routes found!")
			self.finish_progress()
			return self.outputfilepath
		# plot the routegraphs:
		rgp = RGP.RouteGraphPlotter(routegraphs, self.map_zoom_lvl)
		self.add_task_child(rgp)
		filename = rgp.construct_filename("")
		if self.filename_prefix is not None and len(self.filename_prefix) > 0:
			filename = self.filename_prefix+"_"+filename
		self.outputfilepath = rgp.plot(filename)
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
		activitygraphs = []
		#for activity in self.activities:
		#	agc = AG.ActivityGraphConstructor()
		#	self.add_task_child(agc)
		#	activitygraphs.append(agc.build_from_database(activity))
		#
		## plot animation:
		#tgp = TGP.TourGraphPlotter(activitygraphs, self.map_zoom_lvl, color_key=self.color_axis_id, add_legend=len(activitygraphs)>1, add_label=len(activitygraphs)<2, add_profile=len(activitygraphs)<2)
		#self.add_task_child(tgp)
		#tgp.create_tour_animation(split_type="time", split_size=self.speedup//self.fps, fps=self.fps, synchronize_start="no", zoom_in=self.zoom_in, result_filename=self.filename_prefix)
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
		self.timeframes = None

	def set_timeframes(self, min_times:list, max_times:list):
		if len(min_times) == len(max_times):
			self.timeframes = [[min_times[i], max_times[i]] for i in range(len(min_times))]
		else:
			## todo: raise exception or print warning
			return

	def run_plotter(self):
		#rpp = RPP.RouteProfilePlotter(self.activities)
		#self.add_task_child(rpp)
		#rpp.parse_data()
		#self.outputfilepath = rpp.plot(self.axis_x_key, self.axis_y_key, self.color_key, basename=self.filename_prefix, timeframes=self.timeframes)
		self.finish_progress()
		#return self.outputfilepath
