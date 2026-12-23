#!usr/bin/python
# -*- coding: utf-8 -*-import string

import io
import os
import subprocess
import calendar
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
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
from src.plotting.org_plotting import PLOT_WIDTH, PLOT_HEIGHT, PLOT_DPI, MAP_DPI, OUTPUT_BASE, SUBFOLDER_GRAPHS, SUBFOLDER_MAPS, SUBFOLDER_ANIMATIONS, SUBFOLDER_PORTRAIT, COLORS_PROGRESS

MONTHCODES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dez"]

COLOR_COUNT = "tab:red"
COLOR_DISTANCE = "tab:blue"
COLOR_ELEVATION = "tab:green"

# get color from AS.AxisSpecs.key:
COLOR_BY_KEY = {
	"distance_km" : COLOR_DISTANCE,
	"elevation" : COLOR_ELEVATION
}

def get_calendar_month_bars(month_keys:list[tuple[int, int]]) -> tuple[list[datetime], list[int]]:
	"""Return month-start positions and exact calendar widths in days."""
	starts = [datetime(year, month, 1) for year, month in month_keys]
	widths = []
	for start in starts:
		if start.month == 12:
			next_month = start.replace(year=start.year + 1, month=1)
		else:
			next_month = start.replace(month=start.month + 1)
		widths.append((next_month - start).days)
	return starts, widths


def get_yearmonth_tuple_list(activities):
	months = []
	if not activities:
		return []

	months_with_activities = {}
	for act in activities:
		month = (act.activity_dto.datetime.year, act.activity_dto.datetime.month)
		if month not in months_with_activities:
			months_with_activities[month] = []
		months_with_activities[month].append(act)

	first = min(months_with_activities)
	last = max(months_with_activities)
	year, month = first
	while (year, month) <= last:
		months.append((year, month))
		if month == 12:
			year += 1
			month = 1
		else:
			month += 1
	return months


def fig2img(fig):
	"""
	Convert a Matplotlib figure to a PIL Image and return it
	"""
	buf = io.BytesIO()
	fig.savefig(buf)
	buf.seek(0)
	img = Image.open(buf)
	return img


def format_table(table):
	table.auto_set_font_size(False)
	table.set_fontsize(10)
	table.scale(1, 1.55)
	for (row, _), cell in table.get_celld().items():
		if row == 0:
			cell.set_text_props(weight="bold", color="white")
			cell.set_facecolor("#34495e")
		elif row % 2 == 0:
			cell.set_facecolor("#eef3f6")

class PlotSpecificationObject():
	'''
	Base clsas for PlotSpecificationObject and MapSpecificationObject
	'''
	def __init__(self,
			name_base:str="",
			outputfolder:str|None=None,
			dpi:int=100):
		self.name_base = name_base
		if outputfolder is None:
			self.outputfolder = OUTPUT_BASE
		else:
			self.outputfolder = outputfolder
		self.dpi = dpi

	def __str__(self):
		return "PlotSpecificationObject: "+self.name_base


class ColoredPlotSpecificationObject(PlotSpecificationObject):
	def __init__(self,
			key_color:AS.AxisSpecs=AS.AXIS_NOAXIS,
			color:str|None=None,
			name_base:str="",
			outputfolder:str|None=None,
			dpi:int=100):
		# attribute that defines the color of the plot:
		self.key_color = key_color
		# default color if key_color is AS.AXIS_NOAXIS:
		self.color = color

		self.name_base = name_base
		if outputfolder is None:
			self.outputfolder = OUTPUT_BASE
		else:
			self.outputfolder = outputfolder
		self.dpi = dpi

class DataPlotSpecificationObject(ColoredPlotSpecificationObject):
	def __init__(self,
			key_color:AS.AxisSpecs=AS.AXIS_NOAXIS,
			color:str|None=None,
			split_type:str="length",
			split_size:int=1000,
			records_highlight:bool=False,
			records_only:bool=False,
			name_base:str="",
			outputfolder:str|None=None,
			dpi:int=100):
		super().__init__(key_color, color, name_base, outputfolder, dpi)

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


class AggregatedPlotSpecificationObject(ColoredPlotSpecificationObject):
	def __init__(self,
			key_x:AS.AxisSpecs,
			key_y:AS.AxisSpecs,
			key_color:AS.AxisSpecs=AS.AXIS_NOAXIS,
			color:str|None=None,
			name_base:str="graph",
			outputfolder:str|None=None,
			dpi:int=PLOT_DPI):
		super().__init__(key_color, color, name_base, outputfolder, dpi)
		self.key_x = key_x
		self.key_y = key_y

		self.name_base = name_base
		if outputfolder is None:
			self.outputfolder = OUTPUT_BASE
		else:
			self.outputfolder = outputfolder
		self.dpi = dpi

	def __str__(self):
		return "AggregatedGraphSpecificationObject: x:"+str(self.key_x.label)+"("+str(self.key_x.datasource)+"), y:"+str(self.key_y.label)+"("+str(self.key_y.datasource)+"), c:"+str(self.key_color.label)+"("+str(self.key_color.datasource)+")"


class GraphSpecificationObject(DataPlotSpecificationObject):
	def __init__(self,
			key_x:AS.AxisSpecs,
			key_y:AS.AxisSpecs,
			key_color:AS.AxisSpecs=AS.AXIS_NOAXIS,
			color:str|None=None,
			split_type:str="length",
			split_size:int=1000,
			activity_aggregates:bool=False,
			split_aggregates:bool=False,
			records_highlight:bool=False,
			records_only:bool=False,
			name_base:str="graph",
			outputfolder:str|None=None,
			dpi:int=PLOT_DPI):
		super().__init__(key_color, color, split_type, split_size, records_highlight, records_only, name_base, outputfolder, dpi)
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


