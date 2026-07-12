"""
Simplified Tonnetz Visualization Module for Tethys System

Core functions: Standard Tonnetz grid + Heatmap coloring + Trajectory plotting
"""

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon
import matplotlib.colors as mcolors
from matplotlib.patches import FancyArrowPatch
from matplotlib.patches import ConnectionPatch
from typing import List, Dict, Tuple, Optional
from pathlib import Path as PathLib

# Set scientific publication style with English fonts
plt.rcParams.update({
    'font.size': 11,
    'font.family': 'serif',
    'font.serif': ['DejaVu Serif', 'serif'],  # Remove Times New Roman to avoid Chinese character issues
    'axes.labelsize': 12,
    'axes.titlesize': 14,
    'xtick.labelsize': 10,
    'ytick.labelsize': 10,
    'legend.fontsize': 10,
    'figure.titlesize': 16,
    'figure.dpi': 150,
    'savefig.dpi': 300,
    'savefig.bbox': 'tight',
    'axes.linewidth': 1.2,
    'lines.linewidth': 1.5,
    'patch.linewidth': 1.2,
    'backend': 'Agg'
})


class SimpleTonnetzVisualizer:
    """Simplified Tonnetz visualizer focused on core functions"""
    
    def __init__(self):
        """Initialize standard Tonnetz coordinate system"""
        self._setup_standard_tonnetz()
        self._setup_colors()
        self._setup_note_names()
        
    def _setup_note_names(self):
        """Setup English note names"""
        self.note_names = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
        
    def _setup_standard_tonnetz(self):
        """Setup diamond-style Tonnetz coordinate system based on attachment layout"""
        # Create coordinates according to diamond/rhomboid lattice
        self.pc_positions = {}
        
        # Setup rhomboid grid parameters
        self.grid_rows = 7
        self.grid_cols = 7
        self.node_spacing = 1.0
        
        # Diamond lattice vectors
        self.u_vector = np.array([1.0, 0.0])  # Horizontal
        self.v_vector = np.array([0.5, np.sqrt(3)/2])  # 60-degree angle
        
        # Create pitch class mapping based on circle of fifths
        self._create_diamond_positions()
        
        # Setup major/minor regions
        self._setup_major_minor_regions()
        
    def _create_diamond_positions(self):
        """Create diamond lattice positions with proper pitch class mapping"""
        self.grid_positions = {}
        self.position_to_pc = {}
        
        # Circle of fifths ordering: F C G D A E B F# C# G# D# A#
        fifth_circle = [5, 0, 7, 2, 9, 4, 11, 6, 1, 8, 3, 10]
        
        # Create diamond lattice
        center_row, center_col = 3, 3
        
        for row in range(self.grid_rows):
            for col in range(self.grid_cols):
                # Calculate position using rhomboid coordinates
                row_offset = row - center_row
                col_offset = col - center_col
                
                # Diamond lattice position
                x = col_offset * self.u_vector[0] + row_offset * self.v_vector[0]
                y = col_offset * self.u_vector[1] + row_offset * self.v_vector[1]
                
                # Map to pitch class using circle of fifths
                pc_index = (col_offset * 7 + row_offset * 4) % 12
                pc = fifth_circle[pc_index]
                
                self.grid_positions[(row, col)] = (x, y)
                self.position_to_pc[(row, col)] = pc
                
                if pc not in self.pc_positions:
                    self.pc_positions[pc] = []
                self.pc_positions[pc].append((x, y))
                
    def _setup_major_minor_regions(self):
        """Setup colored regions for major and minor triads"""
        self.major_regions = []
        self.minor_regions = []
        
        # Define some example triad regions (triangular areas)
        # These will be drawn as colored background regions
        
        # Major triad examples (upward triangles in attachment)
        major_triangles = [
            # C major region
            [(0, 0), (1, 0), (0, 1)],
            # G major region  
            [(1, 0), (2, 0), (1, 1)],
            # F major region
            [(-1, 0), (0, 0), (-1, 1)]
        ]
        
        # Minor triad examples (downward triangles in attachment)
        minor_triangles = [
            # A minor region
            [(0, -1), (1, -1), (1, 0)],
            # E minor region
            [(1, -1), (2, -1), (2, 0)],
            # D minor region
            [(-1, -1), (0, -1), (0, 0)]
        ]
        
        # Convert to actual coordinates
        for triangle in major_triangles:
            coords = []
            for row_offset, col_offset in triangle:
                x = col_offset * self.u_vector[0] + row_offset * self.v_vector[0] 
                y = col_offset * self.u_vector[1] + row_offset * self.v_vector[1]
                coords.append((x, y))
            self.major_regions.append(coords)
            
        for triangle in minor_triangles:
            coords = []
            for row_offset, col_offset in triangle:
                x = col_offset * self.u_vector[0] + row_offset * self.v_vector[0]
                y = col_offset * self.u_vector[1] + row_offset * self.v_vector[1] 
                coords.append((x, y))
            self.minor_regions.append(coords)
    
    def _setup_colors(self):
        """Setup color scheme"""
        self.colors = {
            'background': '#FAFAFA',
            'grid_lines': '#CCCCCC',
            'text': '#2E3440',
            'trajectory': '#E74C3C',
            'trajectory_start': '#27AE60',
            'trajectory_end': '#8E44AD',
            'major_triad': '#3498DB',
            'minor_triad': '#E67E22',
            'plr_annotation': '#34495E'
        }
        
        # Heatmap color mapping
        self.heatmap_cmap = plt.cm.YlOrRd
        
    def generate_standard_lattice(self, figsize=(14, 10), show_plr_annotations=True) -> plt.Figure:
        """Generate diamond-style Tonnetz grid with optional PLR legend annotations"""
        fig, ax = plt.subplots(figsize=figsize)
        ax.set_facecolor('#FAFAFA')
        
        # Draw diamond grid with colored regions
        self._draw_diamond_grid_with_regions(ax)
        
        # Draw nodes and labels
        self._draw_diamond_nodes(ax)
        
        # Add PLR transformation legend if requested
        if show_plr_annotations:
            self._add_plr_transformation_legend(ax)
        
        # Set figure properties
        ax.set_aspect('equal')
        ax.set_title('Neo-Riemannian Tonnetz (Diamond Lattice)', fontsize=16, fontweight='bold')
        ax.axis('off')
        
        plt.tight_layout()
        return fig
    
    def _draw_diamond_grid_with_regions(self, ax):
        """Draw diamond grid with major/minor colored regions"""
        # Draw major regions (red/pink background)
        for region_coords in self.major_regions:
            triangle = Polygon(region_coords, facecolor='#FFB6C1', alpha=0.4, 
                             edgecolor='none', zorder=0)
            ax.add_patch(triangle)
        
        # Draw minor regions (blue background)  
        for region_coords in self.minor_regions:
            triangle = Polygon(region_coords, facecolor='#B6D7FF', alpha=0.4,
                             edgecolor='none', zorder=0)
            ax.add_patch(triangle)
        
        # Draw grid lines
        self._draw_diamond_grid_lines(ax)
    
    def _draw_diamond_grid_lines(self, ax):
        """Draw diamond lattice connection lines"""
        # Draw connections in diamond pattern
        for row in range(self.grid_rows):
            for col in range(self.grid_cols):
                if (row, col) in self.grid_positions:
                    x, y = self.grid_positions[(row, col)]
                    
                    # Horizontal connections
                    if col < self.grid_cols - 1 and (row, col + 1) in self.grid_positions:
                        x2, y2 = self.grid_positions[(row, col + 1)]
                        ax.plot([x, x2], [y, y2], 'k-', alpha=0.6, linewidth=1)
                    
                    # Diagonal connections (diamond pattern)
                    if row < self.grid_rows - 1 and (row + 1, col) in self.grid_positions:
                        x2, y2 = self.grid_positions[(row + 1, col)]
                        ax.plot([x, x2], [y, y2], 'k-', alpha=0.6, linewidth=1)
    
    def _draw_diamond_nodes(self, ax):
        """Draw nodes with enhanced diamond-style labels and larger, bold fonts"""
        for (row, col), (x, y) in self.grid_positions.items():
            pc = self.position_to_pc[(row, col)]
            
            # Draw node circle (white background, slightly larger)
            circle = Circle((x, y), 0.35, facecolor='white', 
                          edgecolor='black', linewidth=1.8, zorder=3)
            ax.add_patch(circle)
            
            # Add pitch class name (larger, bold font)
            ax.text(x, y + 0.1, self.note_names[pc], ha='center', va='center', 
                   fontsize=14, fontweight='bold', zorder=4, color='black')
            
            # Add pitch class number (smaller, below, but still visible)
            ax.text(x, y - 0.1, str(pc), ha='center', va='center',
                   fontsize=10, fontweight='bold', zorder=4, color='#555555')
    
    def plot_heatmap(self, similarities: np.ndarray, title: str = "Tonnetz Heatmap", 
                   show_annotations: bool = False, show_regions: bool = False) -> plt.Figure:
        """Plot heatmap on diamond Tonnetz with optional annotations and regions"""
        fig, ax = plt.subplots(figsize=(14, 10), constrained_layout=True)
        ax.set_facecolor('#FAFAFA')
        
        # Draw background regions if requested
        if show_regions:
            self._draw_diamond_grid_with_regions(ax)
        
        # Draw base diamond grid lines
        self._draw_diamond_grid_lines(ax)
        
        # Calculate average similarities
        avg_similarities = np.mean(similarities, axis=1) if similarities.ndim > 1 else similarities
        
        # Plot heatmap on nodes
        for (row, col), (x, y) in self.grid_positions.items():
            pc = self.position_to_pc[(row, col)]
            similarity = avg_similarities[pc] if pc < len(avg_similarities) else 0
            
            # Color based on similarity
            color = self.heatmap_cmap(similarity)
            size = 0.25 + 0.35 * similarity  # Size also reflects similarity
            
            circle = Circle((x, y), size, facecolor=color, 
                          edgecolor='black', linewidth=0.8, alpha=0.9, zorder=2)
            ax.add_patch(circle)
            
            # Add labels with enhanced font
            ax.text(x, y + 0.1, self.note_names[pc], ha='center', va='center', 
                   fontsize=12, fontweight='bold', 
                   color='white' if similarity > 0.5 else 'black', zorder=3)
            ax.text(x, y - 0.1, str(pc), ha='center', va='center',
                   fontsize=9, fontweight='bold', 
                   color='white' if similarity > 0.5 else '#555555', zorder=3)
        
        # Add PLR legend if requested
        if show_annotations:
            self._add_plr_transformation_legend(ax)
        
        # Add colorbar
        sm = plt.cm.ScalarMappable(cmap=self.heatmap_cmap, 
                                  norm=mcolors.Normalize(vmin=0, vmax=1))
        sm.set_array([])
        cbar = fig.colorbar(sm, ax=ax, shrink=0.7, aspect=20)
        cbar.set_label('Chord Similarity', rotation=270, labelpad=20, fontweight='bold')
        
        ax.set_aspect('equal')
        ax.set_title(title, fontsize=16, fontweight='bold')
        ax.axis('off')
        
        return fig
    
    def _calculate_circle_edge_points(self, start_pos, end_pos, radius=0.3):
        """Calculate edge points on circles to avoid overlapping with text"""
        start_x, start_y = start_pos
        end_x, end_y = end_pos
        
        # Calculate direction vector
        dx = end_x - start_x
        dy = end_y - start_y
        distance = np.sqrt(dx**2 + dy**2)
        
        if distance == 0:
            return start_pos, end_pos
        
        # Normalize direction vector
        unit_dx = dx / distance
        unit_dy = dy / distance
        
        # Calculate edge points (move inward by radius)
        start_edge = (start_x + radius * unit_dx, start_y + radius * unit_dy)
        end_edge = (end_x - radius * unit_dx, end_y - radius * unit_dy)
        
        return start_edge, end_edge
    
    def plot_trajectory_with_arrows(self, triads: List[Dict], title: str = "Harmonic Trajectory",
                                  show_annotations: bool = False) -> plt.Figure:
        """Plot harmonic trajectory on diamond Tonnetz with arrows from circle edges"""
        if not triads:
            raise ValueError("No triads provided")
            
        fig, ax = plt.subplots(figsize=(14, 10))
        ax.set_facecolor('#FAFAFA')
        
        # Draw base diamond grid with regions
        self._draw_diamond_grid_with_regions(ax)
        self._draw_diamond_nodes(ax)
        
        # Extract trajectory path using new coordinate system
        trajectory_points = []
        for triad in triads:
            pc = triad.get('root', 0)
            if pc in self.pc_positions and self.pc_positions[pc]:
                # Use first position as representative point
                trajectory_points.append(self.pc_positions[pc][0])
        
        if len(trajectory_points) > 1:
            # Draw trajectory with arrows from circle edges
            for i in range(len(trajectory_points) - 1):
                start = trajectory_points[i]
                end = trajectory_points[i + 1]
                
                # Calculate edge points to avoid overlapping text
                start_edge, end_edge = self._calculate_circle_edge_points(start, end, radius=0.4)
                
                # Draw arrow from edge to edge
                arrow = FancyArrowPatch(start_edge, end_edge,
                                      connectionstyle="arc3,rad=0.1",
                                      arrowstyle='->', 
                                      mutation_scale=20,
                                      color=self.colors['trajectory'],
                                      linewidth=3, zorder=4)
                ax.add_patch(arrow)
            
            # Mark start, end, and intermediate points
            self._add_trajectory_points_to_ax(ax, trajectory_points)
        
        # Add PLR legend if requested  
        if show_annotations:
            self._add_plr_transformation_legend(ax)
        
        ax.set_aspect('equal')
        ax.set_title(title, fontsize=16, fontweight='bold')
        ax.axis('off')
        
        plt.tight_layout()
        return fig
        
    def plot_trajectory_clean(self, triads: List[Dict], similarities: np.ndarray = None, 
                            title: str = "Harmonic Trajectory") -> plt.Figure:
        """Plot clean harmonic trajectory with optional heatmap background on diamond lattice"""
        if not triads:
            raise ValueError("No triads provided")
            
        fig, ax = plt.subplots(figsize=(14, 10))
        ax.set_facecolor('#FAFAFA')
        
        # Optional heatmap background
        if similarities is not None:
            avg_similarities = np.mean(similarities, axis=1) if similarities.ndim > 1 else similarities
            
            for (row, col), (x, y) in self.grid_positions.items():
                pc = self.position_to_pc[(row, col)]
                similarity = avg_similarities[pc] if pc < len(avg_similarities) else 0
                
                color = self.heatmap_cmap(similarity)
                size = 0.2 + 0.3 * similarity
                
                circle = Circle((x, y), size, facecolor=color, 
                              edgecolor='black', linewidth=0.5, alpha=0.6, zorder=2)
                ax.add_patch(circle)
        else:
            # Draw diamond grid without heatmap
            self._draw_diamond_grid_with_regions(ax)
        
        # Draw diamond grid lines
        self._draw_diamond_grid_lines(ax)
        
        # Draw node labels with enhanced visibility
        self._draw_diamond_nodes(ax)
        
        # Plot trajectory with arrows from circle edges
        trajectory_points = []
        for triad in triads:
            pc = triad.get('root', 0)
            if pc in self.pc_positions and self.pc_positions[pc]:
                trajectory_points.append(self.pc_positions[pc][0])
        
        if len(trajectory_points) > 1:
            # Draw arrows with enhanced style from circle edges
            for i in range(len(trajectory_points) - 1):
                start = trajectory_points[i]
                end = trajectory_points[i + 1]
                
                # Calculate edge points to avoid overlapping text
                start_edge, end_edge = self._calculate_circle_edge_points(start, end, radius=0.4)
                
                arrow = FancyArrowPatch(start_edge, end_edge,
                                      connectionstyle="arc3,rad=0.1",
                                      arrowstyle='->', 
                                      mutation_scale=20,
                                      color=self.colors['trajectory'],
                                      linewidth=4, zorder=6)
                ax.add_patch(arrow)
            
            # Mark start, end, and intermediate points
            self._add_trajectory_points_to_ax(ax, trajectory_points)
        
        # Add colorbar if similarities provided
        if similarities is not None:
            sm = plt.cm.ScalarMappable(cmap=self.heatmap_cmap, 
                                      norm=mcolors.Normalize(vmin=0, vmax=1))
            sm.set_array([])
            cbar = fig.colorbar(sm, ax=ax, shrink=0.6)
            cbar.set_label('Chord Similarity', rotation=270, labelpad=20, fontweight='bold')
        
        ax.set_aspect('equal')
        ax.set_title(title, fontsize=16, fontweight='bold')
        ax.axis('off')
        
        plt.tight_layout()
        return fig
    
    def calculate_harmonic_metrics(self, triads: List[Dict]) -> Dict:
        """Calculate harmonic analysis metrics"""
        if not triads:
            return {}
            
        # Extract centroids
        centroids = []
        for triad in triads:
            pc = triad.get('root', 0)
            if pc in self.pc_positions and self.pc_positions[pc]:
                centroids.append(self.pc_positions[pc][0])
        
        if not centroids:
            return {}
            
        centroids = np.array(centroids)
        
        # 1. Overall harmonic center
        overall_centroid = np.mean(centroids, axis=0)
        
        # 2. Find dominant key (most frequent root)
        roots = [t.get('root', 0) for t in triads]
        dominant_key = max(set(roots), key=roots.count)
        
        # 3. Centroid offset standard deviation
        distances_from_center = np.linalg.norm(centroids - overall_centroid, axis=1)
        centroid_std = np.std(distances_from_center)
        
        # 4. Harmonic path length
        path_length = 0
        for i in range(1, len(centroids)):
            path_length += np.linalg.norm(centroids[i] - centroids[i-1])
        
        # 5. Tonal area (convex hull area or variance)
        if len(centroids) > 2:
            from scipy.spatial import ConvexHull
            try:
                hull = ConvexHull(centroids)
                tonal_area = hull.volume  # In 2D, volume is area
            except:
                tonal_area = np.var(centroids, axis=0).sum()
        else:
            tonal_area = 0
        
        return {
            'overall_centroid': overall_centroid,
            'dominant_key': self.note_names[dominant_key],
            'centroid_stability': centroid_std,
            'harmonic_path_length': path_length,
            'tonal_area': tonal_area,
            'num_frames': len(triads)
        }
    
    def calculate_plr_transformations(self, triads: List[Dict]) -> Dict:
        """Calculate PLR transformation frequencies"""
        if len(triads) < 2:
            return {'P': 0, 'L': 0, 'R': 0}
        
        transformations = {'P': 0, 'L': 0, 'R': 0}
        
        for i in range(1, len(triads)):
            prev_triad = triads[i-1]
            curr_triad = triads[i]
            
            transformation = self._identify_plr_transformation(prev_triad, curr_triad)
            if transformation in transformations:
                transformations[transformation] += 1
        
        return transformations
    
    def plot_combined_analysis(self, similarities: np.ndarray, triads: List[Dict], 
                             title: str = "Tonnetz Analysis") -> plt.Figure:
        """Plot combined analysis: heatmap + trajectory + metrics"""
        fig = plt.figure(figsize=(16, 12))
        gs = fig.add_gridspec(2, 2, height_ratios=[2, 1], width_ratios=[2, 1])
        
        # Main plot: Combined heatmap and trajectory
        ax_main = fig.add_subplot(gs[0, :])
        ax_main.set_facecolor(self.colors['background'])
        
        # Draw base grid
        self._draw_grid_lines(ax_main)
        
        # Calculate average similarities
        avg_similarities = np.mean(similarities, axis=1) if similarities.ndim > 1 else similarities
        
        # Plot heatmap nodes
        for (row, col), (x, y) in self.grid_positions.items():
            pc = self.position_to_pc[(row, col)]
            similarity = avg_similarities[pc] if pc < len(avg_similarities) else 0
            
            color = self.heatmap_cmap(similarity)
            size = 0.2 + 0.3 * similarity
            
            circle = Circle((x, y), size, facecolor=color, 
                          edgecolor='black', linewidth=0.5, alpha=0.6, zorder=2)
            ax_main.add_patch(circle)
            
            ax_main.text(x, y, self.note_names[pc], ha='center', va='center', 
                   fontsize=8, fontweight='bold', 
                   color='white' if similarity > 0.5 else 'black', zorder=3)
        
        # Plot trajectory with arrows
        if triads:
            trajectory_points = []
            for triad in triads:
                pc = triad.get('root', 0)
                if pc in self.pc_positions and self.pc_positions[pc]:
                    trajectory_points.append(self.pc_positions[pc][0])
            
            if len(trajectory_points) > 1:
                # Draw arrows
                for i in range(len(trajectory_points) - 1):
                    start = trajectory_points[i]
                    end = trajectory_points[i + 1]
                    
                    arrow = FancyArrowPatch(start, end,
                                          connectionstyle="arc3,rad=0.1",
                                          arrowstyle='->', 
                                          mutation_scale=15,
                                          color=self.colors['trajectory'],
                                          linewidth=3, zorder=6)
                    ax_main.add_patch(arrow)
                
                # Mark points
                xs, ys = zip(*trajectory_points)
                ax_main.scatter(xs[0], ys[0], c=self.colors['trajectory_start'], 
                          s=120, marker='o', label='Start', zorder=7, 
                          edgecolor='white', linewidth=2)
                ax_main.scatter(xs[-1], ys[-1], c=self.colors['trajectory_end'], 
                          s=120, marker='s', label='End', zorder=7,
                          edgecolor='white', linewidth=2)
        
        ax_main.set_aspect('equal')
        ax_main.set_title(title, fontsize=16, fontweight='bold')
        ax_main.legend(loc='upper right')
        ax_main.axis('off')
        
        # Add colorbar
        sm = plt.cm.ScalarMappable(cmap=self.heatmap_cmap, 
                                  norm=mcolors.Normalize(vmin=0, vmax=1))
        sm.set_array([])
        cbar = fig.colorbar(sm, ax=ax_main, shrink=0.6)
        cbar.set_label('Chord Similarity', rotation=270, labelpad=20)
        
        # Bottom left: PLR frequencies
        ax_plr = fig.add_subplot(gs[1, 0])
        plr_data = self.calculate_plr_transformations(triads)
        
        labels = list(plr_data.keys())
        values = list(plr_data.values())
        colors_plr = ['#3498DB', '#E74C3C', '#F39C12', '#95A5A6']
        
        bars = ax_plr.bar(labels, values, color=colors_plr, alpha=0.8, 
                         edgecolor='black', linewidth=1)
        ax_plr.set_ylabel('Frequency')
        ax_plr.set_title('PLR Transformation Frequencies', fontweight='bold')
        ax_plr.grid(True, alpha=0.3, axis='y')
        
        # Add value labels
        for bar, value in zip(bars, values):
            if value > 0:
                ax_plr.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.1,
                           str(value), ha='center', va='bottom', fontweight='bold')
        
        # Bottom right: Metrics
        ax_metrics = fig.add_subplot(gs[1, 1])
        metrics = self.calculate_harmonic_metrics(triads)
        
        metrics_text = []
        if metrics:
            metrics_text.extend([
                f"Dominant Key: {metrics.get('dominant_key', 'N/A')}",
                f"Centroid Stability: {metrics.get('centroid_stability', 0):.3f}",
                f"Path Length: {metrics.get('harmonic_path_length', 0):.2f}",
                f"Tonal Area: {metrics.get('tonal_area', 0):.3f}",
                f"Analysis Frames: {metrics.get('num_frames', 0)}"
            ])
        
        ax_metrics.text(0.05, 0.95, '\n'.join(metrics_text), 
                       transform=ax_metrics.transAxes, fontsize=11,
                       verticalalignment='top', fontfamily='monospace',
                       bbox=dict(boxstyle="round,pad=0.5", facecolor='lightgray', alpha=0.8))
        ax_metrics.set_title('Harmonic Metrics', fontweight='bold')
        ax_metrics.axis('off')
        
        plt.tight_layout()
        return fig
    
    def save_figure(self, fig: plt.Figure, filepath: str):
        """Save figure"""
        fig.savefig(filepath, dpi=300, bbox_inches='tight', 
                   facecolor='white', edgecolor='none')
        plt.close(fig)

    def analyze_chord_sequence(self, chord_sequence: List[str]) -> Dict:
        """
        Analyze a chord sequence and return comprehensive metrics.
        
        Args:
            chord_sequence: List of chord symbols (e.g., ['C', 'Am', 'F', 'G'])
            
        Returns:
            Dictionary containing analysis results and triads
        """
        if not chord_sequence:
            return {'triads': [], 'metrics': {}, 'plr_data': {}}
        
        # Parse chord sequence to triads
        triads = self._parse_chord_sequence(chord_sequence)
        
        # Calculate metrics
        metrics = self.calculate_harmonic_metrics(triads)
        plr_data = self.calculate_plr_transformations(triads)
        
        return {
            'chord_sequence': chord_sequence,
            'triads': triads,
            'metrics': metrics,
            'plr_data': plr_data
        }
    
    def _parse_chord_sequence(self, chord_sequence: List[str]) -> List[Dict]:
        """Parse chord symbols into triad data structures"""
        triads = []
        
        for chord_symbol in chord_sequence:
            chord_symbol = chord_symbol.strip()
            
            # Handle minor chords
            if chord_symbol.endswith('m') and not chord_symbol.endswith('dim'):
                root_name = chord_symbol[:-1]
                root_pc = self._note_name_to_pc(root_name)
                triads.append({
                    'root': root_pc,
                    'notes': [root_pc, (root_pc + 3) % 12, (root_pc + 7) % 12],
                    'symbol': chord_symbol,
                    'type': 'minor',
                    'centroid': self.pc_positions.get(root_pc, np.array([0, 0]))
                })
            
            # Handle dominant 7th chords (treat as major for simplicity)
            elif chord_symbol.endswith('7'):
                root_name = chord_symbol[:-1]
                root_pc = self._note_name_to_pc(root_name)
                triads.append({
                    'root': root_pc,
                    'notes': [root_pc, (root_pc + 4) % 12, (root_pc + 7) % 12],
                    'symbol': chord_symbol,
                    'type': 'major',
                    'centroid': self.pc_positions.get(root_pc, np.array([0, 0]))
                })
            
            # Handle major chords (default)
            else:
                root_pc = self._note_name_to_pc(chord_symbol)
                triads.append({
                    'root': root_pc,
                    'notes': [root_pc, (root_pc + 4) % 12, (root_pc + 7) % 12],
                    'symbol': chord_symbol,
                    'type': 'major',
                    'centroid': self.pc_positions.get(root_pc, np.array([0, 0]))
                })
        
        return triads
    
    def _note_name_to_pc(self, note_name: str) -> int:
        """Convert note name to pitch class number"""
        note_map = {
            'C': 0, 'C#': 1, 'Db': 1, 'D': 2, 'D#': 3, 'Eb': 3, 'E': 4,
            'F': 5, 'F#': 6, 'Gb': 6, 'G': 7, 'G#': 8, 'Ab': 8, 'A': 9,
            'A#': 10, 'Bb': 10, 'B': 11
        }
        if note_name not in note_map:
            raise ValueError(f"Unknown note name: '{note_name}'. Valid names: {list(note_map.keys())}")
        return note_map[note_name]
    
    def plot_chord_sequence_analysis(self, chord_sequence: List[str], 
                                   show_heatmap: bool = False,
                                   title: str = None) -> plt.Figure:
        """
        Plot comprehensive analysis of a chord sequence using the updated diamond style.
        """
        if not title:
            title = f"Comprehensive Analysis: {' -> '.join(chord_sequence)}"
        
        # Analyze sequence
        analysis = self.analyze_chord_sequence(chord_sequence)
        triads = analysis['triads']
        metrics = analysis['metrics']
        plr_data = analysis['plr_data']
        
        # Create figure with subplots
        fig = plt.figure(figsize=(16, 12), constrained_layout=True)
        gs = fig.add_gridspec(3, 2, height_ratios=[2, 1, 1], width_ratios=[3, 1])
        
        # Main plot: Trajectory (with optional heatmap)
        ax_main = fig.add_subplot(gs[0, :])
        
        # Use the updated trajectory plotting logic
        self._plot_trajectory_on_ax(ax_main, triads, show_heatmap=show_heatmap)
        
        # Bottom left: PLR transformation frequencies
        ax_plr = fig.add_subplot(gs[1, 0])
        
        labels = list(plr_data.keys())
        values = list(plr_data.values())
        colors_plr = ['#2E86AB', '#A23B72', '#F18F01']  # P, L, R colors
        
        bars = ax_plr.bar(labels, values, color=colors_plr, alpha=0.8, 
                         edgecolor='black', linewidth=1)
        ax_plr.set_ylabel('Frequency')
        ax_plr.set_title('PLR Transformation Frequencies', fontweight='bold')
        ax_plr.grid(True, alpha=0.3, axis='y')
        
        # Add value labels and percentages
        total_trans = sum(values)
        for bar, value in zip(bars, values):
            if value > 0:
                percentage = (value / total_trans * 100) if total_trans > 0 else 0
                ax_plr.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.05,
                           f'{value}\n({percentage:.1f}%)', ha='center', va='bottom', 
                           fontweight='bold', fontsize=9)
        
        # Bottom right: Harmonic metrics
        ax_metrics = fig.add_subplot(gs[1, 1])
        
        metrics_text = []
        if metrics:
            metrics_text.extend([
                f"Sequence Length: {len(chord_sequence)}",
                f"Dominant Key: {metrics.get('dominant_key', 'N/A')}",
                f"Path Length: {metrics.get('harmonic_path_length', 0):.2f}",
                f"Centroid Stability: {metrics.get('centroid_stability', 0):.3f}",
                f"Tonal Area: {metrics.get('tonal_area', 0):.3f}"
            ])
        
        ax_metrics.text(0.05, 0.95, '\n'.join(metrics_text), 
                       transform=ax_metrics.transAxes, fontsize=10,
                       verticalalignment='top', fontfamily='monospace',
                       bbox=dict(boxstyle="round,pad=0.5", facecolor='lightgray', alpha=0.8))
        ax_metrics.set_title('Harmonic Metrics', fontweight='bold')
        ax_metrics.axis('off')
        
        # Bottom: Chord sequence timeline
        ax_timeline = fig.add_subplot(gs[2, :])
        self._plot_timeline_on_ax(ax_timeline, triads, plr_data)
        
        fig.suptitle(title, fontsize=18, fontweight='bold')
        
        return fig
        
    def _plot_trajectory_on_ax(self, ax, triads, show_heatmap=False):
        """Helper to plot a trajectory on a given axes object."""
        ax.set_facecolor('#FAFAFA')
        
        # Optional heatmap background
        if show_heatmap and triads:
            # Create uniform similarity for visualization
            similarities = np.ones(12) * 0.3
            for triad in triads:
                similarities[triad['root']] = 0.8
            
            for (row, col), (x, y) in self.grid_positions.items():
                pc = self.position_to_pc[(row, col)]
                similarity = similarities[pc]
                color = self.heatmap_cmap(similarity)
                size = 0.2 + 0.3 * similarity
                circle = Circle((x, y), size, facecolor=color, 
                              edgecolor='black', linewidth=0.3, alpha=0.4, zorder=1)
                ax.add_patch(circle)
        else:
            self._draw_diamond_grid_with_regions(ax)
        
        # Draw grid and nodes
        self._draw_diamond_grid_lines(ax)
        self._draw_diamond_nodes(ax)
        
        # Plot trajectory logic
        if triads:
            trajectory_points = []
            for triad in triads:
                pc = triad['root']
                if pc in self.pc_positions and self.pc_positions[pc]:
                    trajectory_points.append(self.pc_positions[pc][0])
            
            if len(trajectory_points) > 1:
                # Draw arrows
                for i in range(len(trajectory_points) - 1):
                    start = trajectory_points[i]
                    end = trajectory_points[i + 1]
                    start_edge, end_edge = self._calculate_circle_edge_points(start, end, radius=0.4)
                    arrow = FancyArrowPatch(start_edge, end_edge,
                                          connectionstyle="arc3,rad=0.1",
                                          arrowstyle='->', 
                                          mutation_scale=20,
                                          color=self.colors['trajectory'],
                                          linewidth=3, zorder=5)
                    ax.add_patch(arrow)

                # Add chord labels
                for i, (point, triad) in enumerate(zip(trajectory_points, triads)):
                    color = self.colors['minor_triad'] if triad['type'] == 'minor' else self.colors['major_triad']
                    ax.scatter(point[0], point[1], c=color, s=150, 
                                  alpha=0.6, zorder=6, edgecolor='none')
                    ax.annotate(f"{i+1}. {triad['symbol']}", point, 
                                   xytext=(0, 25), textcoords='offset points',
                                   ha='center', va='bottom', fontsize=11, fontweight='bold',
                                   bbox=dict(boxstyle="round,pad=0.3", 
                                           facecolor='white', alpha=0.8))

                # Mark start, end, and mid points
                self._add_trajectory_points_to_ax(ax, trajectory_points)
        
        ax.set_aspect('equal')
        ax.axis('off')

    def _add_trajectory_points_to_ax(self, ax, trajectory_points):
        """Helper to add start, end, and mid points to a trajectory plot."""
        xs, ys = zip(*trajectory_points)
        start_pos = (xs[0], ys[0])
        end_pos = (xs[-1], ys[-1])
        
        # Handle overlapping start and end points
        if start_pos == end_pos:
            offset = 0.2
            ax.scatter(start_pos[0] - offset, start_pos[1], c=self.colors['trajectory_start'], 
                      s=200, marker='o', label='Start/End', zorder=7, alpha=0.7, edgecolor='none')
        else:
            ax.scatter(xs[0], ys[0], c=self.colors['trajectory_start'], 
                      s=200, marker='o', label='Start', zorder=7, alpha=0.7, edgecolor='none')
            ax.scatter(xs[-1], ys[-1], c=self.colors['trajectory_end'], 
                      s=200, marker='s', label='End', zorder=7, alpha=0.7, edgecolor='none')
        
        # Mark unique intermediate points
        if len(xs) > 2:
            unique_intermediate_points = set(zip(xs[1:-1], ys[1:-1]))
            # Exclude start and end points from the set of intermediate points
            unique_intermediate_points -= {start_pos, end_pos}
            if unique_intermediate_points:
                intermediate_xs, intermediate_ys = zip(*unique_intermediate_points)
                ax.scatter(intermediate_xs, intermediate_ys, c=self.colors['trajectory'], 
                          s=120, alpha=0.6, zorder=6, edgecolor='none', marker='o', label='Mid')
        
        # Custom legend for trajectory points
        handles, labels = ax.get_legend_handles_labels()
        if handles:
            ax.legend(handles=handles, loc='center left', bbox_to_anchor=(0.98, 0.5), 
                      ncol=1, framealpha=0.95, title="Trajectory", title_fontsize=12)
    
    def _plot_timeline_on_ax(self, ax_timeline, triads, plr_data):
        """Helper to plot the chord sequence timeline on a given axes object."""
        chord_sequence = [t['symbol'] for t in triads]
        positions = np.arange(len(chord_sequence))
        
        # Plot chords
        for i, (pos, chord, triad) in enumerate(zip(positions, chord_sequence, triads)):
            color = self.colors['minor_triad'] if triad['type'] == 'minor' else self.colors['major_triad']
            ax_timeline.scatter(pos, 0, s=300, c=color, alpha=0.8, 
                              edgecolors='black', linewidth=1, zorder=3)
            ax_timeline.annotate(chord, (pos, 0), 
                               xytext=(0, 20), textcoords='offset points',
                               ha='center', va='bottom', fontsize=12, fontweight='bold')
        
        # Add transformation arrows and labels
        if len(triads) > 1:
            calculated_transformations = []
            for i in range(1, len(triads)):
                trans = self._identify_plr_transformation(triads[i-1], triads[i])
                calculated_transformations.append(trans)
            
            for i, trans in enumerate(calculated_transformations):
                if i < len(positions) - 1:
                    color = {'P': '#2E86AB', 'L': '#A23B72', 'R': '#F18F01'}.get(trans, '#95A5A6')
                    ax_timeline.annotate('', xy=(i+1, 0), xytext=(i, 0),
                                       arrowprops=dict(arrowstyle='->', color=color, lw=2))
                    ax_timeline.annotate(trans, (i + 0.5, 0), 
                                       xytext=(0, -30), textcoords='offset points',
                                       ha='center', va='top', fontsize=10, fontweight='bold',
                                       color=color,
                                       bbox=dict(boxstyle="round,pad=0.2", 
                                               facecolor=color, alpha=0.3))
        
        ax_timeline.set_xlim(-0.5, len(chord_sequence) - 0.5)
        ax_timeline.set_ylim(-1, 1)
        ax_timeline.set_xlabel('Chord Position in Sequence')
        ax_timeline.set_title('Chord Sequence Timeline with PLR Transformations', fontweight='bold')
        ax_timeline.set_yticks([])
        ax_timeline.grid(True, alpha=0.3, axis='x')
    
    def _identify_plr_transformation(self, triad1: Dict, triad2: Dict) -> str:
        """Identify PLR transformation between two triads (helper method)"""
        root1, type1 = triad1['root'], triad1['type']
        root2, type2 = triad2['root'], triad2['type']
        
        # P transformation (Parallel): Same root, different quality
        if root1 == root2 and type1 != type2:
            return 'P'
        
        # L transformation (Leading-tone exchange)
        if type1 == 'major' and type2 == 'minor':
            # C major (C-E-G) -> E minor (E-G-B): third becomes root
            if (root1 + 4) % 12 == root2:
                return 'L'
            # C major (C-E-G) -> A minor (A-C-E): lowered sixth
            if (root1 + 9) % 12 == root2:
                return 'R'
        elif type1 == 'minor' and type2 == 'major':
            # A minor (A-C-E) -> C major (C-E-G): minor third becomes root
            if (root1 + 3) % 12 == root2:
                return 'L'
            # A minor (A-C-E) -> F major (F-A-C): fifth becomes root
            if (root1 + 8) % 12 == root2:
                return 'R'
        
        # Extended PLR relationships for major-major transitions
        if type1 == 'major' and type2 == 'major':
            interval = (root2 - root1) % 12
            if interval == 4:  # Major third up: C -> E (through Em intermediate)
                return 'L'
            elif interval == 8:  # Minor sixth up: C -> Ab (through Am intermediate)  
                return 'R'
            elif interval == 3:  # Minor third up: C -> Eb (through Cm intermediate)
                return 'P'
            elif interval == 9:  # Major sixth up: C -> A (direct relative relationship)
                return 'R'
            elif interval == 5:  # Fourth up: C -> F (through multiple steps)
                return 'L'
            elif interval == 7:  # Fifth up: C -> G (through multiple steps)
                return 'R'
        
        # Extended PLR relationships for minor-minor transitions  
        if type1 == 'minor' and type2 == 'minor':
            interval = (root2 - root1) % 12
            if interval == 3:  # Minor third up: Am -> Cm (through C intermediate)
                return 'L'
            elif interval == 9:  # Major sixth up: Am -> F#m (through F# intermediate)
                return 'R'
            elif interval == 4:  # Major third up: Am -> C#m (through C# intermediate)
                return 'P'
            elif interval == 8:  # Minor sixth up: Am -> Fm (through F intermediate)
                return 'L'
            elif interval == 5:  # Fourth up: Am -> Dm (through D intermediate)
                return 'R'
            elif interval == 7:  # Fifth up: Am -> Em (through E intermediate)
                return 'L'
        
        # Fallback: Use most direct transformation path
        # This should rarely happen with proper PLR coverage
        major_to_minor_distance = abs(root1 - root2) % 12
        if major_to_minor_distance <= 6:
            if major_to_minor_distance <= 2:
                return 'L'  # Close interval, likely leading-tone
            elif major_to_minor_distance <= 4:
                return 'P'  # Medium interval, parallel motion
            else:
                return 'R'  # Distant interval, relative motion
        else:
            # Use complement distance
            comp_distance = 12 - major_to_minor_distance
            if comp_distance <= 2:
                return 'L'
            elif comp_distance <= 4:
                return 'P' 
            else:
                return 'R' 

    def plot_plr_and_metrics(self, triads: List[Dict], title: str = "PLR Analysis & Harmonic Metrics") -> plt.Figure:
        """Plot PLR transformation frequencies with harmonic metrics in scientific publication style"""
        if not triads:
            raise ValueError("No triads provided")
        
        # Calculate data
        plr_data = self.calculate_plr_transformations(triads)
        metrics = self.calculate_harmonic_metrics(triads)
        
        # Create figure with publication-quality style
        fig = plt.figure(figsize=(14, 10))
        gs = fig.add_gridspec(2, 2, height_ratios=[1.5, 1], width_ratios=[1.2, 1])
        
        # Top: PLR transformation frequency bar chart
        ax_plr = fig.add_subplot(gs[0, :])
        
        # Enhanced PLR visualization
        labels = list(plr_data.keys())
        values = list(plr_data.values())
        total_trans = sum(values) if sum(values) > 0 else 1
        percentages = [(v / total_trans * 100) for v in values]
        
        # Scientific color scheme with theoretical meaning
        colors_plr = {
            'P': '#2E86AB',  # Blue for Parallel (stable, same root)
            'L': '#A23B72',  # Purple for Leading-tone (chromatic motion)
            'R': '#F18F01'   # Orange for Relative (3rd relation)
        }
        bar_colors = [colors_plr[label] for label in labels]
        
        # Create bars with error estimation
        bars = ax_plr.bar(labels, values, color=bar_colors, alpha=0.8, 
                         edgecolor='black', linewidth=1.2, capsize=4)
        
        # Add value and percentage labels
        for bar, value, pct in zip(bars, values, percentages):
            if value > 0:
                ax_plr.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.2,
                           f'{value}\n({pct:.1f}%)', ha='center', va='bottom', 
                           fontweight='bold', fontsize=11)
        
        # Add theoretical interpretation
        ax_plr.set_ylabel('Transformation Frequency', fontsize=12, fontweight='bold')
        ax_plr.set_title('Neo-Riemannian PLR Transformation Distribution', 
                        fontsize=14, fontweight='bold', pad=20)
        ax_plr.grid(True, alpha=0.3, axis='y', linestyle='--')
        
        # Add theoretical annotations
        if total_trans > 0:
            smooth_ratio = (plr_data['P'] + plr_data['L']) / total_trans
            if smooth_ratio > 0.6:
                harmonic_char = "Smooth, connected progressions (P+L dominant)"
            elif plr_data['R'] / total_trans > 0.5:
                harmonic_char = "Modal relationships dominant (R prominent)"
            else:
                harmonic_char = "Balanced harmonic motion"
            
            ax_plr.text(0.02, 0.98, f"Harmonic Character: {harmonic_char}", 
                       transform=ax_plr.transAxes, fontsize=10, fontweight='bold',
                       bbox=dict(boxstyle="round,pad=0.4", facecolor='lightblue', alpha=0.7),
                       verticalalignment='top')
        
        # Bottom left: Harmonic metrics with scientific context
        ax_metrics = fig.add_subplot(gs[1, 0])
        
        if metrics:
            metric_names = ['Path Length', 'Centroid Stability', 'Tonal Area']
            metric_values = [
                metrics.get('harmonic_path_length', 0),
                metrics.get('centroid_stability', 0),
                metrics.get('tonal_area', 0)
            ]
            
            # Normalize values for visualization (0-1 scale)
            max_path = max(metric_values[0], 20)  # Reasonable max for path length
            max_stability = max(metric_values[1], 2)  # Reasonable max for stability
            max_area = max(metric_values[2], 10)  # Reasonable max for area
            
            normalized_values = [
                metric_values[0] / max_path,
                metric_values[1] / max_stability, 
                metric_values[2] / max_area
            ]
            
            # Create radar-style bar chart
            y_pos = np.arange(len(metric_names))
            bars = ax_metrics.barh(y_pos, normalized_values, 
                                  color=['#FF6B6B', '#4ECDC4', '#45B7D1'],
                                  alpha=0.7, edgecolor='black', linewidth=1)
            
            # Add actual values as labels
            for bar, actual_val in zip(bars, metric_values):
                ax_metrics.text(bar.get_width() + 0.02, bar.get_y() + bar.get_height()/2,
                               f'{actual_val:.3f}', va='center', fontweight='bold', fontsize=10)
            
            ax_metrics.set_yticks(y_pos)
            ax_metrics.set_yticklabels(metric_names, fontweight='bold')
            ax_metrics.set_xlabel('Normalized Intensity', fontweight='bold')
            ax_metrics.set_title('Harmonic Complexity Metrics', fontweight='bold')
            ax_metrics.set_xlim(0, 1.2)
            ax_metrics.grid(True, alpha=0.3, axis='x')
        
        # Bottom right: Key and statistical summary  
        ax_summary = fig.add_subplot(gs[1, 1])
        
        summary_text = []
        if metrics:
            summary_text.extend([
                f"Analysis Summary:",
                f"├ Sequence Length: {len(triads)} chords",
                f"├ Dominant Key: {metrics.get('dominant_key', 'N/A')}",
                f"├ Total Transformations: {sum(values)}",
                f"└ Harmonic Centroid: ({metrics.get('overall_centroid', [0,0])[0]:.2f}, {metrics.get('overall_centroid', [0,0])[1]:.2f})",
                "",
                "PLR Theory:",
                "├ P: Parallel (mode change)",
                "├ L: Leading-tone exchange", 
                "└ R: Relative (3rd relation)",
                "",
                "Interpretation:",
                f"├ Stability: {'High' if metrics.get('centroid_stability', 0) < 1 else 'Low'}",
                f"└ Activity: {'High' if metrics.get('harmonic_path_length', 0) > 10 else 'Moderate'}"
            ])
        
        ax_summary.text(0.05, 0.95, '\n'.join(summary_text), 
                       transform=ax_summary.transAxes, fontsize=9,
                       verticalalignment='top', fontfamily='monospace',
                       bbox=dict(boxstyle="round,pad=0.5", facecolor='lightyellow', alpha=0.8))
        ax_summary.set_title('Statistical Summary', fontweight='bold')
        ax_summary.axis('off')
        
        plt.tight_layout()
        return fig
    
    def _draw_grid_lines(self, ax):
        """Draw standard Tonnetz grid lines (for heatmap)"""
        # This method is no longer used for the main lattice, but kept for consistency
        # with other plotting methods that might still use it.
        for row in range(self.grid_rows):
            for col in range(self.grid_cols):
                if (row, col) in self.grid_positions:
                    x, y = self.grid_positions[(row, col)]
                    ax.plot([x - self.node_spacing, x + self.node_spacing],
                            [y, y], 'k-', alpha=0.6, linewidth=1)
                    ax.plot([x, x], [y - self.node_spacing, y + self.node_spacing], 'k-', alpha=0.6, linewidth=1)

    def _add_plr_transformation_legend(self, ax):
        """Add PLR transformation legend with geometric indicators (red/blue style)"""
        from matplotlib.patches import Polygon as MPatch, RegularPolygon
        from matplotlib.lines import Line2D
        import matplotlib.patches as patches
        
        # Create legend elements with red/blue geometric shapes
        legend_elements = []
        
        # Major/Minor regions
        legend_elements.append(MPatch([(0, 0)], closed=False, facecolor='#FFB6C1', 
                                     alpha=0.6, label='Major Triad Regions'))
        legend_elements.append(MPatch([(0, 0)], closed=False, facecolor='#B6D7FF',
                                     alpha=0.6, label='Minor Triad Regions'))
        
        # PLR transformations with red/blue geometric style
        # P: Diamond (red-blue combination)
        legend_elements.append(Line2D([0], [0], marker='D', color='w', 
                                     markerfacecolor='#E74C3C', markeredgecolor='#3498DB',
                                     markeredgewidth=2, markersize=14, 
                                     label='P: Parallel (same root, mode change)'))
        
        # L: Triangle up (red-blue combination)
        legend_elements.append(Line2D([0], [0], marker='^', color='w',
                                     markerfacecolor='#3498DB', markeredgecolor='#E74C3C',
                                     markeredgewidth=2, markersize=14,
                                     label='L: Leading-tone (chromatic motion)'))
        
        # R: Triangle down (red-blue combination)
        legend_elements.append(Line2D([0], [0], marker='v', color='w',
                                     markerfacecolor='#E74C3C', markeredgecolor='#3498DB',
                                     markeredgewidth=2, markersize=14,
                                     label='R: Relative (major ↔ minor, 3rd relation)'))
        
        # Add separator
        legend_elements.append(Line2D([0], [0], color='none', 
                                     label=''))
        
        # Neo-Riemannian theory explanation
        legend_elements.append(Line2D([0], [0], color='none', 
                                     label='Neo-Riemannian Theory:'))
        legend_elements.append(Line2D([0], [0], color='none',
                                     label='• Adjacent triads differ by one note'))
        legend_elements.append(Line2D([0], [0], color='none',
                                     label='• All triads connected via PLR operations'))
        legend_elements.append(Line2D([0], [0], color='none',
                                     label='• Geometric shapes show transformation type'))
        
        # Create legend with transparent background and black border
        legend = ax.legend(handles=legend_elements, loc='center left', 
                          bbox_to_anchor=(1.02, 0.5), 
                          fontsize=11, title='Tonnetz Legend',
                          title_fontsize=13, fancybox=True,
                          borderpad=1, columnspacing=1, handletextpad=0.8,
                          facecolor='none', edgecolor='black')
        
        # Style the legend title
        legend.get_title().set_fontweight('bold')
        legend.get_title().set_color('#2C3E50') 


