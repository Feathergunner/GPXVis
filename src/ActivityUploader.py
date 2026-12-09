#!usr/bin/python
# -*- coding: utf-8 -*-import string

import os
import gpxpy

from src.SubTask import SubTask
from src import ActivityPath as AP
from src.plotting import ActivityPlotter as Plotter
from src.database import DatabaseHandler as DBH
from src.database import Activity, Records
from src.database.DBinit import db

from org import GPX_DIR

class ActivityMetadata():
	'''
	Handles initial parsing of gpx-file
	to extract metadata
	and find first valid trackpoint
	'''
	def __init__(self, gpxdata):
		# basic metadata:
		self.date = None
		self.datetime = None
		self.activitytype_name = "unknown"
		self.name = ""
		# first datapoint:
		self.start_latitude = None
		self.start_longitude = None
		self.start_track = 0
		self.start_segment = 0
		self.start_index = 0
		# aggregated data:
		self.duration_total = 0
		self.distance_total = 0
		self.elevation_gain = 0

		self.is_valid = False
		self._get_gpx_metadata(gpxdata)

	def _validate_gpxdata(self, gpxdata) -> None:
		"""Find the first timestamped track point with a usable position."""
		for track_index, track in enumerate(gpxdata.tracks):
			for segment_index, segment in enumerate(track.segments):
				for point_index, point in enumerate(segment.points):
					if (point.latitude is not None and point.longitude is not None
							and (point.latitude != 0 or point.longitude != 0)
							and point.time is not None):
						self.start_latitude = point.latitude
						self.start_longitude = point.longitude
						# start_gpx_index only describes the first segment of the first track.
						self.start_track = track_index
						self.start_segment = segment_index
						self.start_index = point_index
						self.is_valid = True
						return
		return

	def _get_gpx_metadata(self, gpxdata) -> None:
		'''
		gpxdata: as returned by gpxpy.parse
	
		Reads header of gpxdata and sets basic metadata in self.agraph,
		and finds first valid coordinate (i.e. coordinate that isn't near (0,0) and has a timestamp)
		'''
		self._validate_gpxdata(gpxdata)
		if not self.is_valid:
			return

		# get datetime of activity:
		if gpxdata.time is not None:
			self.date = gpxdata.time.date().isoformat()
			self.datetime = gpxdata.time.isoformat()

		# get name of activity type:
		if gpxdata.tracks and gpxdata.tracks[0].type is not None:
			self.activitytype_name = gpxdata.tracks[0].type
		# get name of activity:
		if gpxdata.tracks and gpxdata.tracks[0].name is not None:
			self.name = gpxdata.tracks[0].name

	def add_aggregated_statistics(self, duration_total, distance_total, elevation_gain):
		self.duration_total = duration_total
		self.distance_total = distance_total
		self.elevation_gain = elevation_gain


def check_for_missing_records(activity:Activity.ActivityDTO) -> list:
	'''
	Given a database.Activity.ActivityDTO, checks if this activity qualifies for any recordtype for which no recorddata yet exists.
	Needs to be run within app_context!

	Returns the list of database.Records.RecordType that contains all recordtypes for which this activity qualifies but that are not yet in the database.
	'''
	relevant_recordtypes = DBH.get_recordtypes_by_(activity.activitytype_id)
	existing_recordtype_ids = [record.recordtype_id for record in DBH.get_recorddata_by_([activity.id])]
	missing_recordtypes = []
	for recordtype in relevant_recordtypes:
		if recordtype.id not in existing_recordtype_ids and recordtype.distance*1000 < activity.distance+1e-3:
			# recordtype is truly missing:
			missing_recordtypes.append(recordtype)
	return missing_recordtypes


