Native mixed-precision transformations
======================================

Once a suitable precision configuration has been identified,
AutoRPE can be used to generate a native mixed-precision
version of the original Fortran application.

Unlike the RPE-enabled application, where reduced numerical
precision is emulated through the ``rpe_var`` derived type,
the native mixed-precision application uses actual Fortran
precision specifiers.

This allows the potential computational and memory benefits
of reduced numerical precision to be evaluated.

This section describes how to perform the mixed-precision
transformation and the steps required to compile, validate
and benchmark the resulting application.

Configuration
-------------

The native mixed-precision transformation can be configured
through the following command-line options:

.. list-table::
   :header-rows: 1
   :widths: 30 50 20

   * - Option
     - Purpose
     - Default value
   * - ``--preprocessed-input-files``
     - Path to the original preprocessed Fortran sources.
     - Required
   * - ``--output-folder``
     - Path to the directory where the mixed-precision
       source files will be stored.
     - Required
   * - ``--root-namelist``
     - Path to the precision namelist containing the
       selected precision configuration.
     - Required
   * - ``--vault``
     - Path to an existing Vault. This option allows
       a previously generated database to be reused,
       primarily for debugging purposes.
     - ``None``
   * - ``--database-name``
     - Filename of the generated Vault.
     - ``vault.pkl``

The input source directory, output directory and precision
namelist must exist before executing the transformation.


Performing the transformation
-----------------------------

The native mixed-precision transformation is performed using
the ``AutoRPE-ImplementMixedtoSources`` command.

The transformation is applied to the original preprocessed
Fortran sources, rather than to the RPE-enabled sources.
The precision namelist specifies the numerical precision
configuration to be implemented.

A basic transformation can be performed with:

.. code-block:: bash

   mkdir -p mixed_precision_sources

   AutoRPE-ImplementMixedtoSources \
       --preprocessed-input-files preprocessed_sources \
       --output-folder mixed_precision_sources \
       --root-namelist namelist_precisions

The resulting mixed-precision source files will be stored
in the specified output directory.