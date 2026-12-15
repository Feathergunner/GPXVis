#!usr/bin/python
# -*- coding: utf-8 -*-import string

import io
import os
import subprocess
from collections import defaultdict
from datetime import datetime, timedelta
import numpy as np
import matplotlib as mpl
from matplotlib import pyplot as plt
from matplotlib.collections import LineCollection
from PIL import Image, ImageDraw

from src.SubTask import SubTask
from src import ActivityPath as AP
from src import OSMMapDownloader as osmmd

from src.misc import ensure_dir_exists, ensure_unique_filename, get_sanitized_value, format_time_hours

from src.plotting import ColorManager as CM
from src.plotting import AxisSpecs as AS
from src.plotting.org_plotting import PLOT_WIDTH, PLOT_HEIGHT, PLOT_DPI, MAP_DPI, OUTPUT_BASE, SUBFOLDER_GRAPHS, SUBFOLDER_MAPS, SUBFOLDER_ANIMATIONS, SUBFOLDER_PORTRAIT

MONTHCODES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dez"]

def fig2img(fig):
	"""
	Convert a Matplotlib figure to a PIL Image and return it
	"""
	buf = io.BytesIO()
	fig.savefig(buf)
	buf.seek(0)
	img = Image.open(buf)
	return img

class PlotSpecificationObject():
	'''
	Base clsas for PlotSpecificationObject and MapSpecificationObject
	'''
	def __init__(self,
			key_color:AS.AxisSpecs=AS.AXIS_NOAXIS,
			split_type:str="length",
			split_size:int=1000,
			records_highlight:bool=False,
			records_only:bool=False,
			name_base:str="",
			outputfolder:str|None=None,
			dpi:int=100):
		# attribute that defines the color of the plot:
		self.key_color = key_color

		# dimension that is used to define splits:
		self.split_type = split_type
		# has to be one of Split.VALID_SPLIT_DIMENSIONS
		# split size in specified dimension:
		self.split_size = split_size

		# how do visualize records:
		self.records_highlight = records_highlight
		# if records_highlight == True, record segments are highlighted in the plot
		self.records_only = records_only
		# if records_only == True, only record segments are plotted
		self.name_base = name_base
		if outputfolder is None:
			self.outputfolder = OUTPUT_BASE
		else:
			self.outputfolder = outputfolder
		self.dpi = dpi

	def __str__(self):
		return "PlotSpecificationObject: c:"+str(self.key_color.label)+"("+str(self.key_color.datasource)+")"


class GraphSpecificationObject(PlotSpecificationObject):
	def __init__(self,
			key_x:AS.AxisSpecs,
			key_y:AS.AxisSpecs,
			key_color:AS.AxisSpecs=AS.AXIS_NOAXIS,
			split_type:str="length",
			split_size:int=1000,
			activity_aggregates:bool=False,
			split_aggregates:bool=False,
			records_highlight:bool=False,
			records_only:bool=False,
			name_base:str="graph",
			outputfolder:str|None=None,
			dpi:int=PLOT_DPI):
		super().__init__(key_color, split_type, split_size, records_highlight, records_only, name_base, outputfolder, dpi)
		self.key_x = key_x
		self.key_y = key_y
		
		activity_datasources = [AS.AxisDataSource.ACTIVITY, AS.AxisDataSource.ACTIVITY_DTO]
		self.activity_aggregates = (key_x.datasource in activity_datasources and key_y.datasource in activity_datasources)
		# if true, plot will contain only one datapoint for each activity
		# if false, the parameter split_aggregates defines the plot type

		if not self.activity_aggregates:
			self.split_aggregates = (key_x.datasource == AS.AxisDataSource.SPLIT or key_y.datasource == AS.AxisDataSource.SPLIT)
		# if true, plot will contain only one datapoint for each split
		#	e.g. for all kinds of plots of aggregated data
		# if false, splits are used for coloring only,
		#	e.g. for elevation profile, mapped routes, etc.

		#if self.activity_aggregates or self.split_aggregates:
		#	self.records_highlight = False
		#	self.records_only = False
		# if activity_aggregates or split_aggregates is set True, only aggregated split data is plotted,
		# so highlighting records is not possible
		# plotting only record data is not supported in this mode.

		## todo: verify that key_x and key_y correspond to the plot type as specified by activity_aggregates and split_aggregates
		## alterntively, set activity_aggregates and split_aggregates based on key_x and key_y?
		
	def __str__(self):
		return "GraphSpecificationObject: x:"+str(self.key_x.label)+"("+str(self.key_x.datasource)+"), y:"+str(self.key_y.label)+"("+str(self.key_y.datasource)+"), c:"+str(self.key_color.label)+"("+str(self.key_color.datasource)+")"


class MapSpecificationObject(PlotSpecificationObject):
	def __init__(self,
			detaillevel:int,
			key_color:AS.AxisSpecs=AS.AXIS_NOAXIS,
			split_type:str="length",
			split_size:int=1000,
			records_highlight:bool=False,
			records_only:bool=False,
			name_base:str="map",
			outputfolder:str|None=None,
			dpi:int=MAP_DPI):
		super().__init__(key_color, split_type, split_size, records_highlight, records_only, name_base, outputfolder, dpi)
		# map parameters:
		self.detaillevel = detaillevel
		self.add_border = True

		# map image size in pixel:
		self.dim_x:int|None = None#dim_x
		self.dim_y:int|None = None#dim_y

		# gps and maptile stats:
		# gps range of activity nodes:
		self.latitude_min:float|None = None
		self.latitude_max:float|None = None
		self.longitude_min:float|None = None
		self.longitude_max:float|None = None

		# map tile indices:
		self.tile_x_min:int|None = None
		self.tile_x_max:int|None = None
		self.tile_y_min:int|None = None
		self.tile_y_max:int|None = None
		self.tile_x_range:int|None = None
		self.tile_y_range:int|None = None

		# gps coordinates of tiles:
		self.latitude_mintile:float|None = None
		self.latitude_maxtile:float|None = None
		self.longitude_mintile:float|None = None
		self.longitude_maxtile:float|None = None
		self.tile_latitude_range:float|None = None
		self.tile_longitude_range:float|None = None

	def setup_map(self, latitude_min:float, latitude_max:float, longitude_min:float, longitude_max:float):
		self.latitude_min = latitude_min
		self.latitude_max = latitude_max
		self.longitude_min = longitude_min
		self.longitude_max = longitude_max

		# get min/max tile coordinates:
		(self.tile_x_min, self.tile_y_min) = osmmd.latlong_to_merccoords(self.latitude_min, self.longitude_min, self.detaillevel)
		(self.tile_x_max, self.tile_y_max) = osmmd.latlong_to_merccoords(self.latitude_max, self.longitude_max, self.detaillevel)
		self.tile_x_max += 1
		self.tile_y_min += 1
		if self.add_border:
			self.tile_x_min -= 1
			self.tile_x_max += 1
			self.tile_y_min += 1
			self.tile_y_max -= 1
	
		# compute tile ranges:
		(self.latitude_mintile, self.longitude_mintile) = osmmd.tile_xy_to_latlon(self.tile_x_min, self.tile_y_min, self.detaillevel)
		(self.latitude_maxtile, self.longitude_maxtile) = osmmd.tile_xy_to_latlon(self.tile_x_max, self.tile_y_max, self.detaillevel)
		self.tile_latitude_range = self.latitude_maxtile - self.latitude_mintile
		self.tile_longitude_range = self.longitude_maxtile - self.longitude_mintile
		self.tile_x_range = self.tile_x_max - self.tile_x_min
		self.tile_y_range = self.tile_y_max - self.tile_y_min


