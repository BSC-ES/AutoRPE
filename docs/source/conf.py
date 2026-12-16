from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

# -- Project information
project = 'AutoRPE'
author = 'Oriol Tintó Prims'
copyright = '2024'
release = '1.0.1'


# -- Master document (index file)
master_doc = 'index'


# -- Extensions and theme
extensions = [
    'sphinx.ext.napoleon',
    'sphinx.ext.autodoc',
    'sphinx.ext.viewcode',
    'sphinx_design',
    'sphinxcontrib.autoprogram',
    'nbsphinx',
    'nbsphinx_link',
    'sphinx_copybutton',
]

html_theme = "pydata_sphinx_theme"

# Same theme as the other BSC-ES tool docs (Autosubmit), with the APP section layout.
html_theme_options = {
    "header_links_before_dropdown": 5,
    "show_nav_level": 3,
    "navigation_depth": 3,
    "show_toc_level": 3,
    "use_edit_page_button": False,
    "icon_links": [
        {
            "name": "Source code",
            "url": "https://earth.bsc.es/gitlab/ces/hpc-for-es-team/AutoRPE",
            "icon": "fa-brands fa-gitlab",
            "type": "fontawesome",
        },
    ],
    "navbar_start": ["navbar-logo"],
    "navbar_center": ["navbar-nav"],
    "navbar_end": ["navbar-icon-links"],
    "navbar_persistent": ["search-button", "theme-switcher"],
    "footer_start": ["copyright", "sphinx-version"],
    "footer_end": ["theme-version"],
    "logo": {
        "image_light": "_static/logo_lightmode_bw.svg",
        "image_dark": "_static/logo_darkmode_bw.svg",
    },
}


html_logo = "_static/logo.svg"
html_favicon = "_static/favicon.svg"
html_sidebars = {"**": ["sidebar-nav-bs"], "index": [], "getting_started": []}

# -- Paths for templates and static files
templates_path = ['_templates']
html_static_path = ['_static']
html_css_files = ['custom.css']

# -- Path setup for source files
source_suffix = '.rst'  # File extension for source files

# -- Ignore external libraries
autodoc_mock_imports = ["tqdm", "paramiko", "networkx"]
# -- API documentation
autosummary_generate = False

autodoc_default_options = {
    "members": True,
    "member-order": "bysource",
    "undoc-members": False,
    "show-inheritance": True,
}

autodoc_typehints = "description"

nbsphinx_execute = 'never'
exclude_patterns = ['**/.ipynb_checkpoints']

suppress_warnings = ["config.cache"]