# File: setup.py
# Description: This file defines the properties and dependencies of your Python package.
# It is used when you run `pip install .` to install your project locally,
# or when you distribute your project to others.

from setuptools import setup, find_packages

setup(
    name='tethys_system',
    version='0.1.0',
    author='AyinMostima',
    author_email='ayinmostima@sjtu.edu.cn',
    description='A comprehensive system for soundscape analysis.',
    packages=find_packages(),

    # This section declares the direct RUN-TIME dependencies of your project.
    # When your package 'tethys_system' is installed, pip will ensure these specific
    # versions of other packages are also installed.
    install_requires=[
        'pandas==2.3.1 ',
        'scikit-maad==1.5.1',   # CORRECTED: The package name is 'scikit-maad', not 'maad'.
        'librosa==0.11.0',
        'torch>=2.3.1',         # Use >= to allow for patch updates, consistent with requirements.
        'torchvision>=0.18.1',  # ADDED: Added torchvision for completeness.
        'soundfile==0.13.1',
        'numpy<2.0',            # Use a version range for NumPy for maximum compatibility.
        'openpyxl',             # Often used by pandas for Excel files, good to list explicitly.
        'scipy==1.13.1',
        'tqdm',                 # A useful progress bar utility.
        'birdnetlib==0.18.0',  # Explicitly adding birdnetlib itself here for clarity
        'tflite-runtime',
        "PyYAML"
    ],

    # Standard metadata for package classification on PyPI (Python Package Index).
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],

    # Specifies the minimum version of Python required to run your project.
    python_requires='>=3.8',
)

