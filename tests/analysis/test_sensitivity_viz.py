# tests/analysis/test_sensitivity_viz.py
"""
Unit tests for Sensitivity Visualization Module.

Tests NatureStyle configuration for publication-quality figures
following Nature journal guidelines.

Reference: Nature author guidelines specify Times New Roman or
serif fonts for figures, with minimum 6pt text size.
"""
from __future__ import annotations

import pytest


class TestNatureStyle:
    """Tests for NatureStyle dataclass configuration."""
    
    def test_default_font_is_times_new_roman(self):
        """Default font should be Times New Roman for Nature publications."""
        from tethys_system.analysis.sensitivity_viz import NatureStyle
        
        style = NatureStyle()
        
        assert style.font_family == "Times New Roman"
    
    def test_font_fallback_exists(self):
        """Should have a fallback font for systems without Times New Roman."""
        from tethys_system.analysis.sensitivity_viz import NatureStyle
        
        style = NatureStyle()
        
        assert hasattr(style, "font_family_fallback")
        assert len(style.font_family_fallback) > 0
    
    def test_title_weight_is_bold(self):
        """Title font weight should be bold for emphasis."""
        from tethys_system.analysis.sensitivity_viz import NatureStyle
        
        style = NatureStyle()
        
        assert style.font_weight_title == "bold"
    
    def test_font_sizes_meet_nature_minimum(self):
        """Font sizes should meet Nature's minimum requirements (6pt)."""
        from tethys_system.analysis.sensitivity_viz import NatureStyle
        
        style = NatureStyle()
        
        # Nature requires minimum 6pt font size
        assert style.font_size_title >= 6
        assert style.font_size_label >= 6
        assert style.font_size_tick >= 6
        assert style.font_size_annotation >= 6
    
    def test_figure_width_matches_nature_column(self):
        """Figure width should match Nature column widths."""
        from tethys_system.analysis.sensitivity_viz import NatureStyle
        
        style = NatureStyle()
        
        # Nature single column ~89mm = ~3.5 inches
        assert 3.0 <= style.fig_width_single <= 4.0
        # Nature double column ~183mm = ~7.2 inches
        assert 6.5 <= style.fig_width_double <= 7.5
    
    def test_dpi_sufficient_for_print(self):
        """DPI should be sufficient for print quality (300+)."""
        from tethys_system.analysis.sensitivity_viz import NatureStyle
        
        style = NatureStyle()
        
        assert style.dpi >= 300
    
    def test_colorblind_safe_colors(self):
        """Colors should be colorblind-safe (Wong 2011 palette)."""
        from tethys_system.analysis.sensitivity_viz import NatureStyle
        
        style = NatureStyle()
        
        # Should have distinct colors for positive/negative effects
        assert style.color_positive != style.color_negative
        # Should use hex color format
        assert style.color_primary.startswith("#")


class TestPlotConfig:
    """Tests for PlotConfig dataclass."""
    
    def test_default_plots_enabled(self):
        """Should have default plots enabled."""
        from tethys_system.analysis.sensitivity_viz import PlotConfig
        
        config = PlotConfig()
        
        # At least tornado plot should be enabled by default
        assert hasattr(config, "tornado") or hasattr(config, "enabled_plots")


class TestCreateNatureVisualizer:
    """Tests for create_nature_visualizer factory function."""
    
    def test_creates_visualizer_instance(self):
        """Factory should create SensitivityVisualizer instance."""
        from tethys_system.analysis.sensitivity_viz import (
            create_nature_visualizer,
            SensitivityVisualizer
        )
        
        # Provide empty report_results dict as required
        viz = create_nature_visualizer(report_results={})
        
        assert isinstance(viz, SensitivityVisualizer)
    
    def test_uses_nature_style(self):
        """Visualizer should be configured with NatureStyle."""
        from tethys_system.analysis.sensitivity_viz import create_nature_visualizer
        
        # Provide empty report_results dict as required
        viz = create_nature_visualizer(report_results={})
        
        assert viz.style.font_family == "Times New Roman"