class RecordUpdater(SubTask):
	def __init__(self, activity:Activity.ActivityDTO, nodelist:list, missing_recordtypes:list):
		self.activity = activity
		self.nodelist = nodelist
		self.missing_recordtypes = missing_recordtypes
		# set a callback function that can be run within app_context:
		super().__init__("RecordUpdater", 2)

	def get_missing_records(self):
		# get new recorddata:
		recorddata = self._compute_records()
		self.finish_progress()
		return recorddata

	def _compute_records(self) -> list:
		'''
		Parses activity graph and computes records.
		Returns a list of database.Records.RecordData
		'''
		# init helper datastructure:
		n_types = len(self.missing_recordtypes)
		if n_types == 0:
			# no recorddata to create:
			return []
		n_edges = len(self.nodelist)-1
		total_distance_at_position = [0]+[-1 for _ in range(n_edges)]
		total_time_at_position = [0]+[-1 for _ in range(n_edges)]
		for e_i in range(n_edges):
			total_distance_at_position[e_i+1] = total_distance_at_position[e_i]+self.nodelist[e_i+1].length
			total_time_at_position[e_i+1] = total_time_at_position[e_i]+self.nodelist[e_i+1].time_delta
		current_ends_pos = [0 for _ in  range(n_types)]
		best_times:list[int|None] = [None for _ in range(n_types)]
		best_times_start_id:list[int|None]  = [None for _ in range(n_types)]
		best_times_end_id:list[int|None]  = [None for _ in range(n_types)]

		# parse activitygraph to find record intervals:
		current_start_pos = -1
		reached_end = False
		while not reached_end:
			reached_end = True
			current_start_pos += 1
			for t_i in range(n_types):
				while current_ends_pos[t_i]<n_edges+1 and  total_distance_at_position[current_ends_pos[t_i]]-total_distance_at_position[current_start_pos] < self.missing_recordtypes[t_i].distance*1000:
					current_ends_pos[t_i] += 1
				if current_ends_pos[t_i] > n_edges:
					continue
				else:
					reached_end = False
					current_record_time = total_time_at_position[current_ends_pos[t_i]]-total_time_at_position[current_start_pos]
					if best_times[t_i] is None or current_record_time < best_times[t_i]:
						best_times[t_i] = current_record_time
						best_times_start_id[t_i] = current_start_pos+1
						best_times_end_id[t_i] = current_ends_pos[t_i]+1

		assert all([best_times_end_id[i] is not None for i in range(n_types)])
		assert all([isinstance(best_times_end_id[i], int) for i in range(n_types)])
		
		# get exact time and elevation data:
		best_times_start = [total_time_at_position[best_times_start_id[t_i]] for t_i in range(n_types)]
		best_times = [total_time_at_position[best_times_end_id[t_i]]-total_time_at_position[best_times_start_id[t_i]] for t_i in range(n_types)]
		elevation_gains = [0 for _ in range(n_types)]
		elevation_deltas = [0 for _ in range(n_types)]
		for t_i in range(n_types):
			for e_i in range(best_times_start_id[t_i], best_times_end_id[t_i]):
				elevation_gains[t_i] += max(0, self.nodelist[e_i].elevation_delta)
				elevation_deltas[t_i] += self.nodelist[e_i].elevation_delta

		# create recorddata objects:
		recorddata = []
		for t_i in range(n_types):
			recorddata.append(Records.RecordData(
				recordtype_id	= self.missing_recordtypes[t_i].id,
				athlete_id		= self.activity.athlete_id,
				activity_id		= self.activity.id,
				time			= best_times[t_i],
				starttime		= best_times_start[t_i],
				endtime			= best_times[t_i]+best_times_start[t_i],
				elevation_gain	= elevation_gains[t_i],
				elevation_delta	= elevation_deltas[t_i]))
		return recorddata


class ActivityUploader(SubTask):
	def __init__(self, files:list, athlete_id:int, app):
		self.files = files
		self.athlete_id = athlete_id
		self.app = app
		super().__init__("ActivityUploadManager", 2+len(files)*2)

	def upload_activities(self) -> None:
		with self.app.app_context():
			for gpxfile in self.files:
				# parse gpx file:
				gpxdata = gpxpy.parse(gpxfile)
				metadata = ActivityMetadata(gpxdata)
				if not metadata.is_valid:
					print("Skipping GPX upload: incomplete/invalid GPS data")
					self.progress += 2
					continue
				nodelist = AP.construct_pathnodes(gpxdata, metadata.start_index)
				fullsplit = AP.Split(nodelist)
				duration_total = fullsplit.time_delta
				distance_total = fullsplit.length
				elevation_gain = fullsplit.elevation_gain
				metadata.add_aggregated_statistics(duration_total, distance_total, elevation_gain)

				# copy file to local folder:
				new_filename = str(self.athlete_id)+"_"+metadata.activitytype_name+"_"+str(metadata.datetime)+".gpx"
				target_filepath = os.path.join(GPX_DIR, new_filename)
				gpxfile.seek(0)
				with open(target_filepath, "wb") as target_file:
					target_file.write(gpxfile.read())
	
				# Add data to database:
				new_activity = DBH.add_activity(target_filepath, metadata.activitytype_name, self.athlete_id)
				self.progress += 1

				# create record data:
				missing_recordtypes = check_for_missing_records(new_activity)
				ru = RecordUpdater(new_activity, nodelist, missing_recordtypes)
				self.add_task_child(ru)
				recorddata = ru.get_missing_records()
				# add to database:
				for record in recorddata:
					db.session.add(record)
				db.session.commit()
	
				# create preview image:
				pl_activitiy = Plotter.Activity(new_activity, nodelist)
				mso = Plotter.MapSpecificationObject(detaillevel=14, name_base="preview_"+str(new_activity.id), outputfolder="previews", dpi=200)
				plotter = Plotter.ActivityMapPlotter([pl_activitiy], mso)
				previewimagepath = plotter.plot_routes()
				# add filepath to database object:

				db_activity = db.session.execute(db.select(Activity.Activity).where(Activity.Activity.id == new_activity.id)).scalar_one_or_none()
				if db_activity is None:
					raise Exception("Error: couldn't find newly added activity in database")
				
				db_activity.imagepath_preview = previewimagepath
				db.session.commit()
				self.progress += 1

		self.finish_progress()

