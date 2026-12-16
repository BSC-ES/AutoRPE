Architecture
============

AutoRPE is organised into different components responsible
for Fortran source-code analysis, source-code transformations
and precision sensitivity analysis.

This section describes the organisation of the repository
and the responsibilities of its main components.


Repository structure
--------------------

The following diagram shows the main directories of the
AutoRPE repository:

.. code-block:: text

   AutoRPE/
   ├── AutoRPE/
   │   ├── AdditionalFiles/
   │   ├── Scripts/
   │   ├── Shared/
   │   ├── UtilsRPE/
   │   │   ├── Classes/
   │   │   ├── preprocess/
   │   │   └── postproc/
   │   └── UtilsWorkflow/
   ├── AutoRPE-Tests/
   │   ├── ImplementRPETests/
   │   ├── ScriptsTests/
   │   └── UtilsRPETests/
   ├── Examples/
   └── docs/

The responsibilities of these directories are summarised
in the following table:

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Directory
     - Description
   * - ``AutoRPE/``
     - Main Python package.
   * - ``AutoRPE/AdditionalFiles/``
     - Auxiliary files, default blacklists, Fortran intrinsics
       and source-code templates.
   * - ``AutoRPE/Scripts/``
     - Command-line entry points.
   * - ``AutoRPE/Shared/``
     - Shared utility functions.
   * - ``AutoRPE/UtilsRPE/``
     - Fortran source-code analysis, dependency management
       and source-code transformations.
   * - ``AutoRPE/UtilsRPE/Classes/``
     - Internal representation of Fortran source-code
       entities and the Vault.
   * - ``AutoRPE/UtilsRPE/preprocess/``
     - Internal source-code preprocessing.
   * - ``AutoRPE/UtilsRPE/postproc/``
     - Source-code post-processing and precision-related
       transformations.
   * - ``AutoRPE/UtilsWorkflow/``
     - Precision sensitivity analysis and experiment
       management.
   * - ``AutoRPE-Tests/``
     - Test suite and Fortran test cases.
   * - ``Examples/``
     - Examples demonstrating the use of AutoRPE.
   * - ``docs/``
     - Sphinx documentation.


Main components
---------------

The internal architecture of AutoRPE is organised around
two main packages, ``UtilsRPE`` and ``UtilsWorkflow``,
supported by command-line scripts, shared utilities and
auxiliary files.

.. figure:: ../images/internal_architecture.svg
   :width: 100%
   :align: center
   :figclass: bordered-figure

   Overview of the main components of AutoRPE.

Command-line interface
~~~~~~~~~~~~~~~~~~~~~~

The ``Scripts`` directory contains the entry points for
the different operations provided by AutoRPE.

These scripts provide the interface between the user and
the internal Python modules responsible for performing
each operation.

Source-code analysis and transformations
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The ``UtilsRPE`` package contains the main implementation
of the source-code analysis and transformation mechanisms
of AutoRPE.

Its responsibilities include:

- Preprocessing and analysis of Fortran source code.
- Identification of variables, procedures and modules.
- Management of variable dependencies and precision
  specifiers.
- Implementation of reduced-precision emulation.
- Native mixed-precision transformations.
- Source-code post-processing.

Internal data structures
~~~~~~~~~~~~~~~~~~~~~~~~

The ``UtilsRPE/Classes`` directory contains the classes
used to represent the different entities identified
during source-code analysis.

The ``Vault`` class acts as the central data structure,
providing access to variables, modules, procedures,
interfaces and their relationships.

Precision sensitivity analysis
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The ``UtilsWorkflow`` package contains the components
associated with precision sensitivity analysis, including
precision search algorithms, job management and remote
execution.

Shared utilities and auxiliary files
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The ``Shared`` directory contains common utility functions,
while ``AdditionalFiles`` contains auxiliary resources
used by AutoRPE, including blacklists, Fortran intrinsic
definitions and the template for the generated
``read_precisions`` module.


Internal architecture and data flow
-----------------------------------

The Vault plays a central role in source-code analysis
and transformation. During the analysis, information about
variables, modules, procedures and their dependencies is
collected and stored in the Vault. This information can
then be accessed by the different components responsible
for modifying the source code.

The precision namelist provides a connection between
reduced-precision emulation, precision sensitivity analysis
and native mixed-precision transformations.

The following sections describe the internal components
and their responsibilities in greater detail.