#!usr/bin/python
# -*- coding: utf-8 -*-import string

from src.SubTask import SubTask

from src import ActivityPath as AP
from src.plotting import ActivityPlotter as Plotter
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

class AppInputManagerBarPlot(AppInputManager):
	def __init__(self):
		super().__init__("AppInputManagerBarPlot",1)

	def run_plotter(self):
		nodelists = [[] for act in self.activities]#[AP.construct_pathnodes_from_activitydto(act_dto) for act_dto in self.activities]
		activities = [Plotter.Activity(self.activities[i], nodelists[i]) for i in range(len(self.activities))]
		# create dummy bso:
		bso = Plotter.BarplotSpecificationObject(None,None,None)
		plotter = Plotter.ActivityAggregatedPlotter(activities, bso)
		self.add_task_child(plotter)
		self.outputfilepath = plotter.plot_data(filename_prefix="barplot_"+self.filename_prefix)
		self.finish_progress()
		return self.outputfilepath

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
	"""Build a single shareable data portrait image for a selection of activities."""
	def __init__(self):
		super().__init__("DataPortrait", 1)
		self.records = []
		self.athlete_name = "Athlete"
		self.date_min = None
		self.date_max = None

	def set_records(self, records:list, athlete_name:str="Athlete", date_min=None, date_max=None):
		self.records = records
		self.athlete_name = athlete_name or "Athlete"
		self.date_min = date_min
		self.date_max = date_max

	def run_portrait_builder(self):
		from collections import defaultdict
		from datetime import datetime
		import os
		import numpy as np
		from matplotlib import pyplot as plt
		from matplotlib.gridspec import GridSpec
		from src.misc import ensure_dir_exists, ensure_unique_filename, format_time_hours
		from src.plotting.org_plotting import OUTPUT_BASE, SUBFOLDER_GRAPHS, PLOT_DPI

		if not self.activities:
			raise ValueError("No activities found for the selected filters and date range.")

		# Use the existing monthly plotter so the portrait's top panel remains
		# consistent with the statistics page.
		activities = [Plotter.Activity(activity, []) for activity in self.activities]
		monthly = Plotter.ActivityAggregatedPlotter(activities, Plotter.BarplotSpecificationObject(None, None, None))
		monthly._setup_bins()

		by_month_hour = defaultdict(int)
		for activity in self.activities:
			start = activity.datetime
			if start is None or activity.duration is None or activity.duration <= 0:
				continue
			# Count every touched hour. Exact end boundaries do not spill into
			# the following hour (for example 10:30 + 30 minutes covers hour 10).
			from datetime import timedelta
			end = start + timedelta(seconds=activity.duration)
			cursor = start.replace(minute=0, second=0, microsecond=0)
			last_slot = (end - timedelta(microseconds=1)).replace(minute=0, second=0, microsecond=0)
			while cursor <= last_slot:
				by_month_hour[(cursor.year, cursor.month, cursor.hour)] += 1
				cursor += timedelta(hours=1)

		total_distance = sum(a.distance or 0 for a in self.activities)
		total_elevation = sum(a.elevation or 0 for a in self.activities)
		total_duration = sum(a.duration or 0 for a in self.activities)
		valid_distance = [a for a in self.activities if a.distance is not None]
		valid_elevation = [a for a in self.activities if a.elevation is not None]
		longest = max(valid_distance, key=lambda a: a.distance) if valid_distance else None
		highest = max(valid_elevation, key=lambda a: a.elevation) if valid_elevation else None

		# Keep the best (fastest) saved time for each record category in this
		# selection. Records are already scoped to activities in the query.
		best_records = {}
		for record in self.records:
			if record.time is None:
				continue
			if record.recordtype_id not in best_records or record.time < best_records[record.recordtype_id].time:
				best_records[record.recordtype_id] = record

		months = monthly.months
		month_labels = [datetime(year, month, 1).strftime("%b %y") for year, month in months]
		heat = np.array([[by_month_hour.get((year, month, hour), 0) for hour in range(24)] for year, month in months])

		fig = plt.figure(figsize=(16, max(11, 6 + len(months) * 0.28)), constrained_layout=True)
		grid = GridSpec(3, 2, figure=fig, height_ratios=[1.25, 0.75, max(1.0, len(months) * 0.055)])
		date_label = lambda value: value.strftime("%d %b %Y") if value else "unknown"
		fig.suptitle(
			f"Activity Data Portrait of {self.athlete_name} from {date_label(self.date_min)} until {date_label(self.date_max)}",
			fontsize=20, fontweight="bold")

		# Monthly plot: same data and visual encoding as ActivityAggregatedPlotter.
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
		ax_count.set_ylabel("Activities", color="tab:blue")
		ax_distance.set_ylabel("Distance (km)", color="tab:orange")
		ax_elevation.set_ylabel("Elevation gain (m)", color="tab:green")
		ax_count.set_title("Monthly activity")
		ax_count.grid(axis="y", linestyle="--", alpha=0.35)
		max_count = max(monthly.bins_count, default=0)
		ax_count.set_ylim(0, max(5, (max_count // 5 + 1) * 5))
		ax_count.set_yticks(np.arange(0, max(5, (max_count // 5 + 1) * 5) + 1, 5))
		lines = [ax_count, ax_distance, ax_elevation]
		handles, labels = [], []
		for axis in lines:
			h, l = axis.get_legend_handles_labels()
			handles.extend(h); labels.extend(l)
		ax_count.legend(handles, labels, loc="upper left", ncol=3, frameon=False)

		# Aggregate summary and extrema.
		ax_summary = fig.add_subplot(grid[1, 0]); ax_summary.axis("off")
		ax_summary.set_title("Overview", loc="left", fontweight="bold")
		summary_rows = [
			("Activities", f"{len(self.activities):,}"),
			("Total distance", f"{total_distance / 1000:.1f} km"),
			("Total elevation gain", f"{total_elevation:.0f} m"),
			("Total duration", format_time_hours(total_duration, include_seconds=False)+" hours"),
			("Longest activity", f"{longest.date} · {longest.distance / 1000:.1f} km" if longest else "—"),
			("Most elevation", f"{highest.date} · {highest.elevation:.0f} m" if highest else "—"),
		]
		table = ax_summary.table(cellText=summary_rows, loc="center", cellLoc="left", colLoc="left")
		table.auto_set_font_size(False); table.set_fontsize(10); table.scale(1, 1.55)
		for (row, _), cell in table.get_celld().items():
			if row == 0: cell.set_text_props(weight="bold", color="white"); cell.set_facecolor("#34495e")
			elif row % 2 == 0: cell.set_facecolor("#eef3f6")

		ax_records = fig.add_subplot(grid[1, 1]); ax_records.axis("off")
		ax_records.set_title("Records", loc="left", fontweight="bold")
		record_rows = [[r.rtype_name, f"{r.rtype_distance:g} km", r.time_hms, r.date] for r in sorted(best_records.values(), key=lambda r: r.time)]
		if not record_rows:
			record_rows = [["No saved records in this range", "", "", ""]]
		record_table = ax_records.table(cellText=record_rows, colLabels=["Record", "Distance", "Time", "Date"], loc="center", cellLoc="left", colLoc="left")
		record_table.auto_set_font_size(False); record_table.set_fontsize(9); record_table.scale(1, 1.35)
		for (row, _), cell in record_table.get_celld().items():
			if row == 0: cell.set_text_props(weight="bold", color="white"); cell.set_facecolor("#34495e")
			elif row % 2 == 0: cell.set_facecolor("#eef3f6")

		ax_heat = fig.add_subplot(grid[2, :])
		image = ax_heat.imshow(heat, aspect="auto", interpolation="nearest", cmap="magma")
		ax_heat.set_title("When You Get Moving", loc="left", fontweight="bold")
		ax_heat.set_yticks(np.arange(len(months))); ax_heat.set_yticklabels(month_labels)
		ax_heat.set_xticks(np.arange(24)); ax_heat.set_xticklabels([f"{hour:02d}:00" for hour in range(24)])
		#ax_heat.set_xlabel("Hour of day")
		fig.colorbar(image, ax=ax_heat, label="Activities during the hour", pad=0.01)

		outputfolder = os.path.join(OUTPUT_BASE, SUBFOLDER_GRAPHS)
		ensure_dir_exists(outputfolder)
		base = self.filename_prefix.strip() or "data_portrait"
		base = "".join(c if c.isalnum() or c in "-_" else "_" for c in base)
		filename = ensure_unique_filename(outputfolder, base) + ".png"
		self.outputfilepath = os.path.join(outputfolder, filename)
		fig.savefig(self.outputfilepath, bbox_inches="tight", pad_inches=0.2, dpi=PLOT_DPI)
		plt.close(fig)
		self.finish_progress()
		return self.outputfilepath
