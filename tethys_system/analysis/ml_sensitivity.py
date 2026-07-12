# tethys_system/analysis/ml_sensitivity.py
"""
ML-based Analyzer Sensitivity Metrics

Provides specialized sensitivity metrics for machine learning classifiers
(BirdNET, YAMNet) that go beyond simple statistics.

References:
    - Kahl, S. et al. (2021). BirdNET: A deep learning solution for avian
      diversity monitoring.
    - Gemmeke, J. et al. (2017). AudioSet: An ontology and human-labeled 
      dataset for audio events.

Core Problem:
    When parameters (e.g., min_confidence) change, are detection results stable?
    - Do the same species get identified?
    - What's the overlap between species lists?
    - Which species are newly detected / lost?
"""
from __future__ import annotations

from typing import Any, Dict, List, Set

import numpy as np


def compute_birdnet_sensitivity_metrics(
    baseline_result: Dict[str, Any],
    variant_result: Dict[str, Any],
    max_detections: int = 5
) -> Dict[str, float]:
    """
    Compute BirdNET-specific sensitivity metrics.
    
    Metrics:
        species_jaccard: Jaccard similarity (intersection/union)
            - Measures species overlap between two detection results
            - Formula: |A intersection B| / |A union B|
            - Range: [0, 1], 1=identical, 0=no overlap
        
        species_count_delta: Change in species count
            - variant_count - baseline_count
            - Positive=more species detected, negative=fewer
        
        top_species_match: Whether top species is consistent
            - 1=match, 0=mismatch
        
        confidence_mean_delta: Change in mean confidence
            - Measures overall confidence shift
        
        n_new_species: Count of newly detected species
        n_lost_species: Count of species no longer detected
    
    Args:
        baseline_result: Baseline detection results dict
        variant_result: Variant detection results dict
        max_detections: Maximum number of detections to consider
    
    Returns:
        Dictionary of sensitivity metrics
    """
    metrics = {}
    
    # Extract detected species sets
    baseline_species: Set[str] = set()
    variant_species: Set[str] = set()
    
    for i in range(1, max_detections + 1):
        b_bird = baseline_result.get(f"bird_{i}")
        v_bird = variant_result.get(f"bird_{i}")
        
        if b_bird and b_bird not in ("None", "nan", None):
            baseline_species.add(str(b_bird))
        if v_bird and v_bird not in ("None", "nan", None):
            variant_species.add(str(v_bird))
    
    # 1. Jaccard similarity
    intersection = baseline_species & variant_species
    union = baseline_species | variant_species
    jaccard = len(intersection) / len(union) if len(union) > 0 else 1.0
    metrics["species_jaccard"] = float(jaccard)
    
    # 2. Species count delta
    metrics["species_count_delta"] = len(variant_species) - len(baseline_species)
    
    # 3. Top species match
    baseline_top = baseline_result.get("bird_1")
    variant_top = variant_result.get("bird_1")
    if baseline_top and variant_top:
        metrics["top_species_match"] = 1.0 if str(baseline_top) == str(variant_top) else 0.0
    else:
        metrics["top_species_match"] = float("nan")
    
    # 4. Confidence delta
    baseline_conf = []
    variant_conf = []
    for i in range(1, max_detections + 1):
        b_conf = baseline_result.get(f"confidence_{i}")
        v_conf = variant_result.get(f"confidence_{i}")
        
        if b_conf is not None and not np.isnan(float(b_conf)):
            baseline_conf.append(float(b_conf))
        if v_conf is not None and not np.isnan(float(v_conf)):
            variant_conf.append(float(v_conf))
    
    if baseline_conf and variant_conf:
        metrics["confidence_mean_delta"] = np.mean(variant_conf) - np.mean(baseline_conf)
        
        # Confidence correlation (if same length)
        min_len = min(len(baseline_conf), len(variant_conf))
        if min_len >= 2:
            corr = np.corrcoef(baseline_conf[:min_len], variant_conf[:min_len])[0, 1]
            metrics["confidence_corr"] = float(corr) if not np.isnan(corr) else 0.0
    else:
        metrics["confidence_mean_delta"] = float("nan")
    
    # 5. New / lost species
    new_species = variant_species - baseline_species
    lost_species = baseline_species - variant_species
    metrics["n_new_species"] = len(new_species)
    metrics["n_lost_species"] = len(lost_species)
    
    return metrics