# =============================================================================
# Librosa 6D Tonal Centroid Visualization Functions (Signal Stream)
# Reference: Harte, C., Sandler, M., & Gasser, M. (2006)
# =============================================================================

def plot_librosa_tonnetz_specshow(tonnetz_6d: np.ndarray, sr: int, hop_length: int,
                                   title: str = "Tonal Centroid Features (6D)",
                                   figsize: Tuple[int, int] = (12, 6)) -> plt.Figure:
    """
    Visualize the 6 dimensions of the Librosa Tonnetz as a spectrogram-style plot.
    
    Reference:
        Harte, C., Sandler, M., & Gasser, M. (2006).
        Detecting harmonic change in musical audio.
        In Proceedings of the 1st ACM workshop on Audio and music
        computing multimedia (pp. 21-26).
    
    The 6D tonnetz space represents:
        Dim 0-1: Fifth axis (perfect fifth = 7 semitones) cos/sin
        Dim 2-3: Minor third axis (3 semitones) cos/sin
        Dim 4-5: Major third axis (4 semitones) cos/sin
    
    Args:
        tonnetz_6d: Tonnetz features array of shape (6, T)
        sr: Sample rate of the original audio
        hop_length: Hop length used in feature extraction
        title: Plot title
        figsize: Figure size tuple
        
    Returns:
        matplotlib Figure object
    """
    import librosa.display
    
    fig, ax = plt.subplots(figsize=figsize)
    
    # Use librosa's specshow with y_axis='tonnetz' for proper labeling
    img = librosa.display.specshow(tonnetz_6d, y_axis='tonnetz', sr=sr, 
                                    hop_length=hop_length, x_axis='time', ax=ax,
                                    cmap='RdBu_r')
    
    fig.colorbar(img, ax=ax, format='%.2f', label='Magnitude')
    ax.set_title(title, fontsize=14, fontweight='bold')
    ax.set_ylabel('Tonnetz Axis')
    ax.set_xlabel('Time (s)')
    
    plt.tight_layout()
    return fig


