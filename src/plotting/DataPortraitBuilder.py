#!usr/bin/python
# -*- coding: utf-8 -*-import string

import os
from datetime import date, datetime, timedelta
from textwrap import fill
import numpy as np
from matplotlib import pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import PathPatch, Polygon, Rectangle
from matplotlib.path import Path
from matplotlib.transforms import Bbox, ScaledTranslation, TransformedBbox, blended_transform_factory
from datetime import datetime
from collections import defaultdict

from src.misc import ensure_dir_exists, ensure_unique_filename, format_time_hours
from src.plotting.ActivityPlotter import ActivityPlotter, AggregatedPlotSpecificationObject, AggregatedActivityPlotter, GraphPlotter, PlotSpecificationObject, MONTHCODES
from src.plotting import AxisSpecs as AS
from src.plotting.org_plotting import PLOT_DPI, OUTPUT_BASE, SUBFOLDER_PORTRAIT

COLOR_PAPER_BRIGHT = "#DEE8C5"
COLOR_PAPER_MEDIUM = "#BFCF9C"
COLOR_PAPER_DARK = "#A4B879"
COLOR_PAPER_SKY = "#DCEDF7"
COLOR_FEATURE1 = "#4060C0"
COLOR_INK = "#283622"
COLOR_GRID = "#8B996B"
COLOR_TABLE_HEADER = "#AFC388"
COLOR_TABLE_STRIPE = "#C7D5A9"
COLOR_COUNT = COLOR_INK
COLOR_DISTANCE = "#294D66"
COLOR_DISTANCE_FILL = "#6E95AC"
COLOR_ELEVATION = "#395A2B"
COLOR_ELEVATION_FILL = "#6F9058"
RECORD_COLOR_STOPS = ("#304B44", "#8B6343", "#B33D31")
HEATMAP_COLORS = LinearSegmentedColormap.from_list(
	"active_hours", [(0, COLOR_PAPER_DARK), (0.33, COLOR_PAPER_BRIGHT), (0.66, "#E8E05A"), (1, "#E8965B")]
)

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


def format_table(table):
	table.auto_set_font_size(False)
	table.set_fontsize(10)
	table.scale(1, 1.55)
	for (row, _), cell in table.get_celld().items():
		cell.set_text_props(color="black")
		cell.set_edgecolor(COLOR_GRID)
		if row == 0:
			cell.set_text_props(weight="bold")
			cell.set_facecolor(COLOR_TABLE_HEADER)
		elif row % 2 == 0:
			cell.set_facecolor(COLOR_TABLE_STRIPE)
		else:
			cell.set_facecolor(COLOR_PAPER_BRIGHT)


def style_portrait_axes(axes):
	"""Apply the portrait palette to axes furniture, including inset axes."""
	axes.set_facecolor(COLOR_PAPER_BRIGHT)
	axes.tick_params(which="both", colors=COLOR_INK)
	for axis in (axes.xaxis, axes.yaxis):
		axis.label.set_color(COLOR_INK)
		axis.get_offset_text().set_color(COLOR_INK)
		for gridline in axis.get_gridlines():
			gridline.set_color(COLOR_GRID)
	for spine in axes.spines.values():
		spine.set_edgecolor(COLOR_INK)
	legend = axes.get_legend()
	if legend is not None:
		legend.get_frame().set_facecolor(COLOR_PAPER_BRIGHT)
		legend.get_frame().set_edgecolor(COLOR_GRID)
		for label in legend.get_texts():
			label.set_color(COLOR_INK)
	for inset_axes in axes.child_axes:
		style_portrait_axes(inset_axes)


def _add_page_width_patch(axes, patch, clip_top:float=1.0) -> None:
	"""Use the page width and clip vertically in row-relative coordinates."""
	transform = blended_transform_factory(axes.get_figure().transFigure, axes.transAxes)
	patch.set_transform(transform)
	patch.set_in_layout(False)
	axes.add_patch(patch)
	patch.set_clip_path(None)
	patch.set_clip_box(TransformedBbox(Bbox.from_extents(0, 0, 1, clip_top), transform))


