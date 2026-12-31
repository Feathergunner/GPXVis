#!usr/bin/python
# -*- coding: utf-8 -*-import string

import io
import os
import subprocess
import calendar
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import Enum, auto
from itertools import zip_longest
import numpy as np
import matplotlib as mpl
from matplotlib import pyplot as plt
from matplotlib.collections import LineCollection
from PIL import Image, ImageDraw

from src.SubTask import SubTask
from src import ActivityPath as AP
from src import OSMMapDownloader as osmmd

from src.misc import ensure_dir_exists, ensure_unique_filename, get_sanitized_value

from src.plotting import ColorManager as CM
from src.plotting import AxisSpecs as AS
from src.plotting.org_plotting import PLOT_WIDTH, PLOT_HEIGHT, PLOT_DPI, MAP_DPI, OUTPUT_BASE, SUBFOLDER_GRAPHS, SUBFOLDER_MAPS, SUBFOLDER_ANIMATIONS, SUBFOLDER_PORTRAIT, COLORS_PROGRESS

MONTHCODES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dez"]

AxisBound = float | date | timedelta
AxisBounds = tuple[AxisBound, AxisBound]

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
			# Legacy arguments retained for callers. Graph mode is derived from the axes.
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


class MapViewport:
	"""Computed geographic bounds, tile geometry, and image size for one map."""

	def __init__(self, latitude_min:float, latitude_max:float, longitude_min:float, longitude_max:float, detaillevel:int, add_border:bool):
		self.image_size:tuple[int, int]|None = None
		self.latitude_min = latitude_min
		self.latitude_max = latitude_max
		self.longitude_min = longitude_min
		self.longitude_max = longitude_max

		# get min/max tile coordinates:
		(self.tile_x_min, self.tile_y_min) = osmmd.latlong_to_merccoords(self.latitude_min, self.longitude_min, detaillevel)
		(self.tile_x_max, self.tile_y_max) = osmmd.latlong_to_merccoords(self.latitude_max, self.longitude_max, detaillevel)
		self.tile_x_max += 1
		self.tile_y_min += 1
		if add_border:
			self.tile_x_min -= 1
			self.tile_x_max += 1
			self.tile_y_min += 1
			self.tile_y_max -= 1
	
		# compute tile ranges:
		(self.latitude_mintile, self.longitude_mintile) = osmmd.tile_xy_to_latlon(self.tile_x_min, self.tile_y_min, detaillevel)
		(self.latitude_maxtile, self.longitude_maxtile) = osmmd.tile_xy_to_latlon(self.tile_x_max, self.tile_y_max, detaillevel)
		self.tile_latitude_range = self.latitude_maxtile - self.latitude_mintile
		self.tile_longitude_range = self.longitude_maxtile - self.longitude_mintile
		self.tile_x_range = self.tile_x_max - self.tile_x_min
		self.tile_y_range = self.tile_y_max - self.tile_y_min


def get_point_on_map(lat:float, lon:float, viewport:MapViewport) -> tuple:
	# Given map viewport, compute pixel offset of lat/lon coordinate:
	# compute distance in full tiles from (0,0) on image:
	relx = (lon-viewport.longitude_mintile)/viewport.tile_longitude_range
	rely = ((lat-viewport.latitude_mintile)/viewport.tile_latitude_range)-1
	# compute absolute pixel distances, consider 1-tile-border:
	x = relx*(osmmd.MAP_DIM_TILE*viewport.tile_x_range)
	y = rely*(osmmd.MAP_DIM_TILE*viewport.tile_y_range)
	return (x, y)


class GraphMode(Enum):
	ACTIVITY_POINTS = auto()
	SPLIT_POINTS = auto()
	NODE_LINES = auto()

	@classmethod
	def from_axes(cls, key_x:AS.AxisSpecs, key_y:AS.AxisSpecs) -> "GraphMode":
		sources = (key_x.datasource, key_y.datasource)
		node = AS.AxisDataSource.PATHNODE
		if sources == (node, node):
			return cls.NODE_LINES
		if node in sources:
			raise ValueError("Both graph axes must use path nodes when either axis uses path nodes.")
		if AS.AxisDataSource.SPLIT in sources:
			return cls.SPLIT_POINTS
		return cls.ACTIVITY_POINTS


@dataclass
class ActivityPlotData:
	"""Prepared data for one activity, with one entry per point or segment."""

	xs: list = field(default_factory=list)
	ys: list = field(default_factory=list)
	colors: list = field(default_factory=list)

	def append(self, x, y, color) -> None:
		"""Add a scalar point or paired coordinate arrays with their color."""
		self.xs.append(x)
		self.ys.append(y)
		self.colors.append(color)

	def iter_line_segment(self) -> Iterator[tuple[np.ndarray, object]]:
		"""Yield connected vertices and colors for a single trace."""
		previous_endpoint = None
		for x, y, color in zip(self.xs, self.ys, self.colors, strict=True):
			x = np.asarray(x)
			y = np.asarray(y)
			if x.ndim != 1 or x.shape != y.shape or x.size == 0:
				raise ValueError("Line segments need non-empty, equally sized one-dimensional coordinate arrays.")

			vertices = np.column_stack((x, y))
			if previous_endpoint is not None:
				# The bridge uses the incoming segment's color.
				vertices = np.concatenate((previous_endpoint, vertices))
			previous_endpoint = vertices[-1:].copy()
			yield vertices, color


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

	def _get_pathnode_point_on_map(self, node:AP.PathNode, viewport:MapViewport) -> tuple:
		'''	
		constructs (x,y)-coords from a node's gps-datapoint, ready for lineplot
		'''
		if not node.is_valid():
			raise Exception("Error: node not valid!")

		assert node.latitude is not None
		assert node.longitude is not None

		return get_point_on_map(node.latitude, node.longitude, viewport)

	def construct_aggregated_plotpoint(self, sum_y_so_far:float, apso:AggregatedPlotSpecificationObject, cm:CM.ColorManager) -> ActivityPlotData:
		data = ActivityPlotData()
		data.append(self._get_data(apso.key_x), sum_y_so_far+self._get_data(apso.key_y), cm.get_color_by_activity(self))
		return data

	def construct_plotpoints(self, gso:GraphSpecificationObject, cm:CM.ColorManager, mode:GraphMode) -> ActivityPlotData:
		data = ActivityPlotData()

		if mode is GraphMode.ACTIVITY_POINTS:
			# One point per activity.
			data.append(self._get_data(gso.key_x), self._get_data(gso.key_y), cm.get_color_by_activity(self))

		elif mode is GraphMode.SPLIT_POINTS:
			# One point per split.
			if gso.records_only:
				splits = self.recordsplits.values()
			else:
				splits = self.get_complete_splits()
			for split in splits:
				data.append(self._get_data(gso.key_x, split), self._get_data(gso.key_y, split), self._get_color_for_split(split, gso, cm))
		else:
			# One line segment per split.
			if gso.records_only:
				splits = self.recordsplits.values()
			else:
				splits = self.splits
			for split in splits:
				xs = np.asarray([self._get_data(gso.key_x, split, node) for node in split.nodelist])
				ys = np.asarray([self._get_data(gso.key_y, split, node) for node in split.nodelist])
				data.append(xs, ys, self._get_color_for_split(split, gso, cm))

		return data

	def construct_routepoints(self, mso:MapSpecificationObject, cm:CM.ColorManager, viewport:MapViewport) -> ActivityPlotData:
		data = ActivityPlotData()
		if mso.records_only:
			# TODO: plot only records.
			return data

		for split in self.splits:
			points = [self._get_pathnode_point_on_map(node, viewport) for node in split.nodelist]
			xs = np.asarray([p[0] for p in points])
			ys = np.asarray([p[1] for p in points])
			data.append(xs, ys, self._get_color_for_split(split, mso, cm))
		return data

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
		self._activity_dtos:list|None = None
		self._records_by_activity:list|None = None

		self.add_legend = False
		self.cm = None
		self.figure = None
		self.axes = None
		super().__init__("ActivityPlotter", 3+len(self.activities)//10)

	@classmethod
	def from_activity_dtos(cls, activity_dtos:list, spec, records_by_activity:list|None=None):
		"""Defer GPX reads until the plotter is attached to the job."""
		plotter = cls([], spec)
		plotter._activity_dtos = activity_dtos
		plotter._records_by_activity = records_by_activity
		return plotter

	def activity_count(self) -> int:
		if self._activity_dtos is not None:
			return len(self._activity_dtos)
		return len(self.activities)

	def _init_task(self, weight_per_activity:int, weight_offset:int=1) -> None:
		self.start_progress()
		self.weight = weight_per_activity*self.activity_count() + weight_offset
		self._prepare_activities()
		return 

	def _prepare_activities(self) -> None:
		# add one weight per activity for Activity construction:
		self.weight += self.activity_count()//10
		if self._activity_dtos is None:
			# if no activity_dto are specified, skip:
			self.progress += self.activity_count()//10
			return
		elif len(self.activities) > 0:
			# if self.activities already known, skip:
			self.progress += self.activity_count()//10
			return

		self.activities = []
		for i in range(len(self._activity_dtos)):
			if self.cancelled:
				return
			nodelist = AP.construct_pathnodes_from_activitydto(self._activity_dtos[i])
			if self._records_by_activity is None:
				self.activities.append(Activity(self._activity_dtos[i], nodelist, []))
			else:
				self.activities.append(Activity(self._activity_dtos[i], nodelist, self._records_by_activity[i]))
			if (i+1) % 10 == 0:
				self.progress += 1

	def _set_legend_flag(self, pso:DataPlotSpecificationObject):
		if not pso.key_color == AS.AXIS_NOAXIS and pso.key_color.color_cat:
			self.add_legend = True
		else:
			self.add_legend = False

	def _add_legend(self, pso:DataPlotSpecificationObject, axes=None):
		if axes is None:
			axes = self.axes
		if axes is None:
			raise Exception("Error: Axis not defined!")

		if not pso.key_color == AS.AXIS_ACTIVITY:
			# ensure that each label appears only once:
			handles, labels = axes.get_legend_handles_labels()
			by_label = dict(zip(labels, handles))
			axes.legend(by_label.values(), by_label.keys(), loc="upper right")
		else:
			axes.legend(loc="upper right")

	def _construct_plotname(self, so, prefix:str) -> str:
		plotname = so.name_base
		if len(prefix) > 0:
			plotname = prefix+"_"+plotname
		return plotname

	def _setup_plot_axes(self, so:GraphSpecificationObject, axes, x_bounds:AxisBounds, y_bounds:AxisBounds):
		min_x, max_x = x_bounds
		min_y, max_y = y_bounds
		num_ticks = 10
		# x-axis:
		if so.key_x.range_min is not None:
			axis_min_x = max(min_x, so.key_x.range_min)
		else:
			axis_min_x = min_x
		if so.key_x.range_max is not None:
			axis_max_x = min(max_x, so.key_x.range_max)
		else:
			axis_max_x = max_x
		axis_diff_x = axis_max_x-axis_min_x
		
		if get_sanitized_value(axis_diff_x) > 0:
			xtickrange = [axis_min_x+i*(axis_diff_x/num_ticks) for i in range(num_ticks+1)]
		else:
			xtickrange = [axis_min_x]
		xticklabels = [so.key_x.format(x) for x in xtickrange]
		
		# y-axis:
		if so.key_y.range_min is not None:
			axis_min_y = max(min_y, so.key_y.range_min)
		else:
			axis_min_y = min_y
		if so.key_y.range_max is not None:
			axis_max_y = min(max_y, so.key_y.range_max)
		else:
			axis_max_y = max_y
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

	def _setup_plot_axes_adaptive(self, so:AggregatedPlotSpecificationObject, axes, x_bounds:AxisBounds, y_bounds:AxisBounds, requested_x_bounds=(None, None)):
		"""Set axes using rounded numeric ticks, with 5–10 ticks where possible."""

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

		min_x, max_x = x_bounds
		requested_min, requested_max = requested_x_bounds
		if requested_min is not None:
			min_x = min(requested_min, min_x)
		if requested_max is not None:
			max_x = max(requested_max, max_x)

		setup_axis(so.key_x, min_x, max_x, True)
		setup_axis(so.key_y, *y_bounds, False)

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
		cbar = axes.figure.colorbar(sm, ax=axes, orientation='horizontal', pad=0.1, aspect=30)
		color_ticks, color_tick_labels = self.cm.get_color_legend_data()
		colorbar_label = pso.key_color.label
		if len(pso.key_color.unit) > 0:
			colorbar_label += " ("+pso.key_color.unit+")"
		cbar.set_label(colorbar_label)
		cbar.set_ticks(color_ticks)
		cbar.set_ticklabels(color_tick_labels)

	def _save_image_and_finish(self, result_filename:str, outputfolder:str, _pad_inches:float, _dpi:int) -> str:
		if self.cancelled:
			return ""
		if self.figure is None:
			raise Exception("Error! No figure defined.")
		# save plot:
		outputpath = os.path.join(outputfolder, ensure_unique_filename(outputfolder, result_filename)+".png")
		self.figure.savefig(outputpath, bbox_inches='tight', pad_inches=_pad_inches, dpi=_dpi)
		plt.close('all')
		self.finish_progress()
		return outputpath


class GraphPlotter(ActivityPlotter, ABC):
	def __init__(self, activities:list, spec:PlotSpecificationObject):
		super().__init__(activities)
		self.graph_spec:PlotSpecificationObject = spec

	def plot_data(self, filename_prefix:str="") -> str:
		result_filename = self._construct_plotname(self.graph_spec, filename_prefix)
		return self._export_graph(result_filename)

	@abstractmethod
	def construct_plot(self, axes, finish:bool=True) -> None:
		"""Render the graph into caller-supplied axes."""

	def _export_graph(self, result_filename:str) -> str:
		"""Render and save a standalone graph using an export-owned figure."""
		figure, axes = plt.subplots(figsize=(PLOT_WIDTH, PLOT_HEIGHT), dpi=self.graph_spec.dpi)
		try:
			self.construct_plot(axes, finish=False)
			if self.cancelled:
				return ""
			outputfolder = os.path.join(self.graph_spec.outputfolder, SUBFOLDER_GRAPHS)
			outputpath = os.path.join(outputfolder, ensure_unique_filename(outputfolder, result_filename)+".png")
			figure.savefig(outputpath, bbox_inches='tight', pad_inches=0.2, dpi=self.graph_spec.dpi)
		finally:
			plt.close(figure)
		self.finish_progress()
		return outputpath


class ActivityDataPlotter(GraphPlotter):
	def __init__(self, activities:list, gso:GraphSpecificationObject):
		super().__init__(activities, gso)
		self._set_legend_flag(gso)

	def _construct_plotname(self, so, prefix:str) -> str:
		plotname = super()._construct_plotname(so, prefix)
		plotname += "_"+self.graph_spec.key_x.label+"_"+self.graph_spec.key_y.label
		return plotname

	def _construct_plotdata(self, mode:GraphMode) -> tuple[list[ActivityPlotData], AxisBounds, AxisBounds]:
		plot_data = [activity.construct_plotpoints(self.graph_spec, self.cm, mode) for activity in self.activities]

		if mode is not GraphMode.NODE_LINES:
			min_x = min([min(data.xs) for data in plot_data])
			max_x = max([max(data.xs) for data in plot_data])
			min_y = min([min(data.ys) for data in plot_data])
			max_y = max([max(data.ys) for data in plot_data])
		else:
			min_x = min([min([min(split) for split in data.xs]) for data in plot_data])
			max_x = max([max([max(split) for split in data.xs]) for data in plot_data])
			min_y = min([min([min(split) for split in data.ys]) for data in plot_data])
			max_y = max([max([max(split) for split in data.ys]) for data in plot_data])

		if self.graph_spec.key_x == AS.AXIS_DATE:
			min_x = min_x.date()
			max_x = max_x.date()
		if self.graph_spec.key_y == AS.AXIS_DATE:
			min_y = min_y.date()
			max_y = max_y.date()
		return plot_data, (min_x, max_x), (min_y, max_y)

	def construct_plot(self, axes, finish:bool=True) -> None:
		self._init_task(2,2)
		mode = GraphMode.from_axes(self.graph_spec.key_x, self.graph_spec.key_y)
		# parse activity data, construct splits:
		for activity in self.activities:
			if self.cancelled:
				return
			activity.init_splits(self.graph_spec.split_type, self.graph_spec.split_size, pso=self.graph_spec)
			self.progress += 1

		self.cm = CM.ColorManager(self, self.graph_spec)
		self._setup_colorbar(self.graph_spec, axes)
		plot_data, x_bounds, y_bounds = self._construct_plotdata(mode)
		self._setup_plot_axes(self.graph_spec, axes, x_bounds, y_bounds)
		self.progress += 1

		# plot data:
		for i, data in enumerate(plot_data):
			if self.cancelled:
				return
			activity_label = ""
			if self.add_legend:
				activity_label = self.activities[i].get_label_for_color(self.graph_spec)
			if mode is GraphMode.NODE_LINES:
				if self.graph_spec.records_only:
					# Each record is its own trace, including overlapping records.
					traces = [ActivityPlotData(xs=[x], ys=[y], colors=[color]) for x, y, color in zip(data.xs, data.ys, data.colors, strict=True)]
				else:
					traces = [data]
				segments = []
				segment_colors = []
				for trace in traces:
					for vertices, color in trace.iter_line_segment():
						segments.append(vertices)
						segment_colors.append(color)
				axes.add_collection(LineCollection(segments, colors=segment_colors, label=activity_label))
			else:
				axes.scatter(data.xs, data.ys, color=data.colors, label=activity_label)
			self.progress += 1

		if self.add_legend:
			self._add_legend(self.graph_spec, axes)
		if finish:
			self.finish_progress()

class AggregatedActivityPlotter(GraphPlotter):
	def __init__(self, activities:list, apso:AggregatedPlotSpecificationObject, activities_reference:list|None=None):
		if not apso.key_x.datasource == AS.AxisDataSource.ACTIVITY_DTO:
			raise Exception("Error: key_x.datasource is not a precomputed value!")
		if not apso.key_y.datasource == AS.AxisDataSource.ACTIVITY_DTO:
			raise Exception("Error: key_y.datasource is not a precomputed value!")
		super().__init__(activities, apso)
		self.activities_reference = activities_reference
		
	def _construct_plotdata(self) -> tuple[list[ActivityPlotData], list[ActivityPlotData] | None, AxisBounds, AxisBounds]:
		def _construct_plotdata_for_(activities):	
			sum_y = 0
			plot_data = []
			base_year = self.activities[0].activity_dto.datetime.year
			for activity in activities:
				if self.cancelled:
					return plot_data, (0,0,0,0)
				data = activity.construct_aggregated_plotpoint(sum_y, self.graph_spec, self.cm)
				if self.graph_spec.key_x == AS.AXIS_DATE:
					# brute force x key value:
					data.xs[0] = data.xs[0].replace(year=base_year)
				sum_y = data.ys[0]
				plot_data.append(data)
			min_x = min([data.xs[0] for data in plot_data])
			max_x = max([data.xs[0] for data in plot_data])
			min_y = min([data.ys[0] for data in plot_data])
			max_y = max([data.ys[0] for data in plot_data])
			return plot_data, (min_x, max_x, min_y, max_y)

		plot_data, (min_x, max_x, min_y, max_y) = _construct_plotdata_for_(self.activities)
		plot_data_reference = None
		if self.activities_reference is not None:
			plot_data_reference, (ref_min_x, ref_max_x, ref_min_y, ref_max_y) = _construct_plotdata_for_(self.activities_reference)
			min_x = min(min_x, ref_min_x)
			max_x = max(max_x, ref_max_x)
			min_y = min(min_y, ref_min_y)
			max_y = max(max_y, ref_max_y)

		if self.graph_spec.key_x == AS.AXIS_DATE:
			min_x = min_x.date()
			max_x = max_x.date()
		if self.graph_spec.key_y == AS.AXIS_DATE:
			min_y = min_y.date()
			max_y = max_y.date()

		return plot_data, plot_data_reference, (min_x, max_x), (min_y, max_y)

	def construct_plot(self, axes, finish:bool=True, min_x=None, max_x=None) -> None:
		self.cm = CM.ColorManager(self, self.graph_spec)
		plot_data, plot_data_reference, x_bounds, y_bounds = self._construct_plotdata()
		if self.cancelled:
			return
		self._setup_plot_axes_adaptive(self.graph_spec, axes, x_bounds, y_bounds, (min_x, max_x))
		# adjust y-axis label:
		axes.set_ylabel("Cumulative "+self.graph_spec.key_y.get_label_with_unit())

		# plot data:
		xs = [data.xs[0] for data in plot_data]
		ys = [data.ys[0] for data in plot_data]
		axes.plot(xs, ys, color=plot_data[0].colors[0], label=str(self.activities[0].activity_dto.datetime.year), zorder=2)
		if plot_data_reference is not None:
			xs_ref = [data.xs[0] for data in plot_data_reference]
			ys_ref = [data.ys[0] for data in plot_data_reference]
			axes.plot(xs_ref, ys_ref, color="0.65", label=str(self.activities_reference[0].activity_dto.datetime.year), zorder=1)
			axes.legend()
		if self.graph_spec.key_x == AS.AXIS_DATE:
			axes.set_xlabel("Month")
			date_strs = [date.get_text() for date in axes.get_xticklabels()]
			axes.set_xticklabels([date_str.split("-")[2]+"."+MONTHCODES[int(date_str.split("-")[1])-1] for date_str in date_strs[:-1]]+[""])
		axes.grid(alpha=0.3, linestyle="--")
		if finish:
			self.finish_progress()

class ActivityMapPlotter(ActivityPlotter):
	def __init__(self, activities:list, mso:MapSpecificationObject):
		self.mso = mso
		super().__init__(activities)
		self._set_legend_flag(mso)

	def _construct_gps_stats(self) -> MapViewport:
		"""Compute the viewport from the full paths of the selected activities."""
		if len(self.activities) == 0:
			raise Exception("Error: no activities!")

		positions = (
			(node.latitude, node.longitude)
			for activity in self.activities
			for node in activity.nodelist
			if node.is_valid()
		)
		first_position = next(positions, None)
		if first_position is None:
			raise ValueError("No valid GPS coordinates found in the selected activities.")

		latitude_min, longitude_min = first_position
		latitude_max, longitude_max = first_position
		for latitude, longitude in positions:
			latitude_min = min(latitude_min, latitude)
			latitude_max = max(latitude_max, latitude)
			longitude_min = min(longitude_min, longitude)
			longitude_max = max(longitude_max, longitude)

		return MapViewport(latitude_min, latitude_max, longitude_min, longitude_max, self.mso.detaillevel, self.mso.add_border)

	def _construct_map(self) -> MapViewport:
		'''
		Construct a map that covers the required GPS frame, download map tiles if neccessary.
		'''
		# determine gps range:
		viewport = self._construct_gps_stats()

		if not (isinstance(viewport.latitude_min, float) and isinstance(viewport.latitude_max, float) and isinstance(viewport.longitude_min, float) and isinstance(viewport.longitude_max, float)):
			raise Exception("Error: Map viewport bounds must be floats!")

		# get map:
		mapdownloader = osmmd.OSMMapDownloader(viewport.latitude_min, viewport.latitude_max, viewport.longitude_min, viewport.longitude_max, zoom=self.mso.detaillevel, add_border=self.mso.add_border)
		self.add_task_child(mapdownloader)

		try:
			mapdownloader.get_map()
			if self.cancelled:
				return viewport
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
			viewport.image_size = mapimage.size
		
			# plot map:
			plt.imshow(mapimage)
		except FileNotFoundError:
			print ("no map image. plot route graph without map.")

		return viewport

	def _construct_routepoints(self, viewport:MapViewport) -> list[ActivityPlotData]:
		'''
		Given the map viewport and a ColorManager,
		construct for every activity the x,y-coordinates of the route in the image dimension.
		'''
		return [activity.construct_routepoints(self.mso, self.cm, viewport) for activity in self.activities]

	def plot_routes(self, filename_prefix:str="") -> str:
		self._init_task(2,3)

		# parse activity data, construct splits:
		for activity in self.activities:
			if self.cancelled:
				return ""
			activity.init_splits(self.mso.split_type, self.mso.split_size, pso=self.mso)
			self.progress += 1
		# download and construct map image:
		viewport = self._construct_map()
		if self.cancelled:
			return ""
		# init colormanager:
		self.cm = CM.ColorManager(self, self.mso)
		# construct plot coordinates:
		plot_data = self._construct_routepoints(viewport)
		if self.cancelled:
			return ""
		self.progress += 1

		# plot routes on map
		for i, data in enumerate(plot_data):
			if self.cancelled:
				return ""
			segments = []
			segment_colors = []
			for vertices, color in data.iter_line_segment():
				segments.append(vertices)
				segment_colors.append(color)
			segment_label = ""
			if self.add_legend:
				segment_label = self.activities[i].get_label_for_color(self.mso)
			self.axes.add_collection(LineCollection(segments, colors=segment_colors, label=segment_label))
			self.progress += 1

		if self.add_legend:
			self._add_legend(self.mso)

		if self.mso.add_border:
			# reduce margin to fixed size in all directions:
			(x_a, y_a) = get_point_on_map(viewport.latitude_min, viewport.longitude_max, viewport)
			(x_b, y_b) = get_point_on_map(viewport.latitude_max, viewport.longitude_min, viewport)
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

		self.start_progress()
		self.weight = self.activity_count()+1
		self._prepare_activities()

		if self.cancelled:
			return

		# parse activity data, construct synchronized splits:
		startindices = [0]*len(self.activities)
		#if synchronize_start == "starttime":
		#	startindices = self._find_common_startindex_by_timestamp()
		#elif synchronize_start == "distance":
		#	startindices = self._find_common_startindex_by_distance()	
		for i in range(len(self.activities)):
			if self.cancelled:
				return
			self.activities[i].init_splits(self.mso.split_type, self.mso.split_size, startindices[i])
			self.progress += 1

		# download and construct map image:
		viewport = self._construct_map()
		if self.cancelled:
			return
		# init colormanager:
		self.cm = CM.ColorManager(self, self.mso)
		# construct plot coordinates:
		route_data = self._construct_routepoints(viewport)
		if self.cancelled:
			return
		# Each activity contributes one segment per frame until its iterator ends.
		frame_count = max((len(data.xs) for data in route_data), default=0)
		# add one step every tenth frame:
		self.weight += frame_count//10
		activity_segments = [data.iter_line_segment() for data in route_data]

		# init filename, required as target for ffmpeg output stream: 
		outputfolder = os.path.join(self.mso.outputfolder, SUBFOLDER_ANIMATIONS)
		ensure_dir_exists(outputfolder)
		result_filename = self._construct_plotname(self.mso, filename_prefix)
		outputpath = os.path.join(outputfolder, ensure_unique_filename(outputfolder, result_filename, "mp4")+".mp4")

		if viewport.image_size is None:
			raise RuntimeError("Cannot animate routes without a map image.")
		frame_width, frame_height = viewport.image_size
		if zoom_in:
			# reset figure size
			self.figure.set_size_inches(img_dim/self.figure.dpi, img_dim/self.figure.dpi)
			frame_width = frame_height = img_dim

		# ffmpeg command with settings:
		cmd = [
			"ffmpeg",
			"-y",
			"-f", "rawvideo",
			"-vcodec", "rawvideo",
			"-pix_fmt", "rgba",
			"-s", f"{frame_width}x{frame_height}",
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

		with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
			for frame_index, frame_segments in enumerate(zip_longest(*activity_segments), start=1):
				if self.cancelled:
					continue
				segments = []
				segment_colors = []
				for i, segment in enumerate(frame_segments):
					if segment is None:
						continue
					vertices, color = segment
					segments.append(vertices)
					segment_colors.append(color)
					endpoint_x, endpoint_y = vertices[-1]
					markerpoints[i].set_data([[endpoint_x], [endpoint_y]])
					if zoom_in and i == 0:
						# zoom in to map section around current position:
						x_min = int(endpoint_x - img_dim/2)
						x_max = int(endpoint_x + img_dim/2)
						y_min = int(endpoint_y + img_dim/2)
						y_max = int(endpoint_y - img_dim/2)
						self.axes.set_xlim(x_min, x_max)
						self.axes.set_ylim(y_min, y_max)
				self.axes.add_collection(LineCollection(segments, colors=segment_colors))

				# convert pyplot plot to PIL image:
				frame = fig2img(plt.gcf())
				draw = ImageDraw.Draw(frame)
				# Send the frame directly to FFmpeg
				proc.stdin.write(frame.tobytes())
				# Credit the final frame only after FFmpeg exits successfully.
				if frame_index % 10 == 0:
					self.progress += 1

			proc.stdin.close()
			return_code = proc.wait()
			self.finish_progress()
			
		if return_code != 0:
			raise RuntimeError(f"FFmpeg exited with code {return_code}")