def plot_librosa_tonnetz_timeseries(tonnetz_6d: np.ndarray, sr: int, hop_length: int,
                                     title: str = "Tonal Centroid Time Series",
                                     figsize: Tuple[int, int] = (14, 8)) -> plt.Figure:
    """
    Plot the 6 Tonnetz dimensions as separate time series with tonal drift visualization.
    
    This visualization helps understand:
    - Which tonal axes are most active (variance)
    - Tonal drift patterns over time
    - Correlation between different harmonic intervals
    
    Args:
        tonnetz_6d: Tonnetz features array of shape (6, T)
        sr: Sample rate of the original audio
        hop_length: Hop length used in feature extraction
        title: Plot title
        figsize: Figure size tuple
        
    Returns:
        matplotlib Figure object
    """
    n_frames = tonnetz_6d.shape[1]
    times = np.arange(n_frames) * hop_length / sr
    
    # Axis labels based on Harte et al. convention
    axis_labels = [
        'Fifth (cos)', 'Fifth (sin)',
        'Minor 3rd (cos)', 'Minor 3rd (sin)', 
        'Major 3rd (cos)', 'Major 3rd (sin)'
    ]
    axis_colors = ['#1f77b4', '#1f77b4', '#2ca02c', '#2ca02c', '#d62728', '#d62728']
    line_styles = ['-', '--', '-', '--', '-', '--']
    
    fig, axes = plt.subplots(3, 1, figsize=figsize, sharex=True)
    
    # Fifth axis (dim 0-1)
    axes[0].plot(times, tonnetz_6d[0], color='#1f77b4', linestyle='-', 
                 label='Fifth (cos)', linewidth=1.5)
    axes[0].plot(times, tonnetz_6d[1], color='#1f77b4', linestyle='--', 
                 label='Fifth (sin)', linewidth=1.5, alpha=0.7)
    axes[0].fill_between(times, tonnetz_6d[0], alpha=0.2, color='#1f77b4')
    axes[0].set_ylabel('Fifth Axis', fontweight='bold')
    axes[0].legend(loc='upper right')
    axes[0].grid(True, alpha=0.3)
    axes[0].axhline(y=0, color='k', linestyle='-', alpha=0.3)
    
    # Minor third axis (dim 2-3)
    axes[1].plot(times, tonnetz_6d[2], color='#2ca02c', linestyle='-', 
                 label='Minor 3rd (cos)', linewidth=1.5)
    axes[1].plot(times, tonnetz_6d[3], color='#2ca02c', linestyle='--', 
                 label='Minor 3rd (sin)', linewidth=1.5, alpha=0.7)
    axes[1].fill_between(times, tonnetz_6d[2], alpha=0.2, color='#2ca02c')
    axes[1].set_ylabel('Minor 3rd Axis', fontweight='bold')
    axes[1].legend(loc='upper right')
    axes[1].grid(True, alpha=0.3)
    axes[1].axhline(y=0, color='k', linestyle='-', alpha=0.3)
    
    # Major third axis (dim 4-5)
    axes[2].plot(times, tonnetz_6d[4], color='#d62728', linestyle='-', 
                 label='Major 3rd (cos)', linewidth=1.5)
    axes[2].plot(times, tonnetz_6d[5], color='#d62728', linestyle='--', 
                 label='Major 3rd (sin)', linewidth=1.5, alpha=0.7)
    axes[2].fill_between(times, tonnetz_6d[4], alpha=0.2, color='#d62728')
    axes[2].set_ylabel('Major 3rd Axis', fontweight='bold')
    axes[2].set_xlabel('Time (s)')
    axes[2].legend(loc='upper right')
    axes[2].grid(True, alpha=0.3)
    axes[2].axhline(y=0, color='k', linestyle='-', alpha=0.3)
    
    fig.suptitle(title, fontsize=14, fontweight='bold')
    plt.tight_layout()
    return fig


