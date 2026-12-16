Preparing your application
==========================

Before implementing RPE, the original Fortran application must be
prepared for source-code analysis and transformation. This section
describes the preparation of the input sources and the configuration
of the transformation process.

Source-code preparation
-----------------------

The original application should compile and run correctly before
introducing RPE. Ensure that the required compilers, libraries and
application-specific dependencies are available.

Preprocessing
~~~~~~~~~~~~~

AutoRPE operates on **preprocessed Fortran source code**. If the
application uses preprocessor directives, macros or conditional
compilation, the sources must be preprocessed using the same
configuration and preprocessing flags as those used to compile
the original application.

This ensures that the source code analysed by AutoRPE corresponds
to the configuration under study, since changes to preprocessing
options may alter the variables, procedures and dependencies
present in the code.

The procedure for obtaining the preprocessed sources depends on
the build system of the application.


Source-code organisation
~~~~~~~~~~~~~~~~~~~~~~~~

AutoRPE expects all input source files to be located in a single
directory. If the original application uses a nested directory
structure, the preprocessed source files must be collected into
a single directory before performing the transformation.

Keep the original sources, preprocessed sources, transformed sources
and experiment outputs in separate directories. For example:

.. code-block:: text

   experiment/
   ├── original_sources/
   ├── preprocessed_sources/
   ├── rpe_sources/
   └── results/

The input directory (``preprocessed_sources``) should contain the preprocessed source files to be
modified by AutoRPE, as well as the source dependencies needed for
their analysis, including:

- Modules containing variable and parameter declarations.
- Modules defining precision specifiers and derived types.
- Source files containing functions and subroutines.
- Modules containing procedure interfaces.

Missing dependencies may prevent AutoRPE from correctly identifying
variable attributes, resolving procedure calls or determining the
transformations required to maintain type compatibility.

The output directory (``rpe_sources``) will contain the transformed Fortran sources.

.. warning::

   The RPE implementation command deletes an existing output source
   directory before recreating it. Never use the original or preprocessed
   source directory as the output directory.

Application-specific configuration
----------------------------------

Precision specifiers
~~~~~~~~~~~~~~~~~~~~

Fortran applications may define numerical precision using explicit
kind values, named precision parameters or precision parameters
imported from other modules.

AutoRPE automatically identifies and classifies precision specifiers
during source-code analysis. By default, the following mappings
are used:

.. list-table::
   :header-rows: 1
   :widths: 40 60

   * - Specifier
     - Precision
   * - ``wp``
     - Working precision
   * - ``dp``, ``8``
     - Double precision
   * - ``sp``, ``4``
     - Single precision

Additional precision specifiers are identified and classified by
analysing their declarations and resolving their definitions.

However, an application may use a different name to represent its
working precision (for example, OpenIFS uses ``jprb`` alongside
``wp``). Since working precision can correspond to either single
or double precision depending on the application configuration,
its role cannot necessarily be inferred from its definition alone.

In such cases, additional working-precision specifiers must be
explicitly provided using the ``--working-precision`` option,
as described in the following section.

.. important::
     It is the user's responsibility to identify any additional
     working-precision specifiers used in the code and
     provide them to AutoRPE.

.. It is therefore the user's responsibility to identify any additional
.. working-precision specifiers used in the application and provide
.. them to AutoRPE using the ``--working-precision`` option.
.. The specifier ``wp`` is recognised by default and does not need
.. to be explicitly provided.


Setting the working precision
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

By default, AutoRPE assumes that the working precision of the
application corresponds to double precision (``dp``).

The working precision configured in AutoRPE should match that of
the original application, allowing the tool to correctly resolve
the numerical precision of variables declared using working-precision
specifiers.

If the original application uses single precision as its working
precision, this can be configured through the Python interface:

.. code-block:: python

   from AutoRPE.UtilsRPE import VariablePrecision

   VariablePrecision.set_working_precision("sp")


.. Before introducing RPE, identify how numerical precision is defined in
.. the original application. Fortran applications may use intrinsic kind
.. values, named precision parameters or precision parameters imported
.. from other modules.

.. The working precision selected for the transformation should correspond
.. to the original precision of the variables under study. For example,
.. when using the Python interface, double precision can be selected with:

.. .. code-block:: python

..    from AutoRPE.UtilsRPE import VariablePrecision

..    VariablePrecision.set_working_precision("dp")

Blacklists
~~~~~~~~~~

Blacklists allow selected source entities to be excluded from the RPE
transformation. They are useful when certain parts of the application
must retain their original representation or are not suitable for
transformation.

.. The default blacklist contains model-specific entries and should be
.. reviewed before applying AutoRPE to a different application.
.. important::

   If no custom blacklist is provided, AutoRPE uses a default
   blacklist originally created for NEMO, containing
   application-specific I/O and communication files.
   Users should either provide a blacklist appropriate for their
   application or review the default one.

A custom blacklist can be supplied using the ``--black-list-file``
option. For example, a file named ``blacklist.txt`` may contain:

.. code-block:: text

     # Banned files

     module_a.f90
     module_b.f90
     program_c.f90

The blacklist can then be provided when executing AutoRPE:

.. code-block:: bash

   AutoRPE-ImplementRPEtoSource \
       -i preprocessed_sources \
       -o rpe_sources \
       --black-list-file blacklist.txt

Refer to :doc:`../command-line` for the available command-line options.

Preparing a reference experiment
--------------------------------

Before exploring reduced numerical precision, establish a **reference
experiment** using the original application. This provides a baseline
against which the numerical behaviour of the transformed application
can be assessed.

To ensure that subsequent experiments are comparable and reproducible,
the following information should be recorded and preserved:

- **Source code:** revision or version of the original application.
- **Application configuration:** selected components, parameters
  and preprocessing options.
- **Compilation environment:** compiler, compilation flags and
  library versions.
- **Initial conditions and input data:** input files, restart files
  and initialisation parameters, where applicable.
- **Experiment settings:** simulation duration, timestep, runtime
  parameters and parallelisation configuration, where applicable.
- **Reference results:** output files and relevant numerical
  diagnostics for subsequent validation.

Once the sources and reference experiment have been prepared,
continue with :doc:`emulation`.

.. Before exploring reduced numerical precision, establish a reference
.. experiment using the original application. This provides a baseline
.. against which the numerical behaviour of the transformed application
.. can be assessed.

.. Record the source-code revision, application configuration, preprocessing
.. options, compiler and compilation flags, initial conditions and relevant
.. simulation settings to ensure that subsequent experiments are comparable
.. and reproducible.

.. Once the sources and reference experiment have been prepared, continue
.. with :doc:`emulation`.