class MapSpecificationObject(DataPlotSpecificationObject):
	def __init__(self,
			detaillevel:int,
			key_color:AS.AxisSpecs=AS.AXIS_NOAXIS,
			color:str|None=None,
			split_type:str="length",
			split_size:int=1000,
			records_highlight:bool=False,
			records_only:bool=False,
			name_base:str="map",
			outputfolder:str|None=None,
			dpi:int=MAP_DPI):
		super().__init__(key_color, color, split_type, split_size, records_highlight, records_only, name_base, outputfolder, dpi)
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

	def init_gps_range(self, pso:DataPlotSpecificationObject|None=None):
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

	def init_splits(self, split_type, split_size:int, start_offset:int=0, pso:DataPlotSpecificationObject|None=None) -> None:
		# construct splits:
		self.full_activity = AP.Split(self.nodelist)
		if pso is None or not pso.records_only:
			self.splits = AP.construct_splits(self.nodelist, split_type, split_size, start_offset)
		if pso is not None and (pso.records_only or pso.records_highlight):
			self.recordsplits = {record.id : AP.construct_splits_from_recorddata(self.nodelist, record) for record in self.records}

	def get_complete_splits(self) -> list[AP.Split]:
		return [s for s in self.splits if s.is_complete]

	def _get_color_for_split(self, split:AP.Split, pso:DataPlotSpecificationObject, cm:CM.ColorManager):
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

	def construct_aggregated_plotpoint(self, sum_y_so_far:float, apso:AggregatedPlotSpecificationObject, cm:CM.ColorManager):
		# given AggregatedPlotSpecificationObject and ColorManager, construct x, y and colors for plotting
		self.xs = [self._get_data(apso.key_x)]
		self.ys = [sum_y_so_far+self._get_data(apso.key_y)]
		self.colors = [cm.get_color_by_activity(self)]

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

	def get_label_for_color(self, pso:DataPlotSpecificationObject) -> str:
		if pso.key_color == AS.AXIS_ACTIVITY:
			return self.activity_dto.name
		elif not pso.key_color.datasource == AS.AXIS_NOAXIS and pso.key_color.color_cat:
			return str(self._get_data(pso.key_color))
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

	def _set_legend_flag(self, pso:DataPlotSpecificationObject):
		if not pso.key_color == AS.AXIS_NOAXIS and pso.key_color.color_cat:
			self.add_legend = True
		else:
			self.add_legend = False

	def _add_legend(self, pso:DataPlotSpecificationObject):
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

	def _setup_plot_axes(self, so:GraphSpecificationObject|AggregatedPlotSpecificationObject, axes=None):
		if axes is None:
			axes = self.axes
		num_ticks = 10
		# x-axis:
		if so.key_x.range_min is not None:
			axis_min_x = max(self.min_x, so.key_x.range_min)
		else:
			axis_min_x = self.min_x
		if so.key_x.range_max is not None:
			axis_max_x = min(self.max_x, so.key_x.range_max)
		else:
			axis_max_x = self.max_x
		axis_diff_x = axis_max_x-axis_min_x
		
		if get_sanitized_value(axis_diff_x) > 0:
			xtickrange = [axis_min_x+i*(axis_diff_x/num_ticks) for i in range(num_ticks+1)]
		else:
			xtickrange = [axis_min_x]
		xticklabels = [so.key_x.format(x) for x in xtickrange]
		
		# y-axis:
		if so.key_y.range_min is not None:
			axis_min_y = max(self.min_y, so.key_y.range_min)
		else:
			axis_min_y = self.min_y
		if so.key_y.range_max is not None:
			axis_max_y = min(self.max_y, so.key_y.range_max)
		else:
			axis_max_y = self.max_y
		axis_diff_y = axis_max_y - axis_min_y

		if get_sanitized_value(axis_diff_y) > 0:
			ytickrange = [axis_min_y+i*(axis_diff_y/num_ticks) for i in range(num_ticks+1)]
		else:
			ytickrange = [axis_min_y]
		yticklabels = [so.key_y.format(y) for y in ytickrange]

		if so.key_x in AS.TIME_AXES:
			axis_max_x = get_sanitized_value(axis_max_x)
			axis_min_x = get_sanitized_value(axis_min_x)
			axis_diff_x = get_sanitized_value(axis_diff_x)
			xtickrange = [get_sanitized_value(x) for x in xtickrange]

		if so.key_y in AS.TIME_AXES:
			axis_max_y = get_sanitized_value(axis_max_y)
			axis_min_y = get_sanitized_value(axis_min_y)
			axis_diff_y = get_sanitized_value(axis_diff_y)
			ytickrange = [get_sanitized_value(y) for y in ytickrange]

		axes.set_xlim(axis_min_x-(axis_diff_x/20), axis_max_x+(axis_diff_x/20))
		axes.set_ylim(axis_min_y-(axis_diff_y/20), axis_max_y+(axis_diff_y/20))
		axes.set_xticks(xtickrange, xticklabels, rotation=20)
		axes.set_yticks(ytickrange, yticklabels)
		axes.set_xlabel(so.key_x.get_label_with_unit())
		axes.set_ylabel(so.key_y.get_label_with_unit())

	def _setup_plot_axes_adaptive(self, so:GraphSpecificationObject|AggregatedPlotSpecificationObject, axes=None, bounds_x=(None, None)):
		"""Set axes using rounded numeric ticks, with 5–10 ticks where possible."""
		if axes is None:
			axes = self.axes

		def setup_axis(axis_spec, data_min, data_max, is_x:bool):
			axis_min = max(data_min, axis_spec.range_min) if axis_spec.range_min is not None else data_min
			axis_max = min(data_max, axis_spec.range_max) if axis_spec.range_max is not None else data_max

			# plots are wide, so more steps on x-axis than on y-axis
			if is_x:
				optimal_stepnum = 10
			else:
				optimal_stepnum = 5

			# Preserve date axes as dates; their useful tick intervals are calendar
			# based and are handled separately from numeric measurements.
			if isinstance(axis_min, (datetime, date)):
				is_date_only = isinstance(axis_min, date) and not isinstance(axis_min, datetime)
				start = datetime.combine(axis_min, datetime.min.time()) if is_date_only else axis_min
				end = datetime.combine(axis_max, datetime.min.time()) if is_date_only else axis_max
				axis_diff = end - start

				def add_months(value:datetime, month_count:int) -> datetime:
					month_index = value.year * 12 + value.month - 1 + month_count
					year, month_index = divmod(month_index, 12)
					month = month_index + 1
					day = min(value.day, calendar.monthrange(year, month)[1])
					return value.replace(year=year, month=month, day=day)

				# Select a readable fixed interval from the complete displayed span.
				if axis_diff <= timedelta(minutes=60):
					step_kind, step_size = "minute", 10
				elif axis_diff <= timedelta(minutes=180):
					step_kind, step_size = "minute", 15
				elif axis_diff <= timedelta(minutes=360):
					step_kind, step_size = "minute", 30
				elif axis_diff <= timedelta(hours=24):
					step_kind, step_size = "hour", 1
				elif axis_diff <= timedelta(days=14):
					step_kind, step_size = "day", 1
				elif end <= add_months(start, 2):
					step_kind, step_size = "week", 1
				elif end <= add_months(start, 6):
					step_kind, step_size = "week", 2
				elif end <= add_months(start, 24):
					step_kind, step_size = "month", 1
				elif end <= add_months(start, 60):
					step_kind, step_size = "month", 6
				else:
					step_kind, step_size = "year", 1

				# Align the first tick to a natural boundary, then advance by the
				# selected interval until the last tick covers the data maximum.
				if step_kind == "minute":
					first_tick = start.replace(minute=(start.minute // step_size) * step_size, second=0, microsecond=0)
					advance = lambda value: value + timedelta(minutes=step_size)
				elif step_kind == "hour":
					first_tick = start.replace(minute=0, second=0, microsecond=0)
					advance = lambda value: value + timedelta(hours=step_size)
				elif step_kind == "day":
					first_tick = start.replace(hour=0, minute=0, second=0, microsecond=0)
					advance = lambda value: value + timedelta(days=step_size)
				elif step_kind == "week":
					week_start = start - timedelta(days=start.weekday())
					first_tick = week_start.replace(hour=0, minute=0, second=0, microsecond=0)
					advance = lambda value: value + timedelta(weeks=step_size)
				elif step_kind == "month":
					month_number = ((start.month - 1) // step_size) * step_size + 1
					first_tick = start.replace(month=month_number, day=1, hour=0, minute=0, second=0, microsecond=0)
					advance = lambda value: add_months(value, step_size)
				else:
					first_tick = start.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
					advance = lambda value: value.replace(year=value.year + step_size)

				datetime_ticks = [first_tick]
				while datetime_ticks[-1] < end:
					datetime_ticks.append(advance(datetime_ticks[-1]))
				ticks = [tick.date() for tick in datetime_ticks] if is_date_only else datetime_ticks
				limits = (ticks[0], ticks[-1])
				labels = [axis_spec.format(value) for value in ticks]
			else:
				low = float(get_sanitized_value(axis_min))
				high = float(get_sanitized_value(axis_max))
				span = high - low
				if span <= 0:
					ticks = [low]
					limits = (low - 0.05, high + 0.05) if low == 0 else (low * 0.95, high * 1.05)
					precision = 0
				else:
					# Aim for roughly [optimal_stepnum] tick marks, then build candidate steps
					# from familiar 1, 2, 2.5, and 5 multiples of powers of ten.
					# This gives steps such as 0.5, 2, 5, 25, and 1000 as the data
					# range changes scale.
					raw_step = span / optimal_stepnum
					base_exponent = int(np.floor(np.log10(raw_step)))
					candidates = set()
					for exponent in range(base_exponent - 2, base_exponent + 3):
						magnitude = 10 ** exponent
						for multiplier in (1, 2, 2.5, 5):
							candidates.add(multiplier * magnitude)

					options = []
					for step in candidates:
						# Round the lower bound down and upper bound up to step
						# multiples. Thus data from 2 to 42 with a step of 5 gives
						# tick bounds 0 and 45, instead of clipping the data range.
						tick_min = np.floor(low / step) * step
						tick_max = np.ceil(high / step) * step
						if tick_max <= tick_min:
							tick_max = tick_min + step
						count = int(round((tick_max - tick_min) / step)) + 1
						extension = (low - tick_min) + (tick_max - high)
						valid_count = 3 <= count <= 30
						# Score candidates in this order:
						# 1. Prefer 5–10 ticks whenever such a step exists.
						# 2. Within that range, prefer a count near eight.
						# 3. If equally close, prefer less extra range beyond data.
						# 4. Finally, prefer the smaller step for a denser scale.
						score = (not valid_count, abs(count - optimal_stepnum), extension / span, step)
						options.append((score, step, tick_min, tick_max, count))

					# Use the best-scoring step to create evenly spaced ticks and
					# make the axis limits match their rounded end points.
					_, step, tick_min, tick_max, count = min(options, key=lambda option: option[0])
					precision = max(0, -Decimal(f"{step:.15g}").normalize().as_tuple().exponent)
					ticks = [round(tick_min + i * step, precision) for i in range(count)]
					limits = (tick_min, tick_max)
				# Numeric labels follow the chosen tick step, rather than the
				# axis formatter's data precision. Steps >= 1 use integers; smaller
				# steps retain only the decimal places needed to express that step.
				labels = [f"{0 if value == 0 else value:.{precision}f}" for value in ticks]

			if is_x:
				axes.set_xlim(*limits)
				axes.set_xticks(ticks, labels, rotation=20)
				axes.set_xlabel(axis_spec.get_label_with_unit())
			else:
				axes.set_ylim(*limits)
				axes.set_yticks(ticks, labels)
				axes.set_ylabel(axis_spec.get_label_with_unit())

		if bounds_x[0] is not None:
			self.min_x = min(bounds_x[0], self.min_x)
		if bounds_x[1] is not None:
			self.max_x = max(bounds_x[1], self.max_x)

		setup_axis(so.key_x, self.min_x, self.max_x, True)
		setup_axis(so.key_y, self.min_y, self.max_y, False)

	def _setup_colorbar(self, pso:DataPlotSpecificationObject, axes=None):
		if not pso.key_color.color_cont:
			return
		if axes is None:
			axes = self.axes
		if self.cm is None:
			raise Exception("Error! ColorManager not defined!")
		cmmap_norm = mpl.colors.Normalize(vmin=get_sanitized_value(self.cm.min_value), vmax=get_sanitized_value(self.cm.max_value))
		cmap = mpl.colormaps[self.cm.colormap_name]
		sm = mpl.cm.ScalarMappable(norm=cmmap_norm, cmap=cmap)
		cbar = plt.colorbar(sm, ax=axes, orientation='horizontal', pad=0.1, aspect=30)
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

		if self.gso.key_x == AS.AXIS_DATE:
			self.min_x = self.min_x.date()
			self.max_x = self.max_x.date()
		if self.gso.key_y == AS.AXIS_DATE:
			self.min_y = self.min_y.date()
			self.max_y = self.max_y.date()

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
		self._setup_plot_axes(self.gso, self.axes)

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


class AggregatedActivityPlotter(ActivityPlotter):
	def __init__(self, activities:list, apso:AggregatedPlotSpecificationObject, activities_reference:list|None=None):
		if not apso.key_x.datasource == AS.AxisDataSource.ACTIVITY_DTO:
			raise Exception("Error: key_x.datasource is not a precomputed value!")
		if not apso.key_y.datasource == AS.AxisDataSource.ACTIVITY_DTO:
			raise Exception("Error: key_y.datasource is not a precomputed value!")
		super().__init__(activities)
		self.apso = apso
		self.activities_reference = activities_reference
		self.plottype = "lineplot"
		
	def _construct_plotdata(self):
		def _construct_plotdata_for_(activities):	
			sum_y = 0
			base_year = self.activities[0].activity_dto.datetime.year
			for activity in activities:
				activity.construct_aggregated_plotpoint(sum_y, self.apso, self.cm)
				if self.apso.key_x == AS.AXIS_DATE:
					# brute force x key value:
					activity.xs[0] = activity.xs[0].replace(year=base_year)
				sum_y = activity.ys[0]
			min_x = min([activity.xs[0] for activity in activities])
			max_x = max([activity.xs[0] for activity in activities])
			min_y = min([activity.ys[0] for activity in activities])
			max_y = max([activity.ys[0] for activity in activities])
			return (min_x, max_x, min_y, max_y)	

		(self.min_x, self.max_x, self.min_y, self.max_y) = _construct_plotdata_for_(self.activities)
		if self.activities_reference is not None:
			(ref_min_x, ref_max_x, ref_min_y, ref_max_y) = _construct_plotdata_for_(self.activities_reference)
			self.min_x = min(self.min_x, ref_min_x)
			self.max_x = max(self.max_x, ref_max_x)
			self.min_y = min(self.min_y, ref_min_y)
			self.max_y = max(self.max_y, ref_max_y)

		if self.apso.key_x == AS.AXIS_DATE:
			self.min_x = self.min_x.date()
			self.max_x = self.max_x.date()
		if self.apso.key_y == AS.AXIS_DATE:
			self.min_y = self.min_y.date()
			self.max_y = self.max_y.date()

	def construct_plot(self, axes, min_x=None, max_x=None) -> None:
		self.cm = CM.ColorManager(self, self.apso)
		self._construct_plotdata()
		self._setup_plot_axes_adaptive(self.apso, axes, (min_x, max_x))
		# adjust y-axis label:
		axes.set_ylabel("Cumulative "+self.apso.key_y.get_label_with_unit())

		# plot data:
		xs = [act.xs[0] for act in self.activities]
		ys = [act.ys[0] for act in self.activities]
		axes.plot(xs, ys, color=self.activities[0].colors[0], label=str(self.activities[0].activity_dto.datetime.year), zorder=2)
		if self.activities_reference is not None:
			xs_ref = [act.xs[0] for act in self.activities_reference]
			ys_ref = [act.ys[0] for act in self.activities_reference]
			axes.plot(xs_ref, ys_ref, color="0.65", label=str(self.activities_reference[0].activity_dto.datetime.year), zorder=1)
			axes.legend()
		if self.apso.key_x == AS.AXIS_DATE:
			axes.set_xlabel("Month")
			date_strs = [date.get_text() for date in axes.get_xticklabels()]
			axes.set_xticklabels([date_str.split("-")[2]+"."+MONTHCODES[int(date_str.split("-")[1])-1] for date_str in date_strs[:-1]]+[""])
		axes.grid(alpha=0.3, linestyle="--")

	def plot_data(self, filename_prefix:str="") -> str:
		self.figure, self.axes = plt.subplots(figsize=(PLOT_WIDTH, PLOT_HEIGHT), dpi=self.apso.dpi)
		self.construct_plot(self.axes)

		result_filename = self._construct_plotname(self.apso, filename_prefix)
		outputfolder = os.path.join(self.apso.outputfolder, SUBFOLDER_GRAPHS)
		outputpath = self._save_image_and_finish(result_filename, outputfolder, _pad_inches=0.2, _dpi=self.apso.dpi)
		return outputpath

		
class ActivityBarPlotter(ActivityPlotter):
	def __init__(self, activities:list, bso:BarplotSpecificationObject):
		self.activities = activities
		self.bso = bso
		super().__init__(activities)

	def _setup_bins(self):
		if not self.activities:
			return
		self.bins_count = []
		self.bins_distance = []
		self.bins_elevation = []
		self.months = get_yearmonth_tuple_list(self.activities)
		self.bins = []

		months_with_activities = {}
		for act in self.activities:
			month = (act.activity_dto.datetime.year, act.activity_dto.datetime.month)
			if month not in months_with_activities:
				months_with_activities[month] = []
			months_with_activities[month].append(act)	
		
		for (year, month) in self.months:
			if (year,month) in months_with_activities:
				self.bins_count.append(len(months_with_activities[(year, month)]))
				self.bins_distance.append(sum([act.activity_dto.distance_km for act in months_with_activities[(year, month)]]))
				self.bins_elevation.append(sum([act.activity_dto.elevation for act in months_with_activities[(year, month)]]))
			else:
				self.bins_count.append(0)
				self.bins_distance.append(0)
				self.bins_elevation.append(0)

	def construct_plot(self, axes) -> None:
		# init data:
		self._setup_bins()

		ax_count = axes
		ax_distance = ax_count.twinx()
		ax_elevation = ax_count.twinx()
		ax_elevation.spines["right"].set_position(("outward", 62))
		indices = np.arange(len(self.months))
		width = 0.22
		ax_count.bar(indices - width, self.bins_count, width, color=COLOR_COUNT, label="Activities")
		ax_distance.bar(indices, self.bins_distance, width, color=COLOR_DISTANCE, label="Distance (km)")
		ax_elevation.bar(indices + width, self.bins_elevation, width, color=COLOR_ELEVATION, label="Elevation (m)")
		ax_count.set_xticks(indices)
		month_labels = [datetime(year, month, 1).strftime("%b %y") for year, month in self.months]
		ax_count.set_xticklabels(month_labels, rotation=45, ha="right")
		ax_count.set_ylabel("Number of Activities", color=COLOR_COUNT)
		ax_distance.set_ylabel("Distance (km)", color=COLOR_DISTANCE)
		ax_elevation.set_ylabel("Elevation gain (m)", color=COLOR_ELEVATION)
		ax_count.set_title("Monthly activities", loc="left", fontweight="bold")
		ax_count.grid(axis="y", linestyle="--", alpha=0.35)
		max_count = max(self.bins_count, default=0)
		ax_count.set_ylim(0, max_count*1.25 if max_count > 0 else 1)
		ax_count.set_yticks(np.arange(0, max_count*1.25 if max_count > 0 else 1, 5))
		# Each bar series uses a separate y-axis, so give each axis headroom for
		# the shared legend rather than only expanding the activity-count axis.
		max_distance = max(self.bins_distance, default=0)
		max_elevation = max(self.bins_elevation, default=0)
		ax_distance.set_ylim(0, max_distance * 1.25 if max_distance > 0 else 1)
		ax_elevation.set_ylim(0, max_elevation * 1.25 if max_elevation > 0 else 1)
		handles, labels = [], []
		for axis in (ax_count, ax_distance, ax_elevation):
			h, l = axis.get_legend_handles_labels()
			handles.extend(h); labels.extend(l)
		ax_count.legend(handles, labels, loc="upper left", ncol=3, frameon=False)

	def plot_data(self, filename_prefix:str="") -> str:
		# init plot:
		self.figure, self.axes = plt.subplots(figsize=(PLOT_WIDTH, PLOT_HEIGHT), dpi=self.bso.dpi)
		self.construct_plot(self.axes)

		result_filename = self._construct_plotname(self.bso, filename_prefix)
		outputfolder = os.path.join(self.bso.outputfolder, SUBFOLDER_GRAPHS)
		outputpath = self._save_image_and_finish(result_filename, outputfolder, _pad_inches=0.2, _dpi=self.bso.dpi)
		return outputpath


class TrendPlotter(ActivityPlotter):
	def __init__(self, activities:list, date_min:date, date_max:date):
		if date_max < date_min:
			raise ValueError("The trend end date must be on or after the start date.")
		self.date_min = date_min
		self.date_max = date_max
		super().__init__(activities)

		# initialize data structure for monthly aggregates
		dated_activities = [a for a in self.activities if a.activity_dto.datetime is not None]
		dates = [a.activity_dto.datetime.date() for a in dated_activities]
		if self.date_min is None:
			self.date_min = min(dates)
		if self.date_max is None:
			self.date_max = max(dates)
		self.activities = [a for a in dated_activities if self.date_min <= a.activity_dto.datetime.date() <= self.date_max]
		# self.months: tuples of (year, month)
		self.months = []
		cursor = self.date_min.replace(day=1)
		while cursor <= self.date_max.replace(day=1):
			self.months.append((cursor.year, cursor.month))
			cursor = cursor.replace(year=cursor.year + (cursor.month == 12), month=cursor.month % 12 + 1)
		# month_dates: list of dates of the first day of each month, for positioning bars on a time-axis
		# month_widths: widths of monthly bars, adjusted for the correct number of days on a time-axis
		self.month_dates, self.month_widths = get_calendar_month_bars(self.months)

class ActivityTrendPlotter(TrendPlotter):
	"""Plot monthly activity totals and trailing seven-day totals."""
	def __init__(self, activities:list, date_min:date, date_max:date):
		super().__init__(activities, date_min, date_max)

	def construct_plot(self,
			axes,
			key_y:AS.AxisSpecs,
			plot_monthly:bool=True,
			plot_trailing:bool=True,
			plot_scatter:bool=True) -> None:
		# plot data:
		# total number of days:
		days = (self.date_max - self.date_min).days + 1
		# daily value:
		daily = np.zeros(days)
		# collect monthly data:
		monthly_totals_dict = defaultdict(int)
		# activity-scatter-data:
		xs = []
		ys = []
		# parse activities:
		for activity in self.activities:
			day = activity.activity_dto.datetime.date()
			value = getattr(activity.activity_dto, key_y.key)
			if value is None:
				continue
			xs.append(day)
			ys.append(value)
			daily[(day - self.date_min).days] += value
			if (day.year, day.month) not in monthly_totals_dict.keys():
				monthly_totals_dict[(day.year, day.month)] = 0
			monthly_totals_dict[(day.year, day.month)] += value
		# compute monthly totals:
		monthly_totals = [monthly_totals_dict[month] for month in sorted(monthly_totals_dict.keys())]
		# compute trailing 7-days-total:
		trend = [daily[max(0, i - 6):i + 1].sum() for i in range(days)]

		color = COLOR_BY_KEY[key_y.key]
		if plot_monthly:
			# plot monthly total bar plot:
			axes.bar(self.month_dates, monthly_totals, width=[width for width in self.month_widths], align="edge", zorder=1, color=color, alpha=0.5, edgecolor="black", linewidth=0.5, label=f"Monthly total {key_y.label}")
		if plot_trailing:
			# plot 7-days trailing total:
			axes.plot([self.date_min + timedelta(days=i) for i in range(days)], trend, zorder=2, color=color, linewidth=1.6, label=f"Trailing 7-day {key_y.label}")
		if plot_scatter:
			# plot single activities:
			axes.scatter(xs, ys, s=8, color=COLOR_COUNT, zorder=3, label="Activities")

		# setup axes:
		axes.set_xlim(self.month_dates[0] - timedelta(days=7), self.month_dates[-1] + timedelta(days=self.month_widths[-1] + 7))
		axes.set_xticks([month + timedelta(days=width / 2) for month, width in zip(self.month_dates, self.month_widths)])
		axes.set_xticklabels([f"{MONTHCODES[month - 1]} {year}" for year, month in self.months], rotation=5)
		axes.set_ylabel(key_y.label+" ("+key_y.unit+")")
		axes.grid(axis="y", linestyle="--", alpha=0.3)

		# add legend:
		handles, labels = axes.get_legend_handles_labels()
		axes.set_title("Activity trend: "+key_y.label, loc="left", fontweight="bold")
		axes.legend(handles, labels, loc="upper left", fontsize=8)

	def plot_data(self, filename_prefix:str="") -> str:
		self.figure, self.axes = plt.subplots(figsize=(PLOT_WIDTH, PLOT_HEIGHT), dpi=PLOT_DPI)
		self.construct_plot(self.axes, AS.AXIS_LENGTH_ACTIVITY)
		outputfolder = os.path.join(OUTPUT_BASE, SUBFOLDER_GRAPHS)
		result_filename = ensure_unique_filename(outputfolder, (filename_prefix or "activity") + "_trend")
		return self._save_image_and_finish(result_filename, outputfolder, _pad_inches=0.2, _dpi=PLOT_DPI)


class RecordTrendPlotter(TrendPlotter):
	def __init__(self, activities:list, records:list, date_min:date, date_max:date):
		self.records = records
		super().__init__(activities, date_min, date_max)

	def construct_plot(self, axes) -> None:
		"""Plot the fastest saved time per record category and calendar month."""
		best_records_by_month = {}
		category_distances = {}
		for record in self.records:
			month = (record.datetime.year, record.datetime.month)
			if record.datetime is None or record.time is None or record.time <= 0:
				continue
			category = record.rtype_name
			if category not in best_records_by_month:
				best_records_by_month[category] = {}
				category_distances[category] = record.rtype_distance
			if month not in best_records_by_month[category]:
				best_records_by_month[category][month] = None
			if best_records_by_month[category][month] is None or record.time < best_records_by_month[category][month].time:
				best_records_by_month[category][month] = record

		categories_sorted_by_distance = sorted([c for c in category_distances.keys()], key=lambda val: category_distances[val])
		#colors_by_category = {c: COLORS_PROGRESS[i] for c, i in sorted([c for c in category_distances.keys() key:lambda val: category_distances[val]])}
		colors_by_category = {c: COLORS_PROGRESS[id] for id, c in enumerate(categories_sorted_by_distance)}

		n_types = len(categories_sorted_by_distance)
		category_ylims = []#[[min(best_records_by_month[categories_sorted_by_distance[i]])*0.9, max(categories_sorted_by_distance[i])*1.1] for i in range(n_types)]
		for i in range(n_types):
			_min = 0.9*min(best_records_by_month[categories_sorted_by_distance[i]][m].time for m in best_records_by_month[categories_sorted_by_distance[i]])
			_max = 1.1*max(best_records_by_month[categories_sorted_by_distance[i]][m].time for m in best_records_by_month[categories_sorted_by_distance[i]])
			category_ylims.append([_min, _max])

		axis_relvsize = 1.0/n_types
		axes.set_axis_off()

		# create subaxis for each recordtype:
		subaxes = []
		for i in range(n_types):
			if i == 0:
				ax_i = axes.inset_axes([0, i*axis_relvsize, 1, axis_relvsize])
			else:
				ax_i = axes.inset_axes([0, i*axis_relvsize, 1, axis_relvsize], sharex=subaxes[0])
				# Hide duplicate borders and x-axis labels
				ax_i.spines["bottom"].set_visible(False)
				ax_i.tick_params(labelbottom=False, bottom=False)
			subaxes.append(ax_i)
		
			category = categories_sorted_by_distance[i]
			# construct plotdata:
			xs = [date(m[0],m[1],1) for m in best_records_by_month[category]]
			ys = [best_records_by_month[category][m].time for m in best_records_by_month[category]]
			# configure axis dimension, ticks and ticklabels:
			y_min = 0.9*min(ys)
			y_max = 1.1*max(ys)
			y_range = y_max-y_min
			if y_range < 30:
				stepsize = 10
			elif y_range < 60:
				stepsize = 15
			elif y_range < 120:
				stepsize = 30
			elif y_range < 300:
				stepsize = 60
			elif y_range < 600:
				stepsize = 120
			elif y_range < 900:
				stepsize = 180
			elif y_range < 1800:
				stepsize = 300
			elif y_range < 2700:
				stepsize = 600
			elif stepsize < 3600:
				stepsize = 1200
			else:
				stepsize = 1800
			ax_i.set_xticks([month for month in self.month_dates])
			ax_i.set_xticklabels([f"{MONTHCODES[month - 1]} {year}" for year, month in self.months], rotation=5)
			y_ticks = [i for i in range(int(y_min), int(y_max)) if i%stepsize == 0]
			ax_i.set_yticks(y_ticks)
			ax_i.set_yticklabels([format_time_hours(t, True) for t in y_ticks])
			ax_i.set_ylim(y_min, y_max)
			ax_i.plot(xs, ys, linewidth=1, color=colors_by_category[category], alpha=0.2)
			ax_i.scatter(xs, ys, color=colors_by_category[category], label=category)
			ax_i.legend(loc="upper left")
			ax_i.grid(alpha=0.3, linestyle="--")

		# set plot labels:
		axes.set_title("Monthly records", loc="left", fontweight="bold")
		axes.set_xlabel("Month")
		axes.set_ylabel("Time")


class ActivityDistributionPlotter(ActivityPlotter):
	# bin size of distance-bins in km, 
	# bin size of elevation-bins in m
	bin_sizes = {
		"DISTANCE" : 5,
		"ELEVATION" : 100
	}
	plot_colors = {
		"DISTANCE" : COLOR_DISTANCE,
		"ELEVATION" : COLOR_ELEVATION
	}
	plot_titles = {
		"DISTANCE" : "Activity distribution by distance",
		"ELEVATION" : "Activity distribution by elevation gain"
	}
	x_labels = {
		"DISTANCE" : "Distance (km)",
		"ELEVATION" : "Elevation gain (m)"
	}

	def __init__(self, activities, type:str="DISTANCE"):
		if type not in ["DISTANCE", "ELEVATION"]:
			raise Exception("Error: type "+str(type)+" not implemented for ActivityDistributionPlotter")
		self.type = type
		super().__init__(activities)

	def construct_plot(self, axes) -> None:
		if self.type == "DISTANCE":
			data = [a.activity_dto.distance_km for a in self.activities]
		elif self.type == "ELEVATION":
			data = [int(a.activity_dto.elevation) for a in self.activities if a.activity_dto.elevation is not None]
		binsize = ActivityDistributionPlotter.bin_sizes[self.type]
		max_value = max(data, default=0)
		number_of_bins = max(1, int(np.ceil(max_value/binsize)))
		bin_edges = np.arange(number_of_bins + 1) * binsize
		counts, _ = np.histogram(data, bins=bin_edges)
		positions = np.arange(number_of_bins)
		axes.bar(positions, counts, width=0.9, color=ActivityDistributionPlotter.plot_colors[self.type])
		axes.set_xticks(positions)
		axes.set_xticklabels([f"{i*binsize}–{(i+1)*binsize}" for i in positions], rotation=35, ha="right")
		axes.set_title(ActivityDistributionPlotter.plot_titles[self.type], loc="left", fontweight="bold")
		axes.set_xlabel(ActivityDistributionPlotter.x_labels[self.type])
		axes.set_ylabel("Activities")
		axes.grid(axis="y", linestyle="--", alpha=0.3)


	def plot_data(self, filename_prefix:str="") -> str:
		self.fig, self.axes = plt.subplots(figsize=(PLOT_WIDTH, PLOT_HEIGHT), dpi=PLOT_DPI)
		self.construct_plot(self.axes)
		outputfolder = os.path.join(OUTPUT_BASE, SUBFOLDER_GRAPHS)
		result_filename = ensure_unique_filename(outputfolder, (filename_prefix+"_" or "") + "distribution")
		return self._save_image_and_finish(result_filename, outputfolder, _pad_inches=0.2, _dpi=PLOT_DPI)


class ActivityTimeHeatMapPlotter(ActivityPlotter):
	def __init__(self, activities):
		super().__init__(activities)

	def construct_plot(self, axes) -> None:
		months = get_yearmonth_tuple_list(self.activities)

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

		heat = np.array([[by_month_hour.get((year, month, hour), 0) for hour in range(24)] for year, month in months])
		image = axes.imshow(heat, aspect="auto", interpolation="nearest", cmap="magma")
		month_labels = [datetime(year, month, 1).strftime("%b %y") for year, month in months]
		axes.set_yticks(np.arange(len(months))); axes.set_yticklabels(month_labels)
		axes.set_xticks(np.arange(24)); axes.set_xticklabels([f"{hour:02d}:00" for hour in range(24)])

	def plot(self, filename_prefix:str="") -> str:
		self.fig, self.axes = plt.subplots(figsize=(PLOT_WIDTH, PLOT_HEIGHT), dpi=PLOT_DPI)
		self.construct_plot(self.axes)
		outputfolder = os.path.join(OUTPUT_BASE, SUBFOLDER_GRAPHS)
		result_filename = ensure_unique_filename(outputfolder, (filename_prefix+"_" or "") + "heatmap")
		return self._save_image_and_finish(result_filename, outputfolder, _pad_inches=0.2, _dpi=PLOT_DPI)

class ActivityDataPortraitPlotter(ActivityPlotter):
	"""Create a shareable image summarizing one athlete and activity type."""
	def __init__(self,
			activities:list,
			activities_reference:list,
			records:list,
			records_reference:list,
			athlete_name:str,
			activity_type_name:str,
			date_min:date,
			date_max:date):
		self.activities_reference = activities_reference
		self.records = records
		self.records_reference = records_reference
		self.athlete_name = athlete_name or "Athlete"
		self.activity_type_name = activity_type_name or "Activity"
		self.date_min = date_min
		self.date_max = date_max
		super().__init__(activities)

	def plot_data(self, filename_prefix:str="") -> str:
		if not self.activities:
			raise ValueError("No activities found for the selected filters and date range.")

		months = get_yearmonth_tuple_list(self.activities)
		heatmap_height = max(6.0, len(months) * 0.28)
		fig = plt.figure(figsize=(15, 15 + heatmap_height), constrained_layout=True)
		grid = fig.add_gridspec(6, 2, height_ratios=[3, 2, 2, 3, 4, heatmap_height])
		date_label = lambda value: value.strftime("%d %b %Y") if value else "unknown"
		fig.suptitle(
			f"{self.activity_type_name} Data Portrait of {self.athlete_name} from {date_label(self.date_min)} until {date_label(self.date_max)}", fontsize=20, fontweight="bold")

		vertical_index = 0

		# overview of monthly activities, distances, and elevation gain: 
		#ax_overview = fig.add_subplot(grid[vertical_index, :])
		#aap = ActivityBarPlotter(self.activities, BarplotSpecificationObject(None, None, None))
		#aap.construct_plot(ax_overview)
				
		# monthly and trailing 7-day-total activity stats:
		ax_trend_dist = fig.add_subplot(grid[vertical_index, :])
		adtp = ActivityTrendPlotter(self.activities, self.date_min, self.date_max)
		adtp.construct_plot(ax_trend_dist, AS.AXIS_LENGTH_ACTIVITY)
		#ax_trend_elev = fig.add_subplot(grid[vertical_index, 1])
		#adtp = ActivityTrendPlotter(self.activities, self.date_min, self.date_max)
		#adtp.construct_plot(ax_trend_elev, AS.AXIS_ELEVATIONGAIN_ACTIVITY)
		vertical_index += 1

		# cumulative distances during the year:
		ax_aggregated_distance = fig.add_subplot(grid[vertical_index,0])
		apso = AggregatedPlotSpecificationObject(AS.AXIS_DATE, AS.AXIS_LENGTH_ACTIVITY, AS.AXIS_NOAXIS, color=COLOR_DISTANCE)
		aap = AggregatedActivityPlotter(self.activities, apso, self.activities_reference)
		aap.construct_plot(ax_aggregated_distance, self.date_min, self.date_max)
		ax_aggregated_distance.set_title("Cumulative Distance", loc="left", fontweight="bold")

		# cumulative distances during the year:
		ax_aggregated_elevation = fig.add_subplot(grid[vertical_index,1])
		apso = AggregatedPlotSpecificationObject(AS.AXIS_DATE, AS.AXIS_ELEVATIONGAIN_ACTIVITY, AS.AXIS_NOAXIS, color=COLOR_ELEVATION)
		aap = AggregatedActivityPlotter(self.activities, apso, self.activities_reference)
		aap.construct_plot(ax_aggregated_elevation, self.date_min, self.date_max)
		ax_aggregated_elevation.set_title("Cumulative Elevation", loc="left", fontweight="bold")
		vertical_index += 1

		# plot activity distribution by distance:
		ax_distribution_distance = fig.add_subplot(grid[vertical_index, 0])
		adp_distance = ActivityDistributionPlotter(self.activities, "DISTANCE")
		adp_distance.construct_plot(ax_distribution_distance)

		# plot activity distribution by elevation:
		ax_distribution_elevation = fig.add_subplot(grid[vertical_index, 1])
		adp_elevation = ActivityDistributionPlotter(self.activities, "ELEVATION")
		adp_elevation.construct_plot(ax_distribution_elevation)
		vertical_index += 1

		# summary table:
		total_distance = sum(a.activity_dto.distance_km or 0 for a in self.activities)
		total_elevation = sum(a.activity_dto.elevation or 0 for a in self.activities)
		total_duration = sum(a.activity_dto.duration or 0 for a in self.activities)
		longest = max([a.activity_dto for a in self.activities], key=lambda a: a.distance_km)
		mostelevation = max([a.activity_dto for a in self.activities], key=lambda a: a.elevation)
		str_diff_count = ""
		str_diff_dist = ""
		str_diff_elevation = ""
		str_diff_duration = ""
		str_diff_longest = ""
		str_diff_maxelevation = ""
		if len(self.activities_reference) > 0:
			diff_count = len(self.activities)-len(self.activities_reference)
			diff_sign = "+" if diff_count >= 0 else "-"
			str_diff_count = " ("+diff_sign+f"{diff_count:,})"

			reference_distance = sum(a.activity_dto.distance_km or 0 for a in self.activities_reference)
			distance_difference = (total_distance - reference_distance)
			distance_sign = "+" if distance_difference >= 0 else "-"
			str_diff_dist = f" ({distance_sign}{abs(distance_difference):.1f} km)"
			reference_elevation = sum(a.activity_dto.elevation or 0 for a in self.activities_reference)
			elevation_difference = total_elevation - reference_elevation
			elevation_sign = "+" if elevation_difference >= 0 else "-"
			str_diff_elevation = f" ({elevation_sign}{abs(elevation_difference):.0f} m)"
			reference_duration = sum(a.activity_dto.duration or 0 for a in self.activities_reference)
			duration_difference = total_duration - reference_duration
			duration_sign = "+" if duration_difference >= 0 else "-"
			str_diff_duration = f" ({duration_sign}{format_time_hours(abs(duration_difference), include_seconds=False)} hours)"
			longest_reference = max((act.activity_dto.distance_km for act in self.activities_reference), default=None)
			if longest is not None and longest_reference is not None:
				longest_difference = (longest.distance_km - longest_reference)
				longest_sign = "+" if longest_difference >= 0 else "-"
				str_diff_longest = f" ({longest_sign}{abs(longest_difference):.1f} km)"
			mostelevation_reference = max((act.activity_dto.elevation for act in self.activities_reference if act.activity_dto.elevation is not None), default=None)
			if mostelevation is not None and mostelevation_reference is not None:
				max_elevation_difference = mostelevation.elevation - mostelevation_reference
				max_elevation_sign = "+" if max_elevation_difference >= 0 else "-"
				str_diff_maxelevation = f" ({max_elevation_sign}{abs(max_elevation_difference):.0f} m)"

		ax_summary = fig.add_subplot(grid[vertical_index, 0]); ax_summary.axis("off")
		ax_summary.set_title("Statistics (compared with last year)", loc="left", fontweight="bold")
		summary_rows = [
			("Activities", f"{len(self.activities):,}"+str_diff_count),
			("Total distance", f"{total_distance:.1f} km"+str_diff_dist),
			("Total elevation gain", f"{total_elevation:.0f} m"+str_diff_elevation),
			("Total duration", format_time_hours(total_duration, include_seconds=False) + " hours"+str_diff_duration),
			("Longest activity", f"{longest.distance_km:.1f} km ({longest.date})"+str_diff_longest if longest else "—"),
			("Most elevation", f"{mostelevation.elevation:.0f} m ({mostelevation.date})"+str_diff_maxelevation if mostelevation else "—"),
		]
		table = ax_summary.table(cellText=summary_rows, loc="center", cellLoc="left", colLoc="left")
		format_table(table)

		# records table:
		# get data:
		best_records = {}
		for record in self.records:
			if record.time is None:
				continue
			if record.recordtype_id not in best_records or record.time < best_records[record.recordtype_id].time:
				best_records[record.recordtype_id] = record
		records_reference = {}
		for record in self.records_reference:
			if record.time is None:
				continue
			if record.recordtype_id not in records_reference or record.time < records_reference[record.recordtype_id].time:
				records_reference[record.recordtype_id] = record

		ax_records = fig.add_subplot(grid[vertical_index, 1]); ax_records.axis("off")
		ax_records.set_title("Record times (compared with last year)", loc="left", fontweight="bold")

		record_rows = []
		for record in sorted(best_records.values(), key=lambda r: r.rtype_distance):
			str_diff_recordtime = ""
			if record.recordtype_id in records_reference:
				timediff = timedelta(seconds=record.time-records_reference[record.recordtype_id].time)
				if timediff < timedelta(0):
					str_diff_recordtime = " (-"+str(abs(timediff))+")"
				else:
					str_diff_recordtime = " (+"+str(timediff)+")"
			record_rows.append([record.rtype_name, record.time_hms+str_diff_recordtime, record.date])
			
		if len(record_rows) == 0:
			record_rows = [["No saved records in this range", "", ""]]
		record_table = ax_records.table(cellText=record_rows, colLabels=["Record", "Time", "Date"], loc="center", cellLoc="left", colLoc="left")
		format_table(record_table)
		vertical_index += 1

		ax_record_trend = fig.add_subplot(grid[vertical_index, :])
		rtp = RecordTrendPlotter(self.activities, self.records, self.date_min, self.date_max)
		rtp.construct_plot(ax_record_trend)
		vertical_index += 1

		# heatmap:
		# Keep the heatmap full width and give its month rows enough height to
		# make each hourly cell closer to square. Place the color scale in a
		# dedicated, narrow axis immediately beside it.
		heat_layout = grid[vertical_index, :].subgridspec(1, 2, width_ratios=[1, 0.025], wspace=0.035)
		ax_heat = fig.add_subplot(heat_layout[0, 0])
		athmp = ActivityTimeHeatMapPlotter(self.activities)
		athmp.construct_plot(ax_heat)
		ax_heat.set_title("Active Hours", loc="left", fontweight="bold")
		colorbar_axis = fig.add_subplot(heat_layout[0, 1])
		fig.colorbar(ax_heat.get_images()[0], cax=colorbar_axis, label="Activities during the hour")

		# create output file:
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