def plot_librosa_tonnetz_polar(tonnetz_6d: np.ndarray, 
                                title: str = "Tonal Centroid Polar Plot",
                                figsize: Tuple[int, int] = (10, 10)) -> plt.Figure:
    """
    Plot the average position in each of the 3 tonal planes (Fifth, Minor3rd, Major3rd)
    as a polar/radar visualization showing the tonal center.
    
    Args:
        tonnetz_6d: Tonnetz features array of shape (6, T)
        title: Plot title
        figsize: Figure size tuple
        
    Returns:
        matplotlib Figure object
    """
    # Calculate mean position on each axis pair
    fifth_mean = np.mean(tonnetz_6d[0:2], axis=1)  # (2,)
    minor_mean = np.mean(tonnetz_6d[2:4], axis=1)
    major_mean = np.mean(tonnetz_6d[4:6], axis=1)
    
    # Convert to polar coordinates (magnitude, angle)
    fifth_mag = np.sqrt(fifth_mean[0]**2 + fifth_mean[1]**2)
    fifth_angle = np.arctan2(fifth_mean[1], fifth_mean[0])
    
    minor_mag = np.sqrt(minor_mean[0]**2 + minor_mean[1]**2)
    minor_angle = np.arctan2(minor_mean[1], minor_mean[0])
    
    major_mag = np.sqrt(major_mean[0]**2 + major_mean[1]**2)
    major_angle = np.arctan2(major_mean[1], major_mean[0])
    
    fig, axes = plt.subplots(1, 3, figsize=figsize, subplot_kw={'projection': 'polar'})
    
    # Fifth plane
    axes[0].scatter([fifth_angle], [fifth_mag], c='#1f77b4', s=200, zorder=3)
    axes[0].plot([0, fifth_angle], [0, fifth_mag], color='#1f77b4', linewidth=2)
    axes[0].set_title('Fifth Axis\n(7 semitones)', fontweight='bold', pad=15)
    axes[0].set_ylim(0, max(0.5, fifth_mag * 1.2))
    
    # Minor 3rd plane
    axes[1].scatter([minor_angle], [minor_mag], c='#2ca02c', s=200, zorder=3)
    axes[1].plot([0, minor_angle], [0, minor_mag], color='#2ca02c', linewidth=2)
    axes[1].set_title('Minor 3rd Axis\n(3 semitones)', fontweight='bold', pad=15)
    axes[1].set_ylim(0, max(0.5, minor_mag * 1.2))
    
    # Major 3rd plane  
    axes[2].scatter([major_angle], [major_mag], c='#d62728', s=200, zorder=3)
    axes[2].plot([0, major_angle], [0, major_mag], color='#d62728', linewidth=2)
    axes[2].set_title('Major 3rd Axis\n(4 semitones)', fontweight='bold', pad=15)
    axes[2].set_ylim(0, max(0.5, major_mag * 1.2))
    
    fig.suptitle(title, fontsize=14, fontweight='bold', y=1.02)
    plt.tight_layout()
    return fig


