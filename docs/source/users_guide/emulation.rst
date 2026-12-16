Implementing the emulator
=========================

Once the application has been prepared, AutoRPE can be used to
introduce the Reduced Precision Emulator (RPE) library into the
Fortran source code.

This section describes how to perform the transformation, the files
generated during this process and the steps required to compile
and execute the transformed application.

Configuration
-------------

The RPE implementation can be configured through the following
command-line options:

.. list-table::
   :header-rows: 1
   :widths: 23 55 22

   * - Option
     - Purpose
     - Default value
   * - ``--extension``
     - File extensions of the source files to be processed.
       Multiple extensions can be provided.
     - ``.f90``
   * - ``--black-list-file``
     - File containing the list of source files whose real
       declarations should remain unchanged. Lines beginning
       with ``#`` are treated as comments.
     - NEMO-specific blacklist
   * - ``--working-precision``
     - Additional names used as working-precision specifiers.
       Multiple specifiers can be provided. Names are
       case-insensitive, and ``wp`` is recognised by default.
     - ``None``
   * - ``--main``
     - Main module in which precision-reading calls should be
       inserted. If a main program is present, it will
       automatically be selected.
     - ``None``
   * - ``--database-name``
     - Filename of the generated Vault.
     - ``vault.pkl``
   * - ``--namelist-path``
     - Path to the generated precision namelist.
     - ``namelist_precisions``

Multiple file extensions and working-precision specifiers can be
provided as space-separated values:

.. code-block:: bash

   --extension .f90 .F90 --working-precision precision_A precision_B

Parameters, blacklisted declarations and certain external interfaces
are excluded from conversion. These exclusions may propagate through
variable and procedure dependencies.

Performing the transformation
-----------------------------

The RPE implementation is performed using the
``AutoRPE-ImplementRPEtoSource`` command.

Before executing the command, ensure that the source code and
configuration have been prepared as described in
:doc:`preparation_configuration`.

A basic transformation can be performed with:

.. code-block:: bash

   AutoRPE-ImplementRPEtoSource \
       -i preprocessed_sources \
       -o rpe_sources

Additional options allow the transformation to be adapted to
the requirements of the application.


Generated files
---------------

During the RPE implementation process, AutoRPE generates the
transformed Fortran sources and the files required to manage
variable precisions.

RPE-enabled sources
~~~~~~~~~~~~~~~~~~~

The transformed source files contain the modifications required
to introduce the RPE library into the original application,
including variable declarations, library imports and the
instructions required to assign numerical precisions.

Precision management module
~~~~~~~~~~~~~~~~~~~~~~~~~~~

AutoRPE generates an additional Fortran module,
``read_precisions.f90``, responsible for reading and managing
the numerical precisions of the transformed variables.

The module also provides functionality for collecting variable
usage information during the execution of the application.

Precision namelist
~~~~~~~~~~~~~~~~~~

The generated precision namelist contains the ``sbits`` values
associated with the transformed variables, together with comments
identifying their names and corresponding routines and modules.

These values can be modified between executions without
recompiling the application.

Further information on the structure and modification of this
file is provided in :doc:`managing_precisions`.

Vault
~~~~~

The Vault is a database containing information about the analysed
source code, including variables, their attributes, subprograms
and their dependencies.

It is used throughout the different stages of the AutoRPE workflow
and should be preserved together with the corresponding transformed
sources and precision namelist.

Refer to :doc:`vault` for further information.


Compilation and execution
-------------------------

Compiling the transformed application
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The transformed application must be compiled together with the
RPE library and the dependencies of the original application.

Ensure that:

- The RPE library has been compiled using a compatible Fortran
  compiler.
- The RPE module files are accessible during compilation.
- The RPE library is linked to the application.
- The generated ``read_precisions.f90`` module is compiled before
  the source files that depend on it.

The integration of these additional files into the compilation
process depends on the build system of the application.

Adapting application namelists
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The conversion of real variables into the ``rpe_var`` derived
type may require modifications to the original application
namelists.

AutoRPE provides a command to automate these modifications:

.. code-block:: bash

   AutoRPE-AdaptNamelists \
       --database vault.pkl \
       --namelist model.nml

.. warning::

   This command modifies the application namelist in place.
   Keep a copy of the original file before executing it.

This command is intended for application input namelists, not
for the precision namelist generated by AutoRPE.

Initialising variable precisions
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The generated ``read_precisions.f90`` module reads the numerical
precision configuration from the ``namelist_precisions`` file
in the execution directory.

Ensure that the precision-reading and initialisation routines
are called before the transformed variables are used in
numerical calculations.

Reference validation
~~~~~~~~~~~~~~~~~~~~

Before reducing the numerical precision of any variable, execute
the transformed application using the default precision
configuration.

Compare the results against those obtained from the original
application in the reference experiment described in
:doc:`preparation_configuration`.

This step allows potential issues introduced during the RPE
implementation to be identified independently of the effects
of reduced numerical precision.

Variable usage information
--------------------------

Collecting usage information
~~~~~~~~~~~~~~~~~~~~~~~~~~~~

AutoRPE provides functionality to identify which transformed
variables are used during the execution of the application.

When the generated ``print_used_variables`` routine is called,
a file named ``used_variables.txt`` is produced, containing
variable IDs, names, routines, modules and usage flags.

This information can be used to identify variables that have
not been exercised during a particular experiment.

.. note::

   A variable that is not used during a particular execution
   may still be used under different application configurations
   or simulation conditions.

Merging usage reports
~~~~~~~~~~~~~~~~~~~~~

Usage information obtained from multiple executions can be
combined using the following command:

.. code-block:: bash

   AutoRPE-MergeUsedVariables \
       -o merged_usage.txt \
       run1/used_variables.txt \
       run2/used_variables.txt

The input reports must correspond to the same transformed
source code, since the merging process relies on the variable
ordering and layout of the generated files.