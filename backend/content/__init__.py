"""Topic files for medical, legal, and safeguarding text.

One JSON file per topic per language lives in content/am and content/en.
The process loads them into ReviewedContent. Survivor messages are never
written here.
"""

from pathlib import Path

CONTENT_DIR = Path(__file__).resolve().parent
