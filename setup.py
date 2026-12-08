"""Map shared source assets to the application's resource package."""
from setuptools import find_packages, setup


setup(packages=find_packages(include=('core', 'core.*')) + ['core.resources'])
