# Confirmed Equipment Losses – Ukraine vs Russia

An interactive data visualization dashboard built using Python, Plotly and Dash to explore visually confirmed military equipment losses during the Russia–Ukraine war. The project analyzes equipment loss data from both countries to identify temporal trends, compare equipment categories, and explore the composition of reported losses through interactive visualizations.

## Features

- Interactive dashboard comparing visually confirmed equipment losses between Ukraine and Russia
- Mirrored stacked area chart to explore equipment losses over time
- Daily, weekly and monthly temporal aggregation
- Interactive event annotations highlighting major military operations and offensives
- KPI cards displaying key equipment loss statistics
- Top 5 equipment category comparisons
- Country-wise equipment loss distribution
- Hierarchical icicle visualization exploring equipment by country, manufacturer, category and model
- Interactive filtering, zooming, hovering and time-range navigation

## Tech Stack

- Python
- Plotly Dash
- Plotly (Graph Objects and Express)
- Pandas
- NumPy
- HTML / CSS

## Data Source

- **Source:** Oryx – visually confirmed equipment losses
- **Dataset:** Ukraine and Russia military equipment loss records

The dataset is based on visually documented evidence and is not a complete record of all actual equipment losses.

## Demo

🎥 **Project Demo:** Add demo link

## Screenshots

### Stacked Mirror Chart

![Stacked Mirror Chart](screenshots/Mirror_Stacked.jpg)

### Bar Chart

![Bar Chart](screenshots/Icicle_chart.jpg)

### Icicle Chart

![Icicle Chart](screenshots/Bar_Chart.jpg)

## Setup

### 1. Clone the repository

```bash
git clone <your-repository-url>
cd <your-project-folder>
```

### 2. Create a virtual environment

```bash
python3 -m venv venv
```

Activate the environment:

**macOS / Linux**

```bash
source venv/bin/activate
```

**Windows**

```bash
venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install dash pandas numpy plotly
```

### 4. Launch the Dash application

Run the main application:

```bash
python "prototype dash.py"
```

> **Note:** Ensure the required dataset files are placed in the appropriate project directory before launching the application.