def compute_yamnet_sensitivity_metrics(
    baseline_result: Dict[str, Any],
    variant_result: Dict[str, Any],
    top_k: int = 5
) -> Dict[str, float]:
    """
    Compute YAMNet-specific sensitivity metrics.
    
    Similar to BirdNET but for general audio classification.
    
    Metrics:
        class_jaccard: Jaccard similarity of top-k classes
        top_class_match: Whether top class is consistent
        score_mean_delta: Change in mean score
        n_new_classes: Count of newly detected classes
        n_lost_classes: Count of classes no longer detected
    
    Args:
        baseline_result: Baseline classification results
        variant_result: Variant classification results
        top_k: Number of top classes to consider
    
    Returns:
        Dictionary of sensitivity metrics
    """
    metrics = {}
    
    # Extract class sets
    baseline_classes: Set[str] = set()
    variant_classes: Set[str] = set()
    
    for i in range(1, top_k + 1):
        b_class = baseline_result.get(f"yamnet_class_{i}")
        v_class = variant_result.get(f"yamnet_class_{i}")
        
        if b_class and b_class not in ("None", "nan", None):
            baseline_classes.add(str(b_class))
        if v_class and v_class not in ("None", "nan", None):
            variant_classes.add(str(v_class))
    
    # Also check top_class
    b_top = baseline_result.get("yamnet_top_class")
    v_top = variant_result.get("yamnet_top_class")
    if b_top and b_top not in ("None", "nan", None):
        baseline_classes.add(str(b_top))
    if v_top and v_top not in ("None", "nan", None):
        variant_classes.add(str(v_top))
    
    # 1. Jaccard similarity
    intersection = baseline_classes & variant_classes
    union = baseline_classes | variant_classes
    jaccard = len(intersection) / len(union) if len(union) > 0 else 1.0
    metrics["class_jaccard"] = float(jaccard)
    
    # 2. Top class match
    if b_top and v_top:
        metrics["top_class_match"] = 1.0 if str(b_top) == str(v_top) else 0.0
    else:
        metrics["top_class_match"] = float("nan")
    
    # 3. Score delta
    baseline_scores = []
    variant_scores = []
    
    # Top score
    b_score = baseline_result.get("yamnet_top_score")
    v_score = variant_result.get("yamnet_top_score")
    if b_score is not None:
        baseline_scores.append(float(b_score))
    if v_score is not None:
        variant_scores.append(float(v_score))
    
    for i in range(1, top_k + 1):
        b_s = baseline_result.get(f"yamnet_score_{i}")
        v_s = variant_result.get(f"yamnet_score_{i}")
        if b_s is not None:
            baseline_scores.append(float(b_s))
        if v_s is not None:
            variant_scores.append(float(v_s))
    
    if baseline_scores and variant_scores:
        metrics["score_mean_delta"] = np.mean(variant_scores) - np.mean(baseline_scores)
    else:
        metrics["score_mean_delta"] = float("nan")
    
    # 4. New / lost classes
    new_classes = variant_classes - baseline_classes
    lost_classes = baseline_classes - variant_classes
    metrics["n_new_classes"] = len(new_classes)
    metrics["n_lost_classes"] = len(lost_classes)
    
    return metrics


def compute_ml_sensitivity_summary(
    baseline_results: List[Dict[str, Any]],
    variant_results: List[Dict[str, Any]],
    analyzer_type: str = "birdnet"
) -> Dict[str, float]:
    """
    Compute aggregate ML sensitivity metrics across multiple files.
    
    Args:
        baseline_results: List of baseline results per file
        variant_results: List of variant results per file
        analyzer_type: "birdnet" or "yamnet"
    
    Returns:
        Aggregated sensitivity metrics
    """
    if len(baseline_results) != len(variant_results):
        raise ValueError("Baseline and variant result lists must have same length")
    
    all_metrics = []
    
    for b_result, v_result in zip(baseline_results, variant_results):
        if analyzer_type == "birdnet":
            metrics = compute_birdnet_sensitivity_metrics(b_result, v_result)
        elif analyzer_type == "yamnet":
            metrics = compute_yamnet_sensitivity_metrics(b_result, v_result)
        else:
            raise ValueError(f"Unknown analyzer type: {analyzer_type}")
        
        all_metrics.append(metrics)
    
    # Aggregate
    aggregated = {}
    if not all_metrics:
        return aggregated
    
    keys = all_metrics[0].keys()
    for key in keys:
        values = [m[key] for m in all_metrics if not np.isnan(m.get(key, float("nan")))]
        if values:
            aggregated[f"{key}_mean"] = float(np.mean(values))
            aggregated[f"{key}_std"] = float(np.std(values))
    
    return aggregated
