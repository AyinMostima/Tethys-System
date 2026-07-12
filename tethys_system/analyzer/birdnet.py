import pandas as pd
from tethys_system.analyzer.base import BaseAnalyzer

class BirdNetAnalyzer(BaseAnalyzer):
    def __init__(self, audio_path: str, config: dict, analyzer=None, **kwargs):
        super().__init__(audio_path, config, **kwargs)
        # Analyzer will be initialized in the run method, within each process
        self.analyzer = None

    def run(self) -> pd.DataFrame:
        """
        Run the BirdNET analysis to identify bird species with configurable parameters.
        """
        print("Running BirdNET Analyzer...")
        
        try:
            def _cfg_get(path: str, default=None):
                cur = self.config
                for part in path.split('.'):
                    if cur is None:
                        return default
                    if isinstance(cur, dict):
                        cur = cur.get(part, None)
                    else:
                        cur = getattr(cur, part, None)
                return default if cur is None else cur

            def _node_get(node, key: str, default=None):
                if node is None:
                    return default
                if isinstance(node, dict):
                    value = node.get(key, None)
                else:
                    value = getattr(node, key, None)
                return default if value is None else value

            # Lazy import to avoid hard dependency at module import time.
            # BirdNET can run via tflite_runtime or TensorFlow Lite depending on environment.
            from birdnetlib import Recording
            from birdnetlib.analyzer import Analyzer

            # Get birdnet analyzer configuration
            birdnet_config = _cfg_get('analyzer.birdnet', None)
            
            # Analysis parameters
            params = _node_get(birdnet_config, 'parameters', None)
            min_conf = float(_node_get(params, 'min_confidence', 0.1))
            max_detections = int(_node_get(params, 'max_detections', 5))
            overlap = float(_node_get(params, 'overlap', 0))
            
            # Output control
            include_time_info = bool(_node_get(birdnet_config, 'include_time_info', False))
            include_all_detections = bool(_node_get(birdnet_config, 'include_all_detections', False))
            aggregate_method = str(_node_get(birdnet_config, 'aggregate_method', 'confidence'))  # 'confidence' or 'count'
            lat = _cfg_get('global_.lat', _cfg_get('global.lat', None))
            lon = _cfg_get('global_.lon', _cfg_get('global.lon', None))
            
            # Create analyzer instance in run method to avoid pickling issues
            analyzer = Analyzer()
            
            # Create recording with configurable parameters
            recording = Recording(
                analyzer, 
                self.audio_path, 
                min_conf=min_conf, 
                lat=lat, 
                lon=lon,
                overlap=overlap
            )
            recording.analyze()
            
            detections = recording.detections
            
            # Create results dictionary
            results = {}
            
            # Check if detections is empty
            if not detections:
                # Return empty results based on max_detections
                for i in range(1, max_detections + 1):
                    results[f'bird_{i}'] = [None]
                    results[f'confidence_{i}'] = [None]
                    if include_time_info:
                        results[f'start_time_{i}'] = [None]
                        results[f'end_time_{i}'] = [None]
                        
                if include_all_detections:
                    results['all_detections'] = [None]
                    
                return pd.DataFrame(results)
            
            # Aggregate duplicate bird detections
            species_scores = {}
            species_times = {}
            
            for detection in detections:
                species = detection['common_name']
                confidence = detection['confidence']
                start_time = detection['start_time']
                end_time = detection['end_time']
                
                if species not in species_scores:
                    species_scores[species] = []
                    species_times[species] = []
                
                species_scores[species].append(confidence)
                species_times[species].append((start_time, end_time))
            
            # Aggregation method
            aggregated_species = {}
            for species, scores in species_scores.items():
                if aggregate_method == 'confidence':
                    # Use the highest confidence score
                    max_idx = scores.index(max(scores))
                    aggregated_species[species] = {
                        'confidence': scores[max_idx],
                        'times': species_times[species][max_idx] if include_time_info else None
                    }
                elif aggregate_method == 'count':
                    # Use the average confidence of all detections
                    aggregated_species[species] = {
                        'confidence': sum(scores) / len(scores),
                        'times': species_times[species][0] if include_time_info else None  # Use first detection time
                    }
            
            # Sort by confidence
            sorted_species = sorted(aggregated_species.items(), key=lambda x: x[1]['confidence'], reverse=True)
            
            # Generate results - limited to max_detections
            for i in range(max_detections):
                if i < len(sorted_species):
                    species_name, info = sorted_species[i]
                    results[f'bird_{i+1}'] = [species_name]
                    results[f'confidence_{i+1}'] = [info['confidence']]
                    
                    if include_time_info and info['times']:
                        results[f'start_time_{i+1}'] = [info['times'][0]]
                        results[f'end_time_{i+1}'] = [info['times'][1]]
                    elif include_time_info:
                        results[f'start_time_{i+1}'] = [None]
                        results[f'end_time_{i+1}'] = [None]
                else:
                    results[f'bird_{i+1}'] = [None]
                    results[f'confidence_{i+1}'] = [None]
                    if include_time_info:
                        results[f'start_time_{i+1}'] = [None]
                        results[f'end_time_{i+1}'] = [None]
            
            # If including all detections is required
            if include_all_detections:
                all_detections_formatted = []
                for detection in detections:
                    all_detections_formatted.append({
                        'common_name': detection['common_name'],
                        'scientific_name': detection.get('scientific_name', ''),
                        'confidence': detection['confidence'],
                        'start_time': detection['start_time'],
                        'end_time': detection['end_time']
                    })
                results['all_detections'] = [all_detections_formatted]
            
            return pd.DataFrame(results)
            
        except Exception as e:
            print(f"Error in BirdNET analysis: {e}")
            # Return empty results with config-aware column count
            empty_results = {}
            try:
                _bcfg = _cfg_get('analyzer.birdnet', None)
                _params = _node_get(_bcfg, 'parameters', None)
                max_detections = int(_node_get(_params, 'max_detections', 5))
            except Exception:
                max_detections = 5
            for i in range(1, max_detections + 1):
                empty_results[f'bird_{i}'] = [None]
                empty_results[f'confidence_{i}'] = [None]
            return pd.DataFrame(empty_results)
