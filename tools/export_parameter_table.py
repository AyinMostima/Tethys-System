#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Export Parameter Table for Publication

This script extracts all configurable parameters from Tethys configuration
and generates a publication-ready parameter table (LaTeX, Markdown, or CSV).

Usage:
    python tools/export_parameter_table.py --config configs/repro_config.json --format latex
    python tools/export_parameter_table.py --config examples/config.json --format markdown
"""
import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Any

# Parameter metadata: description, unit, reference
PARAMETER_METADATA = {
    # Global parameters
    "global.seed": ("Random seed for reproducibility", "-", "Best practice"),
    "global.device": ("Computation device", "-", "PyTorch"),
    "global.batch_size": ("Files per batch for processing", "-", "Implementation"),
    
    # Acoustic analyzer
    "analyzer.acoustic.gain": ("Microphone gain", "dB", "Calibration"),
    "analyzer.acoustic.vadc": ("ADC voltage reference", "V", "Hardware spec"),
    "analyzer.acoustic.sensitivity": ("Microphone sensitivity", "dBV/Pa", "Datasheet"),
    
    # Chord/Chroma analyzer
    "analyzer.chord.tuning.reference_frequency": ("A4 reference frequency", "Hz", "ISO 16:1975"),
    "analyzer.chord.stft.n_fft": ("STFT window size", "samples", "McFee et al. 2015"),
    "analyzer.chord.stft.hop_length": ("STFT hop length", "samples", "McFee et al. 2015"),
    "analyzer.chord.hmm.self_transition_prob": ("HMM self-transition probability", "-", "Cho & Bello 2014"),
    "analyzer.chord.hmm.observation_temperature": ("Softmax temperature", "-", "Implementation"),
    "analyzer.chord.chroma_backend": ("Chroma computation backend", "-", "Implementation"),
    
    # Harmonic topology
    "analyzer.harmonic_topology.f_ref": ("Reference frequency for pitch", "Hz", "Quinn 2006"),
    "analyzer.harmonic_topology.qc.sparsity_threshold": ("PC sparsity threshold", "-", "Implementation"),
    
    # BirdNET
    "analyzer.birdnet.min_conf": ("Minimum confidence threshold", "-", "Kahl et al. 2021"),
    "analyzer.birdnet.sensitivity": ("Detection sensitivity", "-", "Kahl et al. 2021"),
    
    # YAMNet
    "analyzer.yamnet.min_score": ("Minimum classification score", "-", "Google AudioSet"),
    
    # Sensitivity analysis
    "sensitivity.parameters": ("Parameters to sweep", "-", "Experimental design"),
    "sensitivity.baseline_seed": ("Baseline random seed", "-", "Reproducibility"),
}


def flatten_config(config: Dict, prefix: str = "") -> Dict[str, Any]:
    """Flatten nested config dict to dot-notation keys."""
    result = {}
    for key, value in config.items():
        full_key = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            result.update(flatten_config(value, full_key))
        else:
            result[full_key] = value
    return result


def extract_parameters(config_path: Path) -> List[Dict]:
    """Extract parameters from config file with metadata."""
    with open(config_path, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    flat_config = flatten_config(config)
    
    parameters = []
    for key, value in sorted(flat_config.items()):
        # Skip non-parameter keys
        if key.startswith("input.") or key.endswith(".enabled"):
            continue
        
        # Get metadata if available
        desc, unit, ref = PARAMETER_METADATA.get(key, ("User-defined", "-", "-"))
        
        parameters.append({
            "parameter": key,
            "value": value,
            "unit": unit,
            "description": desc,
            "reference": ref,
        })
    
    return parameters


def format_latex(parameters: List[Dict]) -> str:
    """Format parameters as LaTeX table."""
    lines = [
        r"\begin{table}[htbp]",
        r"\centering",
        r"\caption{Tethys Analysis Parameters}",
        r"\label{tab:parameters}",
        r"\begin{tabular}{llccl}",
        r"\toprule",
        r"Parameter & Value & Unit & Reference \\",
        r"\midrule",
    ]
    
    for p in parameters:
        val = str(p['value'])
        if len(val) > 20:
            val = val[:17] + "..."
        param_escaped = p['parameter'].replace("_", r"\_")
        lines.append(f"{param_escaped} & {val} & {p['unit']} & {p['reference']} \\\\")
    
    lines.extend([
        r"\bottomrule",
        r"\end{tabular}",
        r"\end{table}",
    ])
    
    return "\n".join(lines)


def format_markdown(parameters: List[Dict]) -> str:
    """Format parameters as Markdown table."""
    lines = [
        "# Tethys Analysis Parameters",
        "",
        "| Parameter | Value | Unit | Description | Reference |",
        "|-----------|-------|------|-------------|-----------|",
    ]
    
    for p in parameters:
        val = str(p['value'])
        if len(val) > 30:
            val = val[:27] + "..."
        lines.append(f"| `{p['parameter']}` | {val} | {p['unit']} | {p['description']} | {p['reference']} |")
    
    return "\n".join(lines)


def format_csv(parameters: List[Dict]) -> str:
    """Format parameters as CSV."""
    lines = ["parameter,value,unit,description,reference"]
    
    for p in parameters:
        val = str(p['value']).replace(",", ";")
        desc = p['description'].replace(",", ";")
        lines.append(f"{p['parameter']},{val},{p['unit']},{desc},{p['reference']}")
    
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Export Tethys parameter table")
    parser.add_argument("--config", "-c", required=True, help="Path to config JSON file")
    parser.add_argument("--format", "-f", choices=["latex", "markdown", "csv"], 
                        default="markdown", help="Output format")
    parser.add_argument("--output", "-o", help="Output file (default: stdout)")
    
    args = parser.parse_args()
    
    config_path = Path(args.config)
    if not config_path.exists():
        print(f"Error: Config file not found: {config_path}", file=sys.stderr)
        sys.exit(1)
    
    parameters = extract_parameters(config_path)
    
    if args.format == "latex":
        output = format_latex(parameters)
    elif args.format == "markdown":
        output = format_markdown(parameters)
    else:
        output = format_csv(parameters)
    
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            f.write(output)
        print(f"Written to {args.output}")
    else:
        print(output)


if __name__ == "__main__":
    main()