def plot_librosa_tonnetz_combined(tonnetz_6d: np.ndarray, sr: int, hop_length: int,
                                   title: str = "Librosa Tonnetz Analysis",
                                   figsize: Tuple[int, int] = (16, 12)) -> plt.Figure:
    """
    Combined visualization: specshow + time series + statistics.
    
    Args:
        tonnetz_6d: Tonnetz features array of shape (6, T)
        sr: Sample rate of the original audio
        hop_length: Hop length used in feature extraction
        title: Plot title
        figsize: Figure size tuple
        
    Returns:
        matplotlib Figure object
    """
    import librosa.display
    
    fig = plt.figure(figsize=figsize)
    gs = fig.add_gridspec(3, 2, height_ratios=[1.5, 1, 1], width_ratios=[3, 1])
    
    n_frames = tonnetz_6d.shape[1]
    times = np.arange(n_frames) * hop_length / sr
    
    # Top: Specshow-style heatmap
    ax_spec = fig.add_subplot(gs[0, :])
    img = librosa.display.specshow(tonnetz_6d, y_axis='tonnetz', sr=sr,
                                    hop_length=hop_length, x_axis='time', ax=ax_spec,
                                    cmap='RdBu_r')
    fig.colorbar(img, ax=ax_spec, format='%.2f')
    ax_spec.set_title('6D Tonal Centroid Spectrogram', fontweight='bold')
    
    # Middle left: Fifth axis time series
    ax_fifth = fig.add_subplot(gs[1, 0])
    ax_fifth.plot(times, tonnetz_6d[0], color='#1f77b4', label='cos', linewidth=1)
    ax_fifth.plot(times, tonnetz_6d[1], color='#1f77b4', linestyle='--', label='sin', 
                  linewidth=1, alpha=0.7)
    ax_fifth.set_ylabel('Fifth', fontweight='bold')
    ax_fifth.legend(loc='upper right', fontsize=8)
    ax_fifth.grid(True, alpha=0.3)
    ax_fifth.axhline(y=0, color='k', linestyle='-', alpha=0.2)
    
    # Bottom left: Minor/Major overlay
    ax_thirds = fig.add_subplot(gs[2, 0], sharex=ax_fifth)
    ax_thirds.plot(times, tonnetz_6d[2], color='#2ca02c', label='Minor 3rd', linewidth=1)
    ax_thirds.plot(times, tonnetz_6d[4], color='#d62728', label='Major 3rd', linewidth=1)
    ax_thirds.set_ylabel('Thirds', fontweight='bold')
    ax_thirds.set_xlabel('Time (s)')
    ax_thirds.legend(loc='upper right', fontsize=8)
    ax_thirds.grid(True, alpha=0.3)
    ax_thirds.axhline(y=0, color='k', linestyle='-', alpha=0.2)
    
    # Right column: Statistics
    ax_stats = fig.add_subplot(gs[1:, 1])
    
    # Calculate statistics
    means = np.mean(tonnetz_6d, axis=1)
    stds = np.std(tonnetz_6d, axis=1)
    
    stats_text = [
        'Tonal Centroid Statistics',
        '-' * 30,
        f'Fifth (cos):   mean={means[0]:+.3f}, std={stds[0]:.3f}',
        f'Fifth (sin):   mean={means[1]:+.3f}, std={stds[1]:.3f}',
        f'Minor (cos):   mean={means[2]:+.3f}, std={stds[2]:.3f}',
        f'Minor (sin):   mean={means[3]:+.3f}, std={stds[3]:.3f}',
        f'Major (cos):   mean={means[4]:+.3f}, std={stds[4]:.3f}',
        f'Major (sin):   mean={means[5]:+.3f}, std={stds[5]:.3f}',
        '-' * 30,
        f'Complexity:    {np.mean(stds):.3f}',
        f'Duration:      {times[-1]:.2f} s',
        f'Frames:        {n_frames}'
    ]
    
    ax_stats.text(0.05, 0.95, '\n'.join(stats_text),
                  transform=ax_stats.transAxes, fontsize=9,
                  verticalalignment='top', fontfamily='monospace',
                  bbox=dict(boxstyle='round,pad=0.5', facecolor='#f0f0f0', alpha=0.8))
    ax_stats.axis('off')
    
    fig.suptitle(title, fontsize=16, fontweight='bold')
    plt.tight_layout()
    return fig