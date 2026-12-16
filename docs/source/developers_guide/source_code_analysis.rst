Source-code analysis
====================

Before performing any source-code transformation, AutoRPE
analyses the Fortran source files to identify the entities
defined within the application and the relationships
between them.

The information collected during this process is stored
in the Vault.


Source-code preprocessing
-------------------------

Before parsing, AutoRPE standardises the Fortran source
code to simplify its analysis. This includes normalising
statements and declarations, removing comments and
masking string literals.

These operations are implemented in
``UtilsRPE/preprocess/Preprocessor.py``.


Source-code parsing
-------------------

The main parsing mechanism is implemented in
``UtilsRPE/ObtainSourceFileInfo.py``, through the
``parse_sources`` function.

The analysis identifies variables, modules, subprograms,
interfaces and derived types, together with their
attributes, scopes and relationships.

The parsing mechanism relies on several auxiliary modules:

- ``RegexPattern.py``: definition of regular expressions
  for identifying Fortran constructs.
- ``MaskCreator.py``: masking of selected source-code
  elements to simplify their analysis.
- ``NatureDeterminer.py``: identification and classification
  of Fortran statements and expressions.
- ``AttributeParser.py``: extraction of variable attributes.
- ``CallManager.py``: identification of procedure calls
  and their arguments.


Dependency analysis
-------------------

Once the source code has been parsed, AutoRPE identifies
relationships between variables that impose constraints
on their numerical precision.

This analysis is implemented in ``UtilsRPE/TrackDependency.py``
and uses NetworkX to represent variable dependencies
as a graph. Variables are represented as nodes, while
relationships arising from procedure calls and pointer
assignments are represented as edges.

The connected components of the graph identify groups
of dependent variables. These relationships are stored
in the ``same_as`` attribute of each corresponding
variable in the Vault and are used during subsequent
source-code transformations.