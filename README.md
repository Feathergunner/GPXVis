# GPX Visualiser

A local web app for exploring GPS activities stored in GPX files. GPX Visualiser is the successor to [Activisualizer](https://github.com/Feathergunner/Activisualizer).

## What You Can Do

- **Compare routes on maps:** display multiple activities together and color them by athlete or another set.
- **Explore activity data:** build configurable plots for distance, elevation, elevation gain, slope, time, speed, and pace. Time-based metrics are available when GPX files include timestamps.
- **Replay activities:** create animations from GPS-tracked routes.

## Examples

### Animate an Activity

![Animated GPS activity](examples_and_screenshots/example_animation.gif "Activity animation")

### Compare Multiple Activities

Routes from two athletes are shown in red and blue.

![Map comparing activities](examples_and_screenshots/example_map.png "Multiple activity map")

### Plot Activity Data

Choose the attributes for the x- and y-axes to explore profiles, elevation gain, pace, and more.

| Elevation profile | Elevation gain over time | Pace by distance |
| --- | --- | --- |
| ![Elevation by distance](examples_and_screenshots/example_1_distance_elevation.png "Elevation profile") | ![Elevation gain over time](examples_and_screenshots/example_2_time_elevationgain.png "Elevation gain") | ![Pace by distance](examples_and_screenshots/example_3_distance_pace.png "Pace plot") |

## Using the Web Interface

The app runs in a local browser, with a Python Flask server handling the backend. Add GPX files from the **Upload** tab, then browse the imported entries in **Database**.

![Upload GPX files](examples_and_screenshots/screenshot_upload.png "Upload tab")

![Browse the activity database](examples_and_screenshots/screenshot_database.png "Database tab")

To create a plot, choose a subset of activities by athlete, activity type (such as running, hiking, or cycling), and date range. You can also limit the geographic area to keep a map focused; leave it unrestricted to include routes from anywhere.

![Select activities and map options](examples_and_screenshots/screenshot_maps.png "Map options")

## Getting Started

1. Start the local server:

   ```bash
   python App.py
   ```

2. Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser.
3. Upload GPX files from the web interface.
4. Select activities and create plots or animations.

## Requirements

- Python 3.10 or later
- Python packages: Flask, Flask-SQLAlchemy, SQLAlchemy, gpxpy, Matplotlib, NumPy, and Pillow (`PIL`)
- `ffmpeg` for generating animations

The app also uses Python standard-library modules including `shutil`, `subprocess`, and `threading`.

## Known Bugs

- [ ] Record parsing is not always correct.
- [ ] Plot colorbars are not always correct.
- [ ] The progress bar is not meaningful with the newer `ActivityPlotter` class.

## Future Features / ToDos
### UI & Plots:
- [ ] Improve maps:
  - [ ] Make map margin (around plotted route) equal in all directions.
  - [ ] Labels for maps.
- [ ] Improve plots:
  - [ ] Improve design:
    - [ ] meaningful ticks (e.g. 0, 10, 20 instead of -2, 8.7, 17.2,...).
    - [ ] meaningful titles based on plot type and axes
  - [ ] Support aggregate multiple activities (e.g. monthly, yearly).
  - [x] Support more attributes (e.g. aggregated data).
  - [x] Lineplot/barplot/scatterplot depending on data.
  - [x] Meaningful colors.
- [ ] Generate distribution plots (e.g. barplot of activity-lengths quantities in 5km-bins)
- [ ] Generate sharepic-style reviews of activities.
- [ ] Progress bar for uploading activities.
- [ ] Improve Activity Page:
  - [ ] Preview image of activity on map (Generate preview image during GPX-file upload).
  - [ ] Directly plot tour animation from activity view.
  - [ ] Link from other pages to activity view wherever activities are listed.
- [ ] Track personal records on activities:
  - [ ] Display segments on maps.
  - [x] Improve record list: restrict displayed records, enable sorting.
  - [x] Plot record graphs.
- [x] Overview Page for Activities
- [x] Labels for animations.
- [x] More options for creating animations (multiple activities at once, zoomed-in map).
- [x] Improved progress bar (some processes need to provide more informations and stats).

### Code & Functionalities:  
- [ ] Improve and unify datastructures:
  - [x] Unify plotting functionalities in a single class.
  - [ ] Improve database integration and database code structure.
- [ ] Track personal records on activities:
  - [x] On generic distances (e.g. 5km, 20km, 21.1km, 42.2km).
  - [ ] On custom segments (create segments from gpx-files).
  - [ ] Records w.r.t. elevation gain (e.g. fastest time for 100m of elevation, independent of distance)
  - [ ] Records considering the full activity: longest distance, most elevation gain, longest duration
  - [ ] Parse activities for records during upload to database.
- [ ] Build a package with a straightforward-to-use installer.
- [ ] Support for more gpx-annotations (heartrate, cadence).
- [x] Database version tracking, to allow future database extensions.
- [x] QOL features: default parameters.
