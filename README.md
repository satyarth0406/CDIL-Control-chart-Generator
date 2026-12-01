# CDIL-Control-chart-Generator
Generates control chart based on input data.


 **Main features**
- Accepts subgroup data from:
  - Built-in sample data
  - CSV or Excel uploads
  - A directly editable/pasteable table
- Supports 2–10 numeric measurements per subgroup.
- Calculates subgroup means and ranges.
- Provides three limit modes:
  - Manual/custom limits
  - SPC constants for auto-calculated limits
  - Different modes for the X-bar and R charts

**SPC calculations**
- Uses standard constants (`A2`, `D3`, and `D4`) for subgroup sizes 2–10.
- Calculates X-bar and R-chart center lines and control limits.
- Estimates process sigma for one-sigma and two-sigma rule checks.

**Rule detection**
It detects configurable versions of Western Electric SPC rules:
1. Point beyond the control limits
2. Consecutive points on one side of the center line
3. Six consecutive increasing or decreasing points
4. Two of three points beyond two sigma
5. Four of five points beyond one sigma
6. Alternating points
7. Consecutive points within one sigma of the center line

 **Output**
- Displays interactive Plotly X-bar and R charts.
- Highlights violating points in red.
- Shows limit and center-line values.
- Summarizes violations in separate tables for X-bar and R-bar charts.
- Handles invalid or insufficient data with warnings and errors.
