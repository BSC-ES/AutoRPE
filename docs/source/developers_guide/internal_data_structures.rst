Internal data structures
========================

AutoRPE uses a set of Python classes to represent the
entities identified during source-code analysis and
store the information required for subsequent
transformations.

These classes are implemented in ``UtilsRPE/Classes/``.


Source-code representation
--------------------------

The following classes provide an internal representation
of the Fortran source code:

.. list-table::
   :header-rows: 1
   :widths: 25 75

   * - Class
     - Description
   * - ``SourceFile``
     - Stores the source-code lines, file information
       and masked string substitutions.
   * - ``Module``
     - Extends ``SourceFile`` with information about
       variables, subprograms and accessible modules.
   * - ``Procedure``
     - Provides a common representation of code blocks,
       including their variables and scope.
   * - ``Subprogram``
     - Extends ``Procedure`` with information about
       dummy arguments, interfaces and internal subprograms.
   * - ``Function`` and ``SubRoutine``
     - Specialisations of ``Subprogram`` representing
       Fortran functions and subroutines.
   * - ``DerivedType``
     - Represents derived types, their members and
       type extensions.
   * - ``LineInfo``
     - Associates each source-code line with its
       corresponding code block and loop nesting depth.


Variables and interfaces
------------------------

The ``Variable`` class stores the information associated
with each variable, including its type, dimensions,
scope, declaration, attributes and precision dependencies.

Each variable has a hash identifier (``hash_id``)
generated from its name, procedure and module. Variables
included in the precision namelist are also assigned
a numerical identifier (``id``).

The ``Interface`` class stores the procedures associated
with a Fortran interface. It generates keys based on
the types and dimensions of their mandatory arguments,
including precision-independent keys used to identify
alternative precision implementations.


The Vault
---------

The ``Vault`` class acts as the central data structure
connecting the different objects generated during
source-code analysis.

It maintains collections and dictionaries of variables,
modules, subprograms, interfaces, derived types and
procedure calls. These structures allow information to
be retrieved by name, scope, numerical identifier or
hash identifier.

Case-insensitive containers, implemented in
``CaseInsensitiveUtils.py``, are used throughout these
structures to accommodate the case-insensitive nature
of Fortran.

The Vault also provides methods for managing variable
dependencies, accessible entities and precision
configurations.

For information on loading, exploring and reusing the
Vault, refer to the corresponding section of the
:doc:`../users_guide/vault` User's Guide.