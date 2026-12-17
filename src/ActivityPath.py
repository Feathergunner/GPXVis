#!usr/bin/python
# -*- coding: utf-8 -*-import string

from datetime import timedelta
from typing_extensions import NoDefault

import gpxpy
import numpy as np

from src.misc_geometry import get_latlon_vector_length
from org import GPX_KEYS_HEARTRATE, GPX_KEYS_CADENCE

class PathNode():
	'''
	Class to represent nodes data with activity metadata
	'''
	n:int = 0
	def __init__(self, gpxpoint=None, predecessor=None, smoothing_window=[]):
		'''
		Constructs a graph node from a gpx point (as parsed by gpxpy)
		'''
		self.id:int = PathNode.n
		PathNode.n += 1
		self.latitude:float = 0
		self.longitude:float = 0
		self.elevation:float|None = None
		if gpxpoint is not None and not (gpxpoint.latitude == 0 and gpxpoint.longitude == 0):
			smoothing_window.append(gpxpoint)
			self.latitude = np.mean([point.latitude for point in smoothing_window])
			self.longitude = np.mean([point.longitude for point in smoothing_window])
			self.elevation = np.mean([point.elevation for point in smoothing_window])
		self._init_data(predecessor)

	def _init_data(self, predecessor=None):
		if predecessor is not None:
			# compute stats relative to previous node:
			self.length = get_latlon_vector_length(self.latitude-predecessor.latitude, self.longitude-predecessor.longitude, at_latitude=self.latitude)
			if self.elevation is not None and predecessor.elevation is not None:
				self.elevation_delta = self.elevation-predecessor.elevation
			else:
				self.elevation_delta = 0
		else:
			# no previous node, init data:
			self.length = 0
			self.elevation_delta = 0

	def copy(self, predecessor=None):
		'''
		Copies this node, but with a new predecessor
		'''
		copy_ = PathNode()
		copy_.latitude = self.latitude
		copy_.longitude = self.longitude
		copy_.elevation = self.elevation
		copy_._init_data(predecessor)
		return copy_

	def __str__(self) -> str:
		return "Node at position:("+str(self.latitude)+","+str(self.longitude)+"), elevation: "+str(self.elevation)

	def __repr__(self) -> str:
		return str(self)

	def is_valid(self) -> bool:
		if self.latitude is None or self.longitude is None:
			return False
		return self.latitude != 0 or self.longitude != 0

	def get_position(self) -> tuple[float, float] | None:
		if self.latitude is not None and self.longitude is not None:
			return (self.latitude, self.longitude)
		else:
			return None


class ActivityNode(PathNode):
	def __init__(self, gpxpoint=None, predecessor=None, smoothing_window=[]):
		super().__init__(gpxpoint, predecessor, smoothing_window)
		self.timestamp = None
		self.heartrate = None
		self.cadence = None
		if self.is_valid():
			if gpxpoint is not None:
				# get timestamp:
				self.timestamp = gpxpoint.time.replace(tzinfo=None)
				# get data from extension:
				for extension in gpxpoint.extensions:
					# Garmin stores measurements as children of TrackPointExtension.
					for measurement in extension:
						tag = measurement.tag.split('}')[-1]
						if measurement.text is None:
							continue
						if tag in GPX_KEYS_HEARTRATE:
							self.heartrate = int(measurement.text)
						elif tag in GPX_KEYS_CADENCE:
							self.cadence = int(measurement.text)
		self._init_activity_data(predecessor)

	def _init_activity_data(self, predecessor=None) -> None:
		if self.is_valid() and predecessor is not None:
			# compute stats relative to previous node:
			self.distance_since_start = predecessor.distance_since_start + self.length
			self.time_delta = (self.timestamp - predecessor.timestamp).total_seconds()
			self.time_since_start = predecessor.time_since_start + self.time_delta
			self.elevation_at_start = predecessor.elevation_at_start
			self.elevation_relative = self.elevation-self.elevation_at_start
			self.elevation_gain_since_start = predecessor.elevation_gain_since_start + max(0, self.elevation_delta)

			if self.length > 0:
				self.pace = (self.time_delta/self.length)*(1000/60)
				self.slope = (self.elevation_delta/self.length*100)
			else:
				self.pace = predecessor.pace
				self.slope = predecessor.slope
			if self.time_delta > 0:
				self.speed = (self.length/1000)/(self.time_delta/3600)
			else:
				self.speed = predecessor.speed
		else:
			# no previous node, init data:
			self.distance_since_start = 0
			self.time_since_start = 0
			self.time_delta = 0
			self.elevation_at_start = self.elevation
			self.elevation_relative = 0
			self.elevation_gain_since_start = 0
			self.pace = 0
			self.slope = 0
			self.speed = 0

	def copy(self, predecessor=None):
		'''
		Copies this node, but with a new predecessor
		'''
		copy_ = ActivityNode()
		copy_.latitude = self.latitude
		copy_.longitude = self.longitude
		copy_.elevation = self.elevation
		copy_._init_data(predecessor)
		copy_.timestamp = self.timestamp
		copy_.heartrate = self.heartrate
		copy_.cadence = self.cadence
		copy_._init_activity_data(predecessor)
		return copy_

	def __str__(self):
		_str = super().__str__()
		_str += "\n\tdistance since start: "+str(self.distance_since_start)+"\n\tlength: "+str(self.length)
		if self.heartrate is not None:
			_str += "\n\theartrate: "+str(self.heartrate)
		if self.cadence is not None:
			_str += "\n\tcadence: "+str(self.cadence)
		return _str


class Split():
	VALID_SPLIT_DIMENSIONS = ["length", "time_delta", "elevation_gain"]
	def __init__(self, nodelist:list, is_complete:bool=True, name:str="", re_init:bool=False):
		# nodelist: list of ActivityNode
		self.nodelist:list = nodelist

		# is_complete: a flag that signals if this split has the full required length
		# 	this is ususally only False for the last split of an activity.
		#	Incomplete splits might be omitted in some plots,
		#	because their data lies outside the usual intervals
		self.is_complete:bool = is_complete

		# name: optional string, intendet to be used for splits that represent records
		self.name:str = name

		# re_init: a flag that when True, enforces re-initialization of the nodes
		# s.t. the first node is treated as if it is the beginning of an activity
		# and all node-wise aggregated data (like elevation_gain, time_delta, etc.) is computed w.r.t. the start of this split
		self.re_init:bool = re_init
		if self.re_init:
			self.nodelist = [nodelist[0].copy()]
			for i in range(1, len(nodelist)):
				self.nodelist.append(nodelist[i].copy(predecessor=self.nodelist[i-1]))
		else:
			self.nodelist = nodelist

		self.time_since_start:timedelta = nodelist[0].time_since_start
		self.length:float = sum([node.length for node in nodelist])
		self.time_delta:float = sum([node.time_delta for node in nodelist])

		self.elevation = self._get_mean(nodelist, "elevation")
		self.elevation_gain = sum([node.elevation_delta for node in nodelist if node.elevation_delta > 0])
	
		## todo: compute accurate data:
		## this code ignores that the "sizes" of the nodes are not necessarily equal!
		self.pace = self._get_mean(nodelist, "pace")
		self.pace_best = min([node.pace for node in nodelist])
		self.speed = self._get_mean(nodelist, "speed")
		self.speed_best = max([node.speed for node in nodelist])
		self.slope = self._get_mean(nodelist, "slope")
		self.slope_max = max([node.slope for node in nodelist])
		self.heartrate = self._get_mean(nodelist, "heartrate")
		self.heartrate_max = max([0]+self._get_cleanlist(nodelist, "heartrate"))
		self.cadence = self._get_mean(nodelist, "cadence")

	def _get_cleanlist(self, _list, parameter) -> list[float]:
		# returns a list that contains only non-None values:
		return [getattr(_obj, parameter) for _obj in _list if getattr(_obj, parameter) is not None]

	def _get_mean(self, _list, parameter) -> float:
		# computes the mean of all non-None values in _list
		# if _list only contains None returns 0
		cleanlist = self._get_cleanlist(_list, parameter)
		if len(cleanlist) > 0:
			return float(np.mean(cleanlist))
		else:
			return 0

