# 5. Validation and Robustness

## 5.1 Sensitivity Analysis Architecture

To ensure scientific rigor, Tethys includes a dedicated **Validation Layer** (`tethys_system.analysis`) that systematically tests result stability against parameter perturbations. This architecture prevents "p-hacking" by forcing parameter choices to be robust across a grid of reasonable values.

### 5.1.1 Validation Logic

The `SensitivityRunner` executes the following workflow:

1.  **Subset Selection**: A randomly seeded subset of files (default N=200) is isolated to prevent overfitting to the entire dataset.
2.  **Variant Generation**:
    - **Grid Search**: Cartesian product of parameter ranges (e.g., `n_fft` $\in \{2048, 4096\}$, `window` $\in \{hann, hamming\}$).
    - **Bayesian Optimization**: Uses Gaussian Processes to intelligently sample the parameter space, minimizing an objective function (typically `stability` or `orthogonality`).
3.  **Parallel Execution**: Exploits `joblib` to distribute variants across CPU cores.
4.  **Stability Rating**: Results are compared to a **BASELINE** configuration. Robustness is quantified via:
    - **Pearson Correlation**: Linearity between variant and baseline.
    - **MAD (Median Absolute Deviation)**: Magnitude of shift.

## 5.2 Optimization Loop (Bayesian)

Implemented in `bayesian_sensitivity.py`, utilizing `scikit-optimize`.

```mermaid
graph LR
    Start([Start]) --> Init[Initial Points N=10]
    Init --> Fit[Fit Gaussian Process]
    Fit --> Acq[Optimize Acquisition Func]
    Acq --> Suggest[Suggest New Params]
    Suggest --> Compute[UnifiedMetricsComputer]
    Compute --> Obj[Calc Objective: Stability]
    Obj --> Update[Update GP Model]
    Update --> Check{Max Iter?}
    Check -- No --> Fit
    Check -- Yes --> Final[Return Optimal Config]
```

## 5.3 Collinearity Audit

The `collinearity_audit.py` module enforces the "Orthogonal Feature Mining" philosophy.

- **Purpose**: To verify that H-Metrics (Harmonic) and T-Metrics (Temporal) measure distinct acoustic properties.
- **Method**: Calculates the Variance Inflation Factor (VIF) and Pairwise Correlations between feature groups.
- **Thresholds**:
  - **Green**: Correlation < 0.3 (Strong Orthogonality)
  - **Yellow**: Correlation 0.3 - 0.7 (Partial Overlap)
  - **Red**: Correlation > 0.7 (Redundant information - suggests index removal).

## 5.4 Global Sensitivity Analysis (GSA)

Implemented in `global_sensitivity.py` using `SALib`.

- **Methods**: Sobol Indices (Variance-based) and Morris Method (Screening).
- **Goal**: To attribute output variance to specific input parameters (e.g., "70% of variation in H_F5 comes from `n_fft` choice"). This identifies which parameters require strict standardization vs. which can be flexible.