class BarplotSpecificationObject:
	def __init__(self,
			key_x:AS.AxisSpecs,
			keys_y:list,
			binsize:int,
			name_base:str="graph",
			outputfolder:str|None=None,
			dpi:int=PLOT_DPI):
		self.key_x = key_x
		self.keys_y = keys_y
		self.binsize = binsize

		self.name_base = name_base
		if outputfolder is None:
			self.outputfolder = OUTPUT_BASE
		else:
			self.outputfolder = outputfolder
		self.dpi = dpi


def get_point_on_map(lat:float, lon:float, mso:MapSpecificationObject) -> tuple:
	# Given map specification, compute pixel offset of lat/lon coordinate:
	# compute distance in full tiles from (0,0) on image:
	relx = (lon-mso.longitude_mintile)/mso.tile_longitude_range
	rely = ((lat-mso.latitude_mintile)/mso.tile_latitude_range)-1
	# compute absolute pixel distances, consider 1-tile-border:
	x = relx*(osmmd.MAP_DIM_TILE*mso.tile_x_range)
	y = rely*(osmmd.MAP_DIM_TILE*mso.tile_y_range)
	return (x, y)


class Activity():
	'''
	This class contains all relevant data about a single activity:
	- the metadata and aggregated statistics, as far as they are stored in the database
	- the list of nodes as parsed from the gpx-file
	- the list of records

	Contains functionalities to construct a plot
	'''
	def __init__(self, activity_dto, nodelist:list, recordlist:list=[]):
		# database.Activity.ActivityDTO:
		self.activity_dto = activity_dto
		# list of AP.NodeList:
		self.nodelist = nodelist
		# list of DBH.RecordDataDTO:
		self.records = recordlist

		# aggregated ativity data:
		self.full_activity = None
		# activity splits:
		self.splits = []
		# record splits:
		self.recordsplits = {}

		# gps range:
		self.latitude_min  = None
		self.latitude_max  = None
		self.longitude_min = None
		self.longitude_max = None

		# plot points:
		self.xs = []
		self.ys = []
		self.colors = []

	def init_gps_range(self, pso:PlotSpecificationObject|None=None):
		'''
		check all relevant nodes to determine range of gps coordinates:
		'''
		nodelists = []
		if pso is not None and pso.records_only:
			for record_id in self.recordsplits:
				nodelists.append(self.recordsplits[record_id].nodelist)
		else:
			nodelists.append(self.nodelist)
		for nodelist in nodelists:
			for node in nodelist:
				if node.is_valid():
					if self.latitude_min is None or node.latitude<self.latitude_min:
						self.latitude_min = node.latitude
					if self.latitude_max is None or node.latitude>self.latitude_max:
						self.latitude_max = node.latitude
					if self.longitude_min is None or node.longitude<self.longitude_min:
						self.longitude_min = node.longitude
					if self.longitude_max is None or node.longitude>self.longitude_max:
						self.longitude_max = node.longitude

	def init_splits(self, split_type, split_size:int, start_offset:int=0, pso:PlotSpecificationObject|None=None) -> None:
		# construct splits:
		self.full_activity = AP.Split(self.nodelist)
		if pso is None or not pso.records_only:
			self.splits = AP.construct_splits(self.nodelist, split_type, split_size, start_offset)
		if pso is not None and (pso.records_only or pso.records_highlight):
			self.recordsplits = {record.id : AP.construct_splits_from_recorddata(self.nodelist, record) for record in self.records}

	def get_complete_splits(self) -> list[AP.Split]:
		return [s for s in self.splits if s.is_complete]

	def _get_color_for_split(self, split:AP.Split, pso:PlotSpecificationObject, cm:CM.ColorManager):
		#if gso.key_color.datasource == AS.AxisDataSource.PATHNODE:
		#	return cm.get_color_by_node(split)
		if pso.key_color.datasource == AS.AxisDataSource.SPLIT:
			return cm.get_color_by_split(split)
		elif pso.key_color.datasource in [AS.AxisDataSource.ACTIVITY, AS.AxisDataSource.ACTIVITY_DTO]:
			return cm.get_color_by_activity(self)
		else:
			return None

	def _get_data(self, key:AS.AxisSpecs, split:AP.Split|None=None, node:AP.PathNode|None=None):
		'''
		get single datapoint based on key
		'''
		data = None
		if key.datasource == AS.AxisDataSource.PATHNODE:
			if node is not None:
				data = getattr(node, key.key)
		elif key.datasource == AS.AxisDataSource.SPLIT:
			if split is not None:
				data = getattr(split, key.key)
		elif key.datasource == AS.AxisDataSource.ACTIVITY:
			data = getattr(self.full_activity, key.key)
		elif key.datasource == AS.AxisDataSource.ACTIVITY_DTO:
			data = getattr(self.activity_dto, key.key)
		else:
			raise Exception("Unknown datasource")
			return None
		if key in AS.TIME_AXES:
			return get_sanitized_value(data)
		else:
			return data

	def _get_pathnode_point_on_map(self, node:AP.PathNode, mso:MapSpecificationObject) -> tuple:
		'''	
		constructs (x,y)-coords from a node's gps-datapoint, ready for lineplot
		'''
		if not node.is_valid():
			raise Exception("Error: node not valid!")

		assert node.latitude is not None
		assert node.longitude is not None

		return get_point_on_map(node.latitude, node.longitude, mso)

	def construct_plotpoints(self, gso:GraphSpecificationObject, cm:CM.ColorManager):
		# given GraphSpecificationObject and ColorManager, construct x, y and colors for plotting
		# reset data to be sure:
		self.xs = []
		self.ys = []
		self.colors = []

		if gso.activity_aggregates:
			# one datapoint per activity
			# SCATTERPLOT:
			self.xs.append(self._get_data(gso.key_x))
			self.ys.append(self._get_data(gso.key_y))
			self.colors.append(cm.get_color_by_activity(self))

		elif gso.split_aggregates:
			# one datapoint per split
			# SCATTERPLOT:
			if gso.records_only:
				splits = [self.recordsplits[id] for id in self.recordsplits]
			else:
				splits = self.get_complete_splits()
			for split in splits:
				self.xs.append(self._get_data(gso.key_x, split))
				self.ys.append(self._get_data(gso.key_y, split))
				self.colors.append(self._get_color_for_split(split, gso, cm))
		else:
			# one datapoint per node
			# LINEPLOT
			if gso.records_only:
				splits = [self.recordsplits[id] for id in self.recordsplits]
			else:
				splits = self.splits
			for split in splits:
				self.xs.append(np.asarray([self._get_data(gso.key_x, split, node) for node in split.nodelist]))
				self.ys.append(np.asarray([self._get_data(gso.key_y, split, node) for node in split.nodelist]))
				if gso.records_highlight:
					## todo: set highlight color for nodes within record segments:
					## and linewidth(?)
					self.colors.append(self._get_color_for_split(split, gso, cm))
				else:
					self.colors.append(self._get_color_for_split(split, gso, cm))

	def construct_routepoints(self, mso:MapSpecificationObject, cm:CM.ColorManager):
		# given MapSpecificationObject and ColorManager, construct x, y and colors for plotting
		# reset data to be sure:
		self.xs = []
		self.ys = []
		self.colors = []

		if mso.records_only:
			## todo: plot only records
			for record in self.records:
				continue
		else:
			for split in self.splits:
				points = [self._get_pathnode_point_on_map(node, mso) for node in split.nodelist]
				self.xs.append(np.asarray([p[0] for p in points]))
				self.ys.append(np.asarray([p[1] for p in points]))
				if mso.records_highlight:
					## todo: set highlight color for nodes within record segments:
					## and linewidth(?)
					self.colors.append(self._get_color_for_split(split, mso, cm))
				else:
					self.colors.append(self._get_color_for_split(split, mso, cm))

	def get_label_for_color(self, pso:PlotSpecificationObject) -> str:
		if pso.key_color == AS.AXIS_ACTIVITY:
			return self.activity_dto.name
		elif not pso.key_color.datasource == AS.AXIS_NOAXIS and pso.key_color.color_cat:
			return self._get_data(pso.key_color)
		else:
			return ""


