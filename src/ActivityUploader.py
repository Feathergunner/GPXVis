#!usr/bin/python
# -*- coding: utf-8 -*-import string

import os
import shutil
from pathlib import Path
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
		self.start_progress()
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
			if self.cancelled:
				return []
			reached_end = True
			current_start_pos += 1
			for t_i in range(n_types):
				while current_ends_pos[t_i]<n_edges+1 and total_distance_at_position[current_ends_pos[t_i]]-total_distance_at_position[current_start_pos] < self.missing_recordtypes[t_i].distance*1000:
					current_ends_pos[t_i] += 1
				if current_ends_pos[t_i] > n_edges:
					continue
				else:
					reached_end = False
					current_record_time = total_time_at_position[current_ends_pos[t_i]]-total_time_at_position[current_start_pos]
					if best_times[t_i] is None or current_record_time < best_times[t_i]:
						best_times[t_i] = current_record_time
						best_times_start_id[t_i] = current_start_pos
						best_times_end_id[t_i] = current_ends_pos[t_i]
		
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


def generate_preview_mapimage(activity, nodelist) -> str:
	pl_activitiy = Plotter.Activity(activity, nodelist)
	mso = Plotter.MapSpecificationObject(detaillevel=14, name_base="preview_"+str(activity.id), outputfolder=os.path.join(GPX_DIR,"previews"), dpi=200)
	plotter = Plotter.ActivityMapPlotter([pl_activitiy], mso)
	return plotter.plot_routes()


class ActivityUploader(SubTask):
	def __init__(self, files:list, athlete_id:int, app):
		self.files = files
		self.athlete_id = athlete_id
		self.app = app
		# Each file owns two milestones, including its record and preview work.
		super().__init__("ActivityUpload", max(1, len(files) * 2))

	def upload_activities(self) -> None:
		with self.app.app_context():
			for gpxfile in self.files:
				# Finish the current file, including its records and preview, before stopping.
				if self.cancelled:
					return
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
				new_activity = DBH.add_activity_with_metadata(target_filepath, metadata, self.athlete_id)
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
				previewimagepath = generate_preview_mapimage(new_activity, nodelist)
				# add filepath to database object:
				db_activity = db.session.execute(db.select(Activity.Activity).where(Activity.Activity.id == new_activity.id)).scalar_one_or_none()
				if db_activity is None:
					raise Exception("Error: couldn't find newly added activity in database")
				db_activity.imagepath_preview = previewimagepath
				db.session.commit()
				self.progress += 1

		self.finish_progress()


class ActivityReinitializer(SubTask):
	"""Rebuild record data and preview images for every stored activity."""
	def __init__(self, app):
		self.app = app
		self.error_message = None
		with app.app_context():
			self.activities = DBH.get_activities_by_()
		# Each maintenance action counts completed or skipped activities.
		super().__init__("ReinitializeActivities", max(1, len(self.activities)))

	def recompute_records(self) -> None:
		with self.app.app_context():
			for activity in self.activities:
				if self.cancelled:
					return
				try:
					with open(activity.filepath, "r") as gpxfile:
						gpxdata = gpxpy.parse(gpxfile)
					metadata = ActivityMetadata(gpxdata)
					if not metadata.is_valid:
						print(f"Skipping reinitialization for activity {activity.id}: invalid GPS data")
						self.progress += 1
						continue

					# construct nodelist:
					nodelist = AP.construct_pathnodes(gpxdata, activity.start_gpx_index)
					# get activity from database:
					db_activity = db.session.get(Activity.Activity, activity.id)
					if db_activity is None:
						raise Exception(f"Could not find activity {activity.id} in database")
					# Replace old records and activity statistics in the same transaction.
					db.session.query(Records.RecordData).filter_by(activity_id=activity.id).delete(synchronize_session=False)
					# update aggregated activity data:
					db_activity.distance = nodelist[-1].distance_since_start
					db_activity.duration = nodelist[-1].time_since_start
					db_activity.elevation = nodelist[-1].elevation_gain_since_start
					activity = Activity.ActivityDTO(db_activity)
					# compute recorddata:
					missing_recordtypes = check_for_missing_records(activity)
					ru = RecordUpdater(activity, nodelist, missing_recordtypes)
					self.add_task_child(ru)
					missing_records = ru.get_missing_records()
					if self.cancelled:
						db.session.rollback()
						return
					for record in missing_records:
						db.session.add(record)
					db.session.commit()
					self.progress += 1
				except Exception as error:
					db.session.rollback()
					self.error = True
					self.error_message = str(error)
					raise
		self.finish_progress()

	def regenerate_previews(self) -> None:
		with self.app.app_context():
			preview_dir = Path(GPX_DIR, "previews").resolve()
			for activity in self.activities:
				previewimagepath = None
				try:
					if self.cancelled:
						return
					with open(activity.filepath, "r") as gpxfile:
						gpxdata = gpxpy.parse(gpxfile)
					metadata = ActivityMetadata(gpxdata)
					if not metadata.is_valid:
						print(f"Skipping reinitialization for activity {activity.id}: invalid GPS data")
						self.progress += 1
						continue

					# construct nodelist:
					nodelist = AP.construct_pathnodes(gpxdata, activity.start_gpx_index)
					# get activity from database:
					db_activity = db.session.get(Activity.Activity, activity.id)
					if db_activity is None:
						raise Exception(f"Could not find activity {activity.id} in database")
					previous_preview_path = db_activity.imagepath_preview
					# update aggregated activity data:
					db_activity.distance = nodelist[-1].distance_since_start
					db_activity.duration = nodelist[-1].time_since_start
					db_activity.elevation = nodelist[-1].elevation_gain_since_start
					activity = Activity.ActivityDTO(db_activity)
					# generate preview image:
					previewimagepath = generate_preview_mapimage(activity, nodelist)
					if self.cancelled:
						# undo changes to db_activity (just to be sure)
						db.session.rollback()
						Path(previewimagepath).unlink(missing_ok=True)
						return
					db_activity.imagepath_preview = previewimagepath
					db.session.commit()
					self.progress += 1
				except Exception as error:
					db.session.rollback()
					if previewimagepath:
						Path(previewimagepath).unlink(missing_ok=True)
					self.error = True
					self.error_message = str(error)
					raise
				# Delete old preview after the replacement path commits.
				if previous_preview_path and previous_preview_path != previewimagepath:
					old_path = Path(previous_preview_path)
					old_path.unlink(missing_ok=True)
		self.finish_progress()

	def reinitialize_activities(self) -> None:
		# The combined rebuild has two milestones per activity.
		self.weight = max(1, len(self.activities) * 2)
		with self.app.app_context():
			# Clear stale records and preview images before rebuilding them.
			db.session.query(Records.RecordData).delete(synchronize_session=False)
			db.session.commit()

			preview_dir = os.path.join(GPX_DIR, "previews")
			os.makedirs(preview_dir, exist_ok=True)
			for filename in os.listdir(preview_dir):
				path = os.path.join(preview_dir, filename)
				if os.path.isfile(path) or os.path.islink(path):
					os.remove(path)
				elif os.path.isdir(path):
					shutil.rmtree(path)

			for activity in self.activities:
				try:
					with open(activity.filepath, "r") as gpxfile:
						gpxdata = gpxpy.parse(gpxfile)
					metadata = ActivityMetadata(gpxdata)
					if not metadata.is_valid:
						print(f"Skipping reinitialization for activity {activity.id}: invalid GPS data")
						self.progress += 2
						continue

					# construct nodelist:
					nodelist = AP.construct_pathnodes(gpxdata, activity.start_gpx_index)
					# get activity from database:
					db_activity = db.session.get(Activity.Activity, activity.id)
					if db_activity is None:
						raise Exception(f"Could not find activity {activity.id} in database")
					# update aggregated activity data:
					db_activity.distance = nodelist[-1].distance_since_start
					db_activity.duration = nodelist[-1].time_since_start
					db_activity.elevation = nodelist[-1].elevation_gain_since_start
					activity = Activity.ActivityDTO(db_activity)
					# compute recorddata:
					missing_recordtypes = check_for_missing_records(activity)
					ru = RecordUpdater(activity, nodelist, missing_recordtypes)
					for record in ru.get_missing_records():
						db.session.add(record)
					db.session.commit()
					self.progress += 1
					# generate preview image:
					previewimagepath = generate_preview_mapimage(activity, nodelist)
					db_activity.imagepath_preview = previewimagepath
					db.session.commit()
					self.progress += 1
				except Exception as error:
					db.session.rollback()
					self.error = True
					self.error_message = str(error)
					raise

		self.finish_progress()