def construct_pathnodes(gpxdata, start_gpx_track:int=0, start_gpx_segment:int=0, start_gpx_index:int=0, smooth_window_range:int=1) -> list[ActivityNode]:
	# constructs a list of ActivityNodes from parsed gpx file
	# gpxdata: data as returned by gpxpy.parse(), i.e.
	#	gpxdata = gpxpy.parse(open(self.activity.filepath, 'r'))
	# start_index: first valid datapoint in first segment of first track in gpxdata
	predecessor = None
	nodelist = []
	for track in gpxdata.tracks[start_gpx_track:]:
		for s_i in range(len(track.segments)):
			if s_i < start_gpx_segment:
				continue
			elif (s_i == start_gpx_segment):
				start_index = start_gpx_index
			else:
				start_index = 0
			segment = track.segments[s_i]
			for p_i in range(start_index, len(segment.points)):
				#if not (segment.points[p_i].latitude != 0 or segment.points[p_i].longitude != 0):
				#	continue
				# onstruct smoothing window:
				smoothing_window = []
				size_window_before = 0
				s_i = p_i-1
				while size_window_before < smooth_window_range and s_i >= start_index:
					# if trackpoint is valid, add to window
					if segment.points[s_i].latitude != 0 or segment.points[s_i].longitude != 0:
						smoothing_window.append(segment.points[s_i])
						size_window_before += 1
					s_i -= 1
				size_window_after = 0
				s_i = p_i+1
				while size_window_after < smooth_window_range and s_i<len(segment.points):
					# if trackpoint is valid, add to window
					if segment.points[s_i].latitude != 0 or segment.points[s_i].longitude != 0:
						smoothing_window.append(segment.points[s_i])
						size_window_after += 1
					s_i += 1

				new_node = ActivityNode(segment.points[p_i], predecessor, smoothing_window)
				if new_node.is_valid():
					nodelist.append(new_node)
					predecessor = new_node
	return nodelist

def construct_pathnodes_from_activitydto(activity_dto) -> list[ActivityNode]:
	# activity_dto: database.Activity.ActivityDTO
	gpxdata = None
	with open(activity_dto.filepath, 'r') as gpxfile:
		gpxdata = gpxpy.parse(gpxfile)
	return construct_pathnodes(gpxdata, start_gpx_index=activity_dto.start_gpx_index)

def construct_splits(nodelist:list, split_dimension:str="length", split_size:int=1000, start_offset:int=0) -> list[Split]:
	#check if split_dimension is valid:
	if not split_dimension in Split.VALID_SPLIT_DIMENSIONS:
		## todo: raise exception
		return []

	# constructs a set of splits that covers the full nodelist:
	splits = []
	activity_finished = False
	current_node_index = start_offset
	while not activity_finished:
		new_split_nodes = []
		new_spit_size = 0
		split_finished = False
		while current_node_index<len(nodelist) and not split_finished:
			new_split_nodes.append(nodelist[current_node_index])
			new_spit_size += getattr(nodelist[current_node_index], split_dimension)
			if new_spit_size >= split_size:
				split_finished = True
				# split is complete, add to list:
				splits.append(Split(new_split_nodes))
				# reset new split:
				new_split_nodes = []
				new_spit_size = 0
			current_node_index += 1
		if not split_finished:
			# we have reached the end of the nodelist: 
			activity_finished = True
			if len(new_split_nodes) > 0:
				splits.append(Split(new_split_nodes, is_complete = False))
	return splits

def construct_splits_from_recorddata(nodelist:list, record):
	# record: database.Record.RecordDataDTO
	# constructs one split from the sublist that is defined by the record

	start_node_id = None
	end_node_id = None
	n = len(nodelist)
	i = 0
	while (i < n and nodelist[i].time_since_start < record.starttime):
		i += 1
	start_node_id = i
	while (i < n and nodelist[i].time_since_start <= record.endtime):
		i += 1
	end_node_id = i
	return Split(nodelist[start_node_id:end_node_id], name=record.rtype_name+"_"+record.activity_name, re_init=True)