def add_header_sweep(axes, color_top=COLOR_PAPER_SKY, color_bottom=COLOR_PAPER_SKY, opacity:float=1, left_height:float=0.12, right_height:float=0.96, band_height:float=0.58) -> None:
	"""Draw a full-width sweep and fill the space above it behind the header."""
	half_height = band_height / 2
	left_top, right_top = left_height + half_height, right_height + half_height
	# Let the sweep and its fill extend through the margin above the header row.
	top = max(1, left_top, right_top) + 1
	above = Polygon([
		(0, left_top), (1, right_top), (1, top), (0, top),
	], facecolor=color_top, edgecolor="none", zorder=0)
	_add_page_width_patch(axes, above, clip_top=top)
	band = Polygon([
		(0, left_height - half_height), (1, right_height - half_height),
		(1, right_top), (0, left_top),
	], facecolor=color_bottom, edgecolor="none", alpha=opacity, zorder=0)
	_add_page_width_patch(axes, band, clip_top=top)


def add_record_hills(axes, back_color=COLOR_PAPER_MEDIUM, front_color=COLOR_PAPER_DARK, height_scale:float=1.0, opacity:float=1.0) -> None:
	"""Draw tall hills behind the records and carry the foreground to the page bottom."""
	profiles = (
		(back_color, 0.12, [(0, 0.60), (0.12, 0.65), (0.25, 1.0), (0.40, 0.98),	(0.60, 0.95), (0.71, 0.47), (1, 0.56)]),
		(front_color, 0, [(0, 0.33), (0.22, 0.43), (0.36, 0.30), (0.50, 0.42), 	(0.67, 0.57), (0.81, 0.99), (1, 0.76)]),
	)
	codes = [Path.MOVETO, *([Path.CURVE4] * 6), Path.LINETO, Path.LINETO, Path.CLOSEPOLY]
	for color, base, profile in profiles:
		base *= height_scale
		vertices = [(x, y * height_scale) for x, y in profile] + [(1, base), (0, base), (0, base)]
		hill = PathPatch(Path(vertices, codes), facecolor=color, edgecolor="none", alpha=opacity)
		_add_page_width_patch(axes, hill)
	for inset_axes in axes.child_axes:
		inset_axes.set_facecolor("none")

	# Anchor the ground to the record row and extend one page height below it.
	figure = axes.get_figure()
	row_origin = ScaledTranslation(0, 0, axes.transAxes)
	ground_transform = blended_transform_factory(figure.transFigure, figure.transFigure + row_origin)
	figure.add_artist(Rectangle((0, -1), 1, 1, transform=ground_transform,
		facecolor=front_color, edgecolor="none", alpha=opacity, zorder=-1, in_layout=False))


class BarplotSpecificationObject(PlotSpecificationObject):
	def __init__(self,
			key_x:AS.AxisSpecs,
			keys_y:list,
			binsize:int,
			name_base:str="graph",
			outputfolder:str=OUTPUT_BASE,
			dpi:int=PLOT_DPI):
		super().__init__(name_base, outputfolder, dpi)
		self.key_x = key_x
		self.keys_y = keys_y
		self.binsize = binsize


class ActivityBarPlotter(GraphPlotter):
	def __init__(self, activities:list, bso:BarplotSpecificationObject):
		super().__init__(activities, bso)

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

	def construct_plot(self, axes, finish:bool=True) -> None:
		# init data:
		self._setup_bins()
		if self.cancelled:
			return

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
		if finish:
			self.finish_progress()