class ActivityPlotter(SubTask):
	def __init__(self, activities:list):
		self.activities = activities
		self.add_legend = False

		self.cm = None
		self.figure = None
		self.axes = None
		self.plottype = None
		self.min_x = None
		self.max_x = None
		self.min_y = None
		self.max_y = None
		super().__init__("ActivityPlotter", 3+len(self.activities)//10)

	def _set_legend_flag(self, pso:PlotSpecificationObject):
		if not pso.key_color == AS.AXIS_NOAXIS and pso.key_color.color_cat:
			self.add_legend = True
		else:
			self.add_legend = False

	def _add_legend(self, pso:PlotSpecificationObject):
		if self.axes is None:
			raise Exception("Error: Axis not defined!")

		if not pso.key_color == AS.AXIS_ACTIVITY:
			# ensure that each label appears only once:
			handles, labels = self.axes.get_legend_handles_labels()
			by_label = dict(zip(labels, handles))
			self.axes.legend(by_label.values(), by_label.keys(), loc="upper right")
		else:
			self.axes.legend(loc="upper right")

	def _construct_plotname(self, so, prefix:str) -> str:
		plotname = so.name_base
		if len(prefix) > 0:
			plotname = prefix+"_"+plotname
		return plotname

	def _setup_colorbar(self, pso:PlotSpecificationObject):
		if not pso.key_color.color_cont:
			return
		if self.cm is None:
			raise Exception("Error! ColorManager not defined!")
		cmmap_norm = mpl.colors.Normalize(vmin=get_sanitized_value(self.cm.min_value), vmax=get_sanitized_value(self.cm.max_value))
		cmap = mpl.colormaps[self.cm.colormap_name]
		sm = mpl.cm.ScalarMappable(norm=cmmap_norm, cmap=cmap)
		cbar = plt.colorbar(sm, ax=self.axes, orientation='horizontal', pad=0.1, aspect=30)
		color_ticks, color_tick_labels = self.cm.get_color_legend_data()
		colorbar_label = pso.key_color.label
		if len(pso.key_color.unit) > 0:
			colorbar_label += " ("+pso.key_color.unit+")"
		cbar.set_label(colorbar_label)
		cbar.set_ticks(color_ticks)
		cbar.set_ticklabels(color_tick_labels)

	def _save_image_and_finish(self, result_filename:str, outputfolder:str, _pad_inches:float, _dpi:int) -> str:
		if self.figure is None:
			raise Exception("Error! No figure defined.")
		# save plot:
		#ensure_dir_exists(path)
		outputpath = os.path.join(outputfolder, ensure_unique_filename(outputfolder, result_filename)+".png")
		self.figure.savefig(outputpath, bbox_inches='tight', pad_inches=_pad_inches, dpi=_dpi)
		plt.close('all')
		self.finish_progress()
		return outputpath


class ActivityDataPlotter(ActivityPlotter):
	def __init__(self, activities:list, gso:GraphSpecificationObject):
		self.activities = activities
		self.gso = gso
		super().__init__(activities)
		self._set_legend_flag(gso)

	def _construct_plotname(self, prefix:str) -> str:
		plotname = super()._construct_plotname(self.gso, prefix)
		plotname += "_"+self.gso.key_x.label+"_"+self.gso.key_y.label
		return plotname

	def _setup_plottype(self):
		if not (self.gso.key_x.datasource == AS.AxisDataSource.PATHNODE and self.gso.key_y.datasource == AS.AxisDataSource.PATHNODE):
			self.plottype = "scatterplot"
		else:
			self.plottype = "lineplot"

	def _construct_plotdata(self):
		for activity in self.activities:
			activity.construct_plotpoints(self.gso, self.cm)

		if self.plottype == "scatterplot":
			self.min_x = min([min(activity.xs) for activity in self.activities])
			self.max_x = max([max(activity.xs) for activity in self.activities])
			self.min_y = min([min(activity.ys) for activity in self.activities])
			self.max_y = max([max(activity.ys) for activity in self.activities])
		else:
			self.min_x = min([min([min(split) for split in activity.xs]) for activity in self.activities])
			self.max_x = max([max([max(split) for split in activity.xs]) for activity in self.activities])
			self.min_y = min([min([min(split) for split in activity.ys]) for activity in self.activities])
			self.max_y = max([max([max(split) for split in activity.ys]) for activity in self.activities])

	def _setup_plot_axes(self):
		num_ticks = 10
		# x-axis:
		if self.gso.key_x.range_min is not None:
			axis_min_x = max(self.min_x, self.gso.key_x.range_min)
		else:
			axis_min_x = self.min_x
		if self.gso.key_x.range_max is not None:
			axis_max_x = min(self.max_x, self.gso.key_x.range_max)
		else:
			axis_max_x = self.max_x
		axis_diff_x = axis_max_x-axis_min_x
		
		if get_sanitized_value(axis_diff_x) > 0:
			xtickrange = [axis_min_x+i*(axis_diff_x/num_ticks) for i in range(num_ticks+1)]
		else:
			xtickrange = [axis_min_x]
		xticklabels = [self.gso.key_x.format(x) for x in xtickrange]
		
		# y-axis:
		if self.gso.key_y.range_min is not None:
			axis_min_y = max(self.min_y, self.gso.key_y.range_min)
		else:
			axis_min_y = self.min_y
		if self.gso.key_y.range_max is not None:
			axis_max_y = min(self.max_y, self.gso.key_y.range_max)
		else:
			axis_max_y = self.max_y
		axis_diff_y = axis_max_y - axis_min_y

		if get_sanitized_value(axis_diff_y) > 0:
			ytickrange = [axis_min_y+i*(axis_diff_y/num_ticks) for i in range(num_ticks+1)]
		else:
			ytickrange = [axis_min_y]
		yticklabels = [self.gso.key_y.format(y) for y in ytickrange]

		if self.gso.key_x in AS.TIME_AXES:
			axis_max_x = get_sanitized_value(axis_max_x)
			axis_min_x = get_sanitized_value(axis_min_x)
			axis_diff_x = get_sanitized_value(axis_diff_x)
			xtickrange = [get_sanitized_value(x) for x in xtickrange]

		if self.gso.key_y in AS.TIME_AXES:
			axis_max_y = get_sanitized_value(axis_max_y)
			axis_min_y = get_sanitized_value(axis_min_y)
			axis_diff_y = get_sanitized_value(axis_diff_y)
			ytickrange = [get_sanitized_value(y) for y in ytickrange]

		self.axes.set_xlim(axis_min_x-(axis_diff_x/20), axis_max_x+(axis_diff_x/20))
		self.axes.set_ylim(axis_min_y-(axis_diff_y/20), axis_max_y+(axis_diff_y/20))
		self.axes.set_xticks(xtickrange, xticklabels, rotation=20)
		self.axes.set_yticks(ytickrange, yticklabels)
		self.axes.set_xlabel(self.gso.key_x.get_label_with_unit())
		self.axes.set_ylabel(self.gso.key_y.get_label_with_unit())

	def plot_data(self, filename_prefix:str="") -> str:
		# parse activity data, construct splits:
		for activity in self.activities:
			activity.init_splits(self.gso.split_type, self.gso.split_size, pso=self.gso)

		# init plot:
		self.figure, self.axes = plt.subplots(figsize=(PLOT_WIDTH, PLOT_HEIGHT), dpi=self.gso.dpi)
		self.cm = CM.ColorManager(self, self.gso)
		self._setup_colorbar(self.gso)
		self._setup_plottype()
		self._construct_plotdata()
		self._setup_plot_axes()

		# plot data:
		for i in range(len(self.activities)):
			activity_label = ""
			if self.add_legend:
				activity_label = self.activities[i].get_label_for_color(self.gso)
			if self.plottype == "lineplot":
				segments = []
				num_of_splitssegments = None
				if self.gso.records_only:
					num_of_splitssegments = len(self.activities[i].recordsplits)
				else:
					num_of_splitssegments = len(self.activities[i].splits)
				for j in range(num_of_splitssegments):
					points = np.asarray([[self.activities[i].xs[j][k], self.activities[i].ys[j][k]] for k in range(len(self.activities[i].xs[j]))])
					segments.append(points)
				segment_colors = [self.activities[i].colors[j] for j in range(num_of_splitssegments)]
				self.axes.add_collection(LineCollection(segments, colors=segment_colors, label=activity_label))
			elif self.plottype == "scatterplot":
				self.axes.scatter(self.activities[i].xs, self.activities[i].ys, color=self.activities[i].colors, label=activity_label)
			if (i>0 and i%10 == 0):
				self.progress += 1

		if self.add_legend:
			self._add_legend(self.gso)

		result_filename = self._construct_plotname(filename_prefix)
		outputfolder = os.path.join(self.gso.outputfolder, SUBFOLDER_GRAPHS)
		outputpath = self._save_image_and_finish(result_filename, outputfolder, _pad_inches=0.2, _dpi=self.gso.dpi)
		return outputpath

class ActivityAggregatedPlotter(ActivityPlotter):
	def __init__(self, activities:list, bso:BarplotSpecificationObject):
		self.activities = activities
		self.bso = bso
		super().__init__(activities)

	def _setup_bins(self):
		self.bins_count = []
		self.bins_distance = []
		self.bins_elevation = []
		self.months = []
		if not self.activities:
			return

		months_with_activities = {}
		for act in self.activities:
			month = (act.activity_dto.datetime.year, act.activity_dto.datetime.month)
			if month not in months_with_activities:
				months_with_activities[month] = []
			months_with_activities[month].append(act)	
			#months_with_activities[month] = months_with_activities.get(month, 0) + 1

		first = min(months_with_activities)
		last = max(months_with_activities)

		self.months = []
		self.bins = []
		year, month = first

		while (year, month) <= last:
			self.months.append((year, month))
			if (year,month) in months_with_activities:
				self.bins_count.append(len(months_with_activities[(year, month)]))
				self.bins_distance.append(sum([act.activity_dto.distance for act in months_with_activities[(year, month)]])/1000)
				self.bins_elevation.append(sum([act.activity_dto.elevation for act in months_with_activities[(year, month)]]))
			else:
				self.bins_count.append(0)
				self.bins_distance.append(0)
				self.bins_elevation.append(0)

			if month == 12:
				year += 1
				month = 1
			else:
				month += 1

	def plot_data(self, filename_prefix:str="") -> str:
		# init data:
		self._setup_bins()
		x = [str(year)+","+str(month) for (year, month) in self.months]
		# init plot:
		self.figure, self.axes = plt.subplots(figsize=(PLOT_WIDTH, PLOT_HEIGHT), dpi=self.bso.dpi)
		ax_count = self.axes
		ax_distance = self.axes.twinx()
		ax_elevation = self.axes.twinx()
		
		# Move the third axis spine outward so it doesn't overlap ax_distance.
		ax_elevation.spines["right"].set_position(("outward", 60))
		
		# Keep the extra axis backgrounds transparent so they don't cover the bars.
		ax_distance.patch.set_visible(False)
		ax_elevation.patch.set_visible(False)
		x_ticks = np.arange(0, len(self.months),1)
		width = 0.22
		
		ax_count.bar(x_ticks - width, self.bins_count, width, color="tab:blue", label="Number of Activities")
		ax_distance.bar(x_ticks, self.bins_distance, width, color="tab:orange", label="Distance")
		ax_elevation.bar(x_ticks + width, self.bins_elevation, width, color="tab:green", label="Elevation gain")

		#self.axes.set_xlabel("Month")
		self.axes.set_xticks(x_ticks)
		self.axes.set_xticklabels([MONTHCODES[m-1]+" "+str(y) for (y,m) in self.months], rotation=70)

		# set up y-axes:
		count_color = "tab:blue"
		distance_color = "tab:orange"
		elevation_color = "tab:green"
		axescolors = [count_color, distance_color, elevation_color]

		ax_count.set_yticks(range(0,int(max(self.bins_count))+5,5))
		ax_count.set_ylabel("Number of Activities", color=count_color)
		ax_count.tick_params(axis="y", colors=count_color)
		ax_count.spines["left"].set_color(count_color)
		
		ax_distance.set_yticks(range(0,int(max(self.bins_distance))+10,50))
		ax_distance.set_ylabel("Total Distance (km)", color=distance_color)
		ax_distance.tick_params(axis="y", colors=distance_color)
		ax_distance.spines["right"].set_color(distance_color)

		ax_elevation.set_yticks(range(0,int(max(self.bins_elevation))+250,1000))
		ax_elevation.set_ylabel("Total Elevation gain (m)", color=elevation_color)
		ax_elevation.tick_params(axis="y", colors=elevation_color)
		ax_elevation.spines["right"].set_color(elevation_color)
		ax_elevation.spines["right"].set_position(("outward", 60))

		# add gridlines:
		axes = [ax_count, ax_distance, ax_elevation]
		for i in range(len(axes)):
			ax = axes[i]
			ax.set_axisbelow(True)
			ax.yaxis.grid(True, linestyle="--", linewidth=1, alpha=1, color=axescolors[i])

		result_filename = self._construct_plotname(self.bso, filename_prefix)
		outputfolder = os.path.join(self.bso.outputfolder, SUBFOLDER_GRAPHS)
		outputpath = self._save_image_and_finish(result_filename, outputfolder, _pad_inches=0.2, _dpi=self.bso.dpi)
		return outputpath


class ActivityDistanceTrendPlotter(ActivityPlotter):
	"""Plot monthly distance totals with a trailing seven-day daily average."""
	def __init__(self, activities:list, date_min=None, date_max=None):
		self.date_min = date_min
		self.date_max = date_max
		super().__init__(activities)

	def plot_data(self, filename_prefix:str="") -> str:
		dated = [a for a in self.activities if a.activity_dto.datetime is not None]
		if not dated:
			raise ValueError("No dated activities available for the distance trend plot.")
		first_activity_day = min(a.activity_dto.datetime.date() for a in dated)
		last_activity_day = max(a.activity_dto.datetime.date() for a in dated)
		first_day = self.date_min or first_activity_day.replace(month=1, day=1)
		last_day = self.date_max or last_activity_day
		day_count = (last_day - first_day).days + 1
		daily_distance = np.zeros(day_count)
		monthly_distance = defaultdict(float)
		for activity in dated:
			activity_date = activity.activity_dto.datetime.date()
			if activity_date < first_day or activity_date > last_day:
				continue
			daily_distance[(activity_date - first_day).days] += (activity.activity_dto.distance or 0) / 1000
			monthly_distance[(activity_date.year, activity_date.month)] += (activity.activity_dto.distance or 0) / 1000
		moving_average = np.array([
			daily_distance[max(0, i - 6):i + 1].sum()
			for i in range(day_count)
		])

		month_keys = []
		month_cursor = first_day.replace(day=1)
		last_month = last_day.replace(day=1)
		while month_cursor <= last_month:
			month_keys.append((month_cursor.year, month_cursor.month))
			if month_cursor.month == 12:
				month_cursor = month_cursor.replace(year=month_cursor.year + 1, month=1)
			else:
				month_cursor = month_cursor.replace(month=month_cursor.month + 1)
		month_dates = [datetime(year, month, 15) for year, month in month_keys]
		month_values = [monthly_distance.get(key, 0) for key in month_keys]
		fig, ax_distance = plt.subplots(figsize=(PLOT_WIDTH, PLOT_HEIGHT), dpi=PLOT_DPI)
		ax_distance.bar(month_dates, month_values, width=20, color="tab:blue", alpha=0.75, label="Monthly distance")
		days = [first_day + timedelta(days=i) for i in range(day_count)]
		ax_distance.plot(days, moving_average, color="tab:orange", linewidth=2, label="Trailing 7-day distance")
		activity_dates = [activity.activity_dto.datetime for activity in dated]
		activity_distances = [(activity.activity_dto.distance or 0) / 1000 for activity in dated]
		ax_distance.scatter(activity_dates, activity_distances, color="red", s=28, alpha=0.8,
			label="Individual activities", zorder=4)
		ax_distance.set_ylabel("Distance (km for bars; km/week for line)")
		ax_distance.set_title("Monthly Distance and Trailing 7-Day Distance")
		ax_distance.set_xlabel("Date")
		ax_distance.grid(axis="y", linestyle="--", alpha=0.35)
		fig.autofmt_xdate(rotation=45)
		handles, labels = ax_distance.get_legend_handles_labels()
		ax_distance.legend(handles, labels, loc="upper left")
		self.figure = fig
		self.axes = ax_distance
		outputfolder = os.path.join(OUTPUT_BASE, SUBFOLDER_GRAPHS)
		result_filename = ensure_unique_filename(outputfolder, (filename_prefix or "distance_trend") + "_distance_trend")
		return self._save_image_and_finish(result_filename, outputfolder, _pad_inches=0.2, _dpi=PLOT_DPI)


class ActivityDistanceDistributionPlotter(ActivityPlotter):
	"""Plot activity counts in five-kilometre distance bins."""
	def plot_data(self, filename_prefix:str="") -> str:
		distances_km = [a.activity_dto.distance / 1000 for a in self.activities if a.activity_dto.distance is not None]
		max_distance = max(distances_km, default=0)
		bin_count = max(1, int(np.ceil(max_distance / 5)))
		bin_edges = np.arange(bin_count + 1) * 5
		counts, _ = np.histogram(distances_km, bins=bin_edges)
		fig, ax = plt.subplots(figsize=(PLOT_WIDTH, PLOT_HEIGHT), dpi=PLOT_DPI)
		positions = np.arange(bin_count)
		ax.bar(positions, counts, width=0.9, color="tab:blue")
		ax.set_xticks(positions)
		ax.set_xticklabels([f"{i * 5}–{(i + 1) * 5} km" for i in positions], rotation=45, ha="right")
		ax.set_xlabel("Activity distance")
		ax.set_ylabel("Number of activities")
		ax.set_title("Activity Distance Distribution (5 km bins)")
		ax.set_ylim(bottom=0, top=max(1, max(counts, default=0) * 1.12))
		ax.grid(axis="y", linestyle="--", alpha=0.35)
		self.figure = fig
		self.axes = ax
		outputfolder = os.path.join(OUTPUT_BASE, SUBFOLDER_GRAPHS)
		result_filename = ensure_unique_filename(outputfolder, (filename_prefix or "distance_distribution") + "_distance_bins")
		return self._save_image_and_finish(result_filename, outputfolder, _pad_inches=0.2, _dpi=PLOT_DPI)


class ActivityDataPortraitPlotter(ActivityPlotter):
	"""Create a shareable image summarizing one athlete and activity type."""
	def __init__(self, activities:list, records:list, athlete_name:str, activity_type_name:str,
			date_min=None, date_max=None):
		self.records = records
		self.athlete_name = athlete_name or "Athlete"
		self.activity_type_name = activity_type_name or "Activity"
		self.date_min = date_min
		self.date_max = date_max
		super().__init__(activities)

	def plot_data(self, filename_prefix:str="") -> str:
		if not self.activities:
			raise ValueError("No activities found for the selected filters and date range.")

		# Reuse the monthly aggregation used by the statistics bar plot.
		#monthly_activities = [Activity(activity, []) for activity in self.activities]
		monthly = ActivityAggregatedPlotter(self.activities, BarplotSpecificationObject(None, None, None))
		monthly._setup_bins()

		by_month_hour = defaultdict(int)
		for activity in self.activities:
			start = activity.activity_dto.datetime
			if start is None or activity.activity_dto.duration is None or activity.activity_dto.duration <= 0:
				continue
			end = start + timedelta(seconds=activity.activity_dto.duration)
			cursor = start.replace(minute=0, second=0, microsecond=0)
			last_slot = (end - timedelta(microseconds=1)).replace(minute=0, second=0, microsecond=0)
			while cursor <= last_slot:
				by_month_hour[(cursor.year, cursor.month, cursor.hour)] += 1
				cursor += timedelta(hours=1)

		total_distance = sum(a.activity_dto.distance or 0 for a in self.activities)
		total_elevation = sum(a.activity_dto.elevation or 0 for a in self.activities)
		total_duration = sum(a.activity_dto.duration or 0 for a in self.activities)
		valid_distance = [a.activity_dto for a in self.activities if a.activity_dto.distance is not None]
		valid_elevation = [a.activity_dto for a in self.activities if a.activity_dto.elevation is not None]
		longest = max(valid_distance, key=lambda a: a.distance) if valid_distance else None
		mostelevation = max(valid_elevation, key=lambda a: a.elevation) if valid_elevation else None

		best_records = {}
		for record in self.records:
			if record.time is None:
				continue
			if record.recordtype_id not in best_records or record.time < best_records[record.recordtype_id].time:
				best_records[record.recordtype_id] = record

		months = monthly.months
		month_labels = [datetime(year, month, 1).strftime("%b %y") for year, month in months]
		heat = np.array([[by_month_hour.get((year, month, hour), 0) for hour in range(24)] for year, month in months])
		heatmap_height = max(6.0, len(months) * 0.28)
		fig = plt.figure(figsize=(16, 14 + heatmap_height), constrained_layout=True)
		grid = fig.add_gridspec(5, 2, height_ratios=[3,3,3, 2, heatmap_height])
		date_label = lambda value: value.strftime("%d %b %Y") if value else "unknown"
		fig.suptitle(
			f"{self.activity_type_name} Data Portrait of {self.athlete_name} from {date_label(self.date_min)} until {date_label(self.date_max)}",
			fontsize=20, fontweight="bold")

		ax_count = fig.add_subplot(grid[0, :])
		ax_distance = ax_count.twinx()
		ax_elevation = ax_count.twinx()
		ax_elevation.spines["right"].set_position(("outward", 62))
		indices = np.arange(len(months))
		width = 0.22
		ax_count.bar(indices - width, monthly.bins_count, width, color="tab:blue", label="Activities")
		ax_distance.bar(indices, monthly.bins_distance, width, color="tab:orange", label="Distance (km)")
		ax_elevation.bar(indices + width, monthly.bins_elevation, width, color="tab:green", label="Elevation (m)")
		ax_count.set_xticks(indices)
		ax_count.set_xticklabels(month_labels, rotation=45, ha="right")
		ax_count.set_ylabel("Number of Activities", color="tab:blue")
		ax_distance.set_ylabel("Distance (km)", color="tab:orange")
		ax_elevation.set_ylabel("Elevation gain (m)", color="tab:green")
		ax_count.set_title("Monthly activity")
		ax_count.grid(axis="y", linestyle="--", alpha=0.35)
		max_count = max(monthly.bins_count, default=0)
		count_max = max(5, (max_count // 5 + 1) * 5)
		# Keep one extra tick interval beyond the tallest activity-count bar,
		# leaving clear space for the legend inside the axes.
		count_axis_max = count_max + 5
		ax_count.set_ylim(0, count_axis_max)
		ax_count.set_yticks(np.arange(0, count_axis_max + 1, 5))
		# Each bar series uses a separate y-axis, so give each axis headroom for
		# the shared legend rather than only expanding the activity-count axis.
		max_distance = max(monthly.bins_distance, default=0)
		max_elevation = max(monthly.bins_elevation, default=0)
		ax_distance.set_ylim(0, max_distance * 1.25 if max_distance > 0 else 1)
		ax_elevation.set_ylim(0, max_elevation * 1.25 if max_elevation > 0 else 1)
		handles, labels = [], []
		for axis in (ax_count, ax_distance, ax_elevation):
			h, l = axis.get_legend_handles_labels()
			handles.extend(h); labels.extend(l)
		ax_count.legend(handles, labels, loc="upper left", ncol=3, frameon=False)

		# Distance-only view: monthly totals, seven-day rolling distance, and
		# individual activities, alongside their 5 km distance distribution.
		dated_activities = [a for a in self.activities if a.activity_dto.datetime is not None]
		if dated_activities:
			first_activity_day = min(a.activity_dto.datetime.date() for a in dated_activities)
			last_activity_day = max(a.activity_dto.datetime.date() for a in dated_activities)
			trend_start = self.date_min.date() if isinstance(self.date_min, datetime) else self.date_min
			trend_end = self.date_max.date() if isinstance(self.date_max, datetime) else self.date_max
			trend_start = trend_start or first_activity_day.replace(month=1, day=1)
			trend_end = trend_end or last_activity_day
			trend_days_count = max(1, (trend_end - trend_start).days + 1)
			daily_distances = np.zeros(trend_days_count)
			month_distances = defaultdict(float)
			for activity in dated_activities:
				activity_date = activity.activity_dto.datetime.date()
				if trend_start <= activity_date <= trend_end:
					distance_km = (activity.activity_dto.distance or 0) / 1000
					daily_distances[(activity_date - trend_start).days] += distance_km
					month_distances[(activity_date.year, activity_date.month)] += distance_km
			trend_values = np.array([
				daily_distances[max(0, day - 6):day + 1].sum()
				for day in range(trend_days_count)
			])
			trend_dates = [trend_start + timedelta(days=day) for day in range(trend_days_count)]
			trend_months = []
			month_cursor = trend_start.replace(day=1)
			while month_cursor <= trend_end.replace(day=1):
				trend_months.append((month_cursor.year, month_cursor.month))
				month_cursor = month_cursor.replace(year=month_cursor.year + (month_cursor.month == 12), month=(month_cursor.month % 12) + 1)
			trend_month_dates = [datetime(year, month, 15) for year, month in trend_months]
			trend_month_values = [month_distances.get(key, 0) for key in trend_months]
		else:
			trend_dates, trend_values, trend_month_dates, trend_month_values = [], [], [], []

		ax_trend = fig.add_subplot(grid[1, :])
		ax_trend.bar(trend_month_dates, trend_month_values, width=20, color="tab:blue", alpha=0.65, label="Monthly total distance")
		if trend_dates:
			ax_trend.plot(trend_dates, trend_values, color="tab:orange", linewidth=1.6, label="Trailing 7-day distance")
			ax_trend.scatter([a.activity_dto.datetime for a in dated_activities],
				[(a.activity_dto.distance or 0) / 1000 for a in dated_activities],
				color="red", s=20, alpha=0.8, label="Individual activities", zorder=4)
		ax_trend.set_title("Distance over time", loc="left", fontweight="bold")
		ax_trend.set_ylabel("Distance (km)")
		ax_trend.grid(axis="y", linestyle="--", alpha=0.3)
		ax_trend.legend(loc="upper left", fontsize=8)
		ax_trend.tick_params(axis="x", labelrotation=35)

		ax_distribution = fig.add_subplot(grid[2, 0])
		distance_values = [(a.activity_dto.distance or 0) / 1000 for a in self.activities if a.activity_dto.distance is not None]
		max_distance_km = max(distance_values, default=0)
		distance_bin_count = max(1, int(np.ceil(max_distance_km / 5)))
		distance_bins = np.arange(distance_bin_count + 1) * 5
		distance_counts, _ = np.histogram(distance_values, bins=distance_bins)
		bin_positions = np.arange(distance_bin_count)
		ax_distribution.bar(bin_positions, distance_counts, width=0.9, color="tab:purple")
		ax_distribution.set_xticks(bin_positions)
		ax_distribution.set_xticklabels([f"{i * 5}–{(i + 1) * 5}" for i in bin_positions], rotation=35, ha="right")
		ax_distribution.set_title("Activity distance distribution", loc="left", fontweight="bold")
		ax_distribution.set_xlabel("Distance (km)")
		ax_distribution.set_ylabel("Activities")
		ax_distribution.grid(axis="y", linestyle="--", alpha=0.3)

		ax_elevation_distribution = fig.add_subplot(grid[2, 1])
		elevation_values = [max(0, int(a.activity_dto.elevation or 0)) for a in self.activities if a.activity_dto.elevation is not None]
		elevation_bin_indices = [max(0, int(np.ceil(elevation / 100)) - 1) for elevation in elevation_values]
		elevation_bin_count = max(1, max(elevation_bin_indices, default=0) + 1)
		elevation_counts = np.bincount(elevation_bin_indices, minlength=elevation_bin_count)
		elevation_positions = np.arange(elevation_bin_count)
		ax_elevation_distribution.bar(elevation_positions, elevation_counts, width=0.9, color="tab:green")
		ax_elevation_distribution.set_xticks(elevation_positions)
		ax_elevation_distribution.set_xticklabels([
			"0–100" if i == 0 else f"{i * 100 + 1}–{(i + 1) * 100}"
			for i in elevation_positions
		], rotation=35, ha="right")
		ax_elevation_distribution.set_title("Activity elevation gain distribution", loc="left", fontweight="bold")
		ax_elevation_distribution.set_xlabel("Elevation gain (m)")
		ax_elevation_distribution.set_ylabel("Activities")
		ax_elevation_distribution.grid(axis="y", linestyle="--", alpha=0.3)

		ax_summary = fig.add_subplot(grid[3, 0]); ax_summary.axis("off")
		ax_summary.set_title("Overview", loc="left", fontweight="bold")
		summary_rows = [
			("Activities", f"{len(self.activities):,}"),
			("Total distance", f"{total_distance / 1000:.1f} km"),
			("Total elevation gain", f"{total_elevation:.0f} m"),
			("Total duration", format_time_hours(total_duration, include_seconds=False) + " hours"),
			("Longest activity", f"{longest.distance / 1000:.1f} km ({longest.date})" if longest else "—"),
			("Most elevation", f"{mostelevation.elevation:.0f} m ({mostelevation.date})" if mostelevation else "—"),
		]
		table = ax_summary.table(cellText=summary_rows, loc="center", cellLoc="left", colLoc="left")
		table.auto_set_font_size(False); table.set_fontsize(10); table.scale(1, 1.55)
		for (row, _), cell in table.get_celld().items():
			if row == 0: cell.set_text_props(weight="bold", color="white"); cell.set_facecolor("#34495e")
			elif row % 2 == 0: cell.set_facecolor("#eef3f6")

		ax_records = fig.add_subplot(grid[3, 1]); ax_records.axis("off")
		ax_records.set_title("Records", loc="left", fontweight="bold")
		record_rows = [[r.rtype_name, f"{r.rtype_distance:g} km", r.time_hms, r.date] for r in sorted(best_records.values(), key=lambda r: r.time)]
		if not record_rows:
			record_rows = [["No saved records in this range", "", "", ""]]
		record_table = ax_records.table(cellText=record_rows, colLabels=["Record", "Distance", "Time", "Date"], loc="center", cellLoc="left", colLoc="left")
		record_table.auto_set_font_size(False); record_table.set_fontsize(9); record_table.scale(1, 1.35)
		for (row, _), cell in record_table.get_celld().items():
			if row == 0: cell.set_text_props(weight="bold", color="white"); cell.set_facecolor("#34495e")
			elif row % 2 == 0: cell.set_facecolor("#eef3f6")

		# Keep the heatmap full width and give its month rows enough height to
		# make each hourly cell closer to square. Place the color scale in a
		# dedicated, narrow axis immediately beside it.
		heat_layout = grid[4, :].subgridspec(1, 2, width_ratios=[1, 0.025], wspace=0.035)
		ax_heat = fig.add_subplot(heat_layout[0, 0])
		image = ax_heat.imshow(heat, aspect="auto", interpolation="nearest", cmap="magma")
		ax_heat.set_title("When You Get Moving", loc="left", fontweight="bold")
		ax_heat.set_yticks(np.arange(len(months))); ax_heat.set_yticklabels(month_labels)
		ax_heat.set_xticks(np.arange(24)); ax_heat.set_xticklabels([f"{hour:02d}:00" for hour in range(24)])
		colorbar_axis = fig.add_subplot(heat_layout[0, 1])
		fig.colorbar(image, cax=colorbar_axis, label="Activities during the hour")

		outputfolder = os.path.join(OUTPUT_BASE, SUBFOLDER_PORTRAIT)
		ensure_dir_exists(outputfolder)
		base = filename_prefix.strip() or "data_portrait"
		base = "".join(c if c.isalnum() or c in "-_" else "_" for c in base)
		result_filename = ensure_unique_filename(outputfolder, base) + ".png"
		outputpath = os.path.join(outputfolder, result_filename)
		fig.savefig(outputpath, bbox_inches="tight", pad_inches=0.2, dpi=PLOT_DPI)
		plt.close(fig)
		self.finish_progress()
		return outputpath


class ActivityMapPlotter(ActivityPlotter):
	def __init__(self, activities:list, mso:MapSpecificationObject):
		self.activities = activities
		self.mso = mso
		super().__init__(activities)
		self._set_legend_flag(mso)

	def _construct_gps_stats(self) -> None:
		'''
		Computes all stats required for plotting the gpx data onto a map.
		'''
		if len(self.activities) == 0:
			raise Exception("Error: no activities!")
		latitude_min:float|None = None
		latitude_max:float|None = None
		longitude_min:float|None = None
		longitude_max:float|None = None
		# get min/max lon/lat from all activities:
		for activity in self.activities:
			activity.init_gps_range()
			if latitude_min is None or latitude_min > activity.latitude_min:
				latitude_min = activity.latitude_min
			if latitude_max is None or latitude_max < activity.latitude_max:
				latitude_max = activity.latitude_max
			if longitude_min is None or longitude_min > activity.longitude_min:
				longitude_min = activity.longitude_min
			if longitude_max is None or longitude_max < activity.longitude_max:
				longitude_max = activity.longitude_max

		self.mso.setup_map(latitude_min, latitude_max, longitude_min, longitude_max)

	def _construct_map(self) -> None:
		'''
		Construct a map that covers the required GPS frame, download map tiles if neccessary.
		'''
		# prepare stats:
		self._construct_gps_stats()

		if not (isinstance(self.mso.latitude_min, float) and isinstance(self.mso.latitude_max, float) and isinstance(self.mso.longitude_min, float) and isinstance(self.mso.longitude_max, float)):
			raise Exception("Error: MapSpecificationObject not fully initialized!")

		# get map:
		mapdownloader = osmmd.OSMMapDownloader(self.mso.latitude_min, self.mso.latitude_max, self.mso.longitude_min, self.mso.longitude_max, zoom=self.mso.detaillevel, add_border=self.mso.add_border)
		self.add_task_child(mapdownloader)

		try:
			mapdownloader.get_map()
			mapimage = Image.open(mapdownloader.filepath)
		
			# set up figure:
			im_x, im_y = mapimage.size
			width_inches = im_x / self.mso.dpi
			height_inches = im_y / self.mso.dpi

			# init plot:
			self.figure, self.axes = plt.subplots(figsize=(width_inches, height_inches), dpi=self.mso.dpi)
			self.axes.set_zorder(1)
			self.axes.set_position((0, 0, 1, 1))
			self.axes.set_axis_off()

			# update mso:
			self.mso.dim_x = im_x
			self.mso.dim_y = im_y
		
			# plot map:
			plt.imshow(mapimage)
		except FileNotFoundError:
			print ("no map image. plot route graph without map.")

	def _construct_routepoints(self):
		'''
		Given a fully configured MapSpecificationObject and a ColorManager,
		construct for every activity the x,y-coordinates of the route in the image dimension.
		'''
		for activity in self.activities:
			activity.construct_routepoints(self.mso, self.cm)

	def plot_routes(self, filename_prefix:str="") -> str:
		# parse activity data, construct splits:
		for activity in self.activities:
			activity.init_splits(self.mso.split_type, self.mso.split_size, pso=self.mso)
		# download and construct map image:
		self._construct_map()
		# init colormanager:
		self.cm = CM.ColorManager(self, self.mso)
		# construct plot coordinates:
		self._construct_routepoints()

		# plot routes on map
		for i in range(len(self.activities)):
			segments = []
			for j in range(len(self.activities[i].splits)):
				if j>0:
					points = [[self.activities[i].xs[j-1][-1], self.activities[i].ys[j-1][-1]]]
				else:
					points = []
				points += [[self.activities[i].xs[j][k], self.activities[i].ys[j][k]] for k in range(len(self.activities[i].xs[j]))]
				segments.append(np.asarray(points))
			segment_colors = [self.activities[i].colors[j] for j in range(len(self.activities[i].splits))]
			segment_label = ""
			if self.add_legend:
				segment_label = self.activities[i].get_label_for_color(self.mso)
			self.axes.add_collection(LineCollection(segments, colors=segment_colors, label=segment_label))
			if (i>0 and i%10 == 0):
				self.progress += 1

		if self.add_legend:
			self._add_legend(self.mso)

		if self.mso.add_border:
			# reduce margin to fixed size in all directions:
			(x_a, y_a) = get_point_on_map(self.mso.latitude_min, self.mso.longitude_max, self.mso)
			(x_b, y_b) = get_point_on_map(self.mso.latitude_max, self.mso.longitude_min, self.mso)
			x_min = int(min(x_a, x_b) - self.mso.dpi)
			x_max = int(max(x_a, x_b) + self.mso.dpi)
			y_min = int(min(y_a, y_b) - self.mso.dpi)
			y_max = int(max(y_a, y_b) + self.mso.dpi)
			self.axes.set_xlim(x_min, x_max)
			self.axes.set_ylim(y_max, y_min)

		plt.tight_layout()
		plt.axis('off')

		result_filename = self._construct_plotname(self.mso, filename_prefix)
		outputfolder = os.path.join(self.mso.outputfolder, SUBFOLDER_MAPS)
		outputpath = self._save_image_and_finish(result_filename, outputfolder, _pad_inches=0.0, _dpi=self.mso.dpi)
		return outputpath

	def animate_routes(self,
			filename_prefix:str="",
			fps:int=10,
			synchronize_start:str="no",
			zoom_in:bool=True,
			img_dim:int=512) -> None:

		# parse activity data, construct synchronized splits:
		startindices = [0]*len(self.activities)
		#if synchronize_start == "starttime":
		#	startindices = self._find_common_startindex_by_timestamp()
		#elif synchronize_start == "distance":
		#	startindices = self._find_common_startindex_by_distance()	
		for i in range(len(self.activities)):
			self.activities[i].init_splits(self.mso.split_type, self.mso.split_size, startindices[i])

		# download and construct map image:
		self._construct_map()
		# init colormanager:
		self.cm = CM.ColorManager(self, self.mso)
		# construct plot coordinates:
		self._construct_routepoints()

		# init filename, required as target for ffmpeg output stream: 
		outputfolder = os.path.join(self.mso.outputfolder, SUBFOLDER_ANIMATIONS)
		ensure_dir_exists(outputfolder)
		result_filename = self._construct_plotname(self.mso, filename_prefix)
		outputpath = os.path.join(outputfolder, ensure_unique_filename(outputfolder, result_filename, "mp4")+".mp4")

		if zoom_in:
			# reset figure size
			self.figure.set_size_inches(img_dim/self.figure.dpi, img_dim/self.figure.dpi)
			self.mso.dim_x = img_dim
			self.mso.dim_y = img_dim

		# ffmpeg command with settings:
		cmd = [
			"ffmpeg",
			"-y",
			"-f", "rawvideo",
			"-vcodec", "rawvideo",
			"-pix_fmt", "rgba",
			"-s", f"{self.mso.dim_x}x{self.mso.dim_y}",
			"-r", str(fps),
			"-i", "-",
			"-an",
			"-c:v", "libx264",
			"-pix_fmt", "yuv420p",
			outputpath
		]

		# init plot:
		self.axes.set_axis_off()
		figure_size_inches = self.figure.get_size_inches()
		markerpoints = []
		for i in range(len(self.activities)):
			point, = self.axes.plot([], [], c=self.cm.get_color_by_activity(self.activities[i]), marker='o', markersize=400/self.mso.dpi, zorder=20+i)
			markerpoints.append(point)

		current_split_id = 0
		reached_final_split = False
		with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
			current_linecollection = None
			while not reached_final_split:
				# update process progress:
				#self.progress += 1
				segments = []
				reached_final_split = True
				for i in range(len(self.activities)):
					remaining_splits = False
					activity = self.activities[i]
					if current_split_id < len(activity.splits):
						remaining_splits = True
						# get line segment for split:
						if current_split_id > 0:
							linepoints = [[self.activities[i].xs[current_split_id-1][-1], self.activities[i].ys[current_split_id-1][-1]]]
						else:
							linepoints = []
						linepoints += [[self.activities[i].xs[current_split_id][k], self.activities[i].ys[current_split_id][k]] for k in range(len(self.activities[i].xs[current_split_id]))]
						segments.append(np.asarray(linepoints))

						endpoint_x = linepoints[-1][0]
						endpoint_y = linepoints[-1][1]
						markerpoints[i].set_data([[endpoint_x], [endpoint_y]])
					if zoom_in and i == 0:
						# zoom in to map section around current position:
						x_min = int(endpoint_x - img_dim/2)
						x_max = int(endpoint_x + img_dim/2)
						y_min = int(endpoint_y + img_dim/2)
						y_max = int(endpoint_y - img_dim/2)
						self.axes.set_xlim(x_min, x_max)
						self.axes.set_ylim(y_min, y_max)
				current_linecollection = LineCollection(segments, colors=[self.activities[i].colors[j] for j in range(len(self.activities[i].splits))])
				self.axes.add_collection(current_linecollection)
				reached_final_split = reached_final_split and not remaining_splits

				# convert pyplot plot to PIL image:
				frame = fig2img(plt.gcf())
				draw = ImageDraw.Draw(frame)
				# Send the frame directly to FFmpeg
				proc.stdin.write(frame.tobytes())

				current_split_id += 1
			proc.stdin.close()
			return_code = proc.wait()
			
		if return_code != 0:
			raise RuntimeError(f"FFmpeg exited with code {return_code}")
		self.finish_progress()
