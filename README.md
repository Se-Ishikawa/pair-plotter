# Pair-Plotter

---
## Overview
In experimental and process-development workflows, engineers and researchers often need to quickly assess relationships between multiple measured parameters.  
This repository provides a lightweight, settings-driven utility for generating pair plots and correlation summaries from CSV-based measurement data.  

---
## Included files

This repository includes the following files and directories:
- `pair-plotter.py`  
  Main script for generating pair plots, correlation summaries, and individual scatter plots from CSV-based measurement data.  
  All analysis behavior is controlled via external configuration.
- `settings.csv`  
  Configuration file defining input data paths, variables to analyze, plotting options, correlation settings, and outlier handling behavior.  
  This file enables reproducible and transparent exploratory analysis without modifying the source code.
- `input data.csv`  
  Example multivariate process dataset provided for demonstration and testing purposes.  
  The dataset includes correlated variables, weakly correlated variables, time-dependent trends, and injected outliers.

Generated output files are not included in the repository by default and should be excluded via `.gitignore`.


---
## Typical use cases
- Exploratory analysis of experimental or process-development data
- Preliminary identification of influential process parameters

---
## Input data format
- Input data is provided as CSV files with a header row
- Each column represents a measured or derived variable
- Rows correspond to individual samples, runs, or time points
- Both numeric-only CSVs and mixed-content CSVs are supported  
  (non-numeric columns are automatically ignored)

Example input files are included for demonstration purposes.

---

## Output files
The tool generates the following outputs in the specified output directory:
- `pairplot.png`  
  Overview pair plot for all selected variables
- `correlation.csv`  
  Correlation matrix (Pearson correlation by default)
- `individual/` directory (optional)  
  - Individual scatter plots for each variable pair  
  - Histogram plots for each variable  

Output file generation is fully configurable via `settings.csv`.

---
## Outlier handling
Outliers can be optionally handled using a z-score–based approach:

- Outlier points can be highlighted with a distinct marker
- Outliers can be optionally excluded from correlation calculations
- Outlier behavior is controlled via configuration parameters

This design allows users to visually inspect outliers without automatically discarding data.

---
## Limitations and notes
- Correlation coefficients are provided for exploratory analysis only
- This tool does not perform causality analysis or statistical hypothesis testing
- Linear regression overlays are for visualization purposes only
- Interpretation of results should consider experimental context and domain knowledge

---
## Requirements
- numpy
- pandas
- matplotlib