class TrendPlotter(ActivityPlotter):
	def __init__(self, activities:list, date_min:date, date_max:date, spec:PlotSpecificationObject|None=None):
		if date_max < date_min:
			raise ValueError("The trend end date must be on or after the start date.")
		self.date_min = date_min
		self.date_max = date_max
		if spec is None:
			super().__init__(activities)
		else:
			# Export-capable trends pass their graph specification through to GraphPlotter.
			super().__init__(activities, spec=spec)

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

	def _set_month_ticks(self, axes, positions:list[datetime]) -> None:
		axes.set_xticks(positions)
		axes.set_xticklabels([f"{MONTHCODES[month - 1]} {year}" for year, month in self.months], rotation=5)

class ActivityTrendPlotter(TrendPlotter, GraphPlotter):
	"""Plot monthly activity totals and trailing seven-day totals."""
	def __init__(self, activities:list, date_min:date, date_max:date):
		spec = PlotSpecificationObject(name_base="trend", outputfolder=OUTPUT_BASE, dpi=PLOT_DPI)
		super().__init__(activities, date_min, date_max, spec=spec)

	def _construct_plotname(self, so, prefix:str) -> str:
		return super()._construct_plotname(so, prefix or "activity")

	def construct_plot(self,
			axes,
			key_y:AS.AxisSpecs=AS.AXIS_LENGTH_ACTIVITY,
			plot_monthly:bool=True,
			plot_trailing:bool=True,
			plot_scatter:bool=True,
			finish:bool=True) -> None:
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
			if self.cancelled:
				return
			day = activity.activity_dto.datetime.date()
			value = getattr(activity.activity_dto, key_y.key)
			if value is None:
				continue
			xs.append(day)
			ys.append(value)
			daily[(day - self.date_min).days] += value
			monthly_totals_dict[(day.year, day.month)] += value
		# compute monthly totals:
		monthly_totals = [monthly_totals_dict.get(month, 0) for month in self.months]
		# compute trailing 7-days-total:
		trend = [daily[max(0, i - 6):i + 1].sum() for i in range(days)]
		if self.cancelled:
			return

		color = COLOR_BY_KEY[key_y.key]
		if plot_monthly:
			# plot monthly total bar plot:
			bar_color = COLOR_DISTANCE_FILL if key_y.key == AS.AXIS_LENGTH_ACTIVITY.key else color
			axes.bar(self.month_dates, monthly_totals, width=[width for width in self.month_widths], align="edge", zorder=1, color=bar_color, edgecolor=color, linewidth=0.5, label=f"Monthly total {key_y.label}")
		if plot_trailing:
			# plot 7-days trailing total:
			axes.plot([self.date_min + timedelta(days=i) for i in range(days)], trend, zorder=2, color=color, linewidth=1.6, label=f"{key_y.label} over 7 days")
		if plot_scatter:
			# plot single activities:
			axes.scatter(xs, ys, s=8, color=COLOR_COUNT, zorder=3, label="Activities")
		if self.cancelled:
			return

		# setup axes:
		axes.set_xlim(self.month_dates[0] - timedelta(days=7), self.month_dates[-1] + timedelta(days=self.month_widths[-1] + 7))
		month_centers = [month + timedelta(days=width / 2) for month, width in zip(self.month_dates, self.month_widths)]
		self._set_month_ticks(axes, month_centers)
		axes.set_ylabel(key_y.label+" ("+key_y.unit+")")
		axes.grid(axis="y", linestyle="--", alpha=0.3)

		# add legend:
		handles, labels = axes.get_legend_handles_labels()
		axes.set_title("Activity trend: "+key_y.label, loc="left", fontweight="bold", color=COLOR_INK)
		axes.legend(handles, labels, loc="upper left", fontsize=8)
		if finish:
			self.finish_progress()


