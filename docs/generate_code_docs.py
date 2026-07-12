import os
import datetime

def generate_docs(source_root, output_file):
    """
    Traverses the source_root directory and aggregates all Python files into a Markdown file.
    """
    
    # Absolute path to the source root
    root_abs = os.path.abspath(source_root)
    
    with open(output_file, 'w', encoding='utf-8') as f:
        # Write Header
        f.write(f"# Tethys System Codebase Documentation\n\n")
        f.write(f"Generated on: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        f.write(f"This document contains the aggregated source code for the Tethys System.\n")
        f.write(f"Root directory: `{os.path.basename(root_abs)}`\n\n")
        f.write(f"---\n\n")

        for root, dirs, files in os.walk(root_abs):
            # Sort for consistent order
            dirs.sort()
            files.sort()
            
            # Skip __pycache__ and other hidden directories
            if '__pycache__' in dirs:
                dirs.remove('__pycache__')
            dirs[:] = [d for d in dirs if not d.startswith('.')]

            # Calculate relative path from source root
            rel_path = os.path.relpath(root, root_abs)
            
            if rel_path == '.':
                level = 1
                display_path = os.path.basename(root_abs)
            else:
                level = rel_path.count(os.sep) + 2
                display_path = rel_path.replace(os.sep, '/')

            # Write Directory Header
            # Use appropriate markdown header level
            indent = '#' * min(level, 6)
            if rel_path != '.':
                 f.write(f"{indent} Directory: `{display_path}`\n\n")
            
            for file in files:
                if file.endswith('.py'):
                    file_path = os.path.join(root, file)
                    rel_file_path = os.path.join(rel_path, file).replace(os.sep, '/')
                    if rel_path == '.':
                         rel_file_path = file

                    f.write(f"{indent}# File: `{rel_file_path}`\n\n")
                    f.write(f"```python\n")
                    
                    try:
                        with open(file_path, 'r', encoding='utf-8') as source_code:
                            f.write(source_code.read())
                    except Exception as e:
                        f.write(f"# Error reading file: {e}\n")
                        
                    f.write(f"\n```\n\n")
                    f.write(f"---\n\n")

    print(f"Documentation generated at: {output_file}")

if __name__ == "__main__":
    # Define paths relative to this script
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(script_dir) # Assuming docs/ is one level deep
    
    source_dir = os.path.join(project_root, 'tethys_system')
    output_md = os.path.join(script_dir, 'tETHYS.md')
    
    if os.path.exists(source_dir):
        generate_docs(source_dir, output_md)
    else:
        print(f"Error: Source directory not found at {source_dir}")