class RecordTrendPlotter(TrendPlotter):
	def __init__(self, activities:list, records:list, date_min:date, date_max:date):
		self.records = records
		super().__init__(activities, date_min, date_max)
		self.monthly_times = defaultdict(dict)
		category_distances = {}
		for record in records:
			if self.cancelled:
				return
			if record.datetime is None or record.time is None or record.time <= 0:
				continue
			month = date(record.datetime.year, record.datetime.month, 1)
			category = record.rtype_name
			category_distances.setdefault(category, record.rtype_distance)
			times = self.monthly_times[category]
			times[month] = min(times.get(month, record.time), record.time)
		self.categories = sorted(category_distances, key=category_distances.__getitem__, reverse=True)

	def construct_plot(self, axes, finish:bool=True) -> None:
		"""Place category labels and monthly record plots in a two-column grid."""
		axes.set_axis_off()
		if self.cancelled or not self.categories:
			return 

		figure = axes.get_figure()
		n_types = len(self.categories)
		grid = axes.get_subplotspec().subgridspec(n_types, 2, width_ratios=(1, 8), hspace=0.02)
		cmap = LinearSegmentedColormap.from_list("record_distance", RECORD_COLOR_STOPS, N=max(2, n_types))
		colors = cmap(np.linspace(0, 1, n_types))[::-1]
		time_steps = ((30, 10), (60, 15), (120, 30), (300, 60), (600, 120), (900, 180), (1800, 300), (2700, 600), (3600, 1200))
		for row, (category, color) in enumerate(zip(self.categories, colors)):
			if self.cancelled:
				return
			label = figure.add_subplot(grid[row, 0])
			label.set_axis_off()
			if row == 0:
				label.set_title("Monthly record evolution", loc="left", fontweight="bold", color=COLOR_INK)
			label.text(0, 0.5, fill(category, width=24), transform=label.transAxes, va="center", fontsize=10, fontweight="bold", color=COLOR_INK)

			plot = figure.add_subplot(grid[row, 1])
			plot.patch.set_alpha(0)
			months, times = zip(*sorted(self.monthly_times[category].items()))
			plot.plot(months, times, linewidth=1, color=color, alpha=0.3)
			plot.scatter(months, times, color=color)
			self._set_month_ticks(plot, self.month_dates)
			plot.set_xlim(self.month_dates[0] - timedelta(days=7), self.month_dates[-1] + timedelta(days=7))
			plot.tick_params(axis="x", bottom=row == n_types - 1, labelbottom=row == n_types - 1)

			y_min, y_max = 0.9 * min(times), 1.1 * max(times)
			step = next((step for limit, step in time_steps if y_max - y_min < limit), 1800)
			ticks = [second for second in range(int(y_min), int(y_max)) if second % step == 0]
			plot.set_yticks(ticks, [format_time_hours(second, True) for second in ticks])
			plot.set_ylim(y_min, y_max)
			plot.grid(alpha=0.8, linestyle="--")
		if finish:
			self.finish_progress()


class ActivityDistributionPlotter(GraphPlotter):
	# bin size of distance-bins in km, 
	# bin size of elevation-bins in m
	bin_sizes = {
		"DISTANCE" : 5,
		"ELEVATION" : 100
	}
	plot_colors = {
		"DISTANCE" : COLOR_DISTANCE_FILL,
		"ELEVATION" : COLOR_ELEVATION_FILL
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
		super().__init__(activities, PlotSpecificationObject(name_base="distribution", outputfolder=OUTPUT_BASE, dpi=PLOT_DPI))

	def construct_plot(self, axes, finish:bool=True) -> None:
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
		axes.set_title(ActivityDistributionPlotter.plot_titles[self.type], loc="left", fontweight="bold", color=COLOR_INK)
		axes.set_xlabel(ActivityDistributionPlotter.x_labels[self.type])
		axes.set_ylabel("Activities")
		axes.grid(axis="y", linestyle="--", alpha=0.3)
		if finish:
			self.finish_progress()

	def plot_data(self, filename_prefix:str="") -> str:
		return self._export_graph(f"{filename_prefix}_{self.graph_spec.name_base}")


class ActivityTimeHeatMapPlotter(GraphPlotter):
	def __init__(self, activities):
		super().__init__(activities, PlotSpecificationObject(name_base="heatmap", outputfolder=OUTPUT_BASE, dpi=PLOT_DPI))

	def construct_plot(self, axes, finish:bool=True) -> None:
		months = get_yearmonth_tuple_list(self.activities)

		by_month_hour = defaultdict(int)
		for activity in self.activities:
			if self.cancelled:
				return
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
		axes.imshow(heat, aspect="auto", interpolation="nearest", cmap=HEATMAP_COLORS)
		month_labels = [datetime(year, month, 1).strftime("%b %y") for year, month in months]
		axes.set_yticks(np.arange(len(months))); axes.set_yticklabels(month_labels)
		axes.set_xticks(np.arange(24)); axes.set_xticklabels([f"{hour:02d}:00" for hour in range(24)])
		if finish:
			self.finish_progress()

	def plot(self, filename_prefix:str="") -> str:
		return self._export_graph(f"{filename_prefix}_{self.graph_spec.name_base}")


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
		if len(get_yearmonth_tuple_list(activities)) < 2:
			raise ValueError("A data portrait requires activities in at least two calendar months.")

		self.activities_reference = activities_reference
		self.records = records
		self.records_reference = records_reference
		self.athlete_name = athlete_name or "Athlete"
		self.activity_type_name = activity_type_name or "Activity"
		self.date_min = date_min
		self.date_max = date_max
		super().__init__(activities)
		self.weight = 3

	def construct_header(self, axes, total_distance:float) -> None:
		"""Draw the review title and totals above the portrait charts."""
		start, end = self.date_min, self.date_max
		if start.year != end.year:
			period = f"{start:%b %Y} – {end:%b %Y}"
		elif start == date(start.year, 1, 1) and end == date(end.year, 12, 31):
			period = str(start.year)
		elif start.month == end.month:
			period = f"{start:%b %Y}"
		else:
			period = f"{start:%b}–{end:%b %Y}"

		activity_type = self.activity_type_name.strip() or "Activity"
		activity_type = activity_type[0].upper() + activity_type[1:]
		title = f"{self.athlete_name}s {activity_type} Review of {period}"
		totals = f"{len(self.activities):,} activities  •  {total_distance:.1f} km total distance"

		axes.set_axis_off()
		axes.text(0, 0.72, title, transform=axes.transAxes, va="center",
			fontsize=27, fontweight="bold", color=COLOR_INK)
		axes.text(0, 0.28, totals, transform=axes.transAxes, va="center",
			fontsize=14, fontweight="semibold", color=COLOR_INK)

	def plot_data(self, filename_prefix:str="") -> str:
		if not self.activities:
			raise ValueError("No activities found for the selected filters and date range.")

		months = get_yearmonth_tuple_list(self.activities)
		heatmap_height = max(6.0, len(months) * 0.28)
		header_height = 1.1
		page_margin = 0.2
		content_width = 15
		content_height = 15 + heatmap_height + header_height
		page_width = content_width + 2 * page_margin
		page_height = content_height + 2 * page_margin

		fig = plt.figure(figsize=(page_width, page_height), constrained_layout=True, facecolor=COLOR_PAPER_BRIGHT)
		fig.get_layout_engine().set(rect=(page_margin / page_width, page_margin / page_height, content_width / page_width, content_height / page_height, ))
		grid = fig.add_gridspec(7, 2, height_ratios=[header_height, 3, 2, 2, 3, 4, heatmap_height])
		total_distance = sum(a.activity_dto.distance_km or 0 for a in self.activities)
		ax_header = fig.add_subplot(grid[0, :])
		add_header_sweep(ax_header)
		self.construct_header(ax_header, total_distance)

		vertical_index = 1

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

		reference_activities = self.activities_reference or None

		# cumulative distances during the year:
		ax_aggregated_distance = fig.add_subplot(grid[vertical_index,0])
		apso = AggregatedPlotSpecificationObject(AS.AXIS_DATE, AS.AXIS_LENGTH_ACTIVITY, AS.AXIS_NOAXIS, color=COLOR_DISTANCE)
		aap = AggregatedActivityPlotter(self.activities, apso, reference_activities)
		self.add_task_child(aap)
		aap.construct_plot(ax_aggregated_distance, True, self.date_min, self.date_max)
		ax_aggregated_distance.set_title("Cumulative Distance", loc="left", fontweight="bold", color=COLOR_INK)

		# cumulative distances during the year:
		ax_aggregated_elevation = fig.add_subplot(grid[vertical_index,1])
		apso = AggregatedPlotSpecificationObject(AS.AXIS_DATE, AS.AXIS_ELEVATIONGAIN_ACTIVITY, AS.AXIS_NOAXIS, color=COLOR_ELEVATION)
		aap = AggregatedActivityPlotter(self.activities, apso, reference_activities)
		self.add_task_child(aap)
		aap.construct_plot(ax_aggregated_elevation, True, self.date_min, self.date_max)
		ax_aggregated_elevation.set_title("Cumulative Elevation", loc="left", fontweight="bold", color=COLOR_INK)
		vertical_index += 1

		# plot activity distribution by distance:
		ax_distribution_distance = fig.add_subplot(grid[vertical_index, 0])
		adp_distance = ActivityDistributionPlotter(self.activities, "DISTANCE")
		self.add_task_child(adp_distance)
		adp_distance.construct_plot(ax_distribution_distance)

		# plot activity distribution by elevation:
		ax_distribution_elevation = fig.add_subplot(grid[vertical_index, 1])
		adp_elevation = ActivityDistributionPlotter(self.activities, "ELEVATION")
		self.add_task_child(adp_elevation)
		adp_elevation.construct_plot(ax_distribution_elevation)
		vertical_index += 1

		# summary table:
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
		ax_summary.set_title("Statistics (compared with last year)", loc="left", fontweight="bold", color=COLOR_INK)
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
		self.progress += 1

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
		ax_records.set_title("Record times (compared with last year)", loc="left", fontweight="bold", color=COLOR_INK)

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
		self.progress += 1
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
		self.add_task_child(athmp)
		athmp.construct_plot(ax_heat)
		if self.cancelled:
			plt.close(fig)
			return ""
		ax_heat.set_title("Active Hours", loc="left", fontweight="bold", color=COLOR_INK)
		colorbar_axis = fig.add_subplot(heat_layout[0, 1])
		fig.colorbar(ax_heat.get_images()[0], cax=colorbar_axis, label="Activities during the hour")

		for axes in fig.get_axes():
			style_portrait_axes(axes)
		add_record_hills(ax_record_trend)

		# create output file:
		if self.cancelled:
			plt.close(fig)
			return ""
		outputfolder = os.path.join(OUTPUT_BASE, SUBFOLDER_PORTRAIT)
		ensure_dir_exists(outputfolder)
		base = filename_prefix.strip() or "data_portrait"
		base = "".join(c if c.isalnum() or c in "-_" else "_" for c in base)
		result_filename = ensure_unique_filename(outputfolder, base) + ".png"
		outputpath = os.path.join(outputfolder, result_filename)
		fig.savefig(outputpath, bbox_inches=fig.bbox_inches, dpi=PLOT_DPI, facecolor=COLOR_PAPER_BRIGHT)
		plt.close(fig)
		self.finish_progress()
		return outputpath

	def build_small_portrait(self, filename_prefix:str="") -> str:
		if not self.activities:
			raise ValueError("No activities found for the selected filters and date range.")

		header_height = 1.1
		page_margin = 0.2
		content_width = 10
		content_height = 11 + header_height
		page_width = content_width + 2 * page_margin
		page_height = content_height + 2 * page_margin

		fig = plt.figure(figsize=(page_width, page_height), constrained_layout=True, facecolor=COLOR_PAPER_BRIGHT)
		fig.get_layout_engine().set(rect=(page_margin / page_width, page_margin / page_height, content_width / page_width, content_height / page_height, ))
		grid = fig.add_gridspec(5, 2, height_ratios=[header_height, 3, 2.5, 2.5, 2])
		total_distance = sum(a.activity_dto.distance_km or 0 for a in self.activities)
		ax_header = fig.add_subplot(grid[0, :])
		add_header_sweep(ax_header)
		self.construct_header(ax_header, total_distance)

		vertical_index = 1

		# overview of monthly activities, distances, and elevation gain: 
		#ax_overview = fig.add_subplot(grid[vertical_index, :])
		#aap = ActivityBarPlotter(self.activities, BarplotSpecificationObject(None, None, None))
		#aap.construct_plot(ax_overview)
				
		# monthly and trailing 7-day-total activity stats:
		ax_trend_dist = fig.add_subplot(grid[vertical_index, :])
		adtp = ActivityTrendPlotter(self.activities, self.date_min, self.date_max)
		adtp.construct_plot(ax_trend_dist, AS.AXIS_LENGTH_ACTIVITY)
		ax_trend_dist.set_title("")
		#ax_trend_elev = fig.add_subplot(grid[vertical_index, 1])
		#adtp = ActivityTrendPlotter(self.activities, self.date_min, self.date_max)
		#adtp.construct_plot(ax_trend_elev, AS.AXIS_ELEVATIONGAIN_ACTIVITY)
		vertical_index += 1

		# summary table:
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

		ax_summary = fig.add_subplot(grid[vertical_index, :]); ax_summary.axis("off")
		ax_summary.set_title("Statistics (compared with last year)", loc="left", fontweight="bold", color=COLOR_INK)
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
		vertical_index += 1
		self.progress += 1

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

		ax_records = fig.add_subplot(grid[vertical_index, :]); ax_records.axis("off")
		ax_records.set_title("Record times (compared with last year)", loc="left", fontweight="bold", color=COLOR_INK)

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
		self.progress += 1
		vertical_index += 1

		# plot activity distribution by distance:
		ax_distribution_distance = fig.add_subplot(grid[vertical_index, 0])
		adp_distance = ActivityDistributionPlotter(self.activities, "DISTANCE")
		self.add_task_child(adp_distance)
		adp_distance.construct_plot(ax_distribution_distance)

		# plot activity distribution by elevation:
		ax_distribution_elevation = fig.add_subplot(grid[vertical_index, 1])
		adp_elevation = ActivityDistributionPlotter(self.activities, "ELEVATION")
		self.add_task_child(adp_elevation)
		adp_elevation.construct_plot(ax_distribution_elevation)

		# Draw one continuous landscape behind both distributions.
		ax_hills = fig.add_subplot(grid[vertical_index, :], zorder=-1)
		ax_hills.set_axis_off()
		add_record_hills(ax_hills)
		
		ax_distribution_distance.set_facecolor("none")
		ax_distribution_elevation.set_facecolor("none")

		vertical_index += 1

		for axes in fig.get_axes():
			style_portrait_axes(axes)
		#add_record_hills(ax_records)

		# create output file:
		if self.cancelled:
			plt.close(fig)
			return ""
		outputfolder = os.path.join(OUTPUT_BASE, SUBFOLDER_PORTRAIT)
		ensure_dir_exists(outputfolder)
		base = filename_prefix.strip() or "data_portrait"
		base = "".join(c if c.isalnum() or c in "-_" else "_" for c in base)
		result_filename = ensure_unique_filename(outputfolder, base) + ".png"
		outputpath = os.path.join(outputfolder, result_filename)
		fig.savefig(outputpath, bbox_inches=fig.bbox_inches, dpi=PLOT_DPI, facecolor=COLOR_PAPER_BRIGHT)
		plt.close(fig)
		self.finish_progress()
		return outputpath